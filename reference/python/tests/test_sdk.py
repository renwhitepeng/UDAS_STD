import copy
import json
import pathlib
import unittest

from udas_sdk import (
    DeviceModel, FieldID, MessageType, OperationAccepted, PropertyBinding, ResourceKind,
    PropertyReadResult, PropertyWriteResult, ProtocolError, ResourceClient, ResourceError, ResourceKind, ResourceServer,
    ResultStatus, TLVField, decode_message, decode_value, encode_message,
    encode_value, parse_protocol_info, SecurityContext, SecurityContextStore, ResourceSecurityPolicy,
)

ROOT = pathlib.Path(__file__).resolve().parents[3]
MODEL_SCHEMA = json.loads((ROOT / "schemas/device-model.schema.json").read_text(encoding="utf-8"))
SENSOR = DeviceModel.from_file(ROOT / "examples/device-model-sensor.json", MODEL_SCHEMA)
CLIMATE_PACKAGE = json.loads((ROOT / "examples/vendor-extension-climate.json").read_text(encoding="utf-8"))
CLIMATE = DeviceModel.from_json(CLIMATE_PACKAGE["device_model"], MODEL_SCHEMA)
LIGHTING = DeviceModel.from_file(ROOT / "examples/device-model-lighting.json", MODEL_SCHEMA)
VALUE_VECTORS = json.loads((ROOT / "tests/vectors/value-encoding.json").read_text(encoding="utf-8"))["vectors"]


TEST_SECURITY_CONTEXT = SecurityContext(
    link_encrypted=True,
    link_authenticated=True,
    bonded=True,
    principal_id="test-principal",
    roles=frozenset({"owner", "administrator"}),
)


def secure_server(*args, **kwargs):
    kwargs.setdefault("security_context_provider", lambda: TEST_SECURITY_CONTEXT)
    kwargs.setdefault("bootstrap_authorizer", lambda context: context.link_encrypted)
    return ResourceServer(*args, **kwargs)



class MessageHeaderCompatibilityTests(unittest.TestCase):
    def test_unsupported_protocol_major_is_rejected(self):
        frame = bytearray(encode_message(MessageType.CONTROL, 0, [
            TLVField(FieldID.CONTROL_OPCODE, b"\x01\x00"),
        ]))
        frame[0] = 2
        with self.assertRaises(ProtocolError):
            decode_message(frame)

    def test_session_handshake_control_requires_zero_transaction_id(self):
        with self.assertRaises(ProtocolError):
            encode_message(MessageType.CONTROL, 7, [
                TLVField(FieldID.CONTROL_OPCODE, b"\x01\x00"),
            ])

    def test_reserved_top_level_field_id_is_rejected(self):
        frame = bytes.fromhex("0101000c0400010000000000ff7f0000")
        with self.assertRaises(ProtocolError):
            decode_message(frame)

    def test_base_handshake_control_requires_zero_transaction_id(self):
        frame = bytes.fromhex("0104000c0600010000000000018002000100")
        with self.assertRaises(ProtocolError):
            decode_message(frame)

    def test_control_transaction_id_is_opcode_specific(self):
        # FLOW_CONTROL is an unfrozen optional proposal; this checks only that
        # the generic codec does not invent a blanket CONTROL correlation rule.
        frame = encode_message(MessageType.CONTROL, 7, [
            TLVField(FieldID.CONTROL_OPCODE, b"\x09\x00"),
        ])
        message = decode_message(frame)
        self.assertEqual(message.transaction_id, 7)


class ValueGoldenVectorTests(unittest.TestCase):
    def test_float32_rounding_requires_declared_resolution(self):
        exact_schema = {"type": "number", "x-udas-wire-type": "F32"}
        with self.assertRaises(ProtocolError):
            encode_value(exact_schema, 0.1)
        resolved_schema = {
            "type": "number", "x-udas-wire-type": "F32", "x-udas-resolution": 0.1, "multipleOf": 0.1
        }
        encoded = encode_value(resolved_schema, 0.1)
        self.assertEqual(decode_value(resolved_schema, encoded), 0.1)
        with self.assertRaises(ProtocolError):
            encode_value(resolved_schema, 0.15)

    def test_schema_value_encoding_golden_vectors(self):
        for vector in VALUE_VECTORS:
            with self.subTest(vector=vector["name"]):
                schema = vector["schema"]
                allow_utf8_json = vector.get("allow_utf8_json", False)
                encoded = encode_value(schema, vector["value"], allow_utf8_json=allow_utf8_json)
                self.assertEqual(encoded.hex(), vector["wire_hex"])
                decoded = decode_value(schema, encoded, allow_utf8_json=allow_utf8_json)
                self.assertEqual(decoded, vector["value"])


class DeviceModelBootstrapTests(unittest.TestCase):
    def test_bootstrap_response_loads_model_without_handshake(self):
        bootstrap_schema = {"type": "object", "x-udas-wire-type": "UTF8_JSON"}
        result = encode_value(bootstrap_schema, SENSOR.document, allow_utf8_json=True)
        frame = encode_message(MessageType.RESPONSE, 77, [
            TLVField(FieldID.RESOURCE_ID, b"org.udas.core.device_model"),
            TLVField(FieldID.RESULT_STATUS, b"\x03"),
            TLVField(FieldID.RESULT, result),
        ])
        loaded = DeviceModel.from_bootstrap_response(frame, MODEL_SCHEMA, 77)
        self.assertEqual(set(loaded.resources), set(SENSOR.resources))

    def test_bootstrap_document_limit_is_enforced(self):
        bootstrap_schema = {"type": "object", "x-udas-wire-type": "UTF8_JSON"}
        result = encode_value(bootstrap_schema, SENSOR.document, allow_utf8_json=True)
        frame = encode_message(MessageType.RESPONSE, 78, [
            TLVField(FieldID.RESULT_STATUS, b"\x03"),
            TLVField(FieldID.RESULT, result),
        ])
        with self.assertRaises(ProtocolError):
            DeviceModel.from_bootstrap_response(frame, MODEL_SCHEMA, 78, max_document_octets=100)

    def test_bootstrap_transaction_correlation_is_enforced(self):
        bootstrap_schema = {"type": "object", "x-udas-wire-type": "UTF8_JSON"}
        result = encode_value(bootstrap_schema, SENSOR.document, allow_utf8_json=True)
        frame = encode_message(MessageType.RESPONSE, 79, [
            TLVField(FieldID.RESULT_STATUS, b"\x03"),
            TLVField(FieldID.RESULT, result),
        ])
        with self.assertRaises(ProtocolError):
            DeviceModel.from_bootstrap_response(frame, MODEL_SCHEMA, 80)


