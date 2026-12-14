#!/usr/bin/env python3
"""Build a UDAS Integration Package (.uip) from validated JSON artifacts."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from validate_integration_package import PackageValidationError, validate_uip  # noqa: E402

FORMAT_VERSION = "0.1.0"
BUILD_VERSION = "0.1.0"
VALIDATOR_VERSION = "0.1.0"


def load_json_file(path: Path) -> tuple[dict[str, Any], bytes]:
    try:
        raw = path.read_bytes()
        value = json.loads(raw.decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PackageValidationError(f"{path}: cannot read JSON object: {exc}") from exc
    if not isinstance(value, dict):
        raise PackageValidationError(f"{path}: top-level JSON value must be an object")
    return value, raw


def build_package(
    *,
    device_model_path: Path,
    protocol_profile_path: Path,
    defaults_path: Path,
    compatibility_path: Path,
    output_path: Path,
    vendor_name: str,
    product_name: str,
    category: str,
    model_numbers: list[str],
    package_id: str | None = None,
    package_version: str = "1.0.0",
    profile_id: str = "org.udas.ble",
    profile_version: str = "1.0",
    protocol_version: str = "1.0",
    resource_model_version: str = "1.0",
    ves_spec_version: str = "0.3.0-draft.4",
    minimum_sdk_version: str = "0.1.0",
    maximum_sdk_exclusive: str | None = None,
    firmware_compatibility: str | None = None,
    vendor_extension_path: Path | None = None,
    gatt_mapping_path: Path | None = None,
    test_suite_path: Path | None = None,
    test_run_summary_path: Path | None = None,
    evidence_index_path: Path | None = None,
    created_at: str | None = None,
    source_revision: str | None = None,
) -> dict[str, Any]:
    inputs: list[tuple[str, Path]] = [
        ("device-model/device-model.json", device_model_path),
        ("protocol/profile.json", protocol_profile_path),
        ("integration/defaults.json", defaults_path),
        ("integration/compatibility.json", compatibility_path),
    ]
    optional_inputs = [
        ("vendor-extensions/vendor-extension-package.json", vendor_extension_path),
        ("protocol/gatt-mapping.json", gatt_mapping_path),
        ("tests/test-suite.json", test_suite_path),
        ("tests/results/test-run-summary.json", test_run_summary_path),
        ("evidence/evidence-index.json", evidence_index_path),
    ]
    inputs.extend((archive_name, path) for archive_name, path in optional_inputs if path is not None)

    files: dict[str, bytes] = {}
    parsed: dict[str, dict[str, Any]] = {}
    for archive_name, source_path in inputs:
        value, raw = load_json_file(source_path)
        files[archive_name] = raw
        parsed[archive_name] = value

    model = parsed["device-model/device-model.json"]
    identity = model.get("identity", {})
    vendor_id = identity.get("vendor_id")
    model_id = identity.get("model_id")
    device_type = identity.get("device_type")
    if not all(isinstance(item, str) and item for item in (vendor_id, model_id, device_type)):
        raise PackageValidationError("Device Model identity must contain vendor_id, model_id and device_type")

    resolved_package_id = package_id or f"{vendor_id}.{model_id.replace('_', '-')}"
    if "vendor-extensions/vendor-extension-package.json" in parsed:
        ves = parsed["vendor-extensions/vendor-extension-package.json"]
        if ves.get("vendor_namespace") != vendor_id:
            raise PackageValidationError("VES vendor_namespace must match Device Model identity.vendor_id")
        if ves.get("package_id") != resolved_package_id:
            raise PackageValidationError("VES package_id must match requested UIP package_id")
        if ves.get("device_model") != model:
            raise PackageValidationError("VES device_model must match the selected Device Model file")

    profile = parsed["protocol/profile.json"]
    if profile.get("profile_id") not in (None, profile_id):
        raise PackageValidationError("protocol profile profile_id does not match --profile-id")
    if profile.get("profile_version") not in (None, profile_version):
        raise PackageValidationError("protocol profile profile_version does not match --profile-version")

    artifacts = [
        {
            "path": name,
            "media_type": "application/json",
            "size": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest(),
        }
        for name, payload in sorted(files.items())
    ]
    entrypoints = {
        "device_model": "device-model/device-model.json",
        "protocol_profile": "protocol/profile.json",
        "integration_defaults": "integration/defaults.json",
        "compatibility": "integration/compatibility.json",
    }
    for key, archive_name in (
        ("vendor_extension", "vendor-extensions/vendor-extension-package.json"),
        ("gatt_mapping", "protocol/gatt-mapping.json"),
        ("test_suite", "tests/test-suite.json"),
        ("test_run_summary", "tests/results/test-run-summary.json"),
        ("evidence_index", "evidence/evidence-index.json"),
    ):
        if archive_name in files:
            entrypoints[key] = archive_name

    manifest = {
        "format": "UDAS-UIP",
        "format_version": FORMAT_VERSION,
        "package_id": resolved_package_id,
        "package_version": package_version,
        "created_at": created_at or datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "publisher": {"vendor_id": vendor_id, "vendor_name": vendor_name},
        "product": {
            "product_id": model_id,
            "product_name": product_name,
            "category": category or device_type,
            "model_numbers": model_numbers or [model_id],
        },
        "udas": {
            "profile_id": profile_id,
            "profile_version": profile_version,
            "protocol_version": protocol_version,
            "resource_model_version": resource_model_version,
            "ves_spec_version": ves_spec_version,
        },
        "sdk_compatibility": {
            "minimum_sdk_version": minimum_sdk_version,
            "maximum_sdk_exclusive": maximum_sdk_exclusive,
        },
        "entrypoints": entrypoints,
        "artifacts": artifacts,
        "build": {
            "tool": "UDAS Studio",
            "tool_version": BUILD_VERSION,
            "validator_version": VALIDATOR_VERSION,
            "source_revision": source_revision,
        },
        "trust": {"signature_required": False, "signing_key_id": None},
    }

    if firmware_compatibility:
        manifest["product"]["firmware_compatibility"] = firmware_compatibility

    output_path = output_path.resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(prefix=".udas-uip-", suffix=".tmp", dir=output_path.parent, delete=False) as handle:
            temp_path = Path(handle.name)
        with zipfile.ZipFile(temp_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8"))
            for name in sorted(files):
                archive.writestr(name, files[name])
        result = validate_uip(temp_path)
        os.replace(temp_path, output_path)
        temp_path = None
        return result
    finally:
        if temp_path is not None:
            try:
                temp_path.unlink()
            except FileNotFoundError:
                pass


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device-model", type=Path, required=True)
    parser.add_argument("--protocol-profile", type=Path, required=True)
    parser.add_argument("--defaults", type=Path, required=True)
    parser.add_argument("--compatibility", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--vendor-name", required=True)
    parser.add_argument("--product-name", required=True)
    parser.add_argument("--category", default="")
    parser.add_argument("--model-number", action="append", dest="model_numbers", default=[])
    parser.add_argument("--package-id")
    parser.add_argument("--package-version", default="1.0.0")
    parser.add_argument("--profile-id", default="org.udas.ble")
    parser.add_argument("--profile-version", default="1.0")
    parser.add_argument("--protocol-version", default="1.0")
    parser.add_argument("--resource-model-version", default="1.0")
    parser.add_argument("--ves-spec-version", default="0.3.0-draft.4")
    parser.add_argument("--minimum-sdk-version", default="0.1.0")
    parser.add_argument("--maximum-sdk-exclusive")
    parser.add_argument("--firmware-compatibility")
    parser.add_argument("--vendor-extension", type=Path)
    parser.add_argument("--gatt-mapping", type=Path)
    parser.add_argument("--test-suite", type=Path)
    parser.add_argument("--test-run-summary", type=Path)
    parser.add_argument("--evidence-index", type=Path)
    parser.add_argument("--created-at")
    parser.add_argument("--source-revision")
    args = parser.parse_args()

    try:
        result = build_package(
            device_model_path=args.device_model,
            protocol_profile_path=args.protocol_profile,
            defaults_path=args.defaults,
            compatibility_path=args.compatibility,
            output_path=args.output,
            vendor_name=args.vendor_name,
            product_name=args.product_name,
            category=args.category,
            model_numbers=args.model_numbers,
            package_id=args.package_id,
            package_version=args.package_version,
            profile_id=args.profile_id,
            profile_version=args.profile_version,
            protocol_version=args.protocol_version,
            resource_model_version=args.resource_model_version,
            ves_spec_version=args.ves_spec_version,
            minimum_sdk_version=args.minimum_sdk_version,
            maximum_sdk_exclusive=args.maximum_sdk_exclusive,
            firmware_compatibility=args.firmware_compatibility,
            vendor_extension_path=args.vendor_extension,
            gatt_mapping_path=args.gatt_mapping,
            test_suite_path=args.test_suite,
            test_run_summary_path=args.test_run_summary,
            evidence_index_path=args.evidence_index,
            created_at=args.created_at,
            source_revision=args.source_revision,
        )
    except (OSError, PackageValidationError, ValueError) as exc:
        print(f"BUILD FAILED: {exc}", file=sys.stderr)
        return 1

    print(f"{result['status']} {args.output}")
    print(f"  package_id: {result['package_id']}")
    print(f"  package_version: {result['package_version']}")
    print(f"  artifacts: {result['artifact_count']}")
    for warning in result["warnings"]:
        print(f"  WARNING: {warning}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
