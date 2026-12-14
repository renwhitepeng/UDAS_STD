"""Generic device-side dispatcher; application owns side effects and optional lifecycle persistence.

For REPLAYABLE Events, the application is responsible for retention/replay; emit_event only encodes a frame.
"""
from dataclasses import dataclass
import json
import struct

from .codec import (
    FieldID, MessageType, ProtocolError, ResourceKind, ResultStatus,
    TLVField, decode_message, encode_message,
)
from .value_codec import decode_value, encode_value
from .security import ResourceSecurityPolicy, SecurityContext, SecurityPolicyError

BOOTSTRAP_RESOURCE_ID = "org.udas.core.device_model"
BOOTSTRAP_VALUE_SCHEMA = {"type": "object", "x-udas-wire-type": "UTF8_JSON"}


@dataclass
class PropertyBinding:
    read: object = None
    write: object = None


@dataclass(frozen=True)
class PropertyReadResult:
    value: object
    state_version: int


@dataclass(frozen=True)
class PropertyWriteResult:
    value: object = None
    state_version: int = None


@dataclass(frozen=True)
class OperationAccepted:
    instance_id: bytes = None


class ResourceError(Exception):
    def __init__(self, domain, code, detail=""):
        super().__init__(detail or f"UDAS remote error {domain}:{code}")
        if not 0 <= domain <= 0xFF or not 0 <= code <= 0xFFFF:
            raise ValueError("ResourceError domain/code are outside wire range")
        self.domain = domain
        self.code = code
        self.detail = detail


