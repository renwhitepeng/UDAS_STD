#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use serde::Serialize;
use std::ffi::c_int;
use std::os::raw::c_uchar;

const UDAS_HEADER_SIZE: usize = 12;

#[repr(C)]
struct UdasMessageView {
    protocol_major: u8,
    message_type: u8,
    flags: u8,
    header_length: u8,
    payload_length: u16,
    transaction_id: u32,
    payload: *const u8,
}

#[repr(C)]
struct UdasTlvView {
    field_id: u16,
    critical: u8,
    length: u16,
    value: *const u8,
}

unsafe extern "C" {
    fn udas_decode_message(
        buf: *const c_uchar,
        len: usize,
        out: *mut UdasMessageView,
    ) -> c_int;
    fn udas_tlv_next(
        payload: *const c_uchar,
        payload_len: usize,
        offset: *mut usize,
        out: *mut UdasTlvView,
    ) -> c_int;
}

#[derive(Serialize)]
struct NativeField {
    field_id: u16,
    critical: bool,
    length: u16,
    value_hex: String,
    payload_offset: usize,
}

#[derive(Serialize)]
struct NativeMessage {
    protocol_major: u8,
    message_type: String,
    message_type_code: u8,
    flags: u8,
    header_length: u8,
    payload_length: u16,
    transaction_id: u32,
    fields: Vec<NativeField>,
}

#[derive(Serialize)]
struct NativeDecode {
    ok: bool,
    engine: &'static str,
    status_code: i32,
    status: String,
    error: Option<String>,
    message: Option<NativeMessage>,
}

fn status_name(status: i32) -> &'static str {
    match status {
        0 => "OK",
        1 => "ARGUMENT",
        2 => "TRUNCATED",
        3 => "HEADER",
        4 => "LENGTH",
        5 => "TYPE",
        6 => "TRANSACTION",
        7 => "TLV",
        8 => "UNKNOWN_CRITICAL_FIELD",
        9 => "DUPLICATE_FIELD",
        10 => "FIELD_MESSAGE",
        11 => "CONTROL_OPCODE",
        12 => "VERSION",
        13 => "FRAGMENT",
        14 => "END",
        _ => "UNKNOWN_STATUS",
    }
}

fn message_type_name(value: u8) -> &'static str {
    match value {
        1 => "REQUEST",
        2 => "RESPONSE",
        3 => "EVENT",
        4 => "CONTROL",
        _ => "UNKNOWN",
    }
}

fn failure(status: i32) -> NativeDecode {
    NativeDecode {
        ok: false,
        engine: "udas-c-reference",
        status_code: status,
        status: status_name(status).to_string(),
        error: Some(format!("C reference decoder rejected the frame: {}", status_name(status))),
        message: None,
    }
}

fn to_hex(bytes: &[u8]) -> String {
    bytes.iter().map(|b| format!("{:02X}", b)).collect::<Vec<_>>().join(" ")
}

#[tauri::command]
fn decode_message_native(bytes: Vec<u8>) -> NativeDecode {
    if bytes.len() > u16::MAX as usize {
        return failure(4);
    }
    if bytes.len() < UDAS_HEADER_SIZE {
        return failure(2);
    }

    let mut view = UdasMessageView {
        protocol_major: 0,
        message_type: 0,
        flags: 0,
        header_length: 0,
        payload_length: 0,
        transaction_id: 0,
        payload: std::ptr::null(),
    };

    let status = unsafe { udas_decode_message(bytes.as_ptr(), bytes.len(), &mut view) };
    if status != 0 {
        return failure(status);
    }

    let mut fields = Vec::new();
    let mut offset = 0usize;
    while offset < view.payload_length as usize {
        let field_start = offset;
        let mut tlv = UdasTlvView {
            field_id: 0,
            critical: 0,
            length: 0,
            value: std::ptr::null(),
        };
        let tlv_status = unsafe {
            udas_tlv_next(view.payload, view.payload_length as usize, &mut offset, &mut tlv)
        };
        if tlv_status != 0 {
            return failure(tlv_status);
        }
        let value = unsafe { std::slice::from_raw_parts(tlv.value, tlv.length as usize) };
        fields.push(NativeField {
            field_id: tlv.field_id,
            critical: tlv.critical != 0,
            length: tlv.length,
            value_hex: to_hex(value),
            payload_offset: field_start + UDAS_HEADER_SIZE,
        });
    }

    NativeDecode {
        ok: true,
        engine: "udas-c-reference",
        status_code: 0,
        status: "OK".to_string(),
        error: None,
        message: Some(NativeMessage {
            protocol_major: view.protocol_major,
            message_type: message_type_name(view.message_type).to_string(),
            message_type_code: view.message_type,
            flags: view.flags,
            header_length: view.header_length,
            payload_length: view.payload_length,
            transaction_id: view.transaction_id,
            fields,
        }),
    }
}


