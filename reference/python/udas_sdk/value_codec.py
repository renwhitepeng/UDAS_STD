"""Schema-driven UDAS value encoding; no device-category-specific code."""
import base64
import json
import math
import struct
from decimal import Decimal, InvalidOperation, localcontext

from jsonschema import Draft202012Validator, ValidationError

from .codec import ProtocolError, encode_tlv


WIRE_TYPES = {
    "U8", "U16", "U32", "U64", "I8", "I16", "I32", "I64",
    "F32", "F64", "UTF8", "BYTES", "NESTED_TLV", "ARRAY", "UTF8_JSON",
}
UNSIGNED = {"U8": ("<B", 0, 2**8 - 1), "U16": ("<H", 0, 2**16 - 1),
            "U32": ("<I", 0, 2**32 - 1), "U64": ("<Q", 0, 2**64 - 1)}
SIGNED = {"I8": ("<b", -(2**7), 2**7 - 1), "I16": ("<h", -(2**15), 2**15 - 1),
          "I32": ("<i", -(2**31), 2**31 - 1), "I64": ("<q", -(2**63), 2**63 - 1)}
FLOATS = {"F32": "<f", "F64": "<d"}


def validate_wire_schema(schema, path="$", allow_utf8_json=False):
    if not isinstance(schema, dict):
        raise ProtocolError(f"{path}: Schema must be an object")
    logical_type = schema.get("type")
    wire_type = schema.get("x-udas-wire-type")
    if wire_type not in WIRE_TYPES:
        raise ProtocolError(f"{path}: missing or unsupported x-udas-wire-type")

    if logical_type == "object":
        if wire_type == "UTF8_JSON":
            if not allow_utf8_json:
                raise ProtocolError(f"{path}: UTF8_JSON is reserved for the core device-model bootstrap")
            return
        if wire_type != "NESTED_TLV":
            raise ProtocolError(f"{path}: object requires NESTED_TLV")
        properties = schema.get("properties", {})
        seen = set()
        for name, child in properties.items():
            member_id = child.get("x-udas-member-id") if isinstance(child, dict) else None
            if not isinstance(member_id, int) or isinstance(member_id, bool) or not 1 <= member_id <= 0x7FFE:
                raise ProtocolError(f"{path}.properties.{name}: x-udas-member-id must be in 1..0x7FFE")
            if member_id in seen:
                raise ProtocolError(f"{path}.properties.{name}: duplicate x-udas-member-id {member_id}")
            seen.add(member_id)
            critical = child.get("x-udas-critical", True)
            if not isinstance(critical, bool):
                raise ProtocolError(f"{path}.properties.{name}: x-udas-critical must be boolean")
            validate_wire_schema(child, f"{path}.properties.{name}", allow_utf8_json)
    elif logical_type == "array":
        if wire_type != "ARRAY":
            raise ProtocolError(f"{path}: array requires ARRAY wire type")
        maximum = schema.get("maxItems", schema.get("x-udas-max-items"))
        if not isinstance(maximum, int) or isinstance(maximum, bool) or maximum < 0:
            raise ProtocolError(f"{path}: array requires a finite maxItems")
        if not isinstance(schema.get("items"), dict):
            raise ProtocolError(f"{path}: array requires an items Schema")
        validate_wire_schema(schema["items"], f"{path}.items", allow_utf8_json)
    elif logical_type == "boolean":
        if wire_type != "U8" or schema.get("x-udas-false") != 0 or schema.get("x-udas-true") != 1:
            raise ProtocolError(f"{path}: boolean requires U8 false=0 true=1")
    elif logical_type == "string":
        expected = "BYTES" if schema.get("contentEncoding") == "base64" else "UTF8"
        if wire_type != expected:
            raise ProtocolError(f"{path}: string requires {expected}")
        maximum = schema.get("x-udas-max-bytes")
        if not isinstance(maximum, int) or isinstance(maximum, bool) or maximum < 1:
            raise ProtocolError(f"{path}: string requires positive x-udas-max-bytes")
    elif logical_type in ("integer", "number"):
        if "x-udas-scale" in schema:
            scale = schema["x-udas-scale"]
            if not isinstance(scale, int) or isinstance(scale, bool):
                raise ProtocolError(f"{path}: x-udas-scale must be an integer")
        if "x-udas-resolution" in schema:
            resolution = schema["x-udas-resolution"]
            if isinstance(resolution, bool) or not isinstance(resolution, (int, float)) or not math.isfinite(float(resolution)) or resolution <= 0:
                raise ProtocolError(f"{path}: x-udas-resolution must be a positive finite number")
        if wire_type not in set(UNSIGNED) | set(SIGNED) | set(FLOATS):
            raise ProtocolError(f"{path}: numeric Schema requires a numeric wire type")
        if logical_type == "integer" and wire_type in FLOATS:
            raise ProtocolError(f"{path}: integer Schema cannot use a floating wire type")
        if logical_type == "number" and wire_type in set(UNSIGNED) | set(SIGNED) and "x-udas-scale" not in schema:
            raise ProtocolError(f"{path}: fixed-point number requires x-udas-scale")
    else:
        raise ProtocolError(f"{path}: unsupported or missing logical type {logical_type!r}")


