#!/usr/bin/env python3
"""Unit tests for Layer 1 (App) & Layer 2 (Alloy RE2) PII redaction and JSON log formatting.

Run inside the container:
  docker compose exec app python -m unittest -v test_redaction.py
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
import re
import tempfile
import unittest

os.environ["SIMULATE_BACKGROUND"] = "false"

import app as gw_app

SYNTHETIC_PII = (
    "Contact alice.patel@example.com or +1-415-555-0199, "
    "SSN 123-45-6789, API key sk-live-secret1234567890"
)
RAW_SECRETS = (
    "alice.patel@example.com",
    "123-45-6789",
    "415-555-0199",
    "sk-live-secret1234567890",
)


def _extract_alloy_replace_stages(alloy_text: str) -> list[tuple[str, str]]:
    """Parse stage.replace expression/replace pairs from config.alloy (backtick + quoted)."""
    stages: list[tuple[str, str]] = []
    kv_re = re.compile(
        r'(expression|replace)\s*=\s*(?:`([^`]*)`|"((?:\\.|[^"\\])*)")'
    )
    for match in re.finditer(r"stage\.replace\s*\{", alloy_text):
        idx = match.end()
        depth = 1
        in_str: str | None = None
        escaped = False
        while idx < len(alloy_text) and depth > 0:
            ch = alloy_text[idx]
            if in_str == '"':
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == '"':
                    in_str = None
            elif in_str == "`":
                if ch == "`":
                    in_str = None
            else:
                if ch in ('"', "`"):
                    in_str = ch
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
            idx += 1
        block = alloy_text[match.end() : idx - 1]
        pairs: dict[str, str] = {}
        for key, raw_val, quoted_val in kv_re.findall(block):
            if raw_val != "":
                pairs[key] = raw_val
            else:
                pairs[key] = bytes(quoted_val, "utf-8").decode("unicode_escape")
        if "expression" in pairs and "replace" in pairs:
            stages.append((pairs["expression"], pairs["replace"]))
    return stages


def _apply_alloy_stage_replace(line: str, expression: str, replacement: str) -> str:
    """Emulate Grafana Alloy stage.replace: replace ONLY capture group 1 inside match."""
    pattern = re.compile(expression)

    def _sub(match: re.Match[str]) -> str:
        if match.lastindex:
            full = match.group(0)
            s = match.start(1) - match.start(0)
            e = match.end(1) - match.start(0)
            return full[:s] + replacement + full[e:]
        return match.group(0)

    return pattern.sub(_sub, line)


class TestLlmLogsAndPiiRedaction(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.log_path = os.path.join(self.tmpdir.name, "test.log")
        self.logger = logging.getLogger(f"test-json-{id(self)}")
        self.logger.setLevel(logging.INFO)
        self.logger.propagate = False
        self.handler = logging.FileHandler(self.log_path, encoding="utf-8")
        self.handler.setFormatter(logging.Formatter("%(message)s"))
        self.logger.addHandler(self.handler)

    def tearDown(self) -> None:
        self.logger.removeHandler(self.handler)
        self.handler.close()
        self.tmpdir.cleanup()

    def _load_alloy_stages(self) -> list[tuple[str, str]]:
        alloy_path = Path(__file__).resolve().parent.parent / "config.alloy"
        if not alloy_path.exists():
            self.skipTest("config.alloy is outside /app inside container image")
        return _extract_alloy_replace_stages(alloy_path.read_text(encoding="utf-8"))

    def test_redact_pii_masks_all_four_types(self) -> None:
        masked, counts = gw_app.redact_pii(SYNTHETIC_PII)
        self.assertEqual(counts, {"email": 1, "ssn": 1, "phone": 1, "api_key": 1})
        self.assertIn("[APP_REDACTED_EMAIL]", masked)
        self.assertIn("[APP_REDACTED_SSN]", masked)
        self.assertIn("[APP_REDACTED_PHONE]", masked)
        self.assertIn("[APP_REDACTED_API_KEY]", masked)
        for secret in RAW_SECRETS:
            self.assertNotIn(secret, masked)

    def test_redact_pii_avoids_false_positives_on_timestamps_and_order_ids(self) -> None:
        clean = "2026-12-28T09:20:00Z Order #ORD-4821 model gpt-4o-mini"
        masked, counts = gw_app.redact_pii(clean)
        self.assertEqual(masked, clean)
        self.assertEqual(counts, {})

    def test_all_five_scenarios_write_valid_json_lines(self) -> None:
        for scenario in gw_app.VALID_SCENARIOS:
            with self.subTest(scenario=scenario):
                gw_app.handle_chat(
                    SYNTHETIC_PII if scenario == "pii_leak" else "Hello LLM",
                    scenario=scenario,
                    target_logger=self.logger,
                )
        self.handler.flush()
        lines = Path(self.log_path).read_text(encoding="utf-8").strip().splitlines()
        # 5 scenarios emit 6 lines (pii_leak writes Layer 1 masked + Layer 2 SDK test line).
        self.assertEqual(len(lines), 6)
        required = {"ts", "service", "env", "level", "event", "model", "request_id", "message"}
        for raw in lines:
            parsed = json.loads(raw)
            self.assertTrue(required.issubset(parsed.keys()))
            self.assertEqual(parsed["service"], "llm-gateway")

        # Verify Layer 1 line has zero raw PII.
        layer1 = next(json.loads(l) for l in lines if json.loads(l)["app_redacted"] is True)
        for secret in RAW_SECRETS:
            self.assertNotIn(secret, layer1["message"])

    def test_small_max_tokens_does_not_crash(self) -> None:
        r_ok = gw_app.handle_chat(
            "Short reply",
            scenario="ok",
            max_tokens=50,
            target_logger=self.logger,
        )
        r_pii = gw_app.handle_chat(
            SYNTHETIC_PII,
            scenario="pii_leak",
            max_tokens=20,
            target_logger=self.logger,
        )
        self.assertEqual(r_ok["http_status"], 200)
        self.assertEqual(r_pii["http_status"], 200)

    def test_alloy_re2_capture_groups_scrub_unredacted_line_and_keep_valid_json(self) -> None:
        stages = self._load_alloy_stages()
        self.assertEqual(len(stages), 5)

        gw_app.handle_chat(SYNTHETIC_PII, scenario="pii_leak", target_logger=self.logger)
        self.handler.flush()
        lines = Path(self.log_path).read_text(encoding="utf-8").strip().splitlines()
        sdk_line = next(l for l in lines if json.loads(l)["event"] == "upstream_sdk_debug")

        scrubbed = sdk_line
        for expr, repl in stages:
            scrubbed = _apply_alloy_stage_replace(scrubbed, expr, repl)

        for secret in RAW_SECRETS:
            self.assertNotIn(secret, scrubbed)
        for tag in (
            "[ALLOY_REDACTED_EMAIL]",
            "[ALLOY_REDACTED_SSN]",
            "[ALLOY_REDACTED_PHONE]",
            "[ALLOY_REDACTED_API_KEY]",
        ):
            self.assertIn(tag, scrubbed)

        parsed = json.loads(scrubbed)
        self.assertEqual(parsed["event"], "upstream_sdk_debug")

    def test_alloy_regexes_preserve_benign_words_spacing_and_long_numeric_ids(self) -> None:
        stages = self._load_alloy_stages()

        def scrub(s: str) -> str:
            out = s
            for expr, repl in stages:
                out = _apply_alloy_stage_replace(out, expr, repl)
            return out

        benign = "task-orchestrator-01 disk-nvme0n1-volume flask-llm-gateway Order 999415-555-019999"
        self.assertEqual(scrub(benign), benign)
        self.assertEqual(scrub("Call 415-555-0199 now"), "Call [ALLOY_REDACTED_PHONE] now")
        self.assertEqual(scrub("(415)555-0199"), "[ALLOY_REDACTED_PHONE]")
        self.assertEqual(
            scrub("415-555-0101 415-555-0102 415-555-0103"),
            "[ALLOY_REDACTED_PHONE] [ALLOY_REDACTED_PHONE] [ALLOY_REDACTED_PHONE]",
        )

    def test_unknown_model_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            gw_app.handle_chat(
                "hi",
                model="unbounded-model-123",
                target_logger=self.logger,
            )

    def test_caller_prompt_never_persists_unredacted_in_pii_leak(self) -> None:
        caller_secret = (
            "real.user@bank.test key sk-real-caller-secret99999 top-secret-zebra-passphrase"
        )
        gw_app.handle_chat(
            caller_secret,
            scenario="pii_leak",
            target_logger=self.logger,
        )
        self.handler.flush()
        raw_file = Path(self.log_path).read_text(encoding="utf-8")
        self.assertNotIn("real.user@bank.test", raw_file)
        self.assertNotIn("sk-real-caller-secret99999", raw_file)
        self.assertNotIn("top-secret-zebra-passphrase", raw_file)
        self.assertIn("Simulated unredacted SDK canary:", raw_file)


if __name__ == "__main__":
    unittest.main()
