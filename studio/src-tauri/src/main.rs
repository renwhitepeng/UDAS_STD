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

fn main() {
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![decode_message_native])
        .run(tauri::generate_context!())
        .expect("error while running UDAS Studio");
}

#[cfg(test)]
mod tests {
    use super::*;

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
