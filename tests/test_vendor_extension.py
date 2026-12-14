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

    def test_vendor_package_may_advertise_registered_core_power_capability(self):
        package = copy.deepcopy(PACKAGE)
        model = package["device_model"]
        model["capabilities"].append({
            "capability_id": "org.udas.core.power", "version": "1.0", "required": False
        })
        model["resources"].append({
            "resource_id": "org.udas.core.power.state",
            "capability_refs": ["org.udas.core.power"],
            "kind": "property",
            "value_schema": {
                "type": "boolean",
                "x-udas-wire-type": "U8",
                "x-udas-false": 0,
                "x-udas-true": 1
            },
            "security": {
                "link_encryption": "required",
                "link_authentication": "not_required",
                "bonding": "optional",
                "application_authorization": "public"
            },
            "readable": True,
            "writable": True,
            "observable": False
        })
        self.assertEqual(validate_package(package), [])

    def test_unregistered_core_namespace_is_not_allowed(self):
        package = copy.deepcopy(PACKAGE)
        package["device_model"]["capabilities"][0]["capability_id"] = "org.udas.core.fake"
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
        self.assertTrue(any('non-unique elements' in e for e in validate_package(package)))

    def test_dangling_operation_resource_reference_rejected(self):
        package = copy.deepcopy(PACKAGE)
        package["device_model"]["resources"][1]["effects"] = [
            {"resource_id": "com.acme.climate_control.not_found", "effect": "updates"}
        ]
        self.assertTrue(any("unknown resource reference" in e for e in validate_package(package)))

    def test_async_operation_does_not_require_cross_retry_token_by_default(self):
        package = copy.deepcopy(PACKAGE)
        op = next(r for r in package["device_model"]["resources"] if r["kind"] == "operation")
        op["execution"] = "asynchronous"
        op.pop("request_token_required", None)
        self.assertEqual(validate_package(package), [])

    def test_best_effort_event_does_not_require_sequence_scope(self):
        package = copy.deepcopy(PACKAGE)
        model = package["device_model"]
        event = {
            "resource_id": "com.acme.test.event",
            "capability_refs": [model["capabilities"][0]["capability_id"]],
            "kind": "event",
            "payload_schema": {"type": "object", "x-udas-wire-type": "NESTED_TLV"},
            "security": {
                "link_encryption": "required",
                "link_authentication": "not_required",
                "bonding": "optional",
                "application_authorization": "public"
            },
            "reliability": "best_effort",
            "sequence_scope": "per_resource"
        }
        model["resources"].append(event)
        event["reliability"] = "best_effort"
        event.pop("sequence_scope", None)
        event["replay_supported"] = False
        self.assertEqual(validate_package(package), [])

    def test_sequenced_event_requires_sequence_scope(self):
        package = copy.deepcopy(PACKAGE)
        model = package["device_model"]
        event = {
            "resource_id": "com.acme.test.event",
            "capability_refs": [model["capabilities"][0]["capability_id"]],
            "kind": "event",
            "payload_schema": {"type": "object"},
            "security": {
                "link_encryption": "required",
                "link_authentication": "not_required",
                "bonding": "optional",
                "application_authorization": "public"
            },
            "reliability": "sequenced",
            "sequence_scope": "per_resource"
        }
        model["resources"].append(event)
        event.pop("sequence_scope", None)
        errors = validate_package(package)
        self.assertTrue(any("sequence_scope" in e for e in errors))



    def test_object_member_requires_schema_local_field_id(self):
        package = copy.deepcopy(PACKAGE)
        model = package["device_model"]
        model["resources"].append({
            "resource_id": "com.acme.test.event",
            "capability_refs": [model["capabilities"][0]["capability_id"]],
            "kind": "event",
            "payload_schema": {
                "type": "object",
                "x-udas-wire-type": "NESTED_TLV",
                "properties": {
                    "value": {"type": "string", "x-udas-wire-type": "UTF8", "x-udas-max-bytes": 32}
                }
            },
            "security": {
                "link_encryption": "required",
                "link_authentication": "not_required",
                "bonding": "optional",
                "application_authorization": "public"
            },
            "reliability": "best_effort"
        })
        self.assertTrue(any("x-udas-member-id" in e for e in validate_package(package)))


    def test_vendor_resource_cannot_use_reserved_utf8_json(self):
        package = copy.deepcopy(PACKAGE)
        prop = next(r for r in package["device_model"]["resources"] if r["kind"] == "property")
        prop["value_schema"] = {"type": "object", "x-udas-wire-type": "UTF8_JSON"}
        self.assertTrue(any("UTF8_JSON is reserved" in e for e in validate_package(package)))

if __name__ == "__main__":
    unittest.main()