def _validate_json(schema, value):
    try:
        Draft202012Validator(schema).validate(value)
    except ValidationError as exc:
        raise ProtocolError(f"value does not satisfy Schema: {exc.message}") from exc


def _encode_primitive(schema, value):
    logical_type = schema["type"]
    wire_type = schema["x-udas-wire-type"]
    if logical_type == "boolean":
        if not isinstance(value, bool):
            raise ProtocolError("boolean value required")
        return bytes((schema["x-udas-true"] if value else schema["x-udas-false"],))
    if logical_type in ("integer", "number"):
        if wire_type in FLOATS:
            number = float(value)
            if not math.isfinite(number):
                raise ProtocolError("NaN and Infinity are not supported")
            try:
                packed = struct.pack(FLOATS[wire_type], number)
                represented = struct.unpack(FLOATS[wire_type], packed)[0]
            except (OverflowError, struct.error) as exc:
                raise ProtocolError("floating value is outside wire range") from exc
            resolution = schema.get("x-udas-resolution")
            if resolution is None and represented != number:
                raise ProtocolError("floating value is not exactly representable; declare x-udas-resolution")
            if resolution is not None and abs(represented - number) > float(resolution) / 2:
                raise ProtocolError("floating representation error exceeds half the declared resolution")
            return packed
        if logical_type == "integer" and "x-udas-scale" not in schema:
            if isinstance(value, bool) or not isinstance(value, int):
                raise ProtocolError("integer value required")
            raw = value
        else:
            try:
                with localcontext() as context:
                    context.prec = 50
                    decimal_value = Decimal(str(value))
                    raw_decimal = decimal_value * (Decimal(10) ** int(schema["x-udas-scale"]))
            except (InvalidOperation, ValueError, TypeError) as exc:
                raise ProtocolError("invalid fixed-point value") from exc
            if not raw_decimal.is_finite() or raw_decimal != raw_decimal.to_integral_value():
                raise ProtocolError("value cannot be represented at the declared scale")
            raw = int(raw_decimal)
        fmt, minimum, maximum = (UNSIGNED | SIGNED)[wire_type]
        if raw < minimum or raw > maximum:
            raise ProtocolError("numeric value is outside wire range")
        return struct.pack(fmt, raw)
    if logical_type == "string":
        if not isinstance(value, str):
            raise ProtocolError("string value required")
        if wire_type == "BYTES":
            try:
                raw = base64.b64decode(value, validate=True)
            except Exception as exc:
                raise ProtocolError("BYTES value must be a valid base64 string") from exc
        else:
            raw = value.encode("utf-8", errors="strict")
        if len(raw) > schema["x-udas-max-bytes"]:
            raise ProtocolError("string/bytes value exceeds x-udas-max-bytes")
        return raw
    raise ProtocolError(f"unsupported primitive type {logical_type!r}")


