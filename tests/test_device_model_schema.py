import copy
import json
import pathlib
import unittest
from decimal import Decimal

from jsonschema import Draft202012Validator
from validate_vendor_extension import validate_wire_schema

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / 'schemas/device-model.schema.json').read_text(encoding='utf-8'))
MODEL = json.loads((ROOT / 'examples/device-model-sensor.json').read_text(encoding='utf-8'))
LIGHTING_MODEL = json.loads((ROOT / 'examples/device-model-lighting.json').read_text(encoding='utf-8'))

class DeviceModelSchemaTests(unittest.TestCase):
    def setUp(self):
        Draft202012Validator.check_schema(SCHEMA)
        self.validator = Draft202012Validator(SCHEMA)

    def test_reference_sensor_model_is_valid(self):
        self.assertEqual(list(self.validator.iter_errors(MODEL)), [])

    def test_reference_lighting_model_and_embedded_schemas_are_valid(self):
        self.assertEqual(list(self.validator.iter_errors(LIGHTING_MODEL)), [])
        for resource in LIGHTING_MODEL['resources']:
            for key in ('value_schema', 'input_schema', 'result_schema', 'progress_schema', 'payload_schema'):
                if key in resource:
                    Draft202012Validator.check_schema(resource[key])
                    self.assertEqual(validate_wire_schema(resource[key]), [])

    def test_resource_requires_explicit_capability_refs(self):
        model = copy.deepcopy(MODEL)
        del model['resources'][0]['capability_refs']
        self.assertTrue(list(self.validator.iter_errors(model)))

    def test_each_embedded_resource_schema_is_valid_json_schema(self):
        for resource in MODEL['resources']:
            for key in ('value_schema', 'input_schema', 'result_schema', 'progress_schema', 'payload_schema'):
                if key in resource:
                    Draft202012Validator.check_schema(resource[key])
                    self.assertEqual(validate_wire_schema(resource[key]), [])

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

    def test_operation_does_not_require_advanced_token_or_cancellation_fields(self):
        model = copy.deepcopy(MODEL)
        operation = next(r for r in model['resources'] if r['kind'] == 'operation')
        operation.pop('request_token_required', None)
        operation.pop('cancellable', None)
        self.assertEqual(list(self.validator.iter_errors(model)), [])

    def test_best_effort_event_does_not_require_sequence_scope(self):
        model = copy.deepcopy(MODEL)
        event = next(r for r in model['resources'] if r['kind'] == 'event')
        event['reliability'] = 'best_effort'
        event.pop('sequence_scope', None)
        self.assertEqual(list(self.validator.iter_errors(model)), [])

    def test_best_effort_event_rejects_reliability_extension_fields(self):
        model = copy.deepcopy(MODEL)
        event = next(r for r in model['resources'] if r['kind'] == 'event')
        event['reliability'] = 'best_effort'
        event['sequence_scope'] = 'per_resource'
        self.assertTrue(list(self.validator.iter_errors(model)))

    def test_sequenced_event_requires_sequence_scope(self):
        model = copy.deepcopy(MODEL)
        event = next(r for r in model['resources'] if r['kind'] == 'event')
        event['reliability'] = 'sequenced'
        event.pop('sequence_scope', None)
        self.assertTrue(list(self.validator.iter_errors(model)))

    def test_replayable_event_requires_positive_retention(self):
        model = copy.deepcopy(MODEL)
        event = next(r for r in model['resources'] if r['kind'] == 'event')
        event.update({
            'reliability': 'replayable',
            'sequence_scope': 'per_resource',
            'replay_supported': True,
            'retention_count': 0,
            'retention_ms': 0,
        })
        self.assertTrue(list(self.validator.iter_errors(model)))

    def test_replayable_event_accepts_positive_retention(self):
        model = copy.deepcopy(MODEL)
        event = next(r for r in model['resources'] if r['kind'] == 'event')
        event.update({
            'reliability': 'replayable',
            'sequence_scope': 'per_resource',
            'replay_supported': True,
            'retention_count': 16,
            'retention_ms': 60000,
        })
        self.assertEqual(list(self.validator.iter_errors(model)), [])

    def test_temperature_logical_range_and_resolution(self):
        schema = MODEL['resources'][0]['value_schema']
        range_schema = copy.deepcopy(schema)
        range_schema.pop('multipleOf', None)
        validator = Draft202012Validator(range_schema)
        self.assertEqual(list(validator.iter_errors(25.3)), [])
        self.assertTrue(list(validator.iter_errors(125.1)))
        step = Decimal(str(schema['multipleOf']))
        self.assertNotEqual(Decimal('25.35') % step, Decimal('0'))
        scale = schema['x-udas-scale']
        raw = int(Decimal('25.3') * (Decimal(10) ** scale))
        self.assertEqual(raw, 253)
        self.assertEqual(schema['x-udas-unit'], 'Cel')


    def test_object_schema_requires_unique_local_field_ids(self):
        schema = {
            "type": "object",
            "x-udas-wire-type": "NESTED_TLV",
            "properties": {
                "first": {"type": "boolean", "x-udas-wire-type": "U8", "x-udas-false": 0, "x-udas-true": 1, "x-udas-member-id": 1},
                "second": {"type": "boolean", "x-udas-wire-type": "U8", "x-udas-false": 0, "x-udas-true": 1, "x-udas-member-id": 1}
            }
        }
        self.assertTrue(any("duplicate x-udas-member-id" in e for e in validate_wire_schema(schema)))

    def test_unknown_nested_member_can_be_noncritical(self):
        schema = {
            "type": "object",
            "x-udas-wire-type": "NESTED_TLV",
            "properties": {
                "value": {"type": "string", "x-udas-wire-type": "UTF8", "x-udas-max-bytes": 16, "x-udas-member-id": 1, "x-udas-critical": False}
            }
        }
        self.assertEqual(validate_wire_schema(schema), [])


    def test_array_wire_schema_requires_bounded_item_count(self):
        schema = {
            "type": "array",
            "x-udas-wire-type": "ARRAY",
            "maxItems": 8,
            "items": {"type": "integer", "x-udas-wire-type": "U16"}
        }
        self.assertEqual(validate_wire_schema(schema), [])
        schema.pop("maxItems")
        self.assertTrue(any("finite non-negative maxItems" in e for e in validate_wire_schema(schema)))

if __name__ == '__main__':
    unittest.main()
