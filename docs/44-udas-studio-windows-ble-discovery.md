# UDAS Studio Windows BLE Discovery

**Status:** implementation submitted; Windows CI and physical-device verification pending.

## Scope

The first Windows transport milestone is device discovery only. The Tauri Rust host exposes `ble_scan(duration_ms)`. On Windows it creates a btleplug manager, enumerates BLE adapters, starts a default scan filter, collects the operating system's discovered peripherals for a bounded interval (1–15 seconds; default 5 seconds), then stops scanning.

The response contains the platform peripheral identifier, Bluetooth address, advertised local name, RSSI, TX power level and advertised service UUIDs when available. The React Devices workspace displays these values and structured scan success/failure events.

## Connection and GATT discovery

The Windows host keeps the BLE adapter and discovered peripheral handles in a managed host state so scan and connect operate on the same native adapter/peripheral instances. It exposes `ble_connect(device_id)` and `ble_disconnect(device_id)`. Connect resolves the cached discovered peripheral, applies a 15-second connection timeout, performs GATT service/characteristic discovery with a 15-second timeout, and stores the connected peripheral in a host-managed registry. If a connection created by this call cannot complete service discovery, the host attempts to disconnect it rather than leaving a partially initialized connection behind.

The Devices workspace shows CONNECTED separately from DISCOVERED and renders each discovered GATT service, primary/secondary flag, characteristic UUID, property flags and descriptor UUIDs. Disconnect is explicit. The registry is in-memory and is not restored across application restarts.

The implementation uses btleplug 0.13.5. Its Peripheral API supports connection, service discovery, characteristic enumeration, reads, writes and notifications; the current milestone has implemented connection and discovery only.

## Safety and state semantics

- `DISCOVERED` means the OS reported an advertisement; it does not mean connected.
- Scanning does not perform GATT connection or service discovery.
- No UDAS Protocol Info exchange, version negotiation, MTU negotiation or fragmentation setup occurs in this milestone.
- Scan errors are surfaced to the UI and diagnostic log. No mock devices are returned.
- Non-Windows builds return an explicit unsupported-platform error from this command.

## Current limitations

- The first enumerated BLE adapter is used; adapter selection and adapter power-state diagnostics are not implemented.
- No device connection/disconnection lifecycle, GATT service/characteristic browser, notification stream, read/write or reconnect manager exists yet.
- No Windows Bluetooth permission UX or physical-device interoperability test has been completed.
- The Windows CI job compiles and unit-tests the host; it cannot prove radio hardware or real peripheral interoperability.

## Next milestone

Implement a managed connection registry keyed by a stable session/device handle, explicit connect/disconnect, GATT service and characteristic discovery, property flags, notification subscription, and safe write-with-response/read operations. Protocol framing and UDAS session negotiation remain above the transport adapter and must not be inferred from GATT success.