class DeviceModelTests(unittest.TestCase):
    def test_loads_multiple_device_categories_without_category_parser(self):
        self.assertIn("org.udas.property.temperature", SENSOR.resources)
        self.assertIn("com.acme.climate_control.target_temperature", CLIMATE.resources)
        self.assertEqual(SENSOR.get_resource("org.udas.event.threshold_alarm")["kind"], "event")
        self.assertEqual(CLIMATE.get_resource("com.acme.climate_control.set_operating_mode")["kind"], "operation")

    def test_shared_resource_capability_refs_are_resolved(self):
        refs = SENSOR.capabilities_for_resource("org.udas.property.temperature")
        self.assertEqual([item["capability_id"] for item in refs], ["org.udas.sensor.temperature"])


class ValueCodecTests(unittest.TestCase):
    def test_fixed_point_scalar_round_trip(self):
        schema = SENSOR.schema_for("org.udas.property.temperature", "value")
        encoded = encode_value(schema, 22.5)
        self.assertEqual(decode_value(schema, encoded), 22.5)

    def test_nested_object_round_trip_uses_schema_member_ids(self):
        schema = SENSOR.schema_for("org.udas.event.threshold_alarm", "payload")
        value = {"sensor": "temperature", "value": 24.5, "threshold": 23.0}
        encoded = encode_value(schema, value)
        self.assertEqual(decode_value(schema, encoded), value)

    def test_operation_input_and_empty_result_round_trip(self):
        input_schema = SENSOR.schema_for("org.udas.operation.calibrate", "input")
        result_schema = SENSOR.schema_for("org.udas.operation.calibrate", "result")
        encoded_input = encode_value(input_schema, {"reference_temperature": 22.5})
        self.assertEqual(decode_value(input_schema, encoded_input), {"reference_temperature": 22.5})
        self.assertEqual(encode_value(result_schema, {}), b"")
        self.assertEqual(decode_value(result_schema, b""), {})

    def test_vendor_enum_and_boolean_round_trip(self):
        mode_schema = CLIMATE.schema_for("com.acme.climate_control.set_operating_mode", "input")
        result_schema = CLIMATE.schema_for("com.acme.climate_control.set_operating_mode", "result")
        mode = {"mode": "eco_plus"}
        self.assertEqual(decode_value(mode_schema, encode_value(mode_schema, mode)), mode)
        result = {"applied": True}
        self.assertEqual(decode_value(result_schema, encode_value(result_schema, result)), result)

    def test_array_count_and_item_length_round_trip(self):
        schema = {
            "type": "array",
            "x-udas-wire-type": "ARRAY",
            "maxItems": 4,
            "items": {"type": "integer", "x-udas-wire-type": "U16"}
        }
        value = [1, 256, 4096]
        self.assertEqual(decode_value(schema, encode_value(schema, value)), value)

    def test_unknown_noncritical_member_is_skipped(self):
        schema = {
            "type": "object",
            "x-udas-wire-type": "NESTED_TLV",
            "properties": {
                "value": {
                    "type": "string", "x-udas-wire-type": "UTF8",
                    "x-udas-max-bytes": 16, "x-udas-member-id": 1
                }
            },
            "required": ["value"],
            "additionalProperties": False
        }
        encoded = encode_value(schema, {"value": "ok"})
        # Unknown local member ID 2 with Critical=0 and a one-octet value.
        encoded += bytes.fromhex("0200010078")
        self.assertEqual(decode_value(schema, encoded), {"value": "ok"})

    def test_unknown_critical_member_is_rejected(self):
        schema = {
            "type": "object",
            "x-udas-wire-type": "NESTED_TLV",
            "properties": {
                "value": {
                    "type": "string", "x-udas-wire-type": "UTF8",
                    "x-udas-max-bytes": 16, "x-udas-member-id": 1
                }
            },
            "required": ["value"],
            "additionalProperties": False
        }
        encoded = encode_value(schema, {"value": "ok"}) + bytes.fromhex("0280010078")
        with self.assertRaises(ProtocolError):
            decode_value(schema, encoded)

    def test_reserved_schema_local_member_id_is_rejected(self):
        schema = {
            "type": "object",
            "x-udas-wire-type": "NESTED_TLV",
            "properties": {
                "reserved": {
                    "type": "boolean", "x-udas-wire-type": "U8",
                    "x-udas-false": 0, "x-udas-true": 1,
                    "x-udas-member-id": 0x7FFF,
                }
            },
        }
        with self.assertRaises(ProtocolError):
            encode_value(schema, {"reserved": True})
        empty_schema = {"type": "object", "x-udas-wire-type": "NESTED_TLV", "properties": {}}
        with self.assertRaises(ProtocolError):
            decode_value(empty_schema, bytes.fromhex("ff7f0000"))

    def test_duplicate_schema_member_id_is_rejected(self):
        schema = {
            "type": "object",
            "x-udas-wire-type": "NESTED_TLV",
            "properties": {
                "a": {"type": "boolean", "x-udas-wire-type": "U8", "x-udas-false": 0, "x-udas-true": 1, "x-udas-member-id": 1},
                "b": {"type": "boolean", "x-udas-wire-type": "U8", "x-udas-false": 0, "x-udas-true": 1, "x-udas-member-id": 1}
            }
        }
        with self.assertRaises(ProtocolError):
            encode_value(schema, {"a": True, "b": False})


