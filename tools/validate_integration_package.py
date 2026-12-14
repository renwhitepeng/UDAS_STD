#!/usr/bin/env python3
"""Inspect and validate a UDAS Integration Package (.uip) archive.

This MVP validates package integrity, manifest schema, Device Model schema,
and optional VES schema/semantics. It does not verify package signatures.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import stat
import sys
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_SCHEMA_PATH = ROOT / "schemas" / "udas-integration-package.schema.json"
DEVICE_MODEL_SCHEMA_PATH = ROOT / "schemas" / "device-model.schema.json"
VES_SCHEMA_PATH = ROOT / "schemas" / "vendor-extension-package.schema.json"

MAX_FILES = 256
MAX_TOTAL_UNCOMPRESSED = 32 * 1024 * 1024
MAX_ARTIFACT_SIZE = 8 * 1024 * 1024
MAX_COMPRESSION_RATIO = 100
MAX_MANIFEST_SIZE = 512 * 1024


class PackageValidationError(Exception):
    """A deterministic package validation failure."""


def _load_json(data: bytes, label: str) -> Any:
    def reject_duplicates(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise PackageValidationError(f"{label}: duplicate JSON key {key!r}")
            result[key] = value
        return result

    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PackageValidationError(f"{label}: invalid UTF-8 JSON: {exc}") from exc


def _safe_archive_path(name: str) -> str:
    if not name or "\x00" in name or "\\" in name:
        raise PackageValidationError(f"unsafe archive path: {name!r}")
    path = PurePosixPath(name)
    if path.is_absolute() or any(part in ("", ".", "..") for part in path.parts):
        raise PackageValidationError(f"unsafe archive path: {name!r}")
    if ":" in name or name.startswith("/"):
        raise PackageValidationError(f"unsafe archive path: {name!r}")
    normalized = path.as_posix()
    if normalized != name or normalized.endswith("/"):
        raise PackageValidationError(f"non-canonical archive path: {name!r}")
    return normalized


def _schema_errors(instance: Any, schema: dict, label: str) -> list[str]:
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    return [
        f"{label}{''.join(f'[{part!r}]' if isinstance(part, int) else f'.{part}' for part in error.absolute_path) or ''}: {error.message}"
        for error in validator.iter_errors(instance)
    ]


def _load_archive(path: Path) -> tuple[dict[str, bytes], list[str]]:
    warnings: list[str] = []
    try:
        archive = zipfile.ZipFile(path, "r")
    except (OSError, zipfile.BadZipFile) as exc:
        raise PackageValidationError(f"cannot open UIP ZIP archive: {exc}") from exc

    with archive:
        infos = archive.infolist()
        files = [item for item in infos if not item.is_dir()]
        if len(files) > MAX_FILES:
            raise PackageValidationError(f"archive contains too many files: {len(files)} > {MAX_FILES}")
        names: set[str] = set()
        total_size = 0
        for item in infos:
            if item.is_dir():
                _safe_archive_path(item.filename.rstrip("/"))
                continue
            name = _safe_archive_path(item.filename)
            if name in names:
                raise PackageValidationError(f"duplicate archive entry: {name}")
            names.add(name)
            mode = (item.external_attr >> 16) & 0xFFFF
            if stat.S_ISLNK(mode):
                raise PackageValidationError(f"symbolic links are not allowed: {name}")
            if item.flag_bits & 0x1:
                raise PackageValidationError(f"encrypted ZIP entries are not supported: {name}")
            if item.file_size > MAX_ARTIFACT_SIZE and name != "manifest.json":
                raise PackageValidationError(f"file exceeds size limit: {name}")
            if name == "manifest.json" and item.file_size > MAX_MANIFEST_SIZE:
                raise PackageValidationError("manifest.json exceeds size limit")
            total_size += item.file_size
            if total_size > MAX_TOTAL_UNCOMPRESSED:
                raise PackageValidationError("archive exceeds total uncompressed size limit")
            if item.file_size and item.compress_size == 0:
                raise PackageValidationError(f"invalid zero compressed size: {name}")
            if item.compress_size and item.file_size / item.compress_size > MAX_COMPRESSION_RATIO:
                raise PackageValidationError(f"compression ratio exceeds limit: {name}")

        if "manifest.json" not in names:
            raise PackageValidationError("manifest.json is missing")

        bad_entry = archive.testzip()
        if bad_entry:
            raise PackageValidationError(f"ZIP CRC check failed: {bad_entry}")

        contents: dict[str, bytes] = {}
        for name in sorted(names):
            contents[name] = archive.read(name)
        return contents, warnings


def validate_uip(path: Path, require_signature: bool = False) -> dict[str, Any]:
    diagnostics: list[dict[str, str]] = []
    warnings: list[str] = []
    contents, _ = _load_archive(path)

    manifest = _load_json(contents["manifest.json"], "manifest.json")
    manifest_schema = _load_json(MANIFEST_SCHEMA_PATH.read_bytes(), str(MANIFEST_SCHEMA_PATH))
    errors = _schema_errors(manifest, manifest_schema, "manifest")
    if errors:
        raise PackageValidationError("; ".join(errors))

    artifacts = manifest["artifacts"]
    artifact_by_path: dict[str, dict] = {}
    for artifact in artifacts:
        artifact_path = _safe_archive_path(artifact["path"])
        if artifact_path == "manifest.json" or artifact_path.startswith("signatures/"):
            raise PackageValidationError(f"reserved artifact path: {artifact_path}")
        if artifact_path in artifact_by_path:
            raise PackageValidationError(f"duplicate artifact path in manifest: {artifact_path}")
        artifact_by_path[artifact_path] = artifact

    expected_names = {"manifest.json", *artifact_by_path.keys()}
    signature_name = "signatures/manifest.sig"
    if signature_name in contents:
        expected_names.add(signature_name)
    unexpected = sorted(set(contents) - expected_names)
    missing = sorted(expected_names - set(contents))
    if unexpected:
        raise PackageValidationError(f"unlisted archive files: {', '.join(unexpected)}")
    if missing:
        raise PackageValidationError(f"missing archive files: {', '.join(missing)}")

    for artifact_path, artifact in artifact_by_path.items():
        payload = contents[artifact_path]
        if len(payload) != artifact["size"]:
            raise PackageValidationError(
                f"{artifact_path}: size mismatch (manifest={artifact['size']}, actual={len(payload)})"
            )
        actual_hash = hashlib.sha256(payload).hexdigest()
        if actual_hash != artifact["sha256"]:
            raise PackageValidationError(f"{artifact_path}: SHA-256 mismatch")

    entrypoints = manifest["entrypoints"]
    for key, entrypoint in entrypoints.items():
        if entrypoint not in artifact_by_path:
            raise PackageValidationError(f"entrypoints.{key} is not listed in artifacts: {entrypoint}")

    device_model_path = entrypoints["device_model"]
    device_model = _load_json(contents[device_model_path], device_model_path)
    device_schema = _load_json(DEVICE_MODEL_SCHEMA_PATH.read_bytes(), str(DEVICE_MODEL_SCHEMA_PATH))
    errors = _schema_errors(device_model, device_schema, "device_model")
    if errors:
        raise PackageValidationError("; ".join(errors))

    identity = device_model["identity"]
    if identity["vendor_id"] != manifest["publisher"]["vendor_id"]:
        raise PackageValidationError("device_model.identity.vendor_id must match publisher.vendor_id")

    vendor_extension_path = entrypoints.get("vendor_extension")
    if vendor_extension_path:
        ves_package = _load_json(contents[vendor_extension_path], vendor_extension_path)
        ves_schema = _load_json(VES_SCHEMA_PATH.read_bytes(), str(VES_SCHEMA_PATH))
        errors = _schema_errors(ves_package, ves_schema, "vendor_extension")
        if errors:
            raise PackageValidationError("; ".join(errors))
        if ves_package["device_model"] != device_model:
            raise PackageValidationError("vendor extension device_model must exactly match the package device_model")
        if ves_package["vendor_namespace"] != manifest["publisher"]["vendor_id"]:
            raise PackageValidationError("vendor_extension.vendor_namespace must match publisher.vendor_id")
        if ves_package["package_id"] != manifest["package_id"]:
            raise PackageValidationError("vendor_extension.package_id must match manifest.package_id")

        tests_dir = ROOT / "tests"
        sys.path.insert(0, str(tests_dir))
        try:
            from validate_vendor_extension import validate_package
            semantic_errors = validate_package(ves_package)
        finally:
            if sys.path and sys.path[0] == str(tests_dir):
                sys.path.pop(0)
        if semantic_errors:
            raise PackageValidationError("vendor extension semantic validation failed: " + "; ".join(semantic_errors))

    for key in ("protocol_profile", "integration_defaults", "compatibility"):
        value = _load_json(contents[entrypoints[key]], entrypoints[key])
        if not isinstance(value, dict):
            raise PackageValidationError(f"{entrypoints[key]} must contain a JSON object")

    gatt_path = entrypoints.get("gatt_mapping")
    if gatt_path:
        gatt_mapping = _load_json(contents[gatt_path], gatt_path)
        if not isinstance(gatt_mapping, dict):
            raise PackageValidationError(f"{gatt_path} must contain a JSON object")

    signature_required = manifest["trust"]["signature_required"]
    has_signature = signature_name in contents
    if require_signature and not has_signature:
        raise PackageValidationError("signature is required by validator policy but signatures/manifest.sig is missing")
    if signature_required and not has_signature:
        raise PackageValidationError("manifest requires a signature but signatures/manifest.sig is missing")
    if has_signature:
        warnings.append("signature file is present but signature cryptographic verification is not implemented")
    elif not signature_required:
        warnings.append("package is unsigned; integrity checks do not establish publisher identity")

    status = "VALID_WITH_WARNINGS" if warnings else "VALID"
    return {
        "status": status,
        "format": manifest["format"],
        "format_version": manifest["format_version"],
        "package_id": manifest["package_id"],
        "package_version": manifest["package_version"],
        "vendor_id": manifest["publisher"]["vendor_id"],
        "model_id": identity["model_id"],
        "artifact_count": len(artifacts),
        "resource_count": len(device_model["resources"]),
        "warnings": warnings,
        "diagnostics": diagnostics,
        "signature_verified": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path, help="Path to a .uip ZIP package")
    parser.add_argument("--require-signature", action="store_true",
                        help="Require a signature file (cryptographic verification is not implemented)")
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON result")
    args = parser.parse_args()

    try:
        result = validate_uip(args.package, require_signature=args.require_signature)
    except (OSError, PackageValidationError, KeyError, TypeError, ValueError) as exc:
        result = {"status": "INVALID", "error": str(exc)}
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print(f"INVALID: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"{result['status']} UDAS Integration Package")
        print(f"  package_id: {result['package_id']}")
        print(f"  package_version: {result['package_version']}")
        print(f"  vendor_id: {result['vendor_id']}")
        print(f"  model_id: {result['model_id']}")
        print(f"  artifacts: {result['artifact_count']}")
        print(f"  resources: {result['resource_count']}")
        for warning in result["warnings"]:
            print(f"  WARNING: {warning}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
