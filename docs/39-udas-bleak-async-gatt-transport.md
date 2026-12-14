# 39 UDAS Bleak Async GATT Transport

**Status: Python adapter and fake-client tests implemented. CI validation is pending. Hardware interoperability is not established.**

## 1. Purpose

`reference/python/udas_sdk/bleak_async_transport.py` implements the Python `AsyncTransportAdapter` contract using Bleak. Bleak uses Windows WinRT APIs on Windows and CoreBluetooth on macOS. This provides a shared asynchronous host adapter without blocking OS BLE callback threads.

The adapter is connection-scoped and composes with `AsyncDeviceRuntime`. It does not scan; the host supplies a Bluetooth address or Bleak `BLEDevice` as `device_id`.

## 2. Bootstrap and readiness

1. Create a `BleGattProfile` with approved, injected UUIDs.
2. Register data and disconnect callbacks exactly once.
3. Connect with Bleak and discover the configured UDAS service.
4. Validate Control Point Write, Data Notify and Protocol Info Read properties.
5. Read Protocol Info and validate Protocol/Profile major versions.
6. Obtain the backend's ATT MTU value (conservatively default to ATT MTU 23 if unavailable/invalid).
7. Enable Data notifications.
8. Return from `connect` only after notification setup completes.

The adapter clamps the device's maximum logical-message limit to the host-configured buffer limit. It reassembles complete logical messages before calling the Runtime receiver.

## 3. Send and receive

- Each outbound logical message receives a monotonically increasing Transfer ID.
- The adapter fragments using the negotiated ATT MTU and the shared UDAS fragment codec.
- Each fragment is sent as a GATT Write Request (`response=True`).
- No fragment or logical message is automatically retried.
- A Write Response confirms only a fragment write, not UDAS RESPONSE or Operation completion.
- Inbound notifications are reassembled and delivered only when the complete logical frame is available.
- Invalid fragments or callback failures close the transport and notify the Runtime.

Transfer ID exhaustion requires a new connection/adapter instance; IDs are not wrapped or reused.

## 4. Lifecycle and concurrency

- `set_receiver` is mandatory and may be called exactly once before connect.
- The Bleak notification callback copies bytes and marshals processing onto the owning asyncio event loop with `call_soon_threadsafe`.
- Outbound writes are serialized with an asyncio lock.
- A remote disconnect callback fails the connection and notifies the Runtime.
- Cancellation during a fragment sequence closes the connection because the remote outcome may be ambiguous.
- Adapter instances are single-use; create a new adapter for reconnect.
- The adapter does not provide automatic reconnect, device scanning, permission UX, or background connection management.

## 5. Installation and example

Install the Python reference dependencies:

```bash
python -m pip install -r reference/python/requirements.txt
```

Example:

```python
from udas_sdk import AsyncDeviceRuntime, BleakAsyncTransportAdapter, BleGattProfile

profile = BleGattProfile(
    service_uuid="approved-service-uuid",
    control_point_uuid="approved-control-point-uuid",
    data_uuid="approved-data-uuid",
    protocol_info_uuid="approved-protocol-info-uuid",
)
transport = BleakAsyncTransportAdapter(profile)
runtime = AsyncDeviceRuntime(transport, model_schema="schemas/device-model.schema.json")
```

UUID strings are placeholders and must be replaced with the frozen profile values once assigned.

## 6. Validation and limits

Unit tests inject a fake Bleak client and cover bootstrap, characteristic validation, Protocol Info, fragmentation, notification reassembly, disconnect, cancellation/error cleanup and no-retry behavior.

These tests do not validate Windows Bluetooth driver behavior, Windows permission UX, OEM BLE stack quirks, radio stability or MCU interoperability. Hardware tests are still required on representative Windows 10/11 systems and BLE controllers. On macOS, the adapter uses Bleak's CoreBluetooth backend; the separate native iOS adapter is not implemented through Bleak.

This adapter is not a Windows-only native SDK. It is a cross-platform Python async adapter whose Windows backend is WinRT through Bleak.