use tauri::{AppHandle, Emitter, Manager};
use rusqlite::OptionalExtension;

fn session_db_path(app: &AppHandle) -> Result<std::path::PathBuf, String> {
    let mut dir = app.path().app_data_dir().map_err(|e| format!("resolve app data directory: {e}"))?;
    std::fs::create_dir_all(&dir).map_err(|e| format!("create app data directory: {e}"))?;
    dir.push("udas-studio.sqlite3");
    Ok(dir)
}

const SESSION_DB_SCHEMA_VERSION: i64 = 1;

fn migrate_session_db(conn: &mut rusqlite::Connection) -> Result<(), String> {
    let current: i64 = conn.pragma_query_value(None, "user_version", |row| row.get(0))
        .map_err(|e| format!("read session database version: {e}"))?;
    if current > SESSION_DB_SCHEMA_VERSION {
        return Err(format!("session database schema {current} is newer than supported schema {SESSION_DB_SCHEMA_VERSION}"));
    }
    if current == SESSION_DB_SCHEMA_VERSION {
        return Ok(());
    }

    let tx = conn.transaction().map_err(|e| format!("begin session database migration: {e}"))?;
    if current < 1 {
        tx.execute_batch(
            "CREATE TABLE IF NOT EXISTS studio_sessions (
               session_id TEXT PRIMARY KEY NOT NULL,
               schema_version INTEGER NOT NULL,
               saved_at TEXT NOT NULL,
               payload_json TEXT NOT NULL,
               updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
             );
             CREATE INDEX IF NOT EXISTS idx_studio_sessions_updated_at
               ON studio_sessions(updated_at);"
        ).map_err(|e| format!("apply session database migration v1: {e}"))?;
    }
    tx.pragma_update(None, "user_version", SESSION_DB_SCHEMA_VERSION)
        .map_err(|e| format!("set session database schema version: {e}"))?;
    tx.commit().map_err(|e| format!("commit session database migration: {e}"))?;
    Ok(())
}

fn open_session_db(app: &AppHandle) -> Result<rusqlite::Connection, String> {
    let path = session_db_path(app)?;
    let mut conn = rusqlite::Connection::open(path).map_err(|e| format!("open session database: {e}"))?;
    conn.busy_timeout(std::time::Duration::from_secs(5))
        .map_err(|e| format!("configure session database busy timeout: {e}"))?;
    conn.execute_batch("PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON;")
        .map_err(|e| format!("configure session database: {e}"))?;
    migrate_session_db(&mut conn)?;
    Ok(conn)
}

fn validate_session_payload(payload: &str) -> Result<String, String> {
    if payload.len() > 2_000_000 { return Err("session payload exceeds 2 MB".into()); }
    let value: serde_json::Value = serde_json::from_str(payload).map_err(|e| format!("invalid session JSON: {e}"))?;
    if value.get("schemaVersion").and_then(|v| v.as_u64()) != Some(1) {
        return Err("unsupported session schema version".into());
    }
    let saved_at = value.get("savedAt").and_then(|v| v.as_str())
        .filter(|v| !v.is_empty() && v.len() <= 64).ok_or("missing or invalid savedAt")?;
    let hex_input = value.get("hexInput").and_then(|v| v.as_str()).ok_or("missing hexInput")?;
    if hex_input.len() > 1_000_000 { return Err("hexInput exceeds 1 MB".into()); }
    let interactions = value.get("interactions").and_then(|v| v.as_array())
        .ok_or("interactions must be an array")?;
    if interactions.len() > 200 { return Err("too many interaction records".into()); }
    let events = value.get("events").and_then(|v| v.as_array())
        .ok_or("events must be an array")?;
    if events.len() > 500 { return Err("too many diagnostic log records".into()); }
    Ok(saved_at.to_string())
}

