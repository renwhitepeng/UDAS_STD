"""Deterministic runtime compatibility evaluation for UDAS packages."""
from __future__ import annotations

import re

from .codec import ProtocolError


_VERSION = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$")


def _parse_version(value):
    match = _VERSION.fullmatch(str(value))
    if not match:
        raise ProtocolError(f"invalid semantic version {value!r}")
    core = tuple(int(match.group(index)) for index in (1, 2, 3))
    prerelease = match.group(4)
    identifiers = tuple(prerelease.split(".")) if prerelease else ()
    return core, identifiers


def _compare_versions(left, right):
    left_core, left_pre = _parse_version(left)
    right_core, right_pre = _parse_version(right)
    if left_core != right_core:
        return (left_core > right_core) - (left_core < right_core)
    if not left_pre and not right_pre:
        return 0
    if not left_pre:
        return 1
    if not right_pre:
        return -1
    for a, b in zip(left_pre, right_pre):
        if a == b:
            continue
        if a.isdigit() and b.isdigit():
            return (int(a) > int(b)) - (int(a) < int(b))
        if a.isdigit() != b.isdigit():
            return -1 if a.isdigit() else 1
        return (a > b) - (a < b)
    return (len(left_pre) > len(right_pre)) - (len(left_pre) < len(right_pre))


def _matches_range(version, expression):
    """Support exact versions and comma-separated SemVer comparator conjunctions."""
    expression = expression.strip()
    if not expression:
        return True
    for clause in expression.split(","):
        clause = clause.strip()
        match = re.fullmatch(r"(>=|>|<=|<|==|=)?\s*(.+)", clause)
        if not match:
            raise ProtocolError(f"unsupported compatibility range {expression!r}")
        operator = match.group(1) or "=="
        comparison = _compare_versions(version, match.group(2))
        if not {
            ">=": comparison >= 0,
            ">": comparison > 0,
            "<=": comparison <= 0,
            "<": comparison < 0,
            "==": comparison == 0,
            "=": comparison == 0,
        }[operator]:
            return False
    return True


def evaluate_package_compatibility(package, runtime):
    """Return COMPATIBLE, INCOMPATIBLE or INDETERMINATE with per-field evidence.

    runtime keys: sdk_version, profile_id, profile_version, protocol_version,
    platform, transport, firmware_version, capabilities.
    """
    if not isinstance(runtime, dict):
        raise ProtocolError("runtime compatibility input must be an object")
    manifest = package.manifest
    checks = []

    def check(name, expected, actual, comparator):
        if actual is None:
            checks.append({"name": name, "status": "INDETERMINATE",
                           "expected": expected, "actual": None})
            return
        passed = comparator(expected, actual)
        checks.append({"name": name, "status": "PASS" if passed else "FAIL",
                       "expected": expected, "actual": actual})

    sdk = manifest["sdk_compatibility"]
    check("sdk_version", sdk, runtime.get("sdk_version"),
          lambda expected, actual: (
              _compare_versions(actual, expected["minimum_sdk_version"]) >= 0
              and (expected.get("maximum_sdk_exclusive") is None
                   or _compare_versions(actual, expected["maximum_sdk_exclusive"]) < 0)
          ))
    udas = manifest["udas"]
    for field in ("profile_id", "profile_version", "protocol_version"):
        check(field, udas[field], runtime.get(field), lambda expected, actual: expected == actual)

    required = set(sdk.get("required_capabilities", []))
    if required:
        actual_caps = runtime.get("capabilities")
        check("required_capabilities", sorted(required), actual_caps,
              lambda expected, actual: set(expected).issubset(set(actual)))

    compatibility = {}
    entrypoint = manifest["entrypoints"].get("compatibility")
    if entrypoint:
        import json
        try:
            compatibility = json.loads(package.artifacts[entrypoint].decode("utf-8"))
        except (KeyError, UnicodeDecodeError, ValueError) as exc:
            raise ProtocolError("package compatibility artifact is invalid") from exc

    for field in ("platform", "transport"):
        supported = compatibility.get(field + "s")
        if supported:
            check(field, supported, runtime.get(field),
                  lambda expected, actual: actual in expected)

    firmware_rule = manifest["product"].get("firmware_compatibility") or compatibility.get("firmware_compatibility")
    if firmware_rule:
        check("firmware_version", firmware_rule, runtime.get("firmware_version"),
              lambda expected, actual: _matches_range(actual, expected))

    statuses = {item["status"] for item in checks}
    overall = "INCOMPATIBLE" if "FAIL" in statuses else (
        "INDETERMINATE" if "INDETERMINATE" in statuses else "COMPATIBLE"
    )
    return {"status": overall, "checks": checks}
