"""UDAS Integration Package loader and in-memory package registry.

Unsigned packages are accepted only when explicitly enabled by the caller.
Cryptographic signature verification is intentionally not claimed by this MVP.
"""
from __future__ import annotations

import hashlib
import json
import re
import stat
import zipfile
from pathlib import Path, PurePosixPath

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

from .codec import ProtocolError
from .device_model import DeviceModel

ROOT = Path(__file__).resolve().parents[3]
MAX_FILES = 256
MAX_TOTAL_SIZE = 32 * 1024 * 1024
MAX_FILE_SIZE = 8 * 1024 * 1024
MAX_COMPRESSION_RATIO = 100
_VALIDATION_TOKEN = object()


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ProtocolError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _json_object(payload: bytes, label: str) -> dict:
    try:
        value = json.loads(payload.decode("utf-8"), object_pairs_hook=_unique_pairs)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProtocolError(f"{label}: invalid UTF-8 JSON") from exc
    if not isinstance(value, dict):
        raise ProtocolError(f"{label}: JSON root must be an object")
    return value


def _safe_path(name: str) -> str:
    if not name or "\x00" in name or "\\" in name or ":" in name:
        raise ProtocolError(f"unsafe package path {name!r}")
    path = PurePosixPath(name)
    if path.is_absolute() or any(part in ("", ".", "..") for part in path.parts):
        raise ProtocolError(f"unsafe package path {name!r}")
    if path.as_posix() != name or name.startswith("/"):
        raise ProtocolError(f"non-canonical package path {name!r}")
    return name


