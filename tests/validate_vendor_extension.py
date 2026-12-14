#!/usr/bin/env python3
"""Semantic validation for UDAS Vendor Extension Packages."""
import argparse
import json
import re
import sys
from pathlib import Path

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

ROOT = Path(__file__).resolve().parents[1]
PACKAGE_SCHEMA = json.loads((ROOT / "schemas/vendor-extension-package.schema.json").read_text(encoding="utf-8"))
DEVICE_MODEL_SCHEMA = json.loads((ROOT / "schemas/device-model.schema.json").read_text(encoding="utf-8"))
SCHEMA_REGISTRY = Registry().with_resource(DEVICE_MODEL_SCHEMA["$id"], Resource.from_contents(DEVICE_MODEL_SCHEMA))
CORE_CAPABILITIES = {"org.udas.core.power": "1.0"}
NAMESPACE_RE = re.compile(r"^[a-z0-9]+(?:\.[a-z0-9_-]+)+$")



WIRE_TYPES = {
    "U8", "U16", "U32", "U64", "I8", "I16", "I32", "I64",
    "F32", "F64", "UTF8", "BYTES", "NESTED_TLV", "ARRAY", "UTF8_JSON",
}


def validate_wire_schema(schema, path="$"):
    """Validate UDAS-specific wire annotations in one JSON Schema tree."""
    errors = []
    if not isinstance(schema, dict):
        return [f"{path}: Schema must be an object"]
    logical_type = schema.get("type")
    wire_type = schema.get("x-udas-wire-type")
    if wire_type not in WIRE_TYPES:
        return [f"{path}: missing or unsupported x-udas-wire-type"]

    if logical_type == "object":
        if wire_type not in ("NESTED_TLV", "UTF8_JSON"):
            errors.append(f"{path}: object requires NESTED_TLV (UTF8_JSON is reserved for bootstrap model)")
        if wire_type == "UTF8_JSON":
            errors.append(f"{path}: UTF8_JSON is reserved for the core device-model bootstrap Property")
            return errors
        properties = schema.get("properties", {})
        seen = set()
        for name, child in properties.items():
            field_id = child.get("x-udas-member-id") if isinstance(child, dict) else None
            if not isinstance(field_id, int) or isinstance(field_id, bool) or not 1 <= field_id <= 0x7FFF:
                errors.append(f"{path}.properties.{name}: x-udas-member-id must be an integer in 1..0x7FFF")
            elif field_id in seen:
                errors.append(f"{path}.properties.{name}: duplicate x-udas-member-id {field_id} in object")
            else:
                seen.add(field_id)
            critical = child.get("x-udas-critical", True) if isinstance(child, dict) else True
            if not isinstance(critical, bool):
                errors.append(f"{path}.properties.{name}: x-udas-critical must be boolean")
            errors.extend(validate_wire_schema(child, f"{path}.properties.{name}"))
    elif logical_type == "array":
        if wire_type != "ARRAY":
            errors.append(f"{path}: array requires x-udas-wire-type ARRAY")
        max_items = schema.get("maxItems", schema.get("x-udas-max-items"))
        if not isinstance(max_items, int) or isinstance(max_items, bool) or max_items < 0:
            errors.append(f"{path}: array requires a finite non-negative maxItems")
        if not isinstance(schema.get("items"), dict):
            errors.append(f"{path}: array requires an items Schema")
        else:
            errors.extend(validate_wire_schema(schema["items"], f"{path}.items"))
    elif logical_type == "boolean":
        if wire_type != "U8" or schema.get("x-udas-false") != 0 or schema.get("x-udas-true") != 1:
            errors.append(f"{path}: boolean requires U8 with x-udas-false=0 and x-udas-true=1")
    elif logical_type == "string":
        is_bytes = schema.get("contentEncoding") == "base64"
        expected_wire = "BYTES" if is_bytes else "UTF8"
        if wire_type != expected_wire:
            errors.append(f"{path}: string requires x-udas-wire-type {expected_wire}")
        max_bytes = schema.get("x-udas-max-bytes")
        if not isinstance(max_bytes, int) or isinstance(max_bytes, bool) or max_bytes < 1:
            errors.append(f"{path}: string requires positive x-udas-max-bytes")
    elif logical_type in ("integer", "number"):
        numeric = {"U8", "U16", "U32", "U64", "I8", "I16", "I32", "I64", "F32", "F64"}
        if wire_type not in numeric:
            errors.append(f"{path}: numeric Schema requires an integer or floating wire type")
        if logical_type == "number" and wire_type in {"U8", "U16", "U32", "U64", "I8", "I16", "I32", "I64"} and "x-udas-scale" not in schema:
            errors.append(f"{path}: fixed-point number requires x-udas-scale")
    elif logical_type == "null":
        errors.append(f"{path}: implicit Null is not supported by the base profile")
    elif logical_type is None:
        errors.append(f"{path}: explicit JSON Schema type is required for wire encoding")
    return errors