#[tauri::command]
fn session_save(app: AppHandle, payload: String) -> Result<(), String> {
    let saved_at = validate_session_payload(&payload)?;
    let conn = open_session_db(&app)?;
    conn.execute(
        "INSERT INTO studio_sessions(session_id, schema_version, saved_at, payload_json, updated_at)
         VALUES('default', 1, ?1, ?2, CURRENT_TIMESTAMP)
         ON CONFLICT(session_id) DO UPDATE SET schema_version=excluded.schema_version,
         saved_at=excluded.saved_at, payload_json=excluded.payload_json, updated_at=CURRENT_TIMESTAMP",
        rusqlite::params![saved_at, payload],
    ).map_err(|e| format!("save session: {e}"))?;
    Ok(())
}

#[tauri::command]
fn session_load(app: AppHandle) -> Result<Option<String>, String> {
    let conn = open_session_db(&app)?;
    conn.query_row(
        "SELECT payload_json FROM studio_sessions WHERE session_id='default'",
        [],
        |row| row.get::<_, String>(0),
    ).optional().map_err(|e| format!("load session: {e}"))
}



#[derive(Serialize)]
struct BleDeviceSummary {
    id: String,
    address: String,
    local_name: Option<String>,
    rssi: Option<i16>,
    tx_power_level: Option<i16>,
    service_uuids: Vec<String>,
}

#[derive(Serialize)]
struct GattCharacteristicSummary {
    uuid: String,
    properties: String,
    descriptors: Vec<String>,
}

#[derive(Serialize)]
struct GattServiceSummary {
    uuid: String,
    primary: bool,
    characteristics: Vec<GattCharacteristicSummary>,
}

#[cfg(target_os = "windows")]
#[derive(Default)]
struct BleHostState {
    adapter: tokio::sync::Mutex<Option<btleplug::platform::Adapter>>,
    discovered: tokio::sync::Mutex<std::collections::HashMap<String, btleplug::platform::Peripheral>>,
    connections: tokio::sync::Mutex<std::collections::HashMap<String, btleplug::platform::Peripheral>>,
    notification_tasks: tokio::sync::Mutex<std::collections::HashMap<String, tokio::task::JoinHandle<()>>>,
    subscriptions: tokio::sync::Mutex<std::collections::HashMap<String, std::collections::HashSet<String>>>,
}

#[cfg(not(target_os = "windows"))]
#[derive(Default)]
struct BleHostState;


#[tauri::command]
async fn ble_scan(
    state: tauri::State<'_, BleHostState>,
    duration_ms: Option<u64>,
) -> Result<Vec<BleDeviceSummary>, String> {
    #[cfg(target_os = "windows")]
    {
        use btleplug::api::{Central, Manager as _, Peripheral as _, ScanFilter};
        use btleplug::platform::Manager;
        use std::collections::BTreeSet;
        let duration = duration_ms.unwrap_or(5_000).clamp(1_000, 15_000);
        let mut adapter_guard = state.adapter.lock().await;
        if adapter_guard.is_none() {
            let manager = Manager::new().await.map_err(|e| format!("initialize Windows BLE manager: {e}"))?;
            let adapters = manager.adapters().await.map_err(|e| format!("enumerate BLE adapters: {e}"))?;
            *adapter_guard = Some(adapters.into_iter().next().ok_or("no Bluetooth LE adapter available")?);
        }
        let adapter = adapter_guard.as_ref().expect("adapter initialized");
        adapter.start_scan(ScanFilter::default()).await.map_err(|e| format!("start BLE scan: {e}"))?;
        tokio::time::sleep(std::time::Duration::from_millis(duration)).await;
        let peripherals = adapter.peripherals().await.map_err(|e| format!("read BLE scan results: {e}"));
        let stop_result = adapter.stop_scan().await;
        let peripherals = peripherals?;
        stop_result.map_err(|e| format!("stop BLE scan: {e}"))?;
        let mut devices = Vec::new();
        let mut discovered = std::collections::HashMap::new();
        for peripheral in peripherals {
            let id = peripheral.id().to_string();
            let properties = peripheral.properties().await
                .map_err(|e| format!("read BLE peripheral properties: {e}"))?;
            if let Some(properties) = properties {
                let service_uuids: BTreeSet<String> = properties.services.iter().map(|uuid| uuid.to_string()).collect();
                devices.push(BleDeviceSummary {
                    id: id.clone(),
                    address: properties.address.to_string(),
                    local_name: properties.local_name,
                    rssi: properties.rssi,
                    tx_power_level: properties.tx_power_level,
                    service_uuids: service_uuids.into_iter().collect(),
                });
                discovered.insert(id, peripheral);
            }
        }
        *state.discovered.lock().await = discovered;
        devices.sort_by(|a, b| a.local_name.cmp(&b.local_name).then(a.address.cmp(&b.address)));
        Ok(devices)
    }
    #[cfg(not(target_os = "windows"))]
    {
        let _ = state;
        let _ = duration_ms;
        Err("native BLE scanning is currently implemented for Windows only".into())
    }
}



