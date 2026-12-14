"""UDAS v1 message and Protocol Info codec (platform independent)."""
from dataclasses import dataclass
from enum import IntEnum
import struct


class ProtocolError(ValueError):
    pass


class MessageType(IntEnum):
    REQUEST = 0x01
    RESPONSE = 0x02
    EVENT = 0x03
    CONTROL = 0x04


class ResourceKind(IntEnum):
    PROPERTY = 0x01
    OPERATION = 0x02
    EVENT = 0x03


class ResultStatus(IntEnum):
    RECEIVED = 0x01
    ACCEPTED = 0x02
    COMPLETED = 0x03
    FAILED = 0x04
    UNKNOWN = 0x05


class FieldID(IntEnum):
    CONTROL_OPCODE = 0x0001
    RESOURCE_KIND = 0x0002
    RESOURCE_ID = 0x0003
    ARGUMENTS = 0x0004
    RESULT = 0x0005
    RESULT_STATUS = 0x0006
    ERROR_DOMAIN = 0x0007
    ERROR_CODE = 0x0008
    REQUEST_TOKEN = 0x0009
    OPERATION_INSTANCE_ID = 0x000A
    EVENT_ID = 0x000B
    EVENT_EPOCH = 0x000C
    EVENT_SEQUENCE = 0x000D
    TIMESTAMP_UTC_MS = 0x000E
    STATE_VERSION = 0x000F
    PROTOCOL_MINOR = 0x0010
    PROFILE_VERSION = 0x0011
    MAX_LOGICAL_MESSAGE = 0x0012
    MAX_INFLIGHT_REQUESTS = 0x0013
    FEATURE_BITMAP = 0x0014
    MODEL_VERSION = 0x0015
    CAPABILITY_REVISION = 0x0016
    EVENT_ACK_SEQUENCE = 0x0017
    DETAIL = 0x0018
    EVENT_PAYLOAD = 0x0019


FIELD_ALLOWED = {
    1: {"CONTROL"},
    2: {"REQUEST"},
    3: {"REQUEST", "RESPONSE", "EVENT"},
    4: {"REQUEST"},
    5: {"RESPONSE"},
    6: {"RESPONSE"},
    7: {"RESPONSE"},
    8: {"RESPONSE"},
    9: {"REQUEST"},
    10: {"RESPONSE", "EVENT"},
    11: {"EVENT"},
    12: {"EVENT"},
    13: {"EVENT"},
    14: {"RESPONSE", "EVENT"},
    15: {"REQUEST", "RESPONSE", "EVENT"},
    16: {"CONTROL"},
    17: {"CONTROL"},
    18: {"CONTROL"},
    19: {"CONTROL"},
    20: {"CONTROL"},
    21: {"CONTROL"},
    22: {"CONTROL"},
    23: {"CONTROL"},
    24: {"RESPONSE"},
    25: {"EVENT"},
}

FIXED_FIELD_LENGTHS = {
    1: 2, 2: 1, 6: 1, 7: 1, 8: 2, 9: 16, 10: 16,
    12: 4, 13: 4, 14: 8, 15: 4, 16: 1, 17: 2,
    18: 2, 19: 1, 20: 4, 22: 4, 23: 4,
}
UTF8_FIELD_IDS = {3, 11, 21, 24}
NESTED_FIELD_IDS = {4, 5, 25}


@dataclass(frozen=True)
class TLVField:
    field_id: int
    value: bytes
    critical: bool = True


@dataclass(frozen=True)
class Message:
    message_type: MessageType
    transaction_id: int
    fields: dict


@dataclass(frozen=True)
class ProtocolInfo:
    format_version: int
    record_length: int
    protocol_major: int
    protocol_minor: int
    profile_major: int
    profile_minor: int
    max_logical_message: int
    extensions: bytes = b""

    @property
    def base_compatible(self):
        return (
            self.protocol_major == 1
            and self.profile_major == 1
            and self.max_logical_message >= 4096
        )


def encode_tlv(field_id, value, critical=True):
    if not isinstance(field_id, int) or isinstance(field_id, bool) or not 1 <= field_id <= 0x7FFF:
        raise ProtocolError("Field ID must be in 1..0x7FFF")
    value = bytes(value)
    if len(value) > 0xFFFF:
        raise ProtocolError("TLV value exceeds U16 length")
    wire_type = field_id | (0x8000 if critical else 0)
    return struct.pack("<HH", wire_type, len(value)) + value


def decode_tlv_sequence(raw, *, message_name=None, top_level=False):
    raw = bytes(raw)
    fields = {}
    offset = 0
    while offset < len(raw):
        if len(raw) - offset < 4:
            raise ProtocolError("truncated TLV header")
        wire_type, length = struct.unpack_from("<HH", raw, offset)
        offset += 4
        field_id = wire_type & 0x7FFF
        critical = bool(wire_type & 0x8000)
        if field_id == 0:
            raise ProtocolError("Field ID zero is reserved")
        if length > len(raw) - offset:
            raise ProtocolError("TLV value exceeds remaining payload")
        value = raw[offset:offset + length]
        offset += length
        if field_id in fields:
            raise ProtocolError(f"duplicate Field ID {field_id}")
        if top_level:
            if field_id == 0x7FFF:
                raise ProtocolError("Field ID 0x7FFF is reserved")
            allowed = FIELD_ALLOWED.get(field_id)
            if allowed is None:
                if critical:
                    raise ProtocolError(f"unknown critical Field ID {field_id}")
                continue
            if message_name not in allowed:
                raise ProtocolError(f"Field ID {field_id} is not valid in {message_name}")
            expected = FIXED_FIELD_LENGTHS.get(field_id)
            if expected is not None and length != expected:
                raise ProtocolError(f"Field ID {field_id} must be {expected} octets")
            if field_id in UTF8_FIELD_IDS:
                try:
                    value.decode("utf-8", errors="strict")
                except UnicodeDecodeError as exc:
                    raise ProtocolError(f"Field ID {field_id} is not valid UTF-8") from exc
        fields[field_id] = TLVField(field_id, value, critical)
    return fields