class ResourceClientTests(unittest.TestCase):
    def setUp(self):
        sensor_document = copy.deepcopy(SENSOR.document)
        next(item for item in sensor_document["resources"] if item["resource_id"] == "org.udas.property.temperature")["state_versioned"] = True
        climate_document = copy.deepcopy(CLIMATE.document)
        next(item for item in climate_document["resources"] if item["resource_id"] == "com.acme.climate_control.target_temperature")["state_versioned"] = True
        self.sensor_client = ResourceClient(DeviceModel.from_json(sensor_document, MODEL_SCHEMA))
        self.climate_client = ResourceClient(DeviceModel.from_json(climate_document, MODEL_SCHEMA))

    def test_property_read_request_is_generic(self):
        frame = self.sensor_client.build_property_read("org.udas.property.temperature", 7)
        message = decode_message(frame)
        self.assertEqual(message.message_type, MessageType.REQUEST)
        self.assertEqual(message.fields[2].value, b"\x01")
        self.assertEqual(message.fields[3].value.decode(), "org.udas.property.temperature")
        self.assertNotIn(4, message.fields)

    def test_property_write_request_uses_model_schema(self):
        resource_id = "com.acme.climate_control.target_temperature"
        frame = self.climate_client.build_property_write(resource_id, 22.5, 8, expected_state_version=4)
        message = decode_message(frame)
        schema = CLIMATE.schema_for(resource_id, "value")
        self.assertEqual(decode_value(schema, message.fields[4].value), 22.5)
        self.assertEqual(message.fields[15].value, b'\x04\x00\x00\x00')

    def test_operation_request_token_is_conditional(self):
        resource_id = "org.udas.operation.calibrate"
        token = bytes(range(16))
        frame = self.sensor_client.build_operation_invoke(
            resource_id, {"reference_temperature": 22.5}, 9, request_token=token
        )
        message = decode_message(frame)
        self.assertEqual(message.fields[9].value, token)
        with self.assertRaises(ProtocolError):
            self.sensor_client.build_operation_invoke(
                resource_id, {"reference_temperature": 22.5}, 10
            )
        with self.assertRaises(ProtocolError):
            self.climate_client.build_operation_invoke(
                "com.acme.climate_control.set_operating_mode", {"mode": "cool"}, 11,
                request_token=token,
            )

    def test_best_effort_event_rejects_sequence_fields(self):
        model_document = copy.deepcopy(SENSOR.document)
        resource_id = "org.udas.event.threshold_alarm"
        event_model = next(r for r in model_document["resources"] if r["resource_id"] == resource_id)
        event_model.update({"reliability": "best_effort", "replay_supported": False, "retention_count": 0, "retention_ms": 0})
        event_model.pop("sequence_scope", None)
        model = DeviceModel.from_json(model_document, MODEL_SCHEMA)
        client = ResourceClient(model)
        payload = encode_value(model.schema_for(resource_id, "payload"), {"sensor": "room", "value": 22.5, "threshold": 22.0})
        frame = encode_message(MessageType.EVENT, 0, [
            TLVField(FieldID.RESOURCE_ID, resource_id.encode()),
            TLVField(FieldID.EVENT_PAYLOAD, payload),
            TLVField(FieldID.EVENT_SEQUENCE, bytes((1, 0, 0, 0))),
        ])
        with self.assertRaises(ProtocolError):
            client.decode_event(frame)

    def test_property_read_response_decodes_by_resource_schema(self):
        resource_id = "org.udas.property.temperature"
        schema = SENSOR.schema_for(resource_id, "value")
        frame = encode_message(MessageType.RESPONSE, 7, [
            TLVField(FieldID.RESULT_STATUS, b"\x03"),
            TLVField(FieldID.RESULT, encode_value(schema, 22.5)),
            TLVField(FieldID.STATE_VERSION, b'\x07\x00\x00\x00'),
        ])
        response = self.sensor_client.decode_response(frame, resource_id, 7, "read")
        self.assertEqual(response.status, ResultStatus.COMPLETED)
        self.assertEqual(response.result, 22.5)
        self.assertEqual(response.state_version, 7)

    def test_response_resource_id_must_match_request_when_present(self):
        resource_id = "org.udas.property.temperature"
        frame = encode_message(MessageType.RESPONSE, 7, [
            TLVField(FieldID.RESOURCE_ID, b"org.udas.property.other"),
            TLVField(FieldID.RESULT_STATUS, b"\x03"),
            TLVField(FieldID.RESULT, encode_value(SENSOR.schema_for(resource_id, "value"), 22.5)),
        ])
        with self.assertRaises(ProtocolError):
            self.sensor_client.decode_response(frame, resource_id, 7, "read")

    def test_received_status_is_exposed_as_nonterminal(self):
        resource_id = "org.udas.property.temperature"
        frame = encode_message(MessageType.RESPONSE, 7, [
            TLVField(FieldID.RESULT_STATUS, b"\x01"),
        ])
        response = self.sensor_client.decode_response(frame, resource_id, 7, "read")
        self.assertEqual(response.status, ResultStatus.RECEIVED)
        self.assertIsNone(response.result)

    def test_synchronous_operation_result_decodes_by_model(self):
        resource_id = "org.udas.operation.calibrate"
        schema = SENSOR.schema_for(resource_id, "result")
        frame = encode_message(MessageType.RESPONSE, 9, [
            TLVField(FieldID.RESULT_STATUS, b"\x03"),
            TLVField(FieldID.RESULT, encode_value(schema, {})),
        ])
        response = self.sensor_client.decode_response(frame, resource_id, 9, "invoke")
        self.assertEqual(response.result, {})

    def test_property_write_does_not_use_async_accepted_status(self):
        resource_id = "org.udas.property.temperature"
        frame = encode_message(MessageType.RESPONSE, 12, [
            TLVField(FieldID.RESULT_STATUS, b"\x02"),
        ])
        with self.assertRaises(ProtocolError):
            self.sensor_client.decode_response(frame, resource_id, 12, "write")

    def test_async_operation_acceptance(self):
        resource_id = "com.acme.climate_control.clean_filter"
        token = bytes(range(16))
        request = self.climate_client.build_operation_invoke(
            resource_id, {"confirm": True}, 11, request_token=token
        )
        self.assertEqual(decode_message(request).message_type, MessageType.REQUEST)
        frame = encode_message(MessageType.RESPONSE, 11, [
            TLVField(FieldID.RESULT_STATUS, b"\x02"),
            TLVField(FieldID.OPERATION_INSTANCE_ID, b"i" * 16),
        ])
        response = self.climate_client.decode_response(frame, resource_id, 11, "invoke")
        self.assertEqual(response.status, ResultStatus.ACCEPTED)
        self.assertEqual(response.operation_instance_id, b"i" * 16)

    def test_failed_response_uses_standard_error_envelope(self):
        resource_id = "org.udas.property.temperature"
        frame = encode_message(MessageType.RESPONSE, 7, [
            TLVField(FieldID.RESULT_STATUS, b"\x04"),
            TLVField(FieldID.ERROR_DOMAIN, b"\x03"),
            TLVField(FieldID.ERROR_CODE, b"\x03\x03"),
        ])
        response = self.sensor_client.decode_response(frame, resource_id, 7, "read")
        self.assertEqual(response.error.domain, 3)
        self.assertEqual(response.error.code, 0x0303)

    def test_event_payload_decodes_by_model(self):
        resource_id = "org.udas.event.threshold_alarm"
        schema = SENSOR.schema_for(resource_id, "payload")
        payload = {"sensor": "temperature", "value": 24.5, "threshold": 23.0}
        frame = encode_message(MessageType.EVENT, 0, [
            TLVField(FieldID.RESOURCE_ID, resource_id.encode()),
            TLVField(FieldID.EVENT_PAYLOAD, encode_value(schema, payload)),
            TLVField(FieldID.EVENT_SEQUENCE, b'\x01\x00\x00\x00'),
            TLVField(FieldID.STATE_VERSION, b'\x09\x00\x00\x00'),
        ])
        event = self.sensor_client.decode_event(frame)
        self.assertEqual(event.resource_id, resource_id)
        self.assertEqual(event.payload, payload)
        self.assertEqual(event.state_version, 9)

    def test_state_version_precondition_requires_opt_in_resource(self):
        with self.assertRaises(ProtocolError):
            ResourceClient(CLIMATE).build_property_write(
                "com.acme.climate_control.target_temperature", 22.5, 12,
                expected_state_version=4,
            )