#[tauri::command]
async fn ble_connect(
    state: tauri::State<'_, BleHostState>,
    device_id: String,
) -> Result<Vec<GattServiceSummary>, String> {
    #[cfg(target_os = "windows")]
    {
        use btleplug::api::Peripheral as _;
        let peripheral = state.discovered.lock().await.get(&device_id).cloned()
            .ok_or("BLE device is no longer in the discovery cache; scan again")?;

        let was_connected = peripheral.is_connected().await
            .map_err(|e| format!("read BLE connection state: {e}"))?;
        if !was_connected {
            match tokio::time::timeout(std::time::Duration::from_secs(15), peripheral.connect()).await {
                Ok(Ok(())) => {}
                Ok(Err(e)) => return Err(format!("BLE GATT connection failed: {e}")),
                Err(_) => {
                    let _ = peripheral.disconnect().await;
                    return Err("BLE GATT connection timed out after 15 seconds".into());
                }
            }
        }

        let discovery = tokio::time::timeout(
            std::time::Duration::from_secs(15),
            peripheral.discover_services(),
        ).await;
        match discovery {
            Ok(Ok(())) => {}
            Ok(Err(e)) => {
                if !was_connected { let _ = peripheral.disconnect().await; }
                return Err(format!("GATT service discovery failed: {e}"));
            }
            Err(_) => {
                if !was_connected { let _ = peripheral.disconnect().await; }
                return Err("GATT service discovery timed out after 15 seconds".into());
            }
        }

        let services = peripheral.services().into_iter().map(|service| GattServiceSummary {
            uuid: service.uuid.to_string(),
            primary: service.primary,
            characteristics: service.characteristics.into_iter().map(|characteristic| {
                GattCharacteristicSummary {
                    uuid: characteristic.uuid.to_string(),
                    properties: format!("{:?}", characteristic.properties),
                    descriptors: characteristic.descriptors.into_iter().map(|descriptor| descriptor.uuid.to_string()).collect(),
                }
            }).collect(),
        }).collect::<Vec<_>>();

        state.connections.lock().await.insert(device_id, peripheral);
        Ok(services)
    }
    #[cfg(not(target_os = "windows"))]
    {
        let _ = state;
        let _ = device_id;
        Err("native BLE connection is currently implemented for Windows only".into())
    }
}

#[tauri::command]
async fn ble_disconnect(
    state: tauri::State<'_, BleHostState>,
    device_id: String,
) -> Result<(), String> {
    #[cfg(target_os = "windows")]
    {
        use btleplug::api::Peripheral as _;
        if let Some(task) = state.notification_tasks.lock().await.remove(&device_id) {
            task.abort();
        }
        state.subscriptions.lock().await.remove(&device_id);
        let peripheral = state.connections.lock().await.remove(&device_id)
            .ok_or("device has no active UDAS Studio BLE connection")?;
        match peripheral.disconnect().await {
            Ok(()) => Ok(()),
            Err(error) => {
                state.connections.lock().await.insert(device_id, peripheral);
                Err(format!("BLE disconnect failed: {error}"))
            }
        }
    }
    #[cfg(not(target_os = "windows"))]
    {
        let _ = state;
        let _ = device_id;
        Err("native BLE connection is currently implemented for Windows only".into())
    }
}

fn gatt_write_payload_limit(mtu: u16) -> usize {
    mtu.saturating_sub(3) as usize
}

fn validate_gatt_write_payload(value_len: usize, mtu: u16) -> Result<(), String> {
    let limit = gatt_write_payload_limit(mtu);
    if value_len > limit {
        return Err(format!("payload is {value_len} bytes; negotiated ATT MTU {mtu} permits at most {limit} bytes for Write Request. Raw GATT writes are not fragmented automatically."));
    }
    Ok(())
}

