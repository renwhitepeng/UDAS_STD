import json
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
CONVENTIONS = json.loads((ROOT / "schemas/core-resource-conventions.json").read_text(encoding="utf-8"))
SENSOR_MODEL = json.loads((ROOT / "examples/device-model-sensor.json").read_text(encoding="utf-8"))


class CoreResourceConventionTests(unittest.TestCase):
    def test_power_convention_remains_optional(self):
        power = next(r for r in CONVENTIONS["resources"] if r["resource_id"] == "org.udas.core.power.state")
        self.assertFalse(power["required"])
        self.assertEqual(power["wire_type"], "U8")
        self.assertEqual(power["encoding"], {"false": 0, "true": 1})

    def test_device_model_is_required_utf8_json_bootstrap_property(self):
        model = next(r for r in CONVENTIONS["resources"] if r["resource_id"] == "org.udas.core.device_model")
        self.assertTrue(model["required"])
        self.assertEqual(model["kind"], "PROPERTY")
        self.assertEqual(model["wire_type"], "UTF8_JSON")
        self.assertEqual(model["max_document_octets"], 4000)
        self.assertEqual(model["max_logical_message_octets"], 4096)
        self.assertEqual(model["interaction"], "generic_property_read")



    def test_reference_model_fits_proposed_single_response_bound(self):
        compact = json.dumps(SENSOR_MODEL, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.assertLessEqual(len(compact), 4000)
        # Header + RESOURCE_ID TLV + RESULT_STATUS TLV + RESULT/root-value TLVs.
        overhead = 12 + 4 + len("org.udas.core.device_model".encode("utf-8")) + 5 + 8
        self.assertLessEqual(len(compact) + overhead, 4096)

if __name__ == "__main__":
    unittest.main()
