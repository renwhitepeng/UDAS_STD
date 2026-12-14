import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
vectors = json.loads((ROOT / 'tests/vectors/basic-message.json').read_text(encoding='utf-8'))['vectors']
registry = json.loads((ROOT / 'schemas/field-registry.json').read_text(encoding='utf-8'))
known_fields = {item['field_id']: item for item in registry['fields']}
known_opcodes = {item['value'] for item in registry['control_opcodes']}
MESSAGE_NAMES = {1: 'REQUEST', 2: 'RESPONSE', 3: 'EVENT', 4: 'CONTROL'}


def parse_tlv_sequence(raw, top_level=False, message_type=None):
    fields = {}
    pos = 0
    while pos < len(raw):
        if len(raw) - pos < 4:
            raise ValueError('truncated TLV header')
        wire_type = int.from_bytes(raw[pos:pos + 2], 'little')
        length = int.from_bytes(raw[pos + 2:pos + 4], 'little')
        field_id = wire_type & 0x7fff
        critical = bool(wire_type & 0x8000)
        if field_id == 0:
            raise ValueError('field id zero is reserved')
        if field_id == 0x7FFF:
            raise ValueError('field id 0x7FFF is reserved in all TLV scopes')
        pos += 4
        if length > len(raw) - pos:
            raise ValueError('truncated TLV value')
        value = raw[pos:pos + length]
        pos += length
        if field_id in fields:
            raise ValueError('duplicate TLV field')
        if top_level:
            definition = known_fields.get(field_id)
            if definition is None:
                if critical:
                    raise ValueError('unknown critical field')
                continue
            if message_type not in definition['allowed_messages']:
                raise ValueError('field used with disallowed message type')
        fields[field_id] = value
    return fields


def parse_message(raw):
    if len(raw) < 12:
        raise ValueError('truncated header')
    major, msg_type, flags, header_len = raw[0], raw[1], raw[2], raw[3]
    payload_len = int.from_bytes(raw[4:6], 'little')
    txid = int.from_bytes(raw[6:10], 'little')
    if major != 1:
        raise ValueError('unsupported protocol major')
    if header_len != 12 or flags != 0 or raw[10:12] != b'\x00\x00':
        raise ValueError('invalid base header')
    if msg_type not in (1, 2, 3, 4):
        raise ValueError('unknown message type')
    if payload_len != len(raw) - 12:
        raise ValueError('payload length mismatch')
    if msg_type in (1, 2) and txid == 0:
        raise ValueError('transaction id required')
    if msg_type == 3 and txid != 0:
        raise ValueError('event transaction id must be zero')
    # CONTROL correlation is opcode/profile-specific; the base parser must not infer it.

    fields = parse_tlv_sequence(raw[12:], top_level=True, message_type=MESSAGE_NAMES[msg_type])

    fixed_lengths = {
        1: 2, 2: 1, 6: 1, 7: 1, 8: 2, 9: 16, 10: 16,
        12: 4, 13: 4, 14: 8, 15: 4, 16: 1, 17: 2,
        18: 2, 19: 1, 20: 4, 22: 4, 23: 4,
    }
    for field_id, expected_len in fixed_lengths.items():
        if field_id in fields and len(fields[field_id]) != expected_len:
            raise ValueError('invalid standard field length')
    for field_id in (3, 11, 21, 24):
        if field_id in fields:
            fields[field_id].decode('utf-8', errors='strict')

    if msg_type == 1:
        if 2 not in fields or 3 not in fields or len(fields[3]) == 0:
            raise ValueError('request requires RESOURCE_KIND and RESOURCE_ID')
        kind = fields[2][0]
        if kind not in (1, 2):
            raise ValueError('unsupported REQUEST resource kind')
        if kind == 2 and 4 not in fields:
            raise ValueError('Operation Invoke requires ARGUMENTS')
        if 4 in fields:
            parse_tlv_sequence(fields[4])
    elif msg_type == 2:
        if 6 not in fields or fields[6][0] not in (1, 2, 3, 4, 5):
            raise ValueError('response requires valid RESULT_STATUS')
        if fields[6][0] in (4, 5) and (7 not in fields or 8 not in fields):
            raise ValueError('FAILED/UNKNOWN response requires ERROR_DOMAIN and ERROR_CODE')
        if 5 in fields:
            parse_tlv_sequence(fields[5])
    elif msg_type == 3:
        if 3 not in fields or len(fields[3]) == 0 or 25 not in fields:
            raise ValueError('event requires RESOURCE_ID and EVENT_PAYLOAD')
        parse_tlv_sequence(fields[25])
    else:
        if 1 not in fields or len(fields[1]) != 2:
            raise ValueError('CONTROL requires one U16 CONTROL_OPCODE')
        opcode = int.from_bytes(fields[1], 'little')
        if opcode not in known_opcodes:
            raise ValueError('unknown CONTROL_OPCODE')
        if opcode in (0x0001, 0x0002, 0x0003) and txid != 0:
            raise ValueError('base Session handshake CONTROL requires Transaction ID zero')

    return {
        'major': major, 'message_type': msg_type, 'flags': flags,
        'header_length': header_len, 'payload_length': payload_len,
        'transaction_id': txid,
    }