class IntegrationPackage:
    """An immutable-in-practice, validated package loaded from a .uip archive."""

    def __init__(self, manifest, device_model, artifacts, trust_status, *, _validation_token=None):
        self.manifest = manifest
        self.device_model = device_model
        self.artifacts = dict(artifacts)
        self.trust_status = trust_status
        self.package_id = manifest["package_id"]
        self.package_version = manifest["package_version"]
        self._validation_token = _validation_token
        self._validated = _validation_token is _VALIDATION_TOKEN
        self._integrity_digest = self._calculate_integrity_digest() if self._validated else None

    def _calculate_integrity_digest(self):
        snapshot = {
            "manifest": self.manifest,
            "device_model": self.device_model.document,
            "artifacts": {name: hashlib.sha256(payload).hexdigest()
                          for name, payload in sorted(self.artifacts.items())},
            "trust_status": self.trust_status,
            "package_id": self.package_id,
            "package_version": self.package_version,
        }
        encoded = json.dumps(snapshot, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    def assert_validated(self):
        if self._validation_token is not _VALIDATION_TOKEN or not self._validated or self._integrity_digest is None:
            raise ProtocolError("UIP package was not created by the validating loader")
        if self._calculate_integrity_digest() != self._integrity_digest:
            raise ProtocolError("validated UIP package contents were modified after loading")
        return self

    @classmethod
    def from_file(
        cls,
        package_path,
        *,
        allow_unsigned=False,
        manifest_schema_path=None,
        device_model_schema_path=None,
    ):
        package_path = Path(package_path)
        manifest_schema_path = Path(manifest_schema_path or ROOT / "schemas" / "udas-integration-package.schema.json")
        device_model_schema_path = Path(device_model_schema_path or ROOT / "schemas" / "device-model.schema.json")

        try:
            archive = zipfile.ZipFile(package_path, "r")
        except (OSError, zipfile.BadZipFile) as exc:
            raise ProtocolError(f"cannot open UIP archive: {exc}") from exc

        contents = {}
        with archive:
            infos = archive.infolist()
            files = [item for item in infos if not item.is_dir()]
            if len(files) > MAX_FILES:
                raise ProtocolError("UIP archive contains too many files")
            total_size = 0
            for info in infos:
                if info.is_dir():
                    _safe_path(info.filename.rstrip("/"))
                    continue
                name = _safe_path(info.filename)
                if name in contents:
                    raise ProtocolError(f"duplicate UIP archive entry {name!r}")
                mode = (info.external_attr >> 16) & 0xFFFF
                if stat.S_ISLNK(mode):
                    raise ProtocolError(f"symbolic link is not allowed: {name}")
                if info.flag_bits & 0x1:
                    raise ProtocolError(f"encrypted ZIP entry is not supported: {name}")
                if info.file_size > (512 * 1024 if name == "manifest.json" else MAX_FILE_SIZE):
                    raise ProtocolError(f"UIP entry exceeds size limit: {name}")
                total_size += info.file_size
                if total_size > MAX_TOTAL_SIZE:
                    raise ProtocolError("UIP archive exceeds total uncompressed size limit")
                if info.file_size and info.compress_size == 0:
                    raise ProtocolError(f"invalid compressed entry: {name}")
                if info.compress_size and info.file_size / info.compress_size > MAX_COMPRESSION_RATIO:
                    raise ProtocolError(f"compression ratio exceeds limit: {name}")
            if "manifest.json" not in {item.filename for item in files}:
                raise ProtocolError("UIP manifest.json is missing")
            bad_entry = archive.testzip()
            if bad_entry:
                raise ProtocolError(f"UIP ZIP CRC check failed: {bad_entry}")
            for info in files:
                contents[info.filename] = archive.read(info.filename)

        manifest = _json_object(contents["manifest.json"], "manifest.json")
        manifest_schema = _json_object(manifest_schema_path.read_bytes(), "UIP manifest schema")
        Draft202012Validator.check_schema(manifest_schema)
        errors = list(Draft202012Validator(
            manifest_schema, format_checker=FormatChecker()
        ).iter_errors(manifest))
        if errors:
            raise ProtocolError("invalid UIP manifest: " + "; ".join(error.message for error in errors))

        artifact_by_path = {}
        for artifact in manifest["artifacts"]:
            name = _safe_path(artifact["path"])
            if name == "manifest.json" or name.startswith("signatures/"):
                raise ProtocolError(f"reserved UIP artifact path {name!r}")
            if name in artifact_by_path:
                raise ProtocolError(f"duplicate UIP artifact {name!r}")
            artifact_by_path[name] = artifact

        signature_path = "signatures/manifest.sig"
        expected = {"manifest.json", *artifact_by_path.keys()}
        has_signature = signature_path in contents
        if has_signature:
            expected.add(signature_path)
        if set(contents) != expected:
            missing = sorted(expected - set(contents))
            extra = sorted(set(contents) - expected)
            raise ProtocolError(f"UIP file set mismatch; missing={missing}, extra={extra}")

        for name, artifact in artifact_by_path.items():
            payload = contents[name]
            if len(payload) != artifact["size"]:
                raise ProtocolError(f"{name}: artifact size mismatch")
            if hashlib.sha256(payload).hexdigest() != artifact["sha256"]:
                raise ProtocolError(f"{name}: artifact SHA-256 mismatch")

        for key, name in manifest["entrypoints"].items():
            if name not in artifact_by_path:
                raise ProtocolError(f"UIP entrypoint {key!r} is not a declared artifact")

        model_document = _json_object(contents[manifest["entrypoints"]["device_model"]], "Device Model")
        model = DeviceModel.from_json(model_document, device_model_schema_path)
        if model.identity["vendor_id"] != manifest["publisher"]["vendor_id"]:
            raise ProtocolError("Device Model vendor_id does not match UIP publisher")

        if "vendor_extension" in manifest["entrypoints"]:
            ves = _json_object(contents[manifest["entrypoints"]["vendor_extension"]], "Vendor Extension")
            ves_schema_path = ROOT / "schemas" / "vendor-extension-package.schema.json"
            ves_schema = _json_object(ves_schema_path.read_bytes(), "VES schema")
            device_schema = _json_object(device_model_schema_path.read_bytes(), "Device Model schema")
            schema_registry = Registry().with_resource(
                device_schema["$id"], Resource.from_contents(device_schema)
            )
            Draft202012Validator.check_schema(ves_schema)
            ves_errors = list(Draft202012Validator(
                ves_schema, registry=schema_registry, format_checker=FormatChecker()
            ).iter_errors(ves))
            if ves_errors:
                raise ProtocolError("invalid Vendor Extension: " + "; ".join(error.message for error in ves_errors))
            if ves.get("device_model") != model.document:
                raise ProtocolError("Vendor Extension Device Model does not match UIP Device Model")
            if ves.get("vendor_namespace") != manifest["publisher"]["vendor_id"]:
                raise ProtocolError("Vendor Extension namespace does not match UIP publisher")
            if ves.get("package_id") != manifest["package_id"]:
                raise ProtocolError("Vendor Extension package_id does not match UIP package_id")
            namespace = ves["vendor_namespace"]
            if not re.fullmatch(r"[a-z0-9]+(?:\.[a-z0-9_-]+)+", namespace):
                raise ProtocolError("Vendor Extension namespace is not a valid reverse-domain identifier")
            core_capabilities = {"org.udas.core.power": "1.0"}
            for capability_id, capability in model.capabilities.items():
                if capability_id in core_capabilities:
                    if capability["version"] != core_capabilities[capability_id]:
                        raise ProtocolError(f"unsupported UDAS core capability version: {capability_id}")
                elif not capability_id.startswith(namespace + "."):
                    raise ProtocolError(f"Vendor Extension capability is outside its namespace: {capability_id}")
            known_resources = set(model.resources)
            for resource_id, resource in model.resources.items():
                for group in ("preconditions", "effects"):
                    for reference in resource.get(group, []):
                        if reference["resource_id"] not in known_resources:
                            raise ProtocolError(
                                f"{resource_id}: {group} references unknown resource {reference['resource_id']!r}"
                            )
                if resource.get("kind") == "event" and resource.get("reliability") == "replayable":
                    if not resource.get("replay_supported", False):
                        raise ProtocolError(f"{resource_id}: replayable Event must set replay_supported=true")
                    if not (resource.get("retention_count", 0) > 0 or resource.get("retention_ms", 0) > 0):
                        raise ProtocolError(f"{resource_id}: replayable Event must declare positive retention")

        for key in ("protocol_profile", "integration_defaults", "compatibility"):
            _json_object(contents[manifest["entrypoints"][key]], manifest["entrypoints"][key])

        if manifest["trust"]["signature_required"] or has_signature:
            raise ProtocolError(
                "UIP signature verification is not implemented; signed packages are not trusted by this SDK MVP"
            )
        if not allow_unsigned:
            raise ProtocolError("unsigned UIP package rejected by trust policy (allow_unsigned=False)")

        artifact_contents = {name: contents[name] for name in artifact_by_path}
        return cls(manifest, model, artifact_contents, "UNSIGNED", _validation_token=_VALIDATION_TOKEN)


class PackageRegistry:
    """In-memory package registry; persistence and upgrade transactions are future work."""

    def __init__(self, *, allow_unsigned=False):
        self.allow_unsigned = allow_unsigned
        self._packages = {}

    def install(self, package: IntegrationPackage):
        if not isinstance(package, IntegrationPackage):
            raise ProtocolError("PackageRegistry.install requires a validated IntegrationPackage")
        package.assert_validated()
        if package.trust_status == "UNSIGNED" and not self.allow_unsigned:
            raise ProtocolError("PackageRegistry trust policy rejects unsigned packages")
        key = (package.package_id, package.package_version)
        if key in self._packages:
            raise ProtocolError(f"UIP package already installed: {key[0]}@{key[1]}")
        self._packages[key] = package
        return package

    def get(self, package_id, package_version):
        try:
            return self._packages[(package_id, package_version)]
        except KeyError as exc:
            raise ProtocolError(f"UIP package not installed: {package_id}@{package_version}") from exc

    def list_installed(self):
        return list(self._packages.values())

    def uninstall(self, package_id, package_version):
        key = (package_id, package_version)
        if key not in self._packages:
            raise ProtocolError(f"UIP package not installed: {package_id}@{package_version}")
        return self._packages.pop(key)