def _validate_message_fields(message_type, fields, transaction_id):
    name = message_type.name
    if 3 in fields and (not fields[3].value or len(fields[3].value) > 128):
        raise ProtocolError("RESOURCE_ID must contain 1..128 UTF-8 octets")
    if message_type in (MessageType.REQUEST, MessageType.RESPONSE):
        if transaction_id == 0:
            raise ProtocolError("REQUEST/RESPONSE Transaction ID must be non-zero")
    elif message_type == MessageType.EVENT and transaction_id != 0:
        raise ProtocolError("EVENT Transaction ID must be zero")
    # CONTROL correlation is defined by the specific opcode/profile, not globally.

    if message_type == MessageType.REQUEST:
        if 2 not in fields or 3 not in fields:
            raise ProtocolError("REQUEST requires RESOURCE_KIND and RESOURCE_ID")
        kind = fields[2].value[0]
        if kind not in (ResourceKind.PROPERTY, ResourceKind.OPERATION):
            raise ProtocolError("REQUEST RESOURCE_KIND must be PROPERTY or OPERATION")
        if not fields[3].value:
            raise ProtocolError("RESOURCE_ID must not be empty")
        if kind == ResourceKind.OPERATION and 4 not in fields:
            raise ProtocolError("Operation Invoke requires ARGUMENTS")
        if 4 in fields:
            decode_tlv_sequence(fields[4].value)
    elif message_type == MessageType.RESPONSE:
        if 6 not in fields or fields[6].value[0] not in (1, 2, 3, 4, 5):
            raise ProtocolError("RESPONSE requires a valid RESULT_STATUS")
        status = fields[6].value[0]
        if status in (ResultStatus.FAILED, ResultStatus.UNKNOWN):
            if 7 not in fields or 8 not in fields:
                raise ProtocolError("FAILED/UNKNOWN requires ERROR_DOMAIN and ERROR_CODE")
        elif 7 in fields or 8 in fields:
            raise ProtocolError("successful RESPONSE must not carry error fields")
        if 5 in fields:
            decode_tlv_sequence(fields[5].value)
    elif message_type == MessageType.EVENT:
        if 3 not in fields or 25 not in fields or not fields[3].value:
            raise ProtocolError("EVENT requires RESOURCE_ID and EVENT_PAYLOAD")
        decode_tlv_sequence(fields[25].value)
    else:
        if 1 not in fields or len(fields[1].value) != 2:
            raise ProtocolError("CONTROL requires one U16 CONTROL_OPCODE")
        opcode = struct.unpack("<H", fields[1].value)[0]
        if opcode in (0x0001, 0x0002, 0x0003) and transaction_id != 0:
            raise ProtocolError("base Session handshake CONTROL opcodes require Transaction ID zero")


def encode_message(message_type, transaction_id, fields):
    message_type = MessageType(message_type)
    if not 0 <= transaction_id <= 0xFFFFFFFF:
        raise ProtocolError("Transaction ID must fit U32")
    if isinstance(fields, dict):
        items = [TLVField(k, bytes(v)) if not isinstance(v, TLVField) else v for k, v in fields.items()]
    else:
        items = list(fields)
    payload = b"".join(encode_tlv(item.field_id, item.value, item.critical) for item in items)
    if len(payload) > 0xFFFF:
        raise ProtocolError("message payload exceeds U16 length")
    encoded_fields = decode_tlv_sequence(payload, message_name=message_type.name, top_level=True)
    _validate_message_fields(message_type, encoded_fields, transaction_id)
    header = struct.pack("<BBBBHIH", 1, int(message_type), 0, 12, len(payload), transaction_id, 0)
    return header + payload


def decode_message(raw):
    raw = bytes(raw)
    if len(raw) < 12:
        raise ProtocolError("truncated UDAS header")
    major, msg_type, flags, header_len, payload_len, txid, reserved = struct.unpack_from("<BBBBHIH", raw, 0)
    if major != 1:
        raise ProtocolError("unsupported UDAS Protocol Major")
    if header_len != 12 or flags != 0 or reserved != 0:
        raise ProtocolError("invalid UDAS base header")
    if len(raw) != header_len + payload_len:
        raise ProtocolError("payload length mismatch")
    try:
        message_type = MessageType(msg_type)
    except ValueError as exc:
        raise ProtocolError("unknown Message Type") from exc
    fields = decode_tlv_sequence(raw[12:], message_name=message_type.name, top_level=True)
    _validate_message_fields(message_type, fields, txid)
    return Message(message_type, txid, fields)


def parse_protocol_info(raw):
    raw = bytes(raw)
    if len(raw) < 8:
        raise ProtocolError("truncated Protocol Info")
    format_version, record_length, protocol_major, protocol_minor, profile_major, profile_minor = raw[:6]
    if format_version != 1:
        raise ProtocolError("unsupported Protocol Info format")
    if record_length < 8 or record_length != len(raw):
        raise ProtocolError("Protocol Info record length mismatch")
    max_logical_message = struct.unpack_from("<H", raw, 6)[0]
    if protocol_major == 0 or profile_major == 0 or max_logical_message == 0:
        raise ProtocolError("invalid Protocol Info value")
    return ProtocolInfo(
        format_version, record_length, protocol_major, protocol_minor,
        profile_major, profile_minor, max_logical_message, raw[8:]
    )
