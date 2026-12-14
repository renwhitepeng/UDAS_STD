import copy
import json
pathlib
import unittest
from decimal import Decimal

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

    def test_each_embedded_resource_schema_is_valid_json_schema(self):
        for resource in MODEL['resources']:
            for key in ('value_schema', 'input_schema', 'result_schema', 'progress_schema', 'payload_schema'):
                if key in resource:
                    Draft202012Validator.check_schema(resource[key])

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

    def test_temperature_logical_range_and_resolution(self):
        schema = MODEL['resources'][0]['value_schema']
        validator = Draft202012Validator(schema)
        self.assertEqual(list(validator.iter_errors(Decimal('25.3'))), [])
        self.assertTrue(list(validator.iter_errors(Decimal('125.1'))))
        self.assertTrue(list(validator.iter_errors(Decimal('25.35'))))
        scale = schema['x-udas-scale']
        raw = int(Decimal('25.3') * (Decimal(10) ** scale))
        self.assertEqual(raw, 253)
        self.assertEqual(schema['x-udas-unit'], 'Cel')

if __name__ == '__main__':
    unittest.main()
