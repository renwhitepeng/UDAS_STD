"""UDAS Device Model loader and resource index."""
import json
from pathlib import Path

from jsonschema import Draft202012Validator, ValidationError

from .codec import MessageType, ProtocolError, ResultStatus, decode_message, decode_tlv_sequence
from .value_codec import decode_value, validate_wire_schema


def _unique_object_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ProtocolError(f"duplicate JSON object key {key!r}")
        result[key] = value
    return result


def _load_json_document(document):
    if isinstance(document, dict):
        return document
    if isinstance(document, (bytes, bytearray)):
        try:
            text = bytes(document).decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise ProtocolError("Device Model must be strict UTF-8") from exc
    elif isinstance(document, str):
        text = document
    else:
        raise ProtocolError("Device Model input must be an object, string or bytes")
    if text.startswith("\ufeff"):
        raise ProtocolError("Device Model JSON must not contain a UTF-8 BOM")
    try:
        value = json.loads(text, object_pairs_hook=_unique_object_pairs)
    except json.JSONDecodeError as exc:
        raise ProtocolError("invalid Device Model JSON") from exc
    if not isinstance(value, dict):
        raise ProtocolError("Device Model root must be an object")
    return value


class DeviceModel:
    def __init__(self, document):
        self.document = document
        self.model_version = document["model_version"]
        self.identity = document["identity"]
        self.capabilities = {
            item["capability_id"]: item for item in document["capabilities"]
        }
        self.resources = {
            item["resource_id"]: item for item in document["resources"]
        }

    @classmethod
    def from_json(cls, document, model_schema):
        model = _load_json_document(document)
        if isinstance(model_schema, (str, Path)):
            model_schema = json.loads(Path(model_schema).read_text(encoding="utf-8"))
        try:
            Draft202012Validator.check_schema(model_schema)
            Draft202012Validator(model_schema).validate(model)
        except ValidationError as exc:
            raise ProtocolError(f"Device Model does not satisfy its Schema: {exc.message}") from exc

        capability_ids = [item["capability_id"] for item in model["capabilities"]]
        if len(capability_ids) != len(set(capability_ids)):
            raise ProtocolError("duplicate capability_id in Device Model")
        resource_ids = [item["resource_id"] for item in model["resources"]]
        if len(resource_ids) != len(set(resource_ids)):
            raise ProtocolError("duplicate resource_id in Device Model")
        known_capabilities = set(capability_ids)

        for index, resource in enumerate(model["resources"]):
            for capability_ref in resource["capability_refs"]:
                if capability_ref not in known_capabilities:
                    raise ProtocolError(
                        f"resource {resource['resource_id']} references unknown capability {capability_ref}"
                    )
            for schema_name in ("value_schema", "input_schema", "result_schema", "progress_schema", "payload_schema"):
                if schema_name in resource:
                    validate_wire_schema(
                        resource[schema_name],
                        f"resources[{index}].{schema_name}",
                    )
        return cls(model)

    @classmethod
    def from_bootstrap_response(
        cls,
        frame,
        model_schema,
        transaction_id,
        max_document_octets=4000,
        max_logical_message=4096,
    ):
        frame = bytes(frame)
        if len(frame) > max_logical_message:
            raise ProtocolError("bootstrap RESPONSE exceeds max_logical_message")
        message = decode_message(frame)
        if message.message_type != MessageType.RESPONSE:
            raise ProtocolError("device-model bootstrap must be a RESPONSE")
        if message.transaction_id != transaction_id:
            raise ProtocolError("bootstrap RESPONSE Transaction ID mismatch")
        if message.fields[6].value[0] != ResultStatus.COMPLETED:
            raise ProtocolError("device-model bootstrap did not complete successfully")
        if 3 in message.fields and message.fields[3].value.decode("utf-8") != "org.udas.core.device_model":
            raise ProtocolError("bootstrap RESPONSE RESOURCE_ID mismatch")
        if 5 not in message.fields:
            raise ProtocolError("device-model bootstrap RESPONSE requires RESULT")
        root_value = decode_tlv_sequence(message.fields[5].value)
        if 1 not in root_value:
            raise ProtocolError("UTF8_JSON bootstrap root wrapper is missing")
        if len(root_value[1].value) > max_document_octets:
            raise ProtocolError("Device Model JSON exceeds max_document_octets")
        bootstrap_schema = {"type": "object", "x-udas-wire-type": "UTF8_JSON"}
        document = decode_value(bootstrap_schema, message.fields[5].value, allow_utf8_json=True)
        return cls.from_json(document, model_schema)

    @classmethod
    def from_file(cls, model_path, model_schema_path):
        model_text = Path(model_path).read_bytes()
        return cls.from_json(model_text, model_schema_path)

    def get_resource(self, resource_id, expected_kind=None):
        try:
            resource = self.resources[resource_id]
        except KeyError as exc:
            raise ProtocolError(f"unknown resource_id {resource_id!r}") from exc
        if expected_kind is not None and resource["kind"] != expected_kind:
            raise ProtocolError(
                f"resource {resource_id!r} is {resource['kind']}, expected {expected_kind}"
            )
        return resource

    def schema_for(self, resource_id, role):
        resource = self.get_resource(resource_id)
        mapping = {
            ("property", "value"): "value_schema",
            ("operation", "input"): "input_schema",
            ("operation", "result"): "result_schema",
            ("operation", "progress"): "progress_schema",
            ("event", "payload"): "payload_schema",
        }
        key = mapping.get((resource["kind"], role))
        if key is None or key not in resource:
            raise ProtocolError(
                f"resource {resource_id!r} has no {role!r} Schema for kind {resource['kind']}"
            )
        return resource[key]

    def capabilities_for_resource(self, resource_id):
        resource = self.get_resource(resource_id)
        return [self.capabilities[item] for item in resource["capability_refs"]]