#[derive(Serialize, Clone)]
struct BleNotificationEvent {
    device_id: String,
    characteristic_uuid: String,
    value: Vec<u8>,
    received_at: String,
}

#[tauri::command]
async fn ble_get_mtu(state: tauri::State<'_, BleHostState>, device_id: String) -> Result<u16, String> {
    #[cfg(target_os = "windows")]
    {
        use btleplug::api::Peripheral as _;
        let peripheral = state.connections.lock().await.get(&device_id).cloned().ok_or("device is not connected")?;
        Ok(peripheral.mtu())
    }
    #[cfg(not(target_os = "windows"))]
    { let _ = (state, device_id); Err("native BLE MTU query is currently implemented for Windows only".into()) }
}

#[tauri::command]
async fn ble_gatt_read(state: tauri::State<'_, BleHostState>, device_id: String, characteristic_uuid: String) -> Result<Vec<u8>, String> {
    #[cfg(target_os = "windows")]
    {
        use btleplug::api::{CharPropFlags, Peripheral as _};
        let peripheral = state.connections.lock().await.get(&device_id).cloned().ok_or("device is not connected")?;
        let characteristic = peripheral.characteristics().into_iter().find(|c| c.uuid.to_string().eq_ignore_ascii_case(&characteristic_uuid)).ok_or("GATT characteristic not found")?;
        if !characteristic.properties.contains(CharPropFlags::READ) { return Err("GATT characteristic does not support Read".into()); }
        tokio::time::timeout(std::time::Duration::from_secs(10), peripheral.read(&characteristic)).await
            .map_err(|_| "GATT Read timed out after 10 seconds".to_string())?
            .map_err(|e| format!("GATT Read failed: {e}"))
    }
    #[cfg(not(target_os = "windows"))]
    { let _ = (state, device_id, characteristic_uuid); Err("native GATT Read is currently implemented for Windows only".into()) }
}

#[tauri::command]
async fn ble_gatt_write(state: tauri::State<'_, BleHostState>, device_id: String, characteristic_uuid: String, value: Vec<u8>) -> Result<(), String> {
    #[cfg(target_os = "windows")]
    {
        use btleplug::api::{CharPropFlags, Peripheral as _, WriteType};
        let peripheral = state.connections.lock().await.get(&device_id).cloned().ok_or("device is not connected")?;
        let characteristic = peripheral.characteristics().into_iter().find(|c| c.uuid.to_string().eq_ignore_ascii_case(&characteristic_uuid)).ok_or("GATT characteristic not found")?;
        if !characteristic.properties.contains(CharPropFlags::WRITE) { return Err("GATT characteristic does not support Write Request".into()); }
        let mtu = peripheral.mtu();
        validate_gatt_write_payload(value.len(), mtu)?;
        tokio::time::timeout(std::time::Duration::from_secs(10), peripheral.write(&characteristic, &value, WriteType::WithResponse)).await
            .map_err(|_| "GATT Write Request timed out after 10 seconds".to_string())?
            .map_err(|e| format!("GATT Write Request failed: {e}"))
    }
    #[cfg(not(target_os = "windows"))]
    { let _ = (state, device_id, characteristic_uuid, value); Err("native GATT Write is currently implemented for Windows only".into()) }
}

