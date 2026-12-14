import copy
import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

from validate_vendor_extension import validate_package

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = json.loads((ROOT / "examples/vendor-extension-climate.json").read_text(encoding="utf-8"))
SCHEMA = json.loads((ROOT / "schemas/vendor-extension-package.schema.json").read_text(encoding="utf-8"))


class VendorExtensionPackageTests(unittest.TestCase):
    def test_package_schema_is_valid(self):
        Draft202012Validator.check_schema(SCHEMA)

    def test_legacy_package_format_is_rejected(self):
        package = copy.deepcopy(PACKAGE)
        package['package_format_version'] = '1.0'
        self.assertTrue(any('1.1' in e for e in validate_package(package)))

    def test_reference_vendor_package_is_valid(self):
        self.assertEqual(validate_package(PACKAGE), [])

    def test_vendor_identity_must_match_namespace(self):
        package = copy.deepcopy(PACKAGE)
        package["device_model"]["identity"]["vendor_id"] = "com.other"
        self.assertTrue(any("must equal vendor_namespace" in e for e in validate_package(package)))

    def test_capability_must_use_vendor_namespace(self):
        package = copy.deepcopy(PACKAGE)
        package["device_model"]["capabilities"][0]["capability_id"] = "org.other.climate"
        self.assertTrue(any("inside vendor namespace" in e for e in validate_package(package)))

    def test_resource_must_reference_declared_capability(self):
        package = copy.deepcopy(PACKAGE)
        package["device_model"]["resources"][0]["capability_refs"] = ["com.acme.unknown"]
        self.assertTrue(any("unknown capability reference" in e for e in validate_package(package)))

    def test_resource_identifier_is_not_ownership_inference(self):
        package = copy.deepcopy(PACKAGE)
        package["device_model"]["resources"][0]["resource_id"] = "com.acme.shared.temperature"
        self.assertEqual(validate_package(package), [])

    def test_resource_may_be_shared_by_multiple_capabilities(self):
        package = copy.deepcopy(PACKAGE)
        package["device_model"]["capabilities"].append({
            "capability_id": "com.acme.climate_advanced", "version": "1.0"
        })
        package["device_model"]["resources"][0]["capability_refs"].append("com.acme.climate_advanced")
        self.assertEqual(validate_package(package), [])

    def test_duplicate_resource_ids_rejected(self):
        package = copy.deepcopy(PACKAGE)
        package["device_model"]["resources"].append(copy.deepcopy(package["device_model"]["resources"][0]))
        self.assertTrue(any("duplicate resource_id" in e for e in validate_package(package)))

    def test_duplicate_capability_refs_rejected(self):
        package = copy.deepcopy(PACKAGE)
        refs = package['device_model']['resources'][0]['capability_refs']
        refs.append(refs[0])
        self.assertTrue(any('duplicate capability reference' in e for e in validate_package(package)))

    def test_dangling_operation_resource_reference_rejected(self):
        package = copy.deepcopy(PACKAGE)
        package["device_model"]["resources"][1]["effects"] = [
            {"resource_id": "com.acme.climate_control.not_found", "effect": "updates"}
        ]
        self.assertTrue(any("unknown resource reference" in e for e in validate_package(package)))

    def test_async_operation_requires_request_token(self):
        package = copy.deepcopy(PACKAGE)
        op = package["device_model"]["resources"][2]
        op["request_token_required"] = False
        self.assertTrue(any("must require a request token" in e for e in validate_package(package)))


if __name__ == "__main__":
    unittest.main()
