# UDAS Studio — Desktop MVP

UDAS Studio is the official desktop workbench for device integration, protocol inspection, diagnostics and conformance testing.

## Current implementation status

- Tauri 2 desktop host + React/TypeScript UI.
- Workspace navigation: Devices, Inspector, Interactions, Resources, Tests, Logs and Reports.
- Offline UDAS HEX inspection with Bytes / Protocol Tree / Semantic View and field selection synchronization.
- Native Rust Host calls the repository C reference codec for structural comparison.
- Offline interaction observations and bounded structured diagnostics.
- SQLite-backed native session snapshot save/restore in the Tauri desktop application.
- Initial Windows BLE discovery and GATT connection workspace: timed scan, persistent adapter/peripheral handles, connect/disconnect, and service/characteristic/descriptor discovery.
- Session JSON import/export with schema and size validation.

The current timeline is an offline Inspector observation, not proof of device transmission or execution. BLE scanning/GATT, live packet capture, resource operations, automated conformance execution and report generation are not yet implemented. Placeholder pages must not be treated as functional.

## Requirements

- Node.js 20+
- Rust stable toolchain
- Tauri 2 platform prerequisites

## Run the web workspace

```bash
cd studio
npm install
npm run dev
```

The browser preview does not provide the native SQLite commands. Use the Tauri desktop shell for native session persistence.

## Run unit tests and production build

```bash
npm test
npm run build
```

## Run the desktop shell

```bash
cd studio
npm install
npm run tauri dev
```

## Session storage

The desktop host stores the default workspace snapshot in the app-specific data directory using SQLite (udas-studio.sqlite3). The database uses WAL mode, a bounded busy timeout, transactional schema migrations via PRAGMA user_version and a versioned payload. Native save validation checks required fields and collection/size limits. JSON import/export remains available for portable snapshots.

Current limitations: one default session slot; no multi-session browser, encryption-at-rest, secret redaction policy, retention controls or database migration beyond the initial table creation. Do not place private keys, tokens or credentials in session data.

## Architecture boundary

The UI is presentation only. Device I/O, protocol codec, resource operations, security checks, trace storage and test execution must be implemented behind application services and adapter ports. No UI component may call BLE APIs or create a parallel protocol registry.

## Roadmap

1. Complete and validate Windows desktop packaging and native session persistence.
2. Add native Windows BLE discovery/GATT through a transport adapter.
3. Add packet receive/send, fragmentation, transaction lifecycle and robust diagnostics.
4. Add Device Model/VES browsing and real Property/Operation/Event interactions.
5. Add conformance/security test execution, simulator, safe replay and evidence reports.


### Windows BLE GATT I/O

The Devices workspace now includes native GATT characteristic Read, Write Request, Notify/Indicate subscribe/unsubscribe, and a bounded live HEX monitor. Writes are limited to the negotiated ATT MTU payload (`MTU - 3`) and are never silently fragmented. A successful ATT Write Request is not a UDAS business response. See [`docs/45-udas-studio-windows-gatt-io.md`](../docs/45-udas-studio-windows-gatt-io.md) for scope and limitations.


### UDAS BLE session bootstrap domain layer

Added a tested Protocol Info v1 parser and baseline session lifecycle model. It validates the fixed 8-byte prefix, optional extension tail, protocol/profile major compatibility, and the ordering requirement that the Data notification channel must be subscribed before SESSION_READY. This domain layer is not yet connected to the Devices UI/native GATT flow; see [`docs/46-udas-studio-ble-session-bootstrap.md`](../docs/46-udas-studio-ble-session-bootstrap.md).

The Devices page now also supports a manual UDAS BLE role mapping (Control Point / Data / Protocol Info) and baseline Session Bootstrap. It validates characteristic properties, reads and validates Protocol Info v1, subscribes the Data channel, and reports SESSION_READY only after successful subscription. Manual mapping is temporary until the official UDAS BLE UUID registry is frozen; UDAS frame send/receive and fragmentation are not yet connected.


### Live UDAS BLE fragmented message path

The Devices workspace now reads the negotiated ATT MTU, validates complete logical HEX messages, fragments TX messages using the 7-byte UDAS BLE fragment header (`ATT_MTU - 10` data bytes), and writes fragments sequentially with Write Request. RX Data notifications are reassembled with bounded per-device capability memory, out-of-order/duplicate handling, conflict/stale-ID checks and 5-second expiry; complete messages pass through the UDAS decoder and appear in Inspector, Interactions and Logs. Partial sends are never retried automatically. See [`docs/47-udas-studio-live-fragmented-data-path.md`](../docs/47-udas-studio-live-fragmented-data-path.md).
