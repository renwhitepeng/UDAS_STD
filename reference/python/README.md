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

## Minimal usage

Load the same Device Model on either side; application code supplies only resource handlers:

```python
from udas_sdk import DeviceModel, PropertyBinding, ResourceClient, ResourceServer

model = DeviceModel.from_file(
    "device-model.json",
    "schemas/device-model.schema.json",
)

controller = ResourceClient(model)

# Replace these stubs with application behavior. The IDs below must exist in model.
def apply_level(value, expected_version):
    raise NotImplementedError

def run_cycle(arguments, request_token):
    raise NotImplementedError

device = ResourceServer(
    model,
    properties={
        "com.vendor.device.level": PropertyBinding(
            read=lambda: 3,
            write=lambda value, expected_version: apply_level(value, expected_version),
        )
    },
    operations={
        "com.vendor.device.start_cycle": lambda arguments, request_token: run_cycle(arguments, request_token)
    },
)
```

For a state-versioned Property, the read handler returns `PropertyReadResult(value, state_version)`; the write handler returns `PropertyWriteResult(value, state_version)` and must atomically compare the expected version before applying the write. The Resource Server is a generic dispatcher/frame builder: application handlers own side effects, Request Token deduplication, asynchronous Operation lifecycle and any REPLAYABLE Event retention/replay store.

## Deliberate boundaries

The SDK does not implement Android/iOS BLE APIs, security pairing, UI behavior or a product-specific application. The C reference layer provides bounded fragment reassembly. A platform BLE adapter supplies complete logical messages to this SDK. Advanced ACK/replay, operation-status polling and mandatory session handshake are not part of the baseline path.
