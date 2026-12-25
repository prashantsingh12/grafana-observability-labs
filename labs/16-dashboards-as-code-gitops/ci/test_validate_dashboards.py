#!/usr/bin/env python3
"""Unit tests for ci/validate_dashboards.py (stdlib unittest only)."""

from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import validate_dashboards as vd


def _base_dashboard(**overrides) -> dict:
    doc = {
        "id": None,
        "uid": "valid-dash-01",
        "title": "Valid Dashboard",
        "schemaVersion": 39,
        "editable": False,
        "panels": [
            {
                "type": "timeseries",
                "title": "RPS",
                "datasource": {"type": "prometheus", "uid": "prometheus"},
                "targets": [
                    {
                        "refId": "A",
                        "datasource": {"type": "prometheus", "uid": "prometheus"},
                        "expr": "sum(rate(http_requests_total[$__rate_interval]))",
                    }
                ],
            }
        ],
    }
    doc.update(overrides)
    return doc


class TestValidateDashboards(unittest.TestCase):
    def _run(self, doc: dict) -> list[str]:
        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td) / "dash.json"
            p.write_text(json.dumps(doc), encoding="utf-8")
            return vd.validate_dashboard(p, {})

    def test_repo_dashboards_pass(self) -> None:
        self.assertEqual(vd.main(), 0)

    def test_panels_null_and_missing_do_not_crash(self) -> None:
        self.assertTrue(any("panels must be a list" in e for e in self._run(_base_dashboard(panels=None))))
        doc = _base_dashboard()
        del doc["panels"]
        self.assertTrue(any("panels must be a list" in e for e in self._run(doc)))

    def test_targets_null_and_null_target_item(self) -> None:
        doc = _base_dashboard()
        doc["panels"][0]["targets"] = None
        self.assertTrue(any("targets must be a list" in e for e in self._run(doc)))
        doc["panels"][0]["targets"] = [None]
        self.assertTrue(any("must be an object" in e for e in self._run(doc)))

    def test_uid_trailing_newline_rejected(self) -> None:
        errs = self._run(_base_dashboard(uid="valid-dash-01\n"))
        self.assertTrue(any("invalid or missing uid" in e for e in errs))

    def test_editable_true_rejected(self) -> None:
        errs = self._run(_base_dashboard(editable=True))
        self.assertTrue(any("editable must be false" in e for e in errs))

    def test_short_rate_and_increase_windows_rejected(self) -> None:
        for expr in ("rate(foo[15s])", "increase(foo[5s])", "rate(foo[500ms])"):
            doc = _base_dashboard()
            doc["panels"][0]["targets"][0]["expr"] = expr
            errs = self._run(doc)
            self.assertTrue(any("short rate/increase window" in e for e in errs), f"Missed {expr}: {errs}")

    def test_datasource_type_mismatch_rejected(self) -> None:
        doc = _base_dashboard()
        doc["panels"][0]["datasource"] = {"type": "loki", "uid": "prometheus"}
        errs = self._run(doc)
        self.assertTrue(any("datasource type must be 'prometheus'" in e for e in errs))

    def test_row_header_allowed_and_collapsed_row_checked(self) -> None:
        ok_doc = _base_dashboard(
            panels=[{"type": "row", "title": "Section", "panels": []}]
        )
        self.assertEqual(self._run(ok_doc), [])

        bad_row = _base_dashboard(
            panels=[
                {
                    "type": "row",
                    "title": "Collapsed",
                    "panels": [
                        {
                            "type": "timeseries",
                            "title": "Nested",
                            "datasource": {"type": "prometheus", "uid": "wrong"},
                            "targets": [],
                        }
                    ],
                }
            ]
        )
        errs = self._run(bad_row)
        self.assertTrue(any("disallowed datasource uid" in e for e in errs))

    def test_localhost_ipv6_caught_and_example_domain_allowed(self) -> None:
        ipv6_doc = _base_dashboard(links=[{"url": "http://[::1]:8000/health"}])
        self.assertTrue(any("[::1]" in e for e in self._run(ipv6_doc)))

        safe_doc = _base_dashboard(links=[{"url": "https://localhost.example.com/docs"}])
        self.assertEqual(self._run(safe_doc), [])

    def test_single_secret_marker_error(self) -> None:
        doc = _base_dashboard()
        doc["panels"][0]["targets"][0]["expr"] = "Bearer secret_token"
        errs = self._run(doc)
        self.assertEqual(sum("potential secret marker" in e for e in errs), 1)


if __name__ == "__main__":
    unittest.main()
