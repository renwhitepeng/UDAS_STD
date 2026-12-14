# UDAS Studio Interaction Timeline and Structured Diagnostics

**Status:** Offline observation timeline and structured in-memory diagnostics implemented.  
**Scope:** Inspector-derived observations only; no live transport integration.

## Interaction timeline

- Successful Inspector decoding records one observation with local timestamp, message type, Transaction ID and TLV field count.
- REQUEST observations remain pending until a later RESPONSE with the same Transaction ID is observed in the current workspace.
- A matched RESPONSE updates the earlier REQUEST record and records the matched request identifier.
- RESPONSE without a previously pending REQUEST is explicitly marked unmatched.
- EVENT and CONTROL messages are recorded as independent observations.
- The timeline is bounded to the latest 200 observations.

## Structured activity log

Each log record carries a stable in-workspace identifier, local display time, severity, category, message, and optional Transaction ID / diagnostic code.

Categories currently used:
- SYSTEM
- TRANSPORT
- PROTOCOL
- INTERACTION
- SECURITY (reserved for security adapter integration)

The in-memory log is bounded to 500 records. The current dock shows the latest five matching records and its filter searches message, severity, category, Transaction ID and diagnostic code.

## Correlation and safety boundaries

- Correlation is by Transaction ID within the current in-memory workspace only.
- It does not yet enforce a negotiated session ID, connection generation, device identity or timeout window.
- Reusing a Transaction ID after an earlier request was marked matched is not treated as a match to that completed request.
- An Inspector observation means only that a byte sequence was manually analyzed. It does not mean a REQUEST was transmitted, accepted or executed by a device.
- A future live transport integration must bind observations to device/session/connection-generation identifiers, enforce Transaction ID lifecycle rules, capture transport timestamps, and distinguish ATT write completion from UDAS RESPONSE or Operation completion.
- Logs are currently memory-only. Persistent session storage, export, sensitive-field redaction and retention controls remain future work.

## Evidence level

The current implementation is a local UI workflow. It does not claim real device communication, protocol conformance, timing accuracy or security verification.


## Local session save / restore

- The top-bar Save Session action stores a versioned workspace snapshot in the current desktop WebView/browser local storage.
- The snapshot includes the current HEX input, up to 200 interaction observations and up to 500 structured activity records.
- Restore Session validates schema version, timestamp, HEX length, collection bounds and every interaction/log record before restoring the snapshot.
- The local snapshot remains in the current WebView profile; JSON export is portable but is not an encrypted backup. Treat exported files as potentially sensitive. Browser storage clearing or application profile reset can remove it.
- Import/Export JSON supports portable snapshots; import is limited to 2 MB and rejects malformed or unsupported data without replacing the current workspace. Device credentials, keys and raw transport captures are not included. Persistent database-backed sessions, encrypted backup, redaction and retention policy remain future work.