class ResourceServerTests(unittest.TestCase):
    def test_missing_trusted_context_fails_closed_before_handler(self):
        resource_id = "org.udas.property.temperature"
        called = []
        server = ResourceServer(SENSOR, properties={
            resource_id: PropertyBinding(read=lambda: called.append(True) or 22.5)
        })
        request = ResourceClient(SENSOR).build_property_read(resource_id, 130)
        response = decode_message(server.handle_request(request))
        self.assertEqual(response.fields[7].value[0], 0x04)
        self.assertEqual(int.from_bytes(response.fields[8].value, "little"), 0x0401)
        self.assertEqual(called, [])

    def test_trusted_context_provider_failure_fails_closed(self):
        resource_id = "org.udas.property.temperature"
        called = []
        def broken_provider():
            raise RuntimeError("Bluetooth stack state unavailable")
        server = ResourceServer(
            SENSOR,
            properties={resource_id: PropertyBinding(read=lambda: called.append(True) or 22.5)},
            security_context_provider=broken_provider,
        )
        request = ResourceClient(SENSOR).build_property_read(resource_id, 135)
        response = decode_message(server.handle_request(request))
        self.assertEqual(int.from_bytes(response.fields[8].value, "little"), 0x0403)
        self.assertEqual(called, [])

    def test_security_context_store_invalidation_and_reconnect(self):
        resource_id = "org.udas.property.temperature"
        store = SecurityContextStore(TEST_SECURITY_CONTEXT)
        called = []
        server = ResourceServer(
            SENSOR,
            properties={resource_id: PropertyBinding(read=lambda: called.append(True) or 22.5)},
            security_context_provider=store,
        )
        request = ResourceClient(SENSOR).build_property_read(resource_id, 138)
        first = decode_message(server.handle_request(request))
        self.assertEqual(first.fields[FieldID.RESULT_STATUS].value[0], ResultStatus.COMPLETED)

        stale_generation = store.generation
        reconnect_generation = store.invalidate()
        denied = decode_message(server.handle_request(request))
        self.assertEqual(denied.fields[6].value[0], ResultStatus.FAILED)
        self.assertEqual(int.from_bytes(denied.fields[8].value, "little"), 0x0403)
        self.assertEqual(len(called), 1)

        with self.assertRaises(RuntimeError):
            store.bind(TEST_SECURITY_CONTEXT, expected_generation=stale_generation)
        store.bind(TEST_SECURITY_CONTEXT, expected_generation=reconnect_generation)
        reconnected = decode_message(server.handle_request(request))
        self.assertEqual(reconnected.fields[FieldID.RESULT_STATUS].value[0], ResultStatus.COMPLETED)
        self.assertEqual(len(called), 2)

    def test_principal_revocation_invalidates_active_session(self):
        store = SecurityContextStore(TEST_SECURITY_CONTEXT)
        server = ResourceServer(
            SENSOR,
            properties={"org.udas.property.temperature": PropertyBinding(read=lambda: 22.5)},
            security_context_provider=store,
        )
        request = ResourceClient(SENSOR).build_property_read("org.udas.property.temperature", 139)
        self.assertEqual(decode_message(server.handle_request(request)).fields[FieldID.RESULT_STATUS].value[0], ResultStatus.COMPLETED)
        self.assertTrue(store.revoke_principal("test-principal"))
        denied = decode_message(server.handle_request(request))
        self.assertEqual(denied.fields[6].value[0], ResultStatus.FAILED)
        self.assertEqual(int.from_bytes(denied.fields[8].value, "little"), 0x0403)
        self.assertFalse(store.revoke_principal("some-other-principal"))

    def test_ownership_transfer_invalidates_context_and_rejects_stale_rebind(self):
        store = SecurityContextStore(TEST_SECURITY_CONTEXT)
        generation = store.generation
        next_generation = store.invalidate_for_ownership_change()
        self.assertGreater(next_generation, generation)
        self.assertIsNone(store())
        with self.assertRaises(RuntimeError):
            store.bind(TEST_SECURITY_CONTEXT, expected_generation=generation)

    def test_link_authentication_is_checked_independently_of_encryption(self):
        model_document = copy.deepcopy(SENSOR.document)
        resource_id = "org.udas.property.temperature"
        next(r for r in model_document["resources"] if r["resource_id"] == resource_id)["security"]["link_authentication"] = "required"
        model = DeviceModel.from_json(model_document, MODEL_SCHEMA)
        server = ResourceServer(
            model,
            properties={resource_id: PropertyBinding(read=lambda: 22.5)},
            security_context_provider=lambda: SecurityContext(link_encrypted=True),
        )
        request = ResourceClient(model).build_property_read(resource_id, 131)
        response = decode_message(server.handle_request(request))
        self.assertEqual(response.fields[7].value[0], 0x04)
        self.assertEqual(int.from_bytes(response.fields[8].value, "little"), 0x0402)

    def test_bonding_requirement_has_distinct_error_and_blocks_handler(self):
        model_document = copy.deepcopy(SENSOR.document)
        resource_id = "org.udas.property.temperature"
        next(r for r in model_document["resources"] if r["resource_id"] == resource_id)["security"]["bonding"] = "required"
        model = DeviceModel.from_json(model_document, MODEL_SCHEMA)
        called = []
        server = ResourceServer(
            model,
            properties={resource_id: PropertyBinding(read=lambda: called.append(True) or 22.5)},
            security_context_provider=lambda: SecurityContext(link_encrypted=True, link_authenticated=True, bonded=False),
        )
        request = ResourceClient(model).build_property_read(resource_id, 135)
        response = decode_message(server.handle_request(request))
        self.assertEqual(response.fields[7].value[0], 0x04)
        self.assertEqual(int.from_bytes(response.fields[8].value, "little"), 0x0406)
        self.assertEqual(called, [])

    def test_custom_security_policy_exception_fails_closed_before_handler(self):
        resource_id = "org.udas.property.temperature"
        called = []
        class BrokenPolicy:
            def authorize(self, resource, action, context):
                raise RuntimeError("policy backend unavailable")
        server = ResourceServer(
            SENSOR,
            properties={resource_id: PropertyBinding(read=lambda: called.append(True) or 22.5)},
            security_context_provider=lambda: TEST_SECURITY_CONTEXT,
            security_policy=BrokenPolicy(),
        )
        request = ResourceClient(SENSOR).build_property_read(resource_id, 137)
        response = decode_message(server.handle_request(request))
        self.assertEqual(response.fields[7].value[0], 0x04)
        self.assertEqual(int.from_bytes(response.fields[8].value, "little"), 0x0403)
        self.assertEqual(called, [])

    def test_vendor_authorizer_exception_fails_closed(self):
        model_document = copy.deepcopy(SENSOR.document)
        resource_id = "org.udas.property.temperature"
        next(r for r in model_document["resources"] if r["resource_id"] == resource_id)["security"]["application_authorization"] = "vendor_defined"
        model = DeviceModel.from_json(model_document, MODEL_SCHEMA)
        server = ResourceServer(
            model,
            properties={resource_id: PropertyBinding(read=lambda: 22.5)},
            security_context_provider=lambda: TEST_SECURITY_CONTEXT,
            security_policy=ResourceSecurityPolicy(vendor_authorizer=lambda resource, action, context: (_ for _ in ()).throw(RuntimeError("policy backend unavailable"))),
        )
        request = ResourceClient(model).build_property_read(resource_id, 136)
        response = decode_message(server.handle_request(request))
        self.assertEqual(response.fields[7].value[0], 0x04)
        self.assertEqual(int.from_bytes(response.fields[8].value, "little"), 0x0403)

    def test_owner_policy_requires_trusted_principal_role(self):
        model_document = copy.deepcopy(SENSOR.document)
        resource_id = "org.udas.property.temperature"
        next(r for r in model_document["resources"] if r["resource_id"] == resource_id)["security"]["application_authorization"] = "owner"
        model = DeviceModel.from_json(model_document, MODEL_SCHEMA)
        server = ResourceServer(
            model,
            properties={resource_id: PropertyBinding(read=lambda: 22.5)},
            security_context_provider=lambda: SecurityContext(link_encrypted=True, principal_id="ordinary-user"),
        )
        request = ResourceClient(model).build_property_read(resource_id, 132)
        response = decode_message(server.handle_request(request))
        self.assertEqual(response.fields[7].value[0], 0x04)
        self.assertEqual(int.from_bytes(response.fields[8].value, "little"), 0x0403)

    def test_vendor_defined_policy_fails_closed_without_allowing_callback(self):
        model_document = copy.deepcopy(SENSOR.document)
        resource_id = "org.udas.property.temperature"
        next(r for r in model_document["resources"] if r["resource_id"] == resource_id)["security"]["application_authorization"] = "vendor_defined"
        model = DeviceModel.from_json(model_document, MODEL_SCHEMA)
        server = ResourceServer(
            model,
            properties={resource_id: PropertyBinding(read=lambda: 22.5)},
            security_context_provider=lambda: TEST_SECURITY_CONTEXT,
            security_policy=ResourceSecurityPolicy(vendor_authorizer=lambda resource, action, context: False),
        )
        request = ResourceClient(model).build_property_read(resource_id, 133)
        response = decode_message(server.handle_request(request))
        self.assertEqual(int.from_bytes(response.fields[8].value, "little"), 0x0403)

    def test_protected_event_delivery_is_authorized_per_connection(self):
        model_document = copy.deepcopy(SENSOR.document)
        resource_id = "org.udas.event.threshold_alarm"
        next(r for r in model_document["resources"] if r["resource_id"] == resource_id)["security"]["application_authorization"] = "owner"
        model = DeviceModel.from_json(model_document, MODEL_SCHEMA)
        server = ResourceServer(
            model,
            security_context_provider=lambda: SecurityContext(link_encrypted=True),
        )
        with self.assertRaises(ResourceError) as raised:
            server.emit_event(resource_id, {"sensor": "room", "value": 22.5, "threshold": 22.0}, sequence=1, epoch=1)
        self.assertEqual(raised.exception.code, 0x0403)

    def test_remote_operation_claims_cannot_override_trusted_security_context(self):
        model_document = copy.deepcopy(CLIMATE.document)
        resource_id = "com.acme.climate_control.clean_filter"
        operation = next(item for item in model_document["resources"] if item["resource_id"] == resource_id)
        operation["security"]["application_authorization"] = "owner"
        operation["request_token_required"] = False
        operation["input_schema"]["properties"]["link_encrypted"] = {
            "type": "boolean", "x-udas-member-id": 2, "x-udas-wire-type": "U8",
            "x-udas-false": 0, "x-udas-true": 1,
        }
        operation["input_schema"]["properties"]["roles"] = {
            "type": "array", "x-udas-member-id": 3, "x-udas-wire-type": "ARRAY",
            "maxItems": 16,
            "items": {"type": "string", "x-udas-wire-type": "UTF8", "x-udas-max-bytes": 64},
        }
        operation["input_schema"]["additionalProperties"] = True
        model = DeviceModel.from_json(model_document, MODEL_SCHEMA)
        invoked = []
        server = ResourceServer(
            model,
            operations={resource_id: lambda arguments, token: invoked.append(arguments) or {"ok": True}},
            security_context_provider=lambda: SecurityContext(
                link_encrypted=True, principal_id="guest", roles=frozenset(),
            ),
        )
        request = ResourceClient(model).build_operation_invoke(
            resource_id,
            {"confirm": True, "link_encrypted": True, "roles": ["owner"]},
            210,
        )
        response = decode_message(server.handle_request(request))
        self.assertEqual(response.fields[FieldID.RESULT_STATUS].value[0], ResultStatus.FAILED)
        self.assertEqual(int.from_bytes(response.fields[FieldID.ERROR_CODE].value, "little"), 0x0403)
        self.assertEqual(invoked, [])

    def test_protected_event_delivery_stops_after_principal_revocation(self):
        model_document = copy.deepcopy(SENSOR.document)
        resource_id = "org.udas.event.threshold_alarm"
        next(r for r in model_document["resources"] if r["resource_id"] == resource_id)["security"]["application_authorization"] = "owner"
        model = DeviceModel.from_json(model_document, MODEL_SCHEMA)
        store = SecurityContextStore(TEST_SECURITY_CONTEXT)
        server = ResourceServer(model, security_context_provider=store)

        first = server.emit_event(
            resource_id, {"sensor": "room", "value": 22.5, "threshold": 22.0},
            sequence=1, epoch=1,
        )
        self.assertTrue(first)
        self.assertTrue(store.revoke_principal("test-principal"))
        with self.assertRaises(ResourceError) as raised:
            server.emit_event(
                resource_id, {"sensor": "room", "value": 22.5, "threshold": 22.0},
                sequence=2, epoch=1,
            )
        self.assertEqual(raised.exception.code, 0x0403)

    def test_bootstrap_requires_explicit_profile_security_policy(self):
        request = ResourceClient.build_model_read(134)
        response = decode_message(ResourceServer(SENSOR).handle_request(request))
        self.assertEqual(response.fields[7].value[0], 0x04)
        self.assertEqual(int.from_bytes(response.fields[8].value, "little"), 0x0403)

    def test_lighting_device_uses_same_generic_resource_client_and_server(self):
        brightness_id = "com.example.lighting.brightness"
        scene_id = "com.example.lighting.activate_scene"
        event_id = "com.example.lighting.state_changed"
        server = secure_server(
            LIGHTING,
            properties={
                brightness_id: PropertyBinding(
                    read=lambda: 65,
                    write=lambda value, expected: value,
                )
            },
            operations={
                scene_id: lambda arguments, token: {"activated": True},
            },
        )
        client = ResourceClient(LIGHTING)
        write = client.build_property_write(brightness_id, 80, 201)
        write_response = client.decode_response(server.handle_request(write), brightness_id, 201, "write")
        self.assertEqual(write_response.status, ResultStatus.COMPLETED)
        self.assertEqual(write_response.result, 80)

        invoke = client.build_operation_invoke(scene_id, {"scene_id": "relax"}, 202)
        invoke_response = client.decode_response(server.handle_request(invoke), scene_id, 202, "invoke")
        self.assertEqual(invoke_response.status, ResultStatus.COMPLETED)
        self.assertEqual(invoke_response.result, {"activated": True})

        event_frame = server.emit_event(event_id, {"brightness": 80, "color_temperature": 3000})
        event = client.decode_event(event_frame)
        self.assertEqual(event.payload, {"brightness": 80, "color_temperature": 3000})

    def test_reserved_device_model_bootstrap_read_round_trip(self):
        request = ResourceClient.build_model_read(100)
        server = secure_server(SENSOR)
        response_frame = server.handle_request(request)
        loaded = DeviceModel.from_bootstrap_response(response_frame, MODEL_SCHEMA, 100)
        self.assertEqual(set(loaded.resources), set(SENSOR.resources))

    def test_bootstrap_size_limit_returns_message_too_large(self):
        request = ResourceClient.build_model_read(100)
        server = secure_server(SENSOR, max_document_octets=100)
        response = decode_message(server.handle_request(request))
        self.assertEqual(response.fields[6].value[0], ResultStatus.FAILED)
        self.assertEqual(response.fields[7].value[0], 0x01)
        self.assertEqual(int.from_bytes(response.fields[8].value, "little"), 0x0106)



    def test_property_read_rejects_operation_only_fields(self):
        resource_id = "org.udas.property.temperature"
        server = secure_server(SENSOR, properties={resource_id: PropertyBinding(read=lambda: 22.5)})
        for extra in (
            TLVField(FieldID.REQUEST_TOKEN, b"t" * 16),
            TLVField(FieldID.STATE_VERSION, b"\x01\x00\x00\x00"),
        ):
            request = encode_message(MessageType.REQUEST, 120, [
                TLVField(FieldID.RESOURCE_KIND, bytes((ResourceKind.PROPERTY,))),
                TLVField(FieldID.RESOURCE_ID, resource_id.encode()),
                extra,
            ])
            response = decode_message(server.handle_request(request))
            self.assertEqual(response.fields[6].value[0], ResultStatus.FAILED)
            self.assertEqual(int.from_bytes(response.fields[8].value, "little"), 0x0303)

    def test_operation_rejects_undeclared_token_and_state_version(self):
        resource_id = "com.acme.climate_control.set_operating_mode"
        schema = CLIMATE.schema_for(resource_id, "input")
        arguments = encode_value(schema, {"mode": "cool"})
        server = secure_server(CLIMATE, operations={resource_id: lambda args, token: {"applied": True}})
        for extra in (
            TLVField(FieldID.REQUEST_TOKEN, b"t" * 16),
            TLVField(FieldID.STATE_VERSION, b"\x01\x00\x00\x00"),
        ):
            request = encode_message(MessageType.REQUEST, 121, [
                TLVField(FieldID.RESOURCE_KIND, bytes((ResourceKind.OPERATION,))),
                TLVField(FieldID.RESOURCE_ID, resource_id.encode()),
                TLVField(FieldID.ARGUMENTS, arguments),
                extra,
            ])
            response = decode_message(server.handle_request(request))
            self.assertEqual(response.fields[6].value[0], ResultStatus.FAILED)
            self.assertEqual(int.from_bytes(response.fields[8].value, "little"), 0x0303)

    def test_property_read_request_response_round_trip(self):
        resource_id = "org.udas.property.temperature"
        client = ResourceClient(SENSOR)
        server = secure_server(SENSOR, properties={
            resource_id: PropertyBinding(read=lambda: 22.5)
        })
        request = client.build_property_read(resource_id, 101)
        response_frame = server.handle_request(request)
        response = client.decode_response(response_frame, resource_id, 101, "read")
        self.assertEqual(response.result, 22.5)

    def test_versioned_property_read_returns_atomic_snapshot(self):
        model_document = copy.deepcopy(SENSOR.document)
        resource_id = "org.udas.property.temperature"
        next(item for item in model_document["resources"] if item["resource_id"] == resource_id)["state_versioned"] = True
        model = DeviceModel.from_json(model_document, MODEL_SCHEMA)
        client = ResourceClient(model)
        server = secure_server(model, properties={
            resource_id: PropertyBinding(read=lambda: PropertyReadResult(22.5, 7))
        })
        request = client.build_property_read(resource_id, 107)
        response = client.decode_response(server.handle_request(request), resource_id, 107, "read")
        self.assertEqual(response.result, 22.5)
        self.assertEqual(response.state_version, 7)

    def test_versioned_property_write_and_state_conflict(self):
        model_document = copy.deepcopy(CLIMATE.document)
        resource_id = "com.acme.climate_control.target_temperature"
        next(item for item in model_document["resources"] if item["resource_id"] == resource_id)["state_versioned"] = True
        model = DeviceModel.from_json(model_document, MODEL_SCHEMA)
        state = {"value": 21.0, "version": 5}

        def write(value, expected_version):
            if expected_version is not None and expected_version != state["version"]:
                raise ResourceError(0x03, 0x0305, "STATE_CONFLICT")
            state["value"] = value
            state["version"] += 1
            return PropertyWriteResult(value=state["value"], state_version=state["version"])

        client = ResourceClient(model)
        server = secure_server(model, properties={
            resource_id: PropertyBinding(
                read=lambda: PropertyReadResult(state["value"], state["version"]),
                write=write,
            )
        })
        request = client.build_property_write(resource_id, 22.5, 102, expected_state_version=5)
        response = client.decode_response(server.handle_request(request), resource_id, 102, "write")
        self.assertEqual(response.result, 22.5)
        self.assertEqual(response.state_version, 6)

        stale_request = client.build_property_write(resource_id, 23.0, 103, expected_state_version=5)
        stale_response = client.decode_response(server.handle_request(stale_request), resource_id, 103, "write")
        self.assertEqual(stale_response.error.code, 0x0305)

    def test_synchronous_operation_round_trip(self):
        resource_id = "org.udas.operation.calibrate"
        client = ResourceClient(SENSOR)
        server = secure_server(SENSOR, operations={
            resource_id: lambda arguments, token: {}
        })
        request = client.build_operation_invoke(
            resource_id, {"reference_temperature": 22.5}, 104, request_token=b"t" * 16
        )
        response = client.decode_response(server.handle_request(request), resource_id, 104, "invoke")
        self.assertEqual(response.result, {})

    def test_asynchronous_operation_acceptance_round_trip(self):
        resource_id = "com.acme.climate_control.clean_filter"
        client = ResourceClient(CLIMATE)
        server = secure_server(CLIMATE, operations={
            resource_id: lambda arguments, token: OperationAccepted(b"o" * 16)
        })
        request = client.build_operation_invoke(
            resource_id, {"confirm": True}, 105, request_token=b"t" * 16
        )
        response = client.decode_response(server.handle_request(request), resource_id, 105, "invoke")
        self.assertEqual(response.status, ResultStatus.ACCEPTED)
        self.assertEqual(response.operation_instance_id, b"o" * 16)

    def test_oversized_operation_response_returns_message_too_large(self):
        model_document = copy.deepcopy(CLIMATE.document)
        resource_id = "com.acme.climate_control.set_operating_mode"
        operation = next(item for item in model_document["resources"] if item["resource_id"] == resource_id)
        operation["result_schema"] = {
            "type": "string", "x-udas-wire-type": "UTF8", "x-udas-max-bytes": 100
        }
        model = DeviceModel.from_json(model_document, MODEL_SCHEMA)
        client = ResourceClient(model)
        server = secure_server(
            model,
            operations={resource_id: lambda arguments, token: "x" * 80},
            max_logical_message=100,
        )
        request = client.build_operation_invoke(resource_id, {"mode": "cool"}, 106)
        self.assertLess(len(request), 100)
        response_frame = server.handle_request(request)
        self.assertLessEqual(len(response_frame), 100)
        response = decode_message(response_frame)
        self.assertEqual(response.fields[6].value[0], ResultStatus.FAILED)
        self.assertEqual(response.fields[7].value[0], 0x01)
        self.assertEqual(int.from_bytes(response.fields[8].value, "little"), 0x0106)

    def test_best_effort_event_emitter_rejects_sequence_fields(self):
        model_document = copy.deepcopy(SENSOR.document)
        event_resource_id = "org.udas.event.threshold_alarm"
        event_model = next(r for r in model_document["resources"] if r["resource_id"] == event_resource_id)
        event_model.update({"reliability": "best_effort", "replay_supported": False, "retention_count": 0, "retention_ms": 0})
        event_model.pop("sequence_scope", None)
        model = DeviceModel.from_json(model_document, MODEL_SCHEMA)
        server = secure_server(model)
        with self.assertRaises(ProtocolError):
            server.emit_event(event_resource_id, {"sensor": "room", "value": 22.5, "threshold": 22.0}, sequence=1)

    def test_best_effort_event_emitter_rejects_epoch_without_sequence(self):
        model_document = copy.deepcopy(SENSOR.document)
        event_resource_id = "org.udas.event.threshold_alarm"
        event_model = next(r for r in model_document["resources"] if r["resource_id"] == event_resource_id)
        event_model.update({"reliability": "best_effort", "replay_supported": False, "retention_count": 0, "retention_ms": 0})
        event_model.pop("sequence_scope", None)
        model = DeviceModel.from_json(model_document, MODEL_SCHEMA)
        server = secure_server(model)
        with self.assertRaises(ProtocolError):
            server.emit_event(event_resource_id, {"sensor": "room", "value": 22.5, "threshold": 22.0}, epoch=1)

    def test_event_emission_round_trip(self):
        resource_id = "org.udas.event.threshold_alarm"
        server = secure_server(SENSOR)
        client = ResourceClient(SENSOR)
        payload = {"sensor": "temperature", "value": 24.5, "threshold": 23.0}
        frame = server.emit_event(resource_id, payload, sequence=3, epoch=1, state_version=8)
        event = client.decode_event(frame)
        self.assertEqual(event.payload, payload)
        self.assertEqual(event.sequence, 3)
        self.assertEqual(event.state_version, 8)


