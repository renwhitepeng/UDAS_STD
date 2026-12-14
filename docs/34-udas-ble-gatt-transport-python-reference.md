# 34 UDAS BLE GATT Transport Adapter (Python Reference)

**Status: backend-driven reference implementation. Not a native OS BLE adapter.**

## 1. Purpose

The Python SDK now includes `BleGattTransportAdapter`, which composes the platform-neutral Runtime contract with a native GATT backend and the UDAS BLE fragmentation primitive.

It implements the GATT-side orchestration sequence:

1. Connect to a selected peripheral.
2. Discover the configured UDAS service and its characteristics.
3. Require Control Point Write, Data Notify and Protocol Info Read.
4. Read and parse Protocol Info v1 before exchanging UDAS frames.
5. Reject incompatible Protocol/Profile major versions.
6. Obtain the actual negotiated ATT MTU from the backend.
7. Subscribe to Data notifications before Runtime bootstrap begins.
8. Fragment logical outbound messages into Control Point Write Requests.
9. Reassemble inbound Data notifications and deliver only complete logical messages.
10. Clear connection-scoped reassembly state on disconnect.

## 2. UUID assignment is deliberately configurable

The BLE Profile document currently states that final 128-bit UUID values have not yet been approved by the project registry. The adapter therefore requires a `BleGattProfile` object containing the service, Control Point, Data and Protocol Info UUIDs. It does not invent or hard-code official UDAS UUIDs.

A production host must use the UUID values published by the frozen registry. Until then, test UUIDs are suitable only for mocks and controlled prototypes.

## 3. Native backend contract

A platform backend supplies these synchronous methods:

- `connect(device_id)`
- `discover_characteristics(service_uuid)` returning a mapping of characteristic UUID to property names
- `read_characteristic(uuid)`
- `start_notify(uuid, callback)`
- `write_characteristic(uuid, data, response=True)`
- `get_mtu()` returning the actual negotiated ATT_MTU
- `stop_notify(uuid)`
- `disconnect()`

The backend is responsible for OS permissions, scanning, native connection callbacks, platform-specific service discovery, actual MTU reporting, and translating native exceptions. Async-native APIs must be bridged through a serialized worker/event-loop boundary; the synchronous SDK contract must not block an OS callback thread.

## 4. Safety and delivery semantics

- The adapter fails closed if a required characteristic/property is missing, Protocol Info is malformed/incompatible, MTU is unavailable/invalid, or notification reassembly fails.
- It uses GATT Write Request for every Control Point fragment. ATT Write Response confirms an individual fragment write only; it does not confirm UDAS request processing or Operation completion.
- Notifications are not assumed reliable at the application level. The adapter delivers only complete reassembled logical messages; it does not invent ACKs or retry missing fragments.
- A failed fragment write terminates the connection and reports a transport failure. It does not automatically resend the logical message, avoiding unsafe duplicate execution.
- Transfer IDs increase per connection and direction. The final nonzero U16 value may be used; reconnect before wrap/reuse.
- The device-advertised maximum logical message length is capped by the host's configured buffer limit.
- Reassembly state is scoped to this adapter connection and cleared on disconnect.
- Raw frame logging remains opt-in through the supplied DiagnosticTrace.

## 5. Example

```python
from udas_sdk import BleGattProfile, BleGattTransportAdapter, DeviceRuntime

profile = BleGattProfile(
    service_uuid="PROJECT-APPROVED-UDAS-SERVICE-UUID",
    control_point_uuid="PROJECT-APPROVED-CONTROL-POINT-UUID",
    data_uuid="PROJECT-APPROVED-DATA-UUID",
    protocol_info_uuid="PROJECT-APPROVED-PROTOCOL-INFO-UUID",
)
transport = BleGattTransportAdapter(native_backend, profile)
runtime = DeviceRuntime(transport, model_schema="schemas/device-model.schema.json")
model = runtime.connect("platform-peripheral-id")
```

The UUID strings above are placeholders, not assigned UDAS UUID values.

## 6. Automated tests

`reference/python/tests/test_ble_gatt_transport.py` uses a fake backend to verify discovery/property checks, Protocol Info compatibility, MTU-aware fragmentation, notification reassembly, write failure behavior, fail-closed disconnect and reassembly cleanup.

These tests prove orchestration behavior against the backend contract only. They do not prove Windows, Android or iOS API conformance, radio behavior, real device compatibility, notification delivery guarantees, or hardware interoperability.

## 7. Remaining work

- Freeze the official BLE service/characteristic UUID registry.
- Implement and test native Windows, Android and iOS backends.
- Validate backend threading/callback behavior and permission/error mapping.
- Test service cache invalidation, reconnect, background/foreground transitions and MTU variations on real devices.
- Run MCU + Android + iOS interoperability and resource-budget tests before freezing the BLE Profile.
