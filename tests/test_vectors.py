import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
vectors = json.loads((ROOT / 'tests/vectors/basic-message.json').read_text(encoding='utf-8'))['vectors']
registry = json.loads((ROOT / 'schemas/field-registry.json').read_text(encoding='utf-8'))
known_fields = {item['field_id'] for item in registry['fields']}

def validate(raw):
    if len(raw) < 12:
        raise ValueError('truncated header')
    major, msg_type, flags, header_len = raw[0], raw[1], raw[2], raw[3]
    payload_len = int.from_bytes(raw[4:6], 'little')
    txid = int.from_bytes(raw[6:10], 'little')
    if major == 0 or header_len < 12 or header_len > len(raw):
        raise ValueError('invalid header')
    if msg_type not in (1, 2, 3, 4):
        raise ValueError('unknown message type')
    if raw[10:12] != b'\x00\x00':
        raise ValueError('reserved bits')
    if payload_len != len(raw) - header_len:
        raise ValueError('payload length mismatch')
    if msg_type in (1, 2) and txid == 0:
        raise ValueError('transaction id required')
    if msg_type == 3 and txid != 0:
        raise ValueError('event transaction id must be zero')
    pos = header_len
    end = len(raw)
    while pos < end:
        if end - pos < 4:
            raise ValueError('truncated TLV header')
        wire_type = int.from_bytes(raw[pos:pos+2], 'little')
        length = int.from_bytes(raw[pos+2:pos+4], 'little')
        field_id = wire_type & 0x7fff
        critical = bool(wire_type & 0x8000)
        if field_id == 0:
            raise ValueError('field id zero is reserved')
        pos += 4
        if length > end - pos:
            raise ValueError('truncated TLV value')
        if critical and field_id not in known_fields:
            raise ValueError('unknown critical field')
        pos += length
    return {'major': major, 'message_type': msg_type, 'flags': flags, 'header_length': header_len, 'payload_length': payload_len, 'transaction_id': txid}

failures = []
for vector in vectors:
    raw = bytes.fromhex(vector['wire_hex'])
    try:
        parsed = validate(raw)
        actual = True
    except ValueError:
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
print('passed', len(vectors), 'UDAS wire vectors')
