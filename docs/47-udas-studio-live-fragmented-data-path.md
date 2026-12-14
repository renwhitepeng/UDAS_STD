# 47 UDAS Studio Live Fragmented Data Path

## Status

Implemented in the Studio frontend/native-host integration. CI and physical-device interoperability must be checked independently. The BLE Profile and fragmentation format referenced here remain proposals until formally frozen.

## TX: logical message to BLE Data Channel

1. Operator enters a complete UDAS logical message (fixed 12-byte header plus TLVs) as HEX.
2. Studio validates the HEX and runs the same structural UDAS decoder used by Inspector. Malformed frames are rejected locally.
3. Studio checks the message length against the connected device's Protocol Info `max_logical_message`.
4. Studio reads the negotiated ATT MTU from the native BLE host. For the 7-byte fragmentation header, the maximum fragment data is `ATT_MTU - 10`.
5. Studio assigns a per-session, per-direction Transfer ID, starting at 1, and fragments the message.
6. Fragments are written sequentially to the mapped Control Point using GATT Write Request. Each individual fragment must fit `ATT_MTU - 3`.
7. A successful ATT Write Response confirms only that attribute write. It does not prove that the peer reassembled, decoded, accepted or executed the UDAS request.
8. Transfer IDs are consumed when an attempt begins. Failed/partial sends are not automatically retried. The next attempt uses the next ID. After 0xFFFF is consumed, reconnect before starting another transfer.

The Studio creates the REQUEST_PENDING interaction record before the first fragment is written, preventing a fast device RESPONSE from racing ahead of local correlation. The operation remains pending until a matching UDAS RESPONSE is observed. If a partial send fails, the log explicitly records an unknown device-side outcome; no automatic replay occurs.

## RX: GATT notification to logical message

1. The native host emits each notification with device ID, characteristic UUID, bytes and receive timestamp.
2. Studio accepts protocol processing only for the currently selected connected device and the manually mapped Data characteristic.
3. The per-session reassembler uses the maximum logical message size declared by Protocol Info as its memory capacity.
4. It validates the incoming GATT value against negotiated ATT_MTU - 3, then validates flags, transfer ID, total length, offset, bounds, duplicate bytes, overlap conflicts and transfer sequence. Out-of-order fragments are supported.
5. A newer Transfer ID can supersede an incomplete older transfer; stale IDs are rejected. Identical duplicate bytes do not increment coverage.
6. Incomplete reassembly expires after 5 seconds and releases its buffers. Disconnect resets the sequence and reassembly state.
7. Only a fully covered logical message with START and END observed is passed to the UDAS frame/TLV decoder.
8. A valid decoded frame is loaded into Inspector HEX input, recorded in Interactions with Transaction ID correlation, and logged in Diagnostics. Invalid frames are logged and never treated as valid business messages.

## Current boundaries

- The operator still maps Control Point, Data and Protocol Info manually because official UDAS BLE UUIDs are not frozen.
- The Control Point and Data role assignment is not cryptographic or semantic proof of device identity.
- The UI currently accepts a complete HEX logical message; it does not yet provide a typed Property/Operation request builder.
- The current TX implementation sends fragments sequentially using Write Request. There is no application-level fragment ACK/retry window.
- RX supports one active reassembly per selected Studio session. Multi-device concurrent session UI is not yet implemented.
- Notifications from other connected devices are not fed into the selected session decoder.
- Real-device interoperability, throughput, loss recovery and MCU memory behavior require hardware testing.
- BLE link security and application authorization are separate from framing and are not implied by successful GATT operations.
