# UDAS Python Reference SDK

This is a platform-independent reference implementation of the generic UDAS data path.

## Scope

- UDAS v1 message header and top-level TLV codec
- Protocol Info v1 parser and baseline compatibility check
- Device Model bootstrap RESPONSE decoding (UTF8_JSON, transaction correlation and size bounds), JSON Schema validation and explicit Capability/Resource indexing
- Schema-driven scalar, object, array and nested TLV value encoding/decoding
- Generic Property Read/Write, Operation Invoke, Response correlation and Event decoding
- Device-side Resource Server dispatch using application-supplied Property/Operation handlers

It deliberately contains no device-category branches. A new device is integrated by supplying its Device Model and vendor resource Schemas; the same parser, Resource Client and Resource Server are reused. State-versioned Property handlers return an atomic value/version snapshot and perform expected-version comparison atomically in the write handler.

## Install and test

From the repository root:

```bash
python -m pip install -r reference/python/requirements.txt
PYTHONPATH=reference/python python -m unittest discover -s reference/python/tests -v
```

## Deliberate boundaries

The SDK does not implement Android/iOS BLE APIs, security pairing, UI behavior or a product-specific application. The C reference layer provides bounded fragment reassembly. A platform BLE adapter supplies complete logical messages to this SDK. Advanced ACK/replay, operation-status polling and mandatory session handshake are not part of the baseline path.