def _decode_primitive(schema, raw):
    logical_type = schema["type"]
    wire_type = schema["x-udas-wire-type"]
    if logical_type == "boolean":
        if len(raw) != 1 or raw[0] not in (schema["x-udas-false"], schema["x-udas-true"]):
            raise ProtocolError("invalid Boolean wire value")
        return raw[0] == schema["x-udas-true"]
    if logical_type in ("integer", "number"):
        if wire_type in FLOATS:
            if len(raw) != struct.calcsize(FLOATS[wire_type]):
                raise ProtocolError("invalid floating wire length")
            value = struct.unpack(FLOATS[wire_type], raw)[0]
            if not math.isfinite(value):
                raise ProtocolError("NaN and Infinity are not supported")
            if "multipleOf" in schema and "x-udas-resolution" in schema:
                with localcontext() as context:
                    context.prec = 50
                    decoded = Decimal(str(value))
                    step = Decimal(str(schema["multipleOf"]))
                    resolution = Decimal(str(schema["x-udas-resolution"]))
                    normalized = (decoded / step).to_integral_value() * step
                    if abs(decoded - normalized) >= resolution / 2:
                        raise ProtocolError("floating value is outside the declared multipleOf/resolution tolerance")
                    return float(normalized)
            return value
        fmt, _, _ = (UNSIGNED | SIGNED)[wire_type]
        if len(raw) != struct.calcsize(fmt):
            raise ProtocolError("invalid integer wire length")
        number = struct.unpack(fmt, raw)[0]
        if "x-udas-scale" in schema:
            return float(Decimal(number) / (Decimal(10) ** int(schema["x-udas-scale"])))
        return number
    if logical_type == "string":
        if len(raw) > schema["x-udas-max-bytes"]:
            raise ProtocolError("string/bytes value exceeds x-udas-max-bytes")
        if wire_type == "BYTES":
            return base64.b64encode(raw).decode("ascii")
        try:
            return raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise ProtocolError("invalid UTF-8 string") from exc
    raise ProtocolError(f"unsupported primitive type {logical_type!r}")


def _encode_array(schema, value):
    items_schema = schema["items"]
    maximum = schema.get("maxItems", schema.get("x-udas-max-items"))
    if len(value) > maximum:
        raise ProtocolError("array exceeds maxItems")
    if len(value) > 0xFFFF:
        raise ProtocolError("array element count exceeds U16")
    output = bytearray(struct.pack("<H", len(value)))
    for item in value:
        encoded = _encode_payload(items_schema, item, allow_utf8_json=False)
        if len(encoded) > 0xFFFF:
            raise ProtocolError("array element exceeds U16 length")
        output.extend(struct.pack("<H", len(encoded)))
        output.extend(encoded)
    return bytes(output)


def _decode_array(schema, raw):
    if len(raw) < 2:
        raise ProtocolError("truncated ARRAY count")
    count = struct.unpack_from("<H", raw, 0)[0]
    maximum = schema.get("maxItems", schema.get("x-udas-max-items"))
    if count > maximum:
        raise ProtocolError("ARRAY count exceeds maxItems")
    offset = 2
    result = []
    for _ in range(count):
        if len(raw) - offset < 2:
            raise ProtocolError("truncated ARRAY element length")
        length = struct.unpack_from("<H", raw, offset)[0]
        offset += 2
        if length > len(raw) - offset:
            raise ProtocolError("truncated ARRAY element")
        result.append(_decode_payload(schema["items"], raw[offset:offset + length], allow_utf8_json=False))
        offset += length
    if offset != len(raw):
        raise ProtocolError("trailing bytes after ARRAY")
    return result


