# 33 UDAS BLE Fragmentation Reference (Python)

**Status:** executable reference primitive; wire profile remains a proposal until cross-platform and hardware interoperability gates pass.

## Scope

The Python SDK now includes a bounded application-fragment sender and receiver matching the 7-octet format in [19-ble-fragmentation.md](19-ble-fragmentation.md):

- `fragment_message()` computes payload capacity from the negotiated ATT MTU (`ATT_MTU - 3 - 7`); it does not hard-code the default-MTU payload size.
- `FragmentReassembler` maintains one active transfer per instance/direction, bounds allocation by `max_logical_message`, and applies a configurable timeout.
- Transfer IDs are non-zero, strictly increasing within a connection, never reused after completion/abort/timeout, and must restart only after `reset()` on a new connection.
- Out-of-order fragments and byte-identical duplicate/overlapping data are accepted; conflicting overlaps, inconsistent total lengths, invalid START/END flags, reserved bits, out-of-range offsets and old IDs are rejected.
- A logical message is returned only when every byte in `[0, Total Length)` has been received. The caller must then pass it to the normal UDAS frame decoder.

## Usage

```python
from udas_sdk import FragmentReassembler, fragment_message

logical_message = bytes.fromhex("0101000c0000000001000000")
packets = fragment_message(logical_message, att_mtu=23, transfer_id=1)

receiver = FragmentReassembler(max_logical_message=4096, timeout=5.0)
complete = None
for packet in packets:
    complete = receiver.feed(packet) or complete

assert complete == logical_message
# On disconnect, discard all per-connection transfer state:
receiver.reset()
```

Create separate reassembler instances for each connection and receive direction. Do not share an instance across devices. The adapter must call `reset()` on disconnect/reconnect and must serialize outbound fragments for a direction; the base profile does not permit interleaving transfer IDs.

## Validation

`reference/python/tests/test_ble_fragmentation.py` covers default and larger ATT MTUs, round trips, out-of-order delivery, identical duplicates, conflicting overlaps, malformed flags/ranges, Transfer ID monotonicity, timeout, disconnect reset and invalid sender inputs.

These tests validate the Python algorithm only. They do not establish BLE stack behavior, Android/iOS/Windows adapter conformance, throughput, notification reliability, MCU memory suitability or hardware interoperability. The BLE Profile and fragmentation chapters remain proposals pending the multi-platform and hardware gates in those specifications.

## Next adapter layer

A native GATT adapter must compose this primitive with service/characteristic discovery, Protocol Info validation, Data CCCD subscription, negotiated MTU, Control Point writes, Data notifications, connection-scoped reset, and platform error mapping. The adapter must not report GATT write acceptance as UDAS request completion. It must not blindly retry a logical request after timeout, particularly for non-idempotent Operations.
