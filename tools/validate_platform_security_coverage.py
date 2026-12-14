#!/usr/bin/env python3
"""Validate evidence references for the UDAS PSA conformance coverage index.

This checks completeness and evidence-link integrity only. It does not execute
platform tests and must not be interpreted as a conformance pass.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "tests/vectors/platform-security-adapter-coverage.json"
VECTORS = ROOT / "tests/vectors/platform-security-adapter.json"
ALLOWED = {"automated", "source_only", "shared_core", "host_contract", "platform_limited", "out_of_scope"}

def main():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    vectors = json.loads(VECTORS.read_text(encoding="utf-8"))
    expected = [item["id"] for item in vectors["vectors"]]
    if manifest["vector_ids"] != expected:
        raise SystemExit("coverage vector_ids do not exactly match the canonical PSA vector registry")
    platforms = manifest["platforms"]
    required_platforms = {"python", "kotlin", "android", "ios", "c_firmware"}
    if set(platforms) != required_platforms:
        raise SystemExit(f"platform set mismatch: {sorted(platforms)}")
    checked = 0
    for platform, entries in platforms.items():
        if set(entries) != set(expected):
            missing = sorted(set(expected) - set(entries))
            extra = sorted(set(entries) - set(expected))
            raise SystemExit(f"{platform}: missing={missing}, extra={extra}")
        for vector_id, item in entries.items():
            status = item.get("status")
            if status not in ALLOWED:
                raise SystemExit(f"{platform}/{vector_id}: invalid status {status!r}")
            evidence = item.get("evidence", {})
            path = ROOT / evidence.get("path", "")
            needle = evidence.get("needle", "")
            if not path.is_file():
                raise SystemExit(f"{platform}/{vector_id}: evidence file missing: {path}")
            content = path.read_text(encoding="utf-8")
            if not needle or needle not in content:
                raise SystemExit(f"{platform}/{vector_id}: evidence marker missing: {needle!r}")
            checked += 1
    print(f"validated {len(expected)} PSA vectors across {len(platforms)} platforms; {checked} evidence references")
    print("NOTE: evidence-index validation only; platform test execution and hardware interoperability are separate gates")

if __name__ == "__main__":
    main()