def _encode_json_document(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _reject_duplicate_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ProtocolError(f"duplicate JSON object key {key!r}")
        result[key] = value
    return result


def _encode_payload(schema, value, allow_utf8_json=False):
    logical_type = schema["type"]
    wire_type = schema["x-udas-wire-type"]
    if logical_type == "object" and wire_type == "NESTED_TLV":
        properties = schema.get("properties", {})
        unknown = set(value) - set(properties)
        if unknown:
            raise ProtocolError(f"object contains members without Schema IDs: {sorted(unknown)}")
        output = bytearray()
        ordered = sorted(properties.items(), key=lambda item: item[1]["x-udas-member-id"])
        for name, child_schema in ordered:
            if name not in value:
                continue
            child = _encode_payload(child_schema, value[name], allow_utf8_json)
            output.extend(encode_tlv(child_schema["x-udas-member-id"], child, child_schema.get("x-udas-critical", True)))
        return bytes(output)
    if logical_type == "object" and wire_type == "UTF8_JSON":
        if not allow_utf8_json:
            raise ProtocolError("UTF8_JSON is reserved for the core bootstrap Property")
        return _encode_json_document(value)
    if logical_type == "array":
        return _encode_array(schema, value)
    return _encode_primitive(schema, value)


def _decode_object(schema, raw, allow_utf8_json=False):
    properties = schema.get("properties", {})
    by_id = {item["x-udas-member-id"]: (name, item) for name, item in properties.items()}
    result = {}
    offset = 0
    seen = set()
    while offset < len(raw):
        if len(raw) - offset < 4:
            raise ProtocolError("truncated nested TLV header")
        wire_type, length = struct.unpack_from("<HH", raw, offset)
        offset += 4
        member_id = wire_type & 0x7FFF
        critical = bool(wire_type & 0x8000)
        if member_id == 0:
            raise ProtocolError("Schema-local member ID zero is reserved")
        if member_id == 0x7FFF:
            raise ProtocolError("Schema-local member ID 0x7FFF is reserved")
        if length > len(raw) - offset:
            raise ProtocolError("nested TLV length exceeds remaining bytes")
        value = raw[offset:offset + length]
        offset += length
        if member_id in seen:
            raise ProtocolError(f"duplicate Schema-local member ID {member_id}")
        seen.add(member_id)
        known = by_id.get(member_id)
        if known is None:
            if critical:
                raise ProtocolError(f"unknown critical Schema-local member ID {member_id}")
            continue
        name, child_schema = known
        expected_critical = child_schema.get("x-udas-critical", True)
        if critical != expected_critical:
            raise ProtocolError(f"Critical bit mismatch for member {name}")
        result[name] = _decode_payload(child_schema, value, allow_utf8_json)
    return result


def _decode_payload(schema, raw, allow_utf8_json=False):
    logical_type = schema["type"]
    wire_type = schema["x-udas-wire-type"]
    if logical_type == "object" and wire_type == "NESTED_TLV":
        value = _decode_object(schema, raw, allow_utf8_json)
        _validate_json(schema, value)
        return value
    if logical_type == "object" and wire_type == "UTF8_JSON":
        if not allow_utf8_json:
            raise ProtocolError("UTF8_JSON is reserved for the core bootstrap Property")
        try:
            value = json.loads(raw.decode("utf-8", errors="strict"), object_pairs_hook=_reject_duplicate_pairs)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ProtocolError("invalid UTF8_JSON document") from exc
        _validate_json(schema, value)
        return value
    if logical_type == "array":
        value = _decode_array(schema, raw)
        _validate_json(schema, value)
        return value
    return _decode_primitive(schema, raw)


def encode_value(schema, value, *, allow_utf8_json=False):
    validate_wire_schema(schema, allow_utf8_json=allow_utf8_json)
    _validate_json(schema, value)
    payload = _encode_payload(schema, value, allow_utf8_json)
    if schema["type"] == "object" and schema["x-udas-wire-type"] == "NESTED_TLV":
        return payload
    return encode_tlv(1, payload, True)


def decode_value(schema, raw, *, allow_utf8_json=False):
    validate_wire_schema(schema, allow_utf8_json=allow_utf8_json)
    raw = bytes(raw)
    if schema["type"] == "object" and schema["x-udas-wire-type"] == "NESTED_TLV":
        value = _decode_object(schema, raw, allow_utf8_json)
        _validate_json(schema, value)
        return value
    offset = 0
    if len(raw) < 4:
        raise ProtocolError("root scalar/array wrapper is missing")
    wire_type, length = struct.unpack_from("<HH", raw, offset)
    offset += 4
    if (wire_type & 0x7FFF) != 1 or not (wire_type & 0x8000) or length != len(raw) - 4:
        raise ProtocolError("invalid root value wrapper")
    value = _decode_payload(schema, raw[offset:], allow_utf8_json)
    _validate_json(schema, value)
    return value