failures = []
for vector in vectors:
    raw = bytes.fromhex(vector['wire_hex'])
    try:
        parsed = parse_message(raw)
        actual = True
    except (ValueError, UnicodeDecodeError):
        parsed = None
        actual = False
    if actual != vector['valid']:
        failures.append(vector['name'])
    if actual and 'expected' in vector:
        expected = vector['expected']
        for key, value in [('protocol_major', parsed['major']), ('message_type', parsed['message_type']), ('flags', parsed['flags']), ('header_length', parsed['header_length']), ('payload_length', parsed['payload_length']), ('transaction_id', parsed['transaction_id'])]:
            if key in expected and expected[key] != value:
                failures.append(vector['name'] + ':' + key)
if failures:
    print('FAILED:', ', '.join(failures))
    sys.exit(1)


protocol_info_vectors = json.loads((ROOT / 'tests/vectors/protocol-info.json').read_text(encoding='utf-8'))['vectors']


def parse_protocol_info(raw):
    if len(raw) < 8:
        raise ValueError('truncated Protocol Info')
    format_version, record_length = raw[0], raw[1]
    if format_version != 1:
        raise ValueError('unsupported Protocol Info format')
    if record_length < 8 or record_length != len(raw):
        raise ValueError('Protocol Info length mismatch')
    protocol_major, protocol_minor, profile_major, profile_minor = raw[2:6]
    max_logical_message = int.from_bytes(raw[6:8], 'little')
    if protocol_major == 0 or profile_major == 0 or max_logical_message == 0:
        raise ValueError('invalid Protocol Info value')
    compatible = protocol_major == 1 and profile_major == 1 and max_logical_message >= 4096
    return compatible


protocol_info_failures = []
for vector in protocol_info_vectors:
    try:
        compatible = parse_protocol_info(bytes.fromhex(vector['wire_hex']))
        actual = True
    except ValueError:
        compatible = None
        actual = False
    if actual != vector['valid']:
        protocol_info_failures.append(vector['name'])
    if actual and 'base_compatible' in vector and compatible != vector['base_compatible']:
        protocol_info_failures.append(vector['name'] + ':compatibility')
if protocol_info_failures:
    print('PROTOCOL INFO FAILED:', ', '.join(protocol_info_failures))
    sys.exit(1)

fragment_vectors = json.loads((ROOT / 'tests/vectors/fragmentation.json').read_text(encoding='utf-8'))['vectors']


def reassemble(parts, mtu):
    transfer_id = None
    last_transfer_id = None
    total = None
    data = {}
    saw_start = False
    saw_end = False
    for part_hex in parts:
        raw = bytes.fromhex(part_hex)
        if len(raw) < 8 or len(raw) > mtu - 3:
            raise ValueError('invalid fragment length')
        flags = raw[0]
        current_id = int.from_bytes(raw[1:3], 'little')
        current_total = int.from_bytes(raw[3:5], 'little')
        offset = int.from_bytes(raw[5:7], 'little')
        chunk = raw[7:]
        end = offset + len(chunk)
        if flags & 0xfc or current_id == 0 or current_total == 0 or not chunk:
            raise ValueError('invalid fragment header')
        if end > current_total:
            raise ValueError('fragment out of bounds')
        if bool(flags & 1) != (offset == 0):
            raise ValueError('invalid START flag')
        if bool(flags & 2) != (end == current_total):
            raise ValueError('invalid END flag')
        if transfer_id is None or current_id != transfer_id:
            if last_transfer_id is not None and current_id <= last_transfer_id:
                raise ValueError('stale or decreasing transfer id')
            transfer_id = current_id
            last_transfer_id = current_id
            total = current_total
            data = {}
            saw_start = False
            saw_end = False
        elif current_total != total:
            raise ValueError('total length mismatch')
        saw_start |= bool(flags & 1)
        saw_end |= bool(flags & 2)
        for index, byte in enumerate(chunk, offset):
            if index in data and data[index] != byte:
                raise ValueError('conflicting overlap')
            data[index] = byte
    if not saw_start or not saw_end or len(data) != total:
        raise ValueError('incomplete transfer')
    return bytes(data[i] for i in range(total))

fragment_failures = []
for vector in fragment_vectors:
    try:
        logical = reassemble(vector['fragments'], vector['att_mtu'])
        actual = True
    except ValueError:
        logical = None
        actual = False
    if actual != vector['valid']:
        fragment_failures.append(vector['name'])
    if actual and logical.hex() != vector['logical_hex']:
        fragment_failures.append(vector['name'] + ':payload')
    if actual:
        try:
            parse_message(logical)
        except (ValueError, UnicodeDecodeError):
            fragment_failures.append(vector['name'] + ':logical-message')
if fragment_failures:
    print('FRAGMENT FAILED:', ', '.join(fragment_failures))
    sys.exit(1)
print('passed', len(vectors), 'UDAS message vectors,', len(protocol_info_vectors), 'Protocol Info vectors and', len(fragment_vectors), 'fragment vectors')
