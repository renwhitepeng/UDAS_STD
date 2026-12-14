import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from udas_sdk import IntegrationPackage, PackageRegistry, ProtocolError

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools"))
from build_integration_package import build_package  # noqa: E402


def create_package(root: Path) -> Path:
    profile = root / "profile.json"
    defaults = root / "defaults.json"
    compatibility = root / "compatibility.json"
    output = root / "sensor.uip"
    profile.write_text(json.dumps({"profile_id": "org.udas.ble", "profile_version": "1.0"}), encoding="utf-8")
    defaults.write_text("{}", encoding="utf-8")
    compatibility.write_text("{}", encoding="utf-8")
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
