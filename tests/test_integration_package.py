import copy
import hashlib
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from validate_integration_package import (  # noqa: E402
    PackageValidationError,
    validate_uip,
)
from build_integration_package import build_package  # noqa: E402

DEVICE_MODEL = json.loads(
    (ROOT / "examples" / "device-model-sensor.json").read_text(encoding="utf-8")
)


def make_package(path: Path, *, mutate_manifest=None, mutate_files=None, extra_files=None):
    files = {
        "device-model/device-model.json": json.dumps(DEVICE_MODEL, separators=(",", ":")).encode(),
        "protocol/profile.json": json.dumps({
            "profile_id": "org.udas.ble", "profile_version": "1.0"
        }).encode(),
        "integration/defaults.json": b"{}",
        "integration/compatibility.json": b"{}",
    }
    if mutate_files:
        mutate_files(files)

    artifacts = [
        {
            "path": name,
            "media_type": "application/json",
            "size": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest(),
        }
        for name, payload in sorted(files.items())
    ]
    manifest = {
        "format": "UDAS-UIP",
        "format_version": "0.1.0",
        "package_id": "com.example.env_sensor",
        "package_version": "1.0.0",
        "created_at": "2026-12-14T10:00:00Z",
        "publisher": {
            "vendor_id": "com.example",
            "vendor_name": "Example Vendor",
        },
        "product": {
            "product_id": "env_sensor",
            "product_name": "Environment Sensor",
            "category": "sensor",
            "model_numbers": ["ENV-01"],
        },
        "udas": {
            "profile_id": "org.udas.ble",
            "profile_version": "1.0",
            "protocol_version": "1.0",
            "resource_model_version": "1.0",
            "ves_spec_version": "0.3.0-draft.4",
        },
        "sdk_compatibility": {
            "minimum_sdk_version": "0.1.0",
            "maximum_sdk_exclusive": None,
        },
        "entrypoints": {
            "device_model": "device-model/device-model.json",
            "protocol_profile": "protocol/profile.json",
            "integration_defaults": "integration/defaults.json",
            "compatibility": "integration/compatibility.json",
        },
        "artifacts": artifacts,
        "build": {
            "tool": "UDAS Studio",
            "tool_version": "0.1.0",
            "validator_version": "0.1.0",
            "source_revision": None,
        },
        "trust": {
            "signature_required": False,
            "signing_key_id": None,
        },
    }
    if mutate_manifest:
        mutate_manifest(manifest)

    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps(manifest).encode())
        for name, payload in files.items():
            archive.writestr(name, payload)
        for name, payload in (extra_files or {}).items():
            archive.writestr(name, payload)
    return manifest