#[tauri::command]
async fn ble_gatt_subscribe(app: AppHandle, state: tauri::State<'_, BleHostState>, device_id: String, characteristic_uuid: String) -> Result<(), String> {
    #[cfg(target_os = "windows")]
    {
        use btleplug::api::{CharPropFlags, Peripheral as _};
        let peripheral = state.connections.lock().await.get(&device_id).cloned().ok_or("device is not connected")?;
        let characteristic = peripheral.characteristics().into_iter().find(|c| c.uuid.to_string().eq_ignore_ascii_case(&characteristic_uuid)).ok_or("GATT characteristic not found")?;
        if !characteristic.properties.intersects(CharPropFlags::NOTIFY | CharPropFlags::INDICATE) {
            return Err("GATT characteristic supports neither Notify nor Indicate".into());
        }
        let mut stream = if state.notification_tasks.lock().await.contains_key(&device_id) {
            None
        } else {
            Some(peripheral.notifications().await.map_err(|e| format!("open GATT notification stream: {e}"))?)
        };
        tokio::time::timeout(std::time::Duration::from_secs(10), peripheral.subscribe(&characteristic)).await
            .map_err(|_| "GATT subscription timed out after 10 seconds".to_string())?
            .map_err(|e| format!("subscribe to GATT characteristic: {e}"))?;
        state.subscriptions.lock().await.entry(device_id.clone()).or_default().insert(characteristic_uuid.to_ascii_lowercase());
        if let Some(mut notifications) = stream.take() {
            use futures_util::StreamExt;
            let event_app = app.clone();
            let event_device_id = device_id.clone();
            let task = tokio::spawn(async move {
                while let Some(notification) = notifications.next().await {
                    let _ = event_app.emit("udas://ble-notification", BleNotificationEvent {
                        device_id: event_device_id.clone(),
                        characteristic_uuid: notification.uuid.to_string(),
                        value: notification.value,
                        received_at: chrono_free_timestamp(),
                    });
                }
            });
            state.notification_tasks.lock().await.insert(device_id, task);
        }
        Ok(())
    }
    #[cfg(not(target_os = "windows"))]
    { let _ = (app, state, device_id, characteristic_uuid); Err("native GATT notifications are currently implemented for Windows only".into()) }
}

#[tauri::command]
async fn ble_gatt_unsubscribe(state: tauri::State<'_, BleHostState>, device_id: String, characteristic_uuid: String) -> Result<(), String> {
    #[cfg(target_os = "windows")]
    {
        use btleplug::api::Peripheral as _;
        let peripheral = state.connections.lock().await.get(&device_id).cloned().ok_or("device is not connected")?;
        let characteristic = peripheral.characteristics().into_iter().find(|c| c.uuid.to_string().eq_ignore_ascii_case(&characteristic_uuid)).ok_or("GATT characteristic not found")?;
        tokio::time::timeout(std::time::Duration::from_secs(10), peripheral.unsubscribe(&characteristic)).await
            .map_err(|_| "GATT unsubscription timed out after 10 seconds".to_string())?
            .map_err(|e| format!("unsubscribe from GATT characteristic: {e}"))?;
        let mut subscriptions = state.subscriptions.lock().await;
        if let Some(active) = subscriptions.get_mut(&device_id) {
            active.remove(&characteristic_uuid.to_ascii_lowercase());
            if active.is_empty() {
                subscriptions.remove(&device_id);
                if let Some(task) = state.notification_tasks.lock().await.remove(&device_id) { task.abort(); }
            }
        }
        Ok(())
    }
    #[cfg(not(target_os = "windows"))]
    { let _ = (state, device_id, characteristic_uuid); Err("native GATT notifications are currently implemented for Windows only".into()) }
}

fn chrono_free_timestamp() -> String {
    format!("unix-ms:{}", std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap_or_default().as_millis())
}

