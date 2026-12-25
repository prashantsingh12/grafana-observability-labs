#!/usr/bin/env python3
"""CI policy validator for GitOps-managed Grafana dashboard JSON files (stdlib only).

Note: Performs dashboard structure, UID, interval, and potential secret-marker checks.
Pair with dedicated secret scanning (e.g., gitleaks) and PromQL tooling in production.
"""

from __future__ import annotations

import json
import pathlib
import re
import sys

ALLOWED_DATASOURCES = {"prometheus": "prometheus"}
UID_PATTERN = re.compile(r"[a-zA-Z0-9_-]{3,40}")
SHORT_RATE_WINDOW = re.compile(r"\b(?:i?rate|increase)\([^]]*\[(?:\d+ms|(?:[1-9]|[1-5]\d)s)\]")
SECRET_PATTERNS = ("glsa_", "Bearer ", "password=")
LOCAL_URL_PATTERN = re.compile(
    r"https?://(?:127\.0\.0\.1|localhost|\[::1\])(?::\d+)?(?:/|[\"'\s,}\]]|$)"
)


def _check_datasource(ds: object, context: str, errors: list[str]) -> None:
    if not isinstance(ds, dict):
        errors.append(f"{context} uses invalid datasource object: {ds!r}")
        return
    uid = ds.get("uid")
    expected_type = ALLOWED_DATASOURCES.get(uid) if isinstance(uid, str) else None
    if expected_type is None:
        errors.append(f"{context} uses disallowed datasource uid: {ds!r}")
    elif ds.get("type") != expected_type:
        errors.append(f"{context} datasource type must be {expected_type!r} for uid {uid!r}, got {ds.get('type')!r}")


def _iter_panels(panels: list[object], errors: list[str]):
    """Yield data panels recursively, traversing collapsed rows and skipping row/text headers."""
    for idx, panel in enumerate(panels):
        if not isinstance(panel, dict):
            errors.append(f"panel at index {idx} must be an object, got {type(panel).__name__}")
            continue
        ptype = panel.get("type")
        if ptype == "row":
            nested = panel.get("panels", [])
            if not isinstance(nested, list):
                errors.append(f"row panel {panel.get('title', idx)!r} has non-list panels field")
                continue
            yield from _iter_panels(nested, errors)
            continue
        if ptype == "text":
            continue
        yield panel


def validate_dashboard(path: pathlib.Path, seen_uids: dict[str, pathlib.Path]) -> list[str]:
    errors: list[str] = []
    raw = path.read_text(encoding="utf-8")

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        return [f"invalid JSON: {exc}"]

    if not isinstance(data, dict):
        return ["root JSON value must be an object"]

    uid = data.get("uid")
    if not isinstance(uid, str) or not UID_PATTERN.fullmatch(uid):
        errors.append(f"invalid or missing uid: {uid!r} (expected 3-40 URL-safe chars)")
    elif uid in seen_uids:
        errors.append(f"duplicate uid {uid!r} (already used in {seen_uids[uid].as_posix()})")
    else:
        seen_uids[uid] = path

    if data.get("id") is not None:
        errors.append(f"id must be null for portable provisioning, got {data.get('id')!r}")

    if not isinstance(data.get("title"), str) or not data["title"].strip():
        errors.append("title must be a non-empty string")

    schema_ver = data.get("schemaVersion")
    if not isinstance(schema_ver, int) or isinstance(schema_ver, bool) or schema_ver < 36:
        errors.append(f"schemaVersion must be >= 36, got {schema_ver!r}")

    if data.get("editable") is not False:
        errors.append(f"editable must be false for GitOps dashboards, got {data.get('editable')!r}")

    panels = data.get("panels")
    if not isinstance(panels, list):
        errors.append("panels must be a list")
    elif not panels:
        errors.append("panels must not be empty")
    else:
        for panel in _iter_panels(panels, errors):
            title = panel.get("title", f"id={panel.get('id')}")
            _check_datasource(panel.get("datasource"), f"panel {title!r}", errors)

            targets = panel.get("targets", [])
            if not isinstance(targets, list):
                errors.append(f"panel {title!r} targets must be a list")
                continue
            for tidx, target in enumerate(targets):
                if not isinstance(target, dict):
                    errors.append(f"panel {title!r} target index {tidx} must be an object")
                    continue
                ref = target.get("refId", tidx)
                _check_datasource(target.get("datasource"), f"panel {title!r} target {ref}", errors)
                expr = target.get("expr", "")
                if isinstance(expr, str) and SHORT_RATE_WINDOW.search(expr):
                    errors.append(f"panel {title!r} uses short rate/increase window (<1m): {expr}")

    for secret in SECRET_PATTERNS:
        if secret in raw:
            errors.append(f"potential secret marker detected: {secret!r}")

    if LOCAL_URL_PATTERN.search(raw):
        errors.append("raw JSON hardcodes localhost/127.0.0.1/[::1] URL")

    return errors


def main() -> int:
    root = pathlib.Path(__file__).resolve().parent.parent
    dashboards_dir = root / "grafana" / "dashboards"
    files = sorted(dashboards_dir.rglob("*.json"))
    if not files:
        print(f"ERROR: no dashboard JSON files found under {dashboards_dir}")
        return 1

    seen_uids: dict[str, pathlib.Path] = {}
    failed = False
    for path in files:
        rel = path.relative_to(root).as_posix()
        errs = validate_dashboard(path, seen_uids)
        if errs:
            failed = True
            print(f"FAIL  {rel}")
            for err in errs:
                print(f"      - {err}")
        else:
            uid = json.loads(path.read_text(encoding="utf-8")).get("uid")
            print(f"PASS  {rel} (uid={uid})")

    if failed:
        print("\nDashboard validation FAILED.")
        return 1
    print(f"\nValidated {len(files)} dashboard(s) cleanly.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
