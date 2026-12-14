#!/usr/bin/env python3
"""Validate one UDAS Device Model using the reference Python SDK."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "reference" / "python"))

from udas_sdk import DeviceModel, ProtocolError  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("device_model", type=Path, help="Path to a Device Model JSON file")
    parser.add_argument(
        "--schema",
        type=Path,
        default=ROOT / "schemas" / "device-model.schema.json",
        help="Device Model JSON Schema (defaults to the repository schema)",
    )
    args = parser.parse_args()

    try:
        model = DeviceModel.from_json(args.device_model.read_bytes(), args.schema)
    except (OSError, ProtocolError) as error:
        print(f"INVALID: {error}", file=sys.stderr)
        return 1

    identity = model.identity
    print("VALID Device Model")
    print(f"  model_id: {identity.get('model_id', '<not declared>')}")
    print(f"  device_type: {identity.get('device_type', '<not declared>')}")
    print(f"  model_version: {model.model_version}")
    print(f"  capabilities: {len(model.capabilities)}")
    print(f"  resources: {len(model.resources)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
