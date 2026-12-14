#!/usr/bin/env python3
"""Validate UDAS protocol identifier registry invariants."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = ROOT / "schemas" / "field-registry.json"
DOC_PATH = ROOT / "docs" / "17-field-and-control-registry.md"


def fail(message: str) -> None:
    raise SystemExit(f"registry validation failed: {message}")


def main() -> None:
    registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    document = DOC_PATH.read_text(encoding="utf-8")

    if registry.get("registry_version") != "0.2.0-draft.4":
        fail("unexpected registry_version")
    if registry.get("control_opcode_encoding") != "U16_LE":
        fail("CONTROL_OPCODE must be U16_LE")

    fields = registry.get("fields", [])
    field_ids = [item["field_id"] for item in fields]
    if len(field_ids) != len(set(field_ids)):
        fail("duplicate Field ID")
    if any(not 1 <= value <= 0x3FFF for value in field_ids):
        fail("standard Field ID outside 0x0001-0x3FFF")
    field_encoding = registry.get("field_id_encoding", {})
    if field_encoding.get("field_id_0x7FFF") != "reserved":
        fail("Field ID 0x7FFF must be reserved")
    if field_encoding.get("nested_member_range") != "0x0001-0x7FFE":
        fail("nested member IDs must use the shared 0x0001-0x7FFE range")

    opcode_field = next((item for item in fields if item["field_id"] == 1), None)
    if not opcode_field or opcode_field.get("name") != "CONTROL_OPCODE":
        fail("Field ID 0x0001 must be CONTROL_OPCODE")
    if opcode_field.get("value_encoding") != "U16":
        fail("CONTROL_OPCODE field value must be U16")

    opcodes = registry.get("control_opcodes", [])
    opcode_values = [item["value"] for item in opcodes]
    opcode_names = [item["name"] for item in opcodes]
    if len(opcode_values) != len(set(opcode_values)):
        fail("duplicate CONTROL_OPCODE value")
    if len(opcode_names) != len(set(opcode_names)):
        fail("duplicate CONTROL_OPCODE name")
    if any(not 1 <= value <= 0x3FFF for value in opcode_values):
        fail("standard CONTROL_OPCODE outside 0x0001-0x3FFF")
    if any(item.get("encoding") != "U16_LE" for item in opcodes):
        fail("every CONTROL_OPCODE must declare U16_LE encoding")
    if any(item.get("status") != "proposal" for item in opcodes):
        fail("unfrozen opcodes must be marked proposal")

    opcodes_by_name = {item["name"]: item for item in opcodes}
    if set(opcodes_by_name) != {"SESSION_HELLO", "SESSION_ACCEPT", "SESSION_REJECT"}:
        fail("only the three optional session handshake opcodes may remain registered")
    advanced_names = {
        "CAPABILITY_READ", "CAPABILITY_DATA", "EVENT_ACK", "EVENT_REPLAY",
        "OPERATION_STATUS", "FLOW_CONTROL", "SESSION_CLOSE",
    }
    if advanced_names.intersection(opcodes_by_name):
        fail("advanced CONTROL proposals must remain unallocated until separately specified")
    scoped_fields = {item["field_id"]: item.get("profile_scope") for item in fields}
    if any(scoped_fields.get(field_id) != "optional_explicit_handshake_only" for field_id in range(16, 23)):
        fail("CONTROL fields 0x0010-0x0016 must be scoped to optional explicit handshake")
    if scoped_fields.get(23) != "optional_event_ack_extension_only":
        fail("EVENT_ACK_SEQUENCE must be scoped to an optional event reliability extension")

    for item in opcodes:
        if item["name"] not in document or f"0x{item['value']:04X}" not in document:
            fail(f"document missing opcode {item['name']}")

    required_spaces = {
        "message_type", "control_opcode", "field_id", "resource_kind",
        "resource_id", "capability_id", "transaction_id", "request_token",
        "operation_instance_id",
    }
    if set(registry.get("identifier_spaces", {})) != required_spaces:
        fail("identifier_spaces must declare all and only the nine governed spaces")

    if "product business functions" not in " ".join(registry.get("notes", [])).lower():
        fail("registry notes must state business functions are not CONTROL_OPCODEs")
    if "0x0001-0x3FFF" not in registry.get("control_opcode_range", {}).get("standard", ""):
        fail("standard CONTROL_OPCODE range missing")

    event_payload = next((item for item in fields if item["field_id"] == 25), None)
    if not event_payload or event_payload.get("name") != "EVENT_PAYLOAD" or event_payload.get("allowed_messages") != ["EVENT"]:
        fail("Field ID 0x0019 must be EVENT_PAYLOAD for EVENT messages")
    if registry.get("minimum_profile_disposition", {}).get("baseline_control_opcodes") != []:
        fail("baseline must not require CONTROL opcodes")
    if "org.udas.core.device_model" not in registry.get("minimum_profile_disposition", {}).get("model_discovery", ""):
        fail("model discovery must use the well-known model Property")


    # Keep the hand-written C decoder field/message mask synchronized with
    # the machine-readable registry without introducing code generation.
    codec_source = (ROOT / "reference" / "c" / "src" / "udas_codec.c").read_text(encoding="utf-8")
    mask_blocks = re.findall(r"((?:case\s+\d+u:\s*)+)return\s+(0x[0-9A-Fa-f]+)u;", codec_source)
    c_masks = {}
    for labels, mask_text in mask_blocks:
        mask = int(mask_text, 16)
        for field_text in re.findall(r"case\s+(\d+)u:", labels):
            c_masks[int(field_text)] = mask
    message_bits = {"REQUEST": 0x01, "RESPONSE": 0x02, "EVENT": 0x04, "CONTROL": 0x08}
    expected_masks = {
        item["field_id"]: sum(message_bits[name] for name in item["allowed_messages"])
        for item in fields
    }
    if c_masks != expected_masks:
        fail(f"C field/message masks differ from registry: C={c_masks}, registry={expected_masks}")

    print(
        f"validated {len(fields)} Field IDs, {len(opcodes)} CONTROL_OPCODEs, "
        "and 9 identifier spaces"
    )


if __name__ == "__main__":
    main()