class ResourceServer:
    def __init__(self, device_model, properties=None, operations=None, max_document_octets=4000, max_logical_message=4096, security_context_provider=None, security_policy=None, bootstrap_authorizer=None):
        self.model = device_model
        self.properties = properties or {}
        self.operations = operations or {}
        self.max_document_octets = max_document_octets
        self.max_logical_message = max_logical_message
        self.security_context_provider = security_context_provider
        self.security_policy = security_policy or ResourceSecurityPolicy()
        self.bootstrap_authorizer = bootstrap_authorizer

    def _trusted_security_context(self):
        if self.security_context_provider is None:
            return SecurityContext()
        try:
            context = self.security_context_provider()
        except Exception as error:
            raise ResourceError(0x04, 0x0403, "trusted security context provider failed") from error
        if not isinstance(context, SecurityContext):
            raise ResourceError(0x04, 0x0403, "trusted security context provider returned an invalid value")
        return context

    def _authorize_resource(self, resource, action):
        try:
            self.security_policy.authorize(resource, action, self._trusted_security_context())
        except SecurityPolicyError as error:
            raise ResourceError(error.domain, error.code, error.detail) from error
        except Exception as error:
            raise ResourceError(0x04, 0x0403, "security policy evaluation failed") from error

    def _authorize_bootstrap(self):
        if self.security_context_provider is None or self.bootstrap_authorizer is None:
            raise ResourceError(0x04, 0x0403, "bootstrap security policy or trusted context is not configured")
        context = self._trusted_security_context()
        try:
            allowed = self.bootstrap_authorizer(context)
        except Exception:
            allowed = False
        if allowed is not True:
            raise ResourceError(0x04, 0x0403, "bootstrap access denied")

    def authorize_event_delivery(self, resource_id):
        """Authorize Event delivery for the trusted connection represented by this server."""
        try:
            resource = self.model.get_resource(resource_id, "event")
        except ProtocolError as error:
            raise ResourceError(0x03, 0x0301, "RESOURCE_NOT_FOUND") from error
        self._authorize_resource(resource, "event_delivery")

    @staticmethod
    def _pack_unsigned(value, bits, label):
        maximum = (1 << bits) - 1
        if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= maximum:
            raise ProtocolError(f"{label} must fit U{bits}")
        return struct.pack("<I" if bits == 32 else "<Q", value)

    @staticmethod
    def _error_response(transaction_id, resource_id, error):
        fields = [
            TLVField(FieldID.RESOURCE_ID, resource_id.encode("utf-8")),
            TLVField(FieldID.RESULT_STATUS, bytes((ResultStatus.FAILED,))),
            TLVField(FieldID.ERROR_DOMAIN, bytes((error.domain,))),
            TLVField(FieldID.ERROR_CODE, struct.pack("<H", error.code)),
        ]
        if error.detail:
            fields.append(TLVField(FieldID.DETAIL, error.detail.encode("utf-8")))
        return encode_message(MessageType.RESPONSE, transaction_id, fields)

    @staticmethod
    def _encode_server_value(schema, value):
        try:
            return encode_value(schema, value)
        except ProtocolError as error:
            raise ResourceError(0x05, 0x0501, f"device handler returned a value outside its Schema: {error}") from error

    def _success_response(self, transaction_id, resource_id, fields):
        frame = encode_message(MessageType.RESPONSE, transaction_id, fields)
        if len(frame) > self.max_logical_message:
            return self._error_response(
                transaction_id, resource_id,
                ResourceError(0x01, 0x0106, "MESSAGE_TOO_LARGE"),
            )
        return frame

    def handle_request(self, frame):
        frame = bytes(frame)
        message = decode_message(frame)
        if message.message_type != MessageType.REQUEST:
            raise ProtocolError("ResourceServer accepts REQUEST messages only")
        transaction_id = message.transaction_id
        resource_id = message.fields[3].value.decode("utf-8")
        kind = ResourceKind(message.fields[2].value[0])
        if len(frame) > self.max_logical_message:
            return self._error_response(transaction_id, resource_id, ResourceError(0x01, 0x0106, "MESSAGE_TOO_LARGE"))
        if resource_id == BOOTSTRAP_RESOURCE_ID:
            try:
                self._authorize_bootstrap()
            except ResourceError as error:
                return self._error_response(transaction_id, resource_id, error)
            if kind != ResourceKind.PROPERTY or 4 in message.fields or 15 in message.fields or 9 in message.fields:
                return self._error_response(transaction_id, resource_id, ResourceError(0x03, 0x0303, "invalid bootstrap Property request"))
            try:
                document_bytes = json.dumps(
                    self.model.document, ensure_ascii=False, separators=(",", ":"), allow_nan=False
                ).encode("utf-8")
                if len(document_bytes) > self.max_document_octets:
                    return self._error_response(transaction_id, resource_id, ResourceError(0x01, 0x0106, "MESSAGE_TOO_LARGE"))
                result = encode_value(BOOTSTRAP_VALUE_SCHEMA, self.model.document, allow_utf8_json=True)
                response = encode_message(MessageType.RESPONSE, transaction_id, [
                    TLVField(FieldID.RESOURCE_ID, resource_id.encode("utf-8")),
                    TLVField(FieldID.RESULT_STATUS, bytes((ResultStatus.COMPLETED,))),
                    TLVField(FieldID.RESULT, result),
                ])
                if len(response) > self.max_logical_message:
                    return self._error_response(transaction_id, resource_id, ResourceError(0x01, 0x0106, "MESSAGE_TOO_LARGE"))
                return response
            except (ProtocolError, ValueError):
                return self._error_response(transaction_id, resource_id, ResourceError(0x05, 0x0501, "device model serialization failed"))

        try:
            resource = self.model.get_resource(resource_id)
        except ProtocolError:
            return self._error_response(
                transaction_id, resource_id,
                ResourceError(0x03, 0x0301, "RESOURCE_NOT_FOUND"),
            )

        if kind == ResourceKind.PROPERTY:
            if resource["kind"] != "property":
                return self._error_response(transaction_id, resource_id, ResourceError(0x03, 0x0302, "RESOURCE_NOT_SUPPORTED"))
            try:
                self._authorize_resource(resource, "write" if 4 in message.fields else "read")
            except ResourceError as error:
                return self._error_response(transaction_id, resource_id, error)
            return self._handle_property(message, resource)
        if kind == ResourceKind.OPERATION:
            if resource["kind"] != "operation":
                return self._error_response(transaction_id, resource_id, ResourceError(0x03, 0x0302, "RESOURCE_NOT_SUPPORTED"))
            try:
                self._authorize_resource(resource, "invoke")
            except ResourceError as error:
                return self._error_response(transaction_id, resource_id, error)
            return self._handle_operation(message, resource)
        return self._error_response(transaction_id, resource_id, ResourceError(0x03, 0x0302, "RESOURCE_NOT_SUPPORTED"))

    def _handle_property(self, message, resource):
        resource_id = resource["resource_id"]
        if 9 in message.fields:
            return self._error_response(message.transaction_id, resource_id, ResourceError(0x03, 0x0303, "REQUEST_TOKEN is only valid for Operations"))
        if 15 in message.fields and 4 not in message.fields:
            return self._error_response(message.transaction_id, resource_id, ResourceError(0x03, 0x0303, "STATE_VERSION is only valid as a Property Write precondition"))
        binding = self.properties.get(resource_id)
        if binding is None:
            return self._error_response(message.transaction_id, resource_id, ResourceError(0x03, 0x0302, "RESOURCE_NOT_SUPPORTED"))
        state_versioned = resource.get("state_versioned", False)
        try:
            if 9 in message.fields:
                raise ResourceError(0x03, 0x0303, "REQUEST_TOKEN is not defined for Property")
            if 4 not in message.fields and 15 in message.fields:
                raise ResourceError(0x03, 0x0303, "STATE_VERSION is not valid for Property Read")
            if 4 in message.fields:
                if not resource.get("writable", False) or binding.write is None:
                    raise ResourceError(0x03, 0x0302, "Property is not writable")
                expected = struct.unpack("<I", message.fields[15].value)[0] if 15 in message.fields else None
                if expected is not None and not state_versioned:
                    raise ResourceError(0x03, 0x0303, "STATE_VERSION is not valid for this Property")
                value = decode_value(resource["value_schema"], message.fields[4].value)
                write_result = binding.write(value, expected)
                if isinstance(write_result, PropertyWriteResult):
                    result_value = write_result.value
                    state_version = write_result.state_version
                else:
                    result_value = write_result
                    state_version = None
                if state_versioned and state_version is None:
                    raise ResourceError(0x05, 0x0501, "versioned write handler must return an atomic state version")
                if not state_versioned and state_version is not None:
                    raise ResourceError(0x05, 0x0501, "non-versioned Property handler returned STATE_VERSION")
                fields = [
                    TLVField(FieldID.RESOURCE_ID, resource_id.encode("utf-8")),
                    TLVField(FieldID.RESULT_STATUS, bytes((ResultStatus.COMPLETED,))),
                ]
                if result_value is not None:
                    fields.append(TLVField(FieldID.RESULT, self._encode_server_value(resource["value_schema"], result_value)))
                if state_version is not None:
                    try:
                        version_bytes = self._pack_unsigned(state_version, 32, "STATE_VERSION")
                    except ProtocolError as error:
                        raise ResourceError(0x05, 0x0501, str(error)) from error
                    fields.append(TLVField(FieldID.STATE_VERSION, version_bytes))
                return self._success_response(message.transaction_id, resource_id, fields)

            if not resource.get("readable", False) or binding.read is None:
                raise ResourceError(0x03, 0x0302, "Property is not readable")
            read_result = binding.read()
            if state_versioned:
                if not isinstance(read_result, PropertyReadResult):
                    raise ResourceError(0x05, 0x0501, "versioned read handler must return an atomic value/state-version snapshot")
                value = read_result.value
                state_version = read_result.state_version
            elif isinstance(read_result, PropertyReadResult):
                if read_result.state_version is not None:
                    raise ResourceError(0x05, 0x0501, "non-versioned Property handler returned STATE_VERSION")
                value = read_result.value
                state_version = None
            else:
                value = read_result
                state_version = None
            fields = [
                TLVField(FieldID.RESOURCE_ID, resource_id.encode("utf-8")),
                TLVField(FieldID.RESULT_STATUS, bytes((ResultStatus.COMPLETED,))),
                TLVField(FieldID.RESULT, self._encode_server_value(resource["value_schema"], value)),
            ]
            if state_version is not None:
                try:
                    version_bytes = self._pack_unsigned(state_version, 32, "STATE_VERSION")
                except ProtocolError as error:
                    raise ResourceError(0x05, 0x0501, str(error)) from error
                fields.append(TLVField(FieldID.STATE_VERSION, version_bytes))
            return self._success_response(message.transaction_id, resource_id, fields)
        except ResourceError as error:
            return self._error_response(message.transaction_id, resource_id, error)
        except ProtocolError as error:
            return self._error_response(message.transaction_id, resource_id, ResourceError(0x03, 0x0303, str(error)))

    def _handle_operation(self, message, resource):
        resource_id = resource["resource_id"]
        handler = self.operations.get(resource_id)
        if handler is None:
            return self._error_response(message.transaction_id, resource_id, ResourceError(0x03, 0x0302, "RESOURCE_NOT_SUPPORTED"))
        token_required = resource.get("request_token_required", False)
        if token_required and 9 not in message.fields:
            return self._error_response(message.transaction_id, resource_id, ResourceError(0x03, 0x0303, "REQUEST_TOKEN required"))
        if not token_required and 9 in message.fields:
            return self._error_response(message.transaction_id, resource_id, ResourceError(0x03, 0x0303, "REQUEST_TOKEN is not declared for this Operation"))
        if 15 in message.fields:
            return self._error_response(message.transaction_id, resource_id, ResourceError(0x03, 0x0303, "STATE_VERSION is only valid for state_versioned Property writes"))
        try:
            arguments = decode_value(resource["input_schema"], message.fields[4].value)
            token = message.fields[9].value if 9 in message.fields else None
            result = handler(arguments, token)
            fields = [TLVField(FieldID.RESOURCE_ID, resource_id.encode("utf-8"))]
            if isinstance(result, OperationAccepted):
                if resource["execution"] != "asynchronous":
                    raise ResourceError(0x05, 0x0501, "synchronous Operation cannot return ACCEPTED")
                fields.append(TLVField(FieldID.RESULT_STATUS, bytes((ResultStatus.ACCEPTED,))))
                if result.instance_id is not None:
                    instance_id = bytes(result.instance_id)
                    if len(instance_id) != 16:
                        raise ResourceError(0x03, 0x0303, "OPERATION_INSTANCE_ID must be 16 octets")
                    fields.append(TLVField(FieldID.OPERATION_INSTANCE_ID, instance_id))
            else:
                fields.append(TLVField(FieldID.RESULT_STATUS, bytes((ResultStatus.COMPLETED,))))
                fields.append(TLVField(FieldID.RESULT, self._encode_server_value(resource["result_schema"], result)))
            return self._success_response(message.transaction_id, resource_id, fields)
        except ResourceError as error:
            return self._error_response(message.transaction_id, resource_id, error)
        except ProtocolError as error:
            return self._error_response(message.transaction_id, resource_id, ResourceError(0x03, 0x0303, str(error)))

    def emit_event(
        self, resource_id, payload, *, event_id=None, epoch=None, sequence=None,
        timestamp_utc_ms=None, state_version=None, operation_instance_id=None,
    ):
        resource = self.model.get_resource(resource_id, "event")
        reliability = resource.get("reliability", "best_effort")
        if reliability in ("sequenced", "replayable") and sequence is None:
            raise ProtocolError("sequenced/replayable Event requires EVENT_SEQUENCE")
        if reliability == "best_effort" and (epoch is not None or sequence is not None):
            raise ProtocolError("BEST_EFFORT Event must not carry EVENT_EPOCH or EVENT_SEQUENCE")
        self.authorize_event_delivery(resource_id)
        fields = [
            TLVField(FieldID.RESOURCE_ID, resource_id.encode("utf-8")),
            TLVField(FieldID.EVENT_PAYLOAD, encode_value(resource["payload_schema"], payload)),
        ]
        if operation_instance_id is not None:
            instance_id = bytes(operation_instance_id)
            if len(instance_id) != 16:
                raise ProtocolError("OPERATION_INSTANCE_ID must be 16 octets")
            fields.append(TLVField(FieldID.OPERATION_INSTANCE_ID, instance_id))
        if event_id is not None:
            fields.append(TLVField(FieldID.EVENT_ID, event_id.encode("utf-8")))
        if epoch is not None:
            fields.append(TLVField(FieldID.EVENT_EPOCH, self._pack_unsigned(epoch, 32, "EVENT_EPOCH")))
        if sequence is not None:
            fields.append(TLVField(FieldID.EVENT_SEQUENCE, self._pack_unsigned(sequence, 32, "EVENT_SEQUENCE")))
        if timestamp_utc_ms is not None:
            fields.append(TLVField(FieldID.TIMESTAMP_UTC_MS, self._pack_unsigned(timestamp_utc_ms, 64, "TIMESTAMP_UTC_MS")))
        if state_version is not None:
            fields.append(TLVField(FieldID.STATE_VERSION, self._pack_unsigned(state_version, 32, "STATE_VERSION")))
        frame = encode_message(MessageType.EVENT, 0, fields)
        if len(frame) > self.max_logical_message:
            raise ProtocolError("EVENT exceeds max_logical_message")
        return frame