class ProtocolInfoTests(unittest.TestCase):
    def test_resource_id_maximum_length_is_enforced(self):
        with self.assertRaises(ProtocolError):
            encode_message(MessageType.REQUEST, 201, [
                TLVField(FieldID.RESOURCE_KIND, b"\x01"),
                TLVField(FieldID.RESOURCE_ID, b"x" * 129),
            ])

    def test_message_decoder_rejects_unsupported_protocol_major(self):
        frame = bytearray(ResourceClient.build_model_read(200))
        frame[0] = 2
        with self.assertRaises(ProtocolError):
            decode_message(frame)


    def test_protocol_info_v1_and_base_compatibility(self):
        info = parse_protocol_info(bytes.fromhex("0108010001000010"))
        self.assertTrue(info.base_compatible)
        self.assertEqual(info.max_logical_message, 4096)

    def test_protocol_info_minor_and_optional_tail(self):
        info = parse_protocol_info(bytes.fromhex("0109010101000010aa"))
        self.assertTrue(info.base_compatible)
        self.assertEqual(info.extensions, b"\xaa")

    def test_small_message_limit_does_not_change_version_compatibility(self):
        info = parse_protocol_info(bytes.fromhex("0108010001000008"))
        self.assertTrue(info.base_compatible)


if __name__ == "__main__":
    unittest.main()
