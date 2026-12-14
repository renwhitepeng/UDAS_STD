# UDAS Kotlin Reference Core

This is an independent Kotlin/JVM implementation of the UDAS wire and schema-value core. It is deliberately platform-neutral so the same protocol code can be reused by an Android BLE adapter without coupling protocol semantics to Android GATT APIs.

## Current scope

- UDAS 1.x 12-octet message header and TLV codec.
- REQUEST / RESPONSE / EVENT / CONTROL structural and message-specific validation.
- Protocol Info v1 parsing.
- Schema-driven Boolean, integer, fixed-point, floating-point, UTF-8, BYTES, nested-object, ARRAY and reserved bootstrap UTF8_JSON value encoding.
- Device Model JSON Schema validation, capability/resource reference validation and bootstrap RESPONSE parsing.
- Shared message, Protocol Info and value-encoding golden vectors.

The implementation does not yet include Android GATT transport, iOS transport, a generic Kotlin Resource Client/Server or production security enforcement. Those remain separate engineering tasks.

## Run tests

From the repository root:

```bash
mvn -f reference/kotlin/pom.xml test
```

The parity suite reads the repository's shared files under `tests/vectors/`, `schemas/` and `examples/`. It does not maintain a second copy of the protocol vectors.

## Design boundary

The Kotlin implementation must remain device-category agnostic. New device categories are described by Device Model / VES schemas and must not add product-specific parsing branches to this module.
