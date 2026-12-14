"""Generic Resource Client built entirely from a Device Model."""
from dataclasses import dataclass
import struct

from .codec import (
    FieldID, MessageType, ProtocolError, ResourceKind, ResultStatus,
    TLVField, decode_message, encode_message,
)
from .value_codec import encode_value, decode_value


@dataclass(frozen=True)
class RemoteError:
    domain: int
    code: int
    detail: str = ""


@dataclass(frozen=True)
class ResourceResponse:
    transaction_id: int
    status: ResultStatus
    result: object = None
    error: RemoteError = None
    operation_instance_id: bytes = None
    state_version: int = None


@dataclass(frozen=True)
class ResourceEvent:
    resource_id: str
    payload: object
    event_id: str = None
    epoch: int = None
    sequence: int = None
    timestamp_utc_ms: int = None
    operation_instance_id: bytes = None
    state_version: int = None


class ResourceClient:
    def __init__(self, device_model):
        self.model = device_model

    @staticmethod
    def _request_fields(kind, resource_id, arguments=None, request_token=None):
        fields = [
            TLVField(FieldID.RESOURCE_KIND, bytes((int(kind),))),
            TLVField(FieldID.RESOURCE_ID, resource_id.encode("utf-8")),
        ]
        if arguments is not None:
            fields.append(TLVField(FieldID.ARGUMENTS, arguments))
        if request_token is not None:
            token = bytes(request_token)
            if len(token) != 16:
                raise ProtocolError("REQUEST_TOKEN must be exactly 16 octets")
            fields.append(TLVField(FieldID.REQUEST_TOKEN, token))
        return fields

    @staticmethod
    def build_model_read(transaction_id):
        """Read the reserved bootstrap Property before a Device Model is loaded."""
        return encode_message(
            MessageType.REQUEST,
            transaction_id,
            ResourceClient._request_fields(ResourceKind.PROPERTY, "org.udas.core.device_model"),
        )

    def build_property_read(self, resource_id, transaction_id):
        resource = self.model.get_resource(resource_id, "property")
        if not resource.get("readable", False):
            raise ProtocolError(f"Property {resource_id!r} is not readable")
        return encode_message(
            MessageType.REQUEST,
            transaction_id,
            self._request_fields(ResourceKind.PROPERTY, resource_id),
        )

    def build_property_write(self, resource_id, value, transaction_id, expected_state_version=None):
        resource = self.model.get_resource(resource_id, "property")
        if not resource.get("writable", False):
            raise ProtocolError(f"Property {resource_id!r} is not writable")
        arguments = encode_value(resource["value_schema"], value)
        fields = self._request_fields(ResourceKind.PROPERTY, resource_id, arguments)
        if expected_state_version is not None:
            if not resource.get("state_versioned", False):
                raise ProtocolError("expected_state_version requires a state_versioned Property")
            if not isinstance(expected_state_version, int) or isinstance(expected_state_version, bool) or not 0 <= expected_state_version <= 0xFFFFFFFF:
                raise ProtocolError("expected_state_version must fit U32")
            fields.append(TLVField(FieldID.STATE_VERSION, struct.pack("<I", expected_state_version)))
        return encode_message(
            MessageType.REQUEST,
            transaction_id,
            fields,
        )

    def build_operation_invoke(self, resource_id, arguments, transaction_id, request_token=None):
        resource = self.model.get_resource(resource_id, "operation")
        token_required = resource.get("request_token_required", False)
        if token_required and request_token is None:
            raise ProtocolError("this Operation requires a REQUEST_TOKEN")
        if not token_required and request_token is not None:
            raise ProtocolError("REQUEST_TOKEN is valid only when this Operation declares request_token_required")
        encoded_arguments = encode_value(resource["input_schema"], arguments)
        return encode_message(
            MessageType.REQUEST,
            transaction_id,
            self._request_fields(
                ResourceKind.OPERATION, resource_id, encoded_arguments, request_token
            ),
        )

    def decode_response(self, frame, resource_id, transaction_id, action):
        message = decode_message(frame)
        if message.message_type != MessageType.RESPONSE:
            raise ProtocolError("expected RESPONSE")
        if message.transaction_id != transaction_id:
            raise ProtocolError("RESPONSE Transaction ID does not match request")
        resource = self.model.get_resource(resource_id)
        if 3 in message.fields:
            returned_id = message.fields[3].value.decode("utf-8")
            if returned_id != resource_id:
                raise ProtocolError("RESPONSE RESOURCE_ID does not match request")

        status = ResultStatus(message.fields[6].value[0])
        if status == ResultStatus.RECEIVED:
            return ResourceResponse(transaction_id, status)

        if status in (ResultStatus.FAILED, ResultStatus.UNKNOWN):
            detail = message.fields.get(24)
            return ResourceResponse(
                transaction_id=transaction_id,
                status=status,
                error=RemoteError(
                    message.fields[7].value[0],
                    struct.unpack("<H", message.fields[8].value)[0],
                    detail.value.decode("utf-8") if detail else "",
                ),
            )

        if resource["kind"] == "property":
            if action not in ("read", "write"):
                raise ProtocolError("Property response action must be read or write")
            if status != ResultStatus.COMPLETED:
                raise ProtocolError("Property Read/Write must complete synchronously")
            if action == "read" and 5 not in message.fields:
                raise ProtocolError("successful Property Read requires RESULT")
            result = (
                decode_value(resource["value_schema"], message.fields[5].value)
                if 5 in message.fields else None
            )
            state_version = message.fields.get(15)
            if resource.get("state_versioned", False) and state_version is None:
                raise ProtocolError("state_versioned Property response requires STATE_VERSION")
            if not resource.get("state_versioned", False) and state_version is not None:
                raise ProtocolError("STATE_VERSION is not valid for a non-versioned Property")
            return ResourceResponse(transaction_id, status, result=result,
                                    state_version=struct.unpack("<I", state_version.value)[0] if state_version else None)

        if resource["kind"] == "operation":
            if action != "invoke":
                raise ProtocolError("Operation response action must be invoke")
            execution = resource["execution"]
            instance = message.fields.get(10)
            if 15 in message.fields:
                raise ProtocolError("STATE_VERSION is only defined for state_versioned Property resources")
            if instance is not None and execution != "asynchronous":
                raise ProtocolError("synchronous Operation must not return OPERATION_INSTANCE_ID")
            if status == ResultStatus.COMPLETED:
                if 5 not in message.fields:
                    raise ProtocolError("completed Operation requires RESULT")
                result = decode_value(resource["result_schema"], message.fields[5].value)
            elif status == ResultStatus.ACCEPTED and execution == "asynchronous":
                result = None
            else:
                raise ProtocolError("invalid status for Operation execution mode")
            return ResourceResponse(
                transaction_id, status, result=result,
                operation_instance_id=instance.value if instance else None,
                state_version=struct.unpack("<I", message.fields[15].value)[0] if 15 in message.fields else None,
            )

        raise ProtocolError("RESPONSE cannot be correlated to an Event resource")

    def decode_event(self, frame):
        message = decode_message(frame)
        if message.message_type != MessageType.EVENT:
            raise ProtocolError("expected EVENT")
        resource_id = message.fields[3].value.decode("utf-8")
        resource = self.model.get_resource(resource_id, "event")
        payload = decode_value(resource["payload_schema"], message.fields[25].value)
        event_id = message.fields.get(11)
        epoch = message.fields.get(12)
        sequence = message.fields.get(13)
        timestamp = message.fields.get(14)
        operation_instance = message.fields.get(10)
        state_version = message.fields.get(15)
        reliability = resource.get('reliability', 'best_effort')
        if reliability in ('sequenced', 'replayable') and sequence is None:
            raise ProtocolError('sequenced/replayable Event requires EVENT_SEQUENCE')
        if reliability == 'best_effort' and (epoch is not None or sequence is not None):
            raise ProtocolError('BEST_EFFORT Event must not carry EVENT_EPOCH or EVENT_SEQUENCE')
        return ResourceEvent(
            resource_id=resource_id,
            payload=payload,
            event_id=event_id.value.decode("utf-8") if event_id else None,
            epoch=struct.unpack("<I", epoch.value)[0] if epoch else None,
            sequence=struct.unpack("<I", sequence.value)[0] if sequence else None,
            timestamp_utc_ms=struct.unpack("<Q", timestamp.value)[0] if timestamp else None,
            operation_instance_id=operation_instance.value if operation_instance else None,
            state_version=struct.unpack("<I", state_version.value)[0] if state_version else None,
        )
