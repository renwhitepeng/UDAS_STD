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
        for ref_group in ("preconditions", "effects"):
            for j, ref in enumerate(resource.get(ref_group, [])):
                if ref["resource_id"] not in resource_ids:
                    errors.append(f"$.device_model.resources[{i}].{ref_group}[{j}].resource_id: unknown resource reference {ref['resource_id']!r}")
        if resource.get("kind") == "operation":
            if resource.get("execution") == "asynchronous" and resource.get("request_token_required") is False:
                errors.append(f"$.device_model.resources[{i}]: asynchronous operation must require a request token")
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
