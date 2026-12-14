# UDAS Studio Windows BLE GATT I/O

## Scope

This increment extends the Windows BLE workspace beyond discovery and GATT service browsing. It adds characteristic Read, Write Request, Notify/Indicate subscription, and a bounded live HEX observation list.

## Native commands

- `ble_gatt_read(device_id, characteristic_uuid)`: requires the characteristic Read property; 10-second timeout.
- `ble_gatt_write(device_id, characteristic_uuid, value)`: requires the Write property and always uses ATT Write Request (`WithResponse`). The negotiated ATT MTU is queried and the payload is rejected when it exceeds `MTU - 3`. Raw GATT writes are not fragmented automatically.
- `ble_gatt_subscribe(device_id, characteristic_uuid)`: requires Notify or Indicate. The ATT subscription call is bounded by a 10-second timeout. A single notification stream task is maintained per connected peripheral and emits `udas://ble-notification` events.
- `ble_gatt_unsubscribe(device_id, characteristic_uuid)`: the ATT unsubscription call is bounded by a 10-second timeout; it stops the stream task when the device has no remaining subscriptions.
- `ble_disconnect`: aborts the notification stream task and clears subscription bookkeeping before disconnecting.

All operations require an existing connection created by the Studio BLE discovery/connect flow. Characteristic UUIDs are resolved against the connected peripheral's discovered GATT characteristics.

## Studio UI

The Devices page renders controls according to the discovered characteristic property flags:
- Read button for Read characteristics.
- HEX input and Write Request button for Write characteristics.
- Subscribe / unsubscribe for Notify or Indicate characteristics.
- A bounded last-200 packet list with timestamp, RX/TX direction, characteristic UUID, and HEX bytes.

Read responses, completed Write Requests, and notification events are shown as raw GATT data. The UI does not claim that a GATT Write Request means a UDAS request was accepted or executed.

## Safety and protocol boundaries

- Write payloads larger than the negotiated ATT MTU payload limit are rejected. The Studio does not silently split arbitrary GATT data.
- No automatic retry is performed for GATT writes.
- A Write Request completion is an ATT-level result only.
- Notifications are transport observations. They are not automatically treated as complete UDAS messages, correlated transactions, or business events.
- The live HEX monitor is bounded to 200 entries in memory.
- This implementation currently targets Windows through btleplug. Other desktop platforms return an explicit unsupported-platform error.
- Real hardware interoperability has not yet been certified. CI compilation and unit tests do not replace testing against representative BLE peripherals.

## Remaining work

1. Validate the Windows btleplug implementation in CI and fix any platform API mismatches.
2. Exercise Read / Write Request / Notify / Indicate against physical devices.
3. Add a UDAS BLE session layer: Protocol Info handshake, negotiated protocol capabilities, UDAS frame encode/decode, BLE fragmentation/reassembly, and Transaction ID correlation.
4. Add reconnect lifecycle, permission/error UX, multi-adapter selection, and persisted capture export.
5. Extend equivalent GATT I/O support to Android and iOS adapters.