def validate_package(package):
    errors = []
    Draft202012Validator.check_schema(PACKAGE_SCHEMA)
    errors.extend(f"$.{'.'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}"
                  for e in Draft202012Validator(PACKAGE_SCHEMA, registry=SCHEMA_REGISTRY).iter_errors(package))
    if errors:
        return errors

    namespace = package["vendor_namespace"]
    model = package["device_model"]
    if not NAMESPACE_RE.fullmatch(namespace):
        errors.append("$.vendor_namespace: invalid reverse-domain namespace")
    if model["identity"]["vendor_id"] != namespace:
        errors.append("$.device_model.identity.vendor_id: must equal vendor_namespace")

    capabilities = model["capabilities"]
    cap_ids = [c["capability_id"] for c in capabilities]
    if len(cap_ids) != len(set(cap_ids)):
        errors.append("$.device_model.capabilities: duplicate capability_id")
    for i, capability in enumerate(capabilities):
        cap_id = capability["capability_id"]
        if cap_id in CORE_CAPABILITIES:
            if capability["version"] != CORE_CAPABILITIES[cap_id]:
                errors.append(f"$.device_model.capabilities[{i}].version: unsupported UDAS core capability version")
        elif not cap_id.startswith(namespace + "."):
            errors.append(f"$.device_model.capabilities[{i}].capability_id: must be inside vendor namespace or a registered UDAS core capability")

    resources = model["resources"]
    resource_ids = [r["resource_id"] for r in resources]
    if len(resource_ids) != len(set(resource_ids)):
        errors.append("$.device_model.resources: duplicate resource_id")
    for i, resource in enumerate(resources):
        refs = resource.get("capability_refs", [])
        if not refs:
            errors.append(f"$.device_model.resources[{i}].capability_refs: at least one capability reference is required")
        if len(refs) != len(set(refs)):
            errors.append(f"$.device_model.resources[{i}].capability_refs: duplicate capability reference")
        for j, capability_ref in enumerate(refs):
            if capability_ref not in cap_ids:
                errors.append(f"$.device_model.resources[{i}].capability_refs[{j}]: unknown capability reference {capability_ref!r}")
        for key in ("value_schema", "input_schema", "result_schema", "progress_schema", "payload_schema"):
            if key in resource:
                try:
                    Draft202012Validator.check_schema(resource[key])
                except Exception as exc:
                    errors.append(f"$.device_model.resources[{i}].{key}: invalid JSON Schema: {exc}")
                errors.extend(validate_wire_schema(resource[key], f"$.device_model.resources[{i}].{key}"))
        for ref_group in ("preconditions", "effects"):
            for j, ref in enumerate(resource.get(ref_group, [])):
                if ref["resource_id"] not in resource_ids:
                    errors.append(f"$.device_model.resources[{i}].{ref_group}[{j}].resource_id: unknown resource reference {ref['resource_id']!r}")
        if resource.get("kind") == "event" and resource.get("reliability") == "replayable":
            if not resource.get("replay_supported", False):
                errors.append(f"$.device_model.resources[{i}]: replayable event must set replay_supported=true")
            if not (resource.get("retention_count", 0) > 0 or resource.get("retention_ms", 0) > 0):
                errors.append(f"$.device_model.resources[{i}]: replayable event must declare positive retention")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", nargs="?", default="examples/vendor-extension-climate.json")
    args = parser.parse_args()
    package = json.loads(Path(args.package).read_text(encoding="utf-8"))
    errors = validate_package(package)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print(f"Valid UDAS Vendor Extension Package: {args.package}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
