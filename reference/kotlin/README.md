# UDAS Kotlin Reference Core

This is an independent Kotlin/JVM implementation of the UDAS wire and schema-value core. It is deliberately platform-neutral so the same protocol code can be reused by an Android BLE adapter without coupling protocol semantics to Android GATT APIs.

## Current scope

- UDAS 1.x 12-octet message header and TLV codec.
- REQUEST / RESPONSE / EVENT / CONTROL structural and message-specific validation.
- Protocol Info v1 parsing.
- Schema-driven Boolean, integer, fixed-point, floating-point, UTF-8, BYTES, nested-object, ARRAY and reserved bootstrap UTF8_JSON value encoding.
- Device Model JSON Schema validation, capability/resource reference validation and bootstrap RESPONSE parsing.
- Generic Property Read/Write, Operation Invoke and Event decoding through a model-driven Kotlin Resource Client.
- Generic Resource Server for Property/Operation dispatch, bootstrap model response and Event emission.
- Fail-closed resource security policy for link encryption, link authentication, Bonding and application authorization, driven by host-supplied trusted context.
- Bounded BLE fragmenter/reassembler with monotonic Transfer IDs, overlap/range checks, timeout and shared fragmentation-vector tests.
- Platform-neutral GATT session orchestration for connect/discovery, Protocol Info compatibility, MTU-aware fragment writes, notification reassembly and disconnect cleanup.
- Shared message, Protocol Info, value-encoding and fragmentation golden vectors plus client/server/session round-trip tests.

The implementation includes generic Kotlin Resource Client/Server interfaces and testable resource security policy, but not concrete Android BluetoothGatt or iOS CoreBluetooth adapters, SMP integration, application identity lifecycle or production platform security adapters. Those remain separate engineering tasks.

## Run tests

From the repository root:

```bash
mvn -f reference/kotlin/pom.xml test
```

The parity suite reads the repository's shared files under `tests/vectors/`, `schemas/` and `examples/`. It does not maintain a second copy of the protocol vectors.

## Design boundary

The Kotlin implementation must remain device-category agnostic. New device categories are described by Device Model / VES schemas and must not add product-specific parsing branches to this module.
