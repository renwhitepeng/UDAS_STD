# UDAS Studio SQLite Session Persistence

**Status:** implementation MVP; desktop CI and Windows runtime verification pending.

## Storage boundary

The Tauri Rust host owns the desktop session database. The database is placed in Tauri's application-specific data directory as udas-studio.sqlite3. The host enables SQLite WAL and initializes studio_sessions with a stable default session key, schema version, saved timestamp, JSON payload and update timestamp.

## Commands

- session_save(payload): rejects payloads larger than 2 MB, invalid JSON, unsupported schema versions and missing savedAt; upserts the default session in a SQLite statement.
- session_load(): returns the saved JSON payload or null when no default session exists.

The React application serializes the current HEX input, offline interaction observations and structured logs, then calls these native commands. After restore, the existing frontend schema validator validates the payload again before replacing workspace state.

## Portability

JSON import/export remains the portable interchange format. SQLite is the local desktop persistence layer and is not intended to be copied while the application is running.

## Security and limitations

- This is a single default workspace slot, not multi-session management.
- No encryption-at-rest or credential vault is implemented.
- No automatic redaction policy, retention/rotation policy or secure deletion is implemented.
- Do not put keys, tokens, passwords or other secrets in session payloads.
- Browser preview mode does not expose the Tauri native SQLite commands.
- Database migration infrastructure beyond initial table creation is not implemented yet.

## Verification required

The code must pass the Studio frontend and Rust native CI jobs. A Windows desktop run must additionally verify that the app-data directory is created, SQLite can be opened, save/restore survives process restart, and JSON import/export remains functional. This document does not claim those runtime checks have already passed.

## Database migrations and validation

SQLite schema changes are tracked with PRAGMA user_version. Version 1 is created inside a transaction; a database with a newer schema version is rejected rather than silently downgraded. The connection uses a bounded busy timeout. Native save validation independently checks the JSON schema version, required fields, UTF-8 byte size, HEX size and interaction/log collection limits before writing. Frontend validation remains a second independent boundary.
