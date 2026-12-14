# UDAS Studio — Desktop MVP

UDAS Studio is the official desktop workbench for device integration, protocol inspection, diagnostics and conformance testing.

## Current implementation status

This branch introduces the first runnable application shell:

- Tauri 2 desktop host + React/TypeScript UI.
- IDE-style workspace with Devices, Inspector, Interactions, Resources, Tests, Logs and Reports navigation.
- Offline HEX input validation and byte/ASCII view.
- Local activity log with filtering and bounded in-memory history.
- Explicit capability labels: no BLE transport is connected and no official UDAS codec is integrated yet.

The current Inspector is a byte-level utility only. It deliberately does **not** guess UDAS Header, Message Type, Transaction ID, TLV, resource semantics or device-side execution.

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

The Tauri CLI must be installed in the development environment before running the desktop command. The repository will add pinned CLI/dependency setup and CI packaging after the first platform build is validated.

## Architecture boundary

The UI is presentation only. Device I/O, protocol codec, resource operations, security checks, trace storage and test execution must be implemented behind application services and adapter ports. No UI component may call BLE APIs or create a parallel protocol registry.

## Roadmap

1. Finish this offline Inspector shell and validate Windows desktop packaging.
2. Connect the official UDAS codec and machine-readable registries.
3. Add Windows BLE discovery/GATT through a native transport adapter.
4. Add packet timeline, transaction correlation, diagnostics and session export.
5. Add Device Model/VES browsing and offline conformance vectors.
6. Add safe real-device operations, simulator and evidence reports.
