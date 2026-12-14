import copy
import json
import pathlib
import unittest

from jsonschema import Draft202012Validator

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / 'schemas/device-model.schema.json').read_text(encoding='utf-8'))
MODEL = json.loads((ROOT / 'examples/device-model-sensor.json').read_text(encoding='utf-8'))

class DeviceModelSchemaTests(unittest.TestCase):
    def setUp(self):
        Draft202012Validator.check_schema(SCHEMA)
        self.validator = Draft202012Validator(SCHEMA)

    def test_reference_sensor_model_is_valid(self):
        self.assertEqual(list(self.validator.iter_errors(MODEL)), [])

    def test_property_requires_value_schema(self):
        model = copy.deepcopy(MODEL)
        del model['resources'][0]['value_schema']
        self.assertTrue(list(self.validator.iter_errors(model)))

    def test_operation_requires_input_and_result_schema(self):
        model = copy.deepcopy(MODEL)
        del model['resources'][3]['result_schema']
        self.assertTrue(list(self.validator.iter_errors(model)))

    def test_event_requires_payload_schema(self):
        model = copy.deepcopy(MODEL)
        del model['resources'][2]['payload_schema']
        self.assertTrue(list(self.validator.iter_errors(model)))

    def test_resource_cannot_mix_schema_kinds(self):
        model = copy.deepcopy(MODEL)
        model['resources'][0]['payload_schema'] = {'type': 'object'}
        self.assertTrue(list(self.validator.iter_errors(model)))

if __name__ == '__main__':
    unittest.main()