class IntegrationPackageTests(unittest.TestCase):

    def test_builder_creates_a_valid_uip_archive(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            profile = root / "profile.json"
            defaults = root / "defaults.json"
            compatibility = root / "compatibility.json"
            output = root / "sensor.uip"
            profile.write_text(json.dumps({"profile_id": "org.udas.ble", "profile_version": "1.0"}), encoding="utf-8")
            defaults.write_text("{}", encoding="utf-8")
            compatibility.write_text("{}", encoding="utf-8")
            result = build_package(
                device_model_path=ROOT / "examples" / "device-model-sensor.json",
                protocol_profile_path=profile,
                defaults_path=defaults,
                compatibility_path=compatibility,
                output_path=output,
                vendor_name="Example Vendor",
                product_name="Environment Sensor",
                category="sensor",
                model_numbers=["ENV-01"],
                created_at="2026-12-14T10:00:00Z",
            )
            self.assertTrue(output.is_file())
            self.assertEqual(result["status"], "VALID_WITH_WARNINGS")
            self.assertEqual(validate_uip(output)["package_id"], "com.example.env-sensor-01")

    def test_manifest_schema_is_valid(self):
        schema = json.loads(
            (ROOT / "schemas" / "udas-integration-package.schema.json").read_text(encoding="utf-8")
        )
        Draft202012Validator.check_schema(schema)

    def test_reference_package_passes_integrity_and_model_validation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sensor.uip"
            make_package(path)
            result = validate_uip(path)
        self.assertEqual(result["status"], "VALID_WITH_WARNINGS")
        self.assertEqual(result["package_id"], "com.example.env_sensor")
        self.assertEqual(result["model_id"], "env-sensor-01")
        self.assertEqual(result["artifact_count"], 4)
        self.assertFalse(result["signature_verified"])

    def test_artifact_hash_tampering_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "tampered.uip"

            def mutate_files(files):
                files["integration/defaults.json"] = b'{"debug":true}'

            # The archive helper computes the hash for the bytes it writes. Rewrite
            # the archive payload after manifest creation to simulate tampering.
            make_package(path)
            with zipfile.ZipFile(path, "r") as source:
                entries = {name: source.read(name) for name in source.namelist()}
            entries["integration/defaults.json"] = b"[]"
            with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as target:
                for name, payload in entries.items():
                    target.writestr(name, payload)
            with self.assertRaisesRegex(PackageValidationError, "SHA-256 mismatch"):
                validate_uip(path)

    def test_path_traversal_artifact_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "unsafe.uip"
            make_package(path, mutate_manifest=lambda m: m["artifacts"][0].update(path="../outside.json"))
            with self.assertRaises(PackageValidationError):
                validate_uip(path)

    def test_unlisted_archive_file_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "extra.uip"
            make_package(path, extra_files={"payload.py": b"print('no')"})
            with self.assertRaisesRegex(PackageValidationError, "unlisted archive files"):
                validate_uip(path)

    def test_missing_artifact_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "missing.uip"
            make_package(path)
            with zipfile.ZipFile(path, "r") as source:
                entries = {name: source.read(name) for name in source.namelist()
                           if name != "integration/defaults.json"}
            with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as target:
                for name, payload in entries.items():
                    target.writestr(name, payload)
            with self.assertRaisesRegex(PackageValidationError, "missing archive files"):
                validate_uip(path)

    def test_publisher_must_match_device_model_vendor(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "wrong-vendor.uip"
            make_package(path, mutate_manifest=lambda m: m["publisher"].update(vendor_id="com.other"))
            with self.assertRaisesRegex(PackageValidationError, "must match publisher.vendor_id"):
                validate_uip(path)

    def test_invalid_device_model_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad-model.uip"

            def mutate_files(files):
                model = copy.deepcopy(DEVICE_MODEL)
                model["identity"].pop("vendor_id")
                files["device-model/device-model.json"] = json.dumps(model).encode()

            # Rebuild manifest hashes from the invalid model, so schema validation
            # rather than integrity validation is the failure under test.
            files = {
                "device-model/device-model.json": json.dumps({
                    **DEVICE_MODEL, "identity": {"model_id": "x", "device_type": "sensor"}
                }).encode(),
                "protocol/profile.json": b'{"profile_id":"org.udas.ble"}',
                "integration/defaults.json": b"{}",
                "integration/compatibility.json": b"{}",
            }
            artifacts = [
                {"path": name, "media_type": "application/json", "size": len(data),
                 "sha256": hashlib.sha256(data).hexdigest()}
                for name, data in sorted(files.items())
            ]
            make_package(path, mutate_files=lambda target: target.update(files))
            with zipfile.ZipFile(path, "r") as source:
                old = {name: source.read(name) for name in source.namelist()}
            manifest = json.loads(old["manifest.json"])
            manifest["artifacts"] = artifacts
            with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as target:
                target.writestr("manifest.json", json.dumps(manifest).encode())
                for name, data in files.items():
                    target.writestr(name, data)
            with self.assertRaises(PackageValidationError):
                validate_uip(path)

    def test_signature_requirement_without_signature_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "unsigned.uip"
            make_package(path)
            with self.assertRaisesRegex(PackageValidationError, "signature is required"):
                validate_uip(path, require_signature=True)


if __name__ == "__main__":
    unittest.main()
