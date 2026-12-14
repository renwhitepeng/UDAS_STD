import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from udas_sdk import (IntegrationPackage, PackageRegistry, PersistentPackageRegistry,
                      ProtocolError, evaluate_package_compatibility)

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools"))
from build_integration_package import build_package  # noqa: E402


def create_package(root: Path, package_version: str = "1.0.0") -> Path:
    root.mkdir(parents=True, exist_ok=True)
    profile = root / "profile.json"
    defaults = root / "defaults.json"
    compatibility = root / "compatibility.json"
    output = root / "sensor.uip"
    profile.write_text(json.dumps({"profile_id": "org.udas.ble", "profile_version": "1.0"}), encoding="utf-8")
    defaults.write_text("{}", encoding="utf-8")
    compatibility.write_text(json.dumps({"platforms": ["windows"], "transports": ["ble"], "firmware_compatibility": ">=1.0.0"}), encoding="utf-8")
    build_package(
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
        package_version=package_version,
    )
    return output


class IntegrationPackageSdkTests(unittest.TestCase):
    def test_loader_loads_model_and_artifacts_when_unsigned_is_explicitly_allowed(self):
        with tempfile.TemporaryDirectory() as directory:
            package_path = create_package(Path(directory))
            package = IntegrationPackage.from_file(package_path, allow_unsigned=True)
        self.assertEqual(package.trust_status, "UNSIGNED")
        self.assertEqual(package.package_id, "com.example.env-sensor-01")
        self.assertIn("org.udas.property.temperature", package.device_model.resources)
        self.assertIn("device-model/device-model.json", package.artifacts)

    def test_package_rejects_post_load_manifest_mutation(self):
        with tempfile.TemporaryDirectory() as directory:
            package = IntegrationPackage.from_file(
                create_package(Path(directory)), allow_unsigned=True
            )
        package.manifest["product"]["model_numbers"][0] = "spoofed-model"
        with self.assertRaisesRegex(ProtocolError, "modified after loading"):
            package.assert_validated()

    def test_direct_constructor_does_not_create_loader_validation_attestation(self):
        from types import SimpleNamespace
        package = IntegrationPackage(
            {"package_id": "com.example.fake", "package_version": "1.0.0"},
            SimpleNamespace(document={}),
            {},
            "UNSIGNED",
        )
        with self.assertRaisesRegex(ProtocolError, "not created by the validating loader"):
            package.assert_validated()

    def test_loader_rejects_unsigned_by_default(self):
        with tempfile.TemporaryDirectory() as directory:
            package_path = create_package(Path(directory))
            with self.assertRaisesRegex(ProtocolError, "allow_unsigned=False"):
                IntegrationPackage.from_file(package_path)

    def test_registry_requires_explicit_unsigned_development_policy(self):
        with tempfile.TemporaryDirectory() as directory:
            package_path = create_package(Path(directory))
            package = IntegrationPackage.from_file(package_path, allow_unsigned=True)
            with self.assertRaisesRegex(ProtocolError, "rejects unsigned"):
                PackageRegistry().install(package)

            registry = PackageRegistry(allow_unsigned=True)
            registry.install(package)
            self.assertIs(registry.get(package.package_id, package.package_version), package)
            with self.assertRaisesRegex(ProtocolError, "already installed"):
                registry.install(package)
            self.assertIs(registry.uninstall(package.package_id, package.package_version), package)
            self.assertEqual(registry.list_installed(), [])



    def test_persistent_registry_survives_restart_and_supports_explicit_rollback(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            v1_path = create_package(root / "v1")
            v2_path = create_package(root / "v2", package_version="1.1.0")
            v1 = IntegrationPackage.from_file(v1_path, allow_unsigned=True)
            v2 = IntegrationPackage.from_file(v2_path, allow_unsigned=True)

            registry = PersistentPackageRegistry(root / "registry", allow_unsigned=True)
            registry.install(v1)
            registry.activate(v1.package_id, v1.package_version)
            registry.install(v2)
            self.assertEqual(registry.get_active(v1.package_id).package_version, "1.0.0")
            with self.assertRaisesRegex(ProtocolError, "active UIP version"):
                registry.uninstall(v1.package_id, "1.0.0")
            registry.activate(v1.package_id, "1.1.0")
            registry.rollback(v1.package_id, "1.0.0")
            self.assertEqual(registry.get_active(v1.package_id).package_version, "1.0.0")

            reopened = PersistentPackageRegistry(root / "registry", allow_unsigned=True)
            self.assertEqual(
                [item.package_version for item in reopened.list_installed(v1.package_id)],
                ["1.0.0", "1.1.0"],
            )
            self.assertEqual(reopened.get_active(v1.package_id).package_version, "1.0.0")
            reopened.activate(v1.package_id, "1.1.0")
            reopened.uninstall(v1.package_id, "1.0.0")
            self.assertEqual(reopened.get_active(v1.package_id).package_version, "1.1.0")

    def test_persistent_registry_rejects_archive_tampering_on_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package_path = create_package(root)
            package = IntegrationPackage.from_file(package_path, allow_unsigned=True)
            registry_path = root / "registry"
            PersistentPackageRegistry(registry_path, allow_unsigned=True).install(package)
            archive = next((registry_path / "packages").glob("*.uip"))
            archive.write_bytes(archive.read_bytes() + b"tamper")
            with self.assertRaisesRegex(ProtocolError, "archive hash mismatch"):
                PersistentPackageRegistry(registry_path, allow_unsigned=True)

    def test_compatibility_evaluator_reports_compatible_and_missing_facts(self):
        with tempfile.TemporaryDirectory() as directory:
            package = IntegrationPackage.from_file(
                create_package(Path(directory)), allow_unsigned=True
            )
        runtime = {
            "sdk_version": "0.1.0",
            "profile_id": "org.udas.ble",
            "profile_version": "1.0",
            "protocol_version": "1.0",
            "platform": "windows",
            "transport": "ble",
            "firmware_version": "1.2.0",
        }
        result = evaluate_package_compatibility(package, runtime)
        self.assertEqual(result["status"], "COMPATIBLE")
        runtime.pop("firmware_version")
        result = evaluate_package_compatibility(package, runtime)
        self.assertEqual(result["status"], "INDETERMINATE")
        self.assertIn("INDETERMINATE", {item["status"] for item in result["checks"]})

    def test_compatibility_evaluator_rejects_out_of_range_firmware(self):
        with tempfile.TemporaryDirectory() as directory:
            package = IntegrationPackage.from_file(
                create_package(Path(directory)), allow_unsigned=True
            )
        runtime = {
            "sdk_version": "0.1.0",
            "profile_id": "org.udas.ble",
            "profile_version": "1.0",
            "protocol_version": "1.0",
            "platform": "windows",
            "transport": "ble",
            "firmware_version": "0.9.9",
        }
        result = evaluate_package_compatibility(package, runtime)
        self.assertEqual(result["status"], "INCOMPATIBLE")
        self.assertTrue(any(
            item["name"] == "firmware_version" and item["status"] == "FAIL"
            for item in result["checks"]
        ))

    def test_loader_accepts_vendor_extension_with_matching_model_and_namespace(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            ves = json.loads((ROOT / "examples" / "vendor-extension-climate.json").read_text(encoding="utf-8"))
            model_path = root / "device-model.json"
            ves_path = root / "vendor-extension.json"
            profile = root / "profile.json"
            defaults = root / "defaults.json"
            compatibility = root / "compatibility.json"
            output = root / "climate.uip"
            model_path.write_text(json.dumps(ves["device_model"]), encoding="utf-8")
            ves_path.write_text(json.dumps(ves), encoding="utf-8")
            profile.write_text(json.dumps({"profile_id": "org.udas.ble", "profile_version": "1.0"}), encoding="utf-8")
            defaults.write_text("{}", encoding="utf-8")
            compatibility.write_text("{}", encoding="utf-8")
            build_package(
                device_model_path=model_path,
                protocol_profile_path=profile,
                defaults_path=defaults,
                compatibility_path=compatibility,
                output_path=output,
                vendor_name="Acme",
                product_name="Home Climate X1",
                category="climate_controller",
                model_numbers=["X1"],
                package_id=ves["package_id"],
                vendor_extension_path=ves_path,
            )
            package = IntegrationPackage.from_file(output, allow_unsigned=True)
        self.assertEqual(package.package_id, "com.acme.home_climate_x1")
        self.assertIn("com.acme.climate_control.clean_filter", package.device_model.resources)

    def test_loader_refuses_packages_that_require_signature(self):
        with tempfile.TemporaryDirectory() as directory:
            package_path = create_package(Path(directory))
            with zipfile.ZipFile(package_path, "r") as source:
                entries = {name: source.read(name) for name in source.namelist()}
            manifest = json.loads(entries["manifest.json"])
            manifest["trust"]["signature_required"] = True
            entries["manifest.json"] = json.dumps(manifest).encode()
            with zipfile.ZipFile(package_path, "w", compression=zipfile.ZIP_DEFLATED) as target:
                for name, payload in entries.items():
                    target.writestr(name, payload)
            with self.assertRaisesRegex(ProtocolError, "signature verification is not implemented"):
                IntegrationPackage.from_file(package_path, allow_unsigned=True)


if __name__ == "__main__":
    unittest.main()