fn main() {
    tauri::Builder::default()
        .manage(BleHostState::default())
        .invoke_handler(tauri::generate_handler![decode_message_native, session_save, session_load, ble_scan, ble_connect, ble_disconnect, ble_get_mtu, ble_gatt_read, ble_gatt_write, ble_gatt_subscribe, ble_gatt_unsubscribe])
        .run(tauri::generate_context!())
        .expect("error while running UDAS Studio");
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn session_payload_validation_accepts_valid_snapshot() {
        let payload = serde_json::json!({
            "schemaVersion": 1,
            "savedAt": "2026-12-14T00:00:00Z",
            "hexInput": "010203",
            "interactions": [],
            "events": []
        }).to_string();
        assert_eq!(validate_session_payload(&payload).unwrap(), "2026-12-14T00:00:00Z");
    }

    #[test]
    fn session_payload_validation_rejects_missing_fields_and_limits() {
        let missing = serde_json::json!({"schemaVersion":1,"savedAt":"2026-12-14T00:00:00Z"}).to_string();
        assert!(validate_session_payload(&missing).unwrap_err().contains("hexInput"));
        let oversized = serde_json::json!({
            "schemaVersion": 1,
            "savedAt": "2026-12-14T00:00:00Z",
            "hexInput": "x".repeat(1_000_001),
            "interactions": [],
            "events": []
        }).to_string();
        assert!(validate_session_payload(&oversized).unwrap_err().contains("hexInput exceeds"));
        let too_many = serde_json::json!({
            "schemaVersion": 1,
            "savedAt": "2026-12-14T00:00:00Z",
            "hexInput": "",
            "interactions": [],
            "events": vec![serde_json::json!({}); 501]
        }).to_string();
        assert!(validate_session_payload(&too_many).unwrap_err().contains("too many diagnostic"));
    }

    #[test]
    fn session_database_migrates_transactionally_to_v1() {
        let mut conn = rusqlite::Connection::open_in_memory().unwrap();
        migrate_session_db(&mut conn).unwrap();
        let version: i64 = conn.pragma_query_value(None, "user_version", |row| row.get(0)).unwrap();
        assert_eq!(version, SESSION_DB_SCHEMA_VERSION);
        let table_count: i64 = conn.query_row(
            "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='studio_sessions'",
            [], |row| row.get(0)
        ).unwrap();
        assert_eq!(table_count, 1);
        migrate_session_db(&mut conn).unwrap();
    }

    #[test]
    fn session_database_rejects_a_newer_schema_without_downgrade() {
        let mut conn = rusqlite::Connection::open_in_memory().unwrap();
        conn.pragma_update(None, "user_version", SESSION_DB_SCHEMA_VERSION + 1).unwrap();
        assert!(migrate_session_db(&mut conn).unwrap_err().contains("newer than supported"));
        let version: i64 = conn.pragma_query_value(None, "user_version", |row| row.get(0)).unwrap();
        assert_eq!(version, SESSION_DB_SCHEMA_VERSION + 1);
    }

    #[test]
    fn gatt_write_payload_respects_negotiated_att_mtu() {
        assert_eq!(gatt_write_payload_limit(23), 20);
        assert!(validate_gatt_write_payload(20, 23).is_ok());
        assert!(validate_gatt_write_payload(21, 23).unwrap_err().contains("permits at most 20"));
        assert_eq!(gatt_write_payload_limit(2), 0);
        assert!(validate_gatt_write_payload(1, 2).is_err());
    }

    #[test]
    fn c_reference_decodes_valid_event() {
        let result = decode_message_native(vec![1, 3, 0, 12, 0, 0, 0, 0, 0, 0, 0, 0]);
        assert!(result.ok);
        let message = result.message.unwrap();
        assert_eq!(message.message_type, "EVENT");
        assert_eq!(message.transaction_id, 0);
        assert!(message.fields.is_empty());
    }

    #[test]
    fn c_reference_rejects_unknown_critical_field() {
        let result = decode_message_native(vec![1, 1, 0, 12, 4, 0, 1, 0, 0, 0, 0, 0, 26, 128, 0, 0]);
        assert!(!result.ok);
        assert_eq!(result.status, "UNKNOWN_CRITICAL_FIELD");
    }

    #[test]
    fn c_reference_decodes_request_tlv() {
        let result = decode_message_native(vec![1, 1, 0, 12, 5, 0, 1, 0, 0, 0, 0, 0, 3, 128, 1, 0, 0x61]);
        assert!(result.ok);
        let message = result.message.unwrap();
        let field = &message.fields[0];
        assert_eq!(field.field_id, 3);
        assert!(field.critical);
        assert_eq!(field.value_hex, "61");
    }

    #[test]
    fn c_reference_matches_shared_structural_vectors() {
        let fixture: serde_json::Value =
            serde_json::from_str(include_str!("../../../tests/vectors/studio-structural-parity.json"))
                .expect("shared structural parity fixture must be valid JSON");
        for vector in fixture["vectors"].as_array().expect("vectors array") {
            let hex = vector["wire_hex"].as_str().expect("wire_hex");
            let bytes = hex.as_bytes().chunks_exact(2).map(|pair| {
                let text = std::str::from_utf8(pair).expect("hex is ASCII");
                u8::from_str_radix(text, 16).expect("wire_hex contains valid hex")
            }).collect::<Vec<_>>();
            let result = decode_message_native(bytes);
            let expected_valid = vector["valid"].as_bool().expect("valid boolean");
            assert_eq!(result.ok, expected_valid, "vector {}", vector["name"]);
            if expected_valid {
                assert_eq!(
                    result.message.as_ref().unwrap().message_type,
                    vector["message_type"].as_str().unwrap(),
                    "vector {} message type",
                    vector["name"]
                );
            } else if let Some(expected_status) = vector["status"].as_str() {
                assert_eq!(result.status, expected_status, "vector {}", vector["name"]);
            }
        }
    }
}
