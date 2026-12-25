#!/usr/bin/env python3
"""CI validator for GitOps-managed Grafana dashboard JSON files (stdlib only)."""

from __future__ import annotations

import json
import pathlib
import re
import sys

ALLOWED_DATASOURCE_UIDS = {"prometheus"}
UID_PATTERN = re.compile(r"^[a-zA-Z0-9_-]{3,40}$")
SHORT_RATE_WINDOW = re.compile(r"\bi?rate\([^]]*\[(?:[1-9]|1[0-4])s\]")
SECRET_PATTERNS = ("glsa_", "Bearer ", "password=")
LOCAL_URL_PATTERN = re.compile(r"https?://(?:127\.0\.0\.1|localhost)(?::\d+)?")


def _iter_panels(panels: list[object]):
    """Yield data panels recursively, traversing collapsed rows and skipping row/text headers."""
    for panel in panels:
        if not isinstance(panel, dict):
            continue
        ptype = panel.get("type")
        if ptype == "row":
            nested = panel.get("panels", [])
            if isinstance(nested, list):
                yield from _iter_panels(nested)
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
    if not isinstance(uid, str) or not UID_PATTERN.match(uid):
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
    if not isinstance(schema_ver, int) or schema_ver < 36:
        errors.append(f"schemaVersion must be >= 36, got {schema_ver!r}")

    if data.get("editable") is not False:
        errors.append(f"editable must be false for GitOps dashboards, got {data.get('editable')!r}")

    for panel in _iter_panels(data.get("panels", [])):
        title = panel.get("title", f"id={panel.get('id')}")
        ds = panel.get("datasource")
        if not isinstance(ds, dict) or ds.get("uid") not in ALLOWED_DATASOURCE_UIDS:
            errors.append(f"panel {title!r} uses disallowed datasource uid: {ds!r}")

        for target in panel.get("targets", []):
            tds = target.get("datasource")
            if not isinstance(tds, dict) or tds.get("uid") not in ALLOWED_DATASOURCE_UIDS:
                errors.append(f"panel {title!r} target {target.get('refId')} uses disallowed datasource uid: {tds!r}")
            expr = target.get("expr", "")
            if isinstance(expr, str) and SHORT_RATE_WINDOW.search(expr):
                errors.append(f"panel {title!r} uses short rate() window (<15s): {expr}")

    for secret in SECRET_PATTERNS:
        if secret in raw:
            errors.append(f"raw JSON contains potential secret marker {secret!r}")

    if LOCAL_URL_PATTERN.search(raw):
        errors.append("raw JSON hardcodes localhost/127.0.0.1 URL")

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
            print(f"PASS  {rel} (uid={json.loads(path.read_text(encoding='utf-8'))['uid']})")

    if failed:
        print("\nDashboard validation FAILED.")
        return 1
    print(f"\nValidated {len(files)} dashboard(s) cleanly.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
