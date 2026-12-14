# UDAS Vendor Interoperability Report

> Complete one report for each device model + firmware + controller-platform combination.
> Do not include BLE keys, pairing secrets, account credentials or personal data. Attach raw protocol captures with identifiers anonymized where necessary.

## 1. Test identity

| Field | Value |
|---|---|
| Manufacturer | |
| Device model / SKU | |
| Hardware revision | |
| Firmware version | |
| BLE chipset | |
| BLE controller / host stack version | |
| UDAS Core draft / Profile | |
| Device Model version | |
| VES Package version (if applicable) | |
| Controller platform / OS version | |
| Controller app / SDK version | |
| Test date / operator | |

## 2. GATT discovery and link

| Check | Expected / observed | Result |
|---|---|---|
| UDAS Service UUID | | PASS / FAIL |
| Control Point UUID and properties | Write required; Write Without Response optional | PASS / FAIL |
| Data UUID and properties | Notify required; Indicate optional | PASS / FAIL |
| Protocol Info UUID and properties | Read required | PASS / FAIL |
| CCCD subscription | Data notifications enabled | PASS / FAIL |
| Negotiated ATT MTU | | PASS / FAIL |
| Effective ATT value limit | ATT MTU - 3 | PASS / FAIL |
| Encryption / authentication / bonding state | | PASS / FAIL |

## 3. Protocol Info and Device Model bootstrap

- Protocol Info raw bytes (hex):
- Parsed protocol major/minor:
- Parsed Profile major/minor:
- Maximum logical message:
- Compatibility result:
- Bootstrap request frame (hex):
- Bootstrap response frame (hex):
- Device Model JSON byte length:
- Device Model Schema validation result:
- Capability and Resource reference validation result:

## 4. Resource interaction

Record the request and response raw frame (hex), decoded fields, expected result and observed result for each case.

| Case | Resource ID | Expected result | Observed result | Raw capture reference | Result |
|---|---|---|---|---|---|
| Property Read | | | | | PASS / FAIL |
| Property Write | | | | | PASS / FAIL |
| State-versioned Read/Write (if declared) | | | | | PASS / FAIL / N/A |
| Synchronous Operation | | | | | PASS / FAIL / N/A |
| Asynchronous Operation (if declared) | | | | | PASS / FAIL / N/A |
| Event delivery | | | | | PASS / FAIL |
| Error response | | | | | PASS / FAIL |

## 5. Fragmentation and recovery

| Case | Expected behavior | Observed behavior | Result |
|---|---|---|---|
| Single-fragment transfer | Complete logical message reassembled | | PASS / FAIL |
| Multi-fragment transfer | Exact original message reconstructed | | PASS / FAIL |
| Out-of-order fragments | Accepted only within the defined transfer rules | | PASS / FAIL |
| Duplicate identical fragment | No duplicate data or corruption | | PASS / FAIL |
| Conflicting overlap | Transfer rejected | | PASS / FAIL |
| Out-of-bounds fragment | Transfer rejected | | PASS / FAIL |
| Reassembly timeout | Partial transfer discarded | | PASS / FAIL |
| Disconnect during transfer | Reassembly state cleared | | PASS / FAIL |
| Reconnect | New session and transfer sequence established | | PASS / FAIL |

## 6. Security and authorization

| Case | Expected behavior | Observed behavior | Result |
|---|---|---|---|
| Protected resource over unencrypted link | Denied with registered security error | | PASS / FAIL |
| Link authentication required but absent | Denied | | PASS / FAIL / N/A |
| Bonding required but absent | Denied with SECURITY.BONDING_REQUIRED | | PASS / FAIL / N/A |
| Missing application principal | Denied when required | | PASS / FAIL |
| Insufficient role | Denied | | PASS / FAIL / N/A |
| Vendor-defined policy without allow decision | Denied | | PASS / FAIL / N/A |
| Disconnect invalidates old context | Old context cannot authorize | | PASS / FAIL |
| Principal revocation | Revoked principal cannot authorize | | PASS / FAIL / N/A |
| Ownership transfer | Old owner context cannot authorize | | PASS / FAIL / N/A |

## 7. Cross-implementation parity

| Input / vector set | C decoder | Python SDK | Kotlin SDK | Device result |
|---|---|---|---|---|
| Basic message vectors | | | | |
| Protocol Info vectors | | | | |
| Value encoding vectors | | | | |
| BLE fragmentation vectors | | | | |
| Device Model validation | | | | |

List any byte-level differences and attach the smallest reproducible vector.

## 8. Deviations and findings

For every failure, include:
- minimal raw frame or Device Model fragment;
- expected behavior and observed behavior;
- whether the issue is Core, Profile, VES, Device Model or vendor handler;
- whether another device category would be affected;
- proposed correction without adding category-specific core commands.

## 9. Sign-off

| Role | Name / organization | Date | Result |
|---|---|---|---|
| Device implementer | | | |
| Controller implementer | | | |
| Interoperability reviewer | | | |
