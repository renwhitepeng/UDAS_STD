# UDAS C Reference Codec (Proposal)

This directory contains a deliberately small, allocation-free C decoder for the candidate 12-octet message header and TLV envelope.

## Build

From this directory:

```sh
cc -std=c99 -Wall -Wextra -Werror -pedantic -Isrc src/udas_codec.c tests/test_codec.c -o test_codec
./test_codec
```

The decoder validates the fixed header, exact payload length, message type and transaction ID constraints. TLV iteration is bounds-checked and exposes the Critical bit. It does not yet implement resource Schema validation, session state, fragmentation, cryptography or BLE platform I/O.

All wire constants remain proposal status until cross-platform and device interoperability tests pass.
