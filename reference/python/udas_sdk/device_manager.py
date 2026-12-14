"""Platform-neutral discovery normalization, UIP resolution and runtime management."""
from __future__ import annotations

from dataclasses import dataclass, field
from threading import RLock
from typing import Callable, Iterable

from .codec import ProtocolError
from .compatibility import evaluate_package_compatibility
from .runtime import DeviceRuntime
from .diagnostics import TracingTransportAdapter


@dataclass(frozen=True)
class DeviceDescriptor:
    """Normalized facts reported by a trusted platform discovery adapter.

    Identity and compatibility facts are observations from the local platform /
    device bootstrap path, never values inferred from a UIP package.
    """
    device_id: str
    vendor_id: str
    model_id: str
    platform: str
    transport: str
    profile_id: str
    profile_version: str
    protocol_version: str
    model_number: str | None = None
    firmware_version: str | None = None
    capabilities: tuple[str, ...] | None = None
    device_type: str | None = None
    display_name: str | None = None
    metadata: dict = field(default_factory=dict, compare=False)

    def __post_init__(self):
        required = (
            "device_id", "vendor_id", "model_id", "platform", "transport",
            "profile_id", "profile_version", "protocol_version",
        )
        for name in required:
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ProtocolError(f"device descriptor {name} must be a non-empty string")
        if self.model_number is not None and (not isinstance(self.model_number, str) or not self.model_number.strip()):
            raise ProtocolError("device model_number must be a non-empty string when provided")
        if self.capabilities is not None:
            if isinstance(self.capabilities, (str, bytes)) or any(
                not isinstance(item, str) or not item for item in self.capabilities
            ):
                raise ProtocolError("device capabilities must be a sequence of non-empty strings")

    @classmethod
    def from_mapping(cls, value):
        if isinstance(value, cls):
            return value
        if not isinstance(value, dict):
            raise ProtocolError("discovery result must be a DeviceDescriptor or object")
        allowed = {
            "device_id", "vendor_id", "model_id", "model_number", "platform", "transport",
            "profile_id", "profile_version", "protocol_version",
            "firmware_version", "capabilities", "device_type", "display_name", "metadata",
        }
        unknown = set(value) - allowed
        if unknown:
            raise ProtocolError(f"unknown device descriptor fields: {sorted(unknown)}")
        data = dict(value)
        if data.get("capabilities") is not None:
            if not isinstance(data["capabilities"], (list, tuple)):
                raise ProtocolError("device capabilities must be an array")
            data["capabilities"] = tuple(data["capabilities"])
        return cls(**data)

    def compatibility_facts(self, sdk_version, sdk_capabilities=None):
        return {
            "sdk_version": sdk_version,
            "profile_id": self.profile_id,
            "profile_version": self.profile_version,
            "protocol_version": self.protocol_version,
            "platform": self.platform,
            "transport": self.transport,
            "firmware_version": self.firmware_version,
            "capabilities": list(sdk_capabilities) if sdk_capabilities is not None else None,
        }


class DeviceDiscovery:
    """Normalize results from a platform-owned scanner callback."""

    def __init__(self, scanner: Callable, *, trace=None):
        if not callable(scanner):
            raise ProtocolError("scanner must be callable")
        self._scanner = scanner
        self.trace = trace

    def scan(self, *, timeout=10.0):
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0:
            raise ProtocolError("scan timeout must be positive")
        if self.trace is not None:
            self.trace.record("DISCOVERY", "SCAN", outcome="STARTED")
        try:
            raw_devices = self._scanner(timeout=timeout)
        except Exception as exc:
            if self.trace is not None:
                self.trace.record("DISCOVERY", "SCAN", outcome="ERROR", detail=str(exc))
            raise
        if raw_devices is None:
            if self.trace is not None:
                self.trace.record("DISCOVERY", "SCAN", outcome="COMPLETED", detail="0 devices")
            return []
        if not isinstance(raw_devices, Iterable) or isinstance(raw_devices, (str, bytes, dict)):
            raise ProtocolError("scanner must return an iterable of device descriptors")
        devices = []
        seen = set()
        for raw in raw_devices:
            descriptor = DeviceDescriptor.from_mapping(raw)
            if descriptor.device_id in seen:
                continue
            seen.add(descriptor.device_id)
            devices.append(descriptor)
        if self.trace is not None:
            self.trace.record("DISCOVERY", "SCAN", outcome="COMPLETED", detail=f"{len(devices)} devices")
        return devices


@dataclass(frozen=True)
class PackageResolution:
    package: object
    compatibility: dict


class PackageResolver:
    """Resolve a device identity to one explicitly active, compatible UIP version.

    It never picks the newest version implicitly. Multiple matching package IDs
    are treated as ambiguous rather than guessed.
    """

    def __init__(self, registry, *, sdk_version, sdk_capabilities=None):
        self.registry = registry
        self.sdk_version = sdk_version
        if sdk_capabilities is not None and (
            not isinstance(sdk_capabilities, (list, tuple))
            or any(not isinstance(item, str) or not item for item in sdk_capabilities)
        ):
            raise ProtocolError("sdk_capabilities must be a sequence of non-empty strings")
        self.sdk_capabilities = tuple(sdk_capabilities) if sdk_capabilities is not None else None

    def resolve(self, descriptor: DeviceDescriptor):
        descriptor = DeviceDescriptor.from_mapping(descriptor)
        matches = []
        for package in self.registry.list_installed():
            package.assert_validated()
            manifest = package.manifest
            product = manifest["product"]
            if manifest["publisher"]["vendor_id"] != descriptor.vendor_id:
                continue
            package_identity = package.device_model.identity
            if package_identity["vendor_id"] != descriptor.vendor_id:
                continue
            if package_identity["model_id"] != descriptor.model_id:
                continue
            if descriptor.model_number is not None and descriptor.model_number not in product["model_numbers"]:
                continue
            matches.append(package)

        if not matches:
            raise ProtocolError(
                f"no installed UIP matches vendor/model {descriptor.vendor_id}/{descriptor.model_id}"
            )
        package_ids = {item.package_id for item in matches}
        if len(package_ids) != 1:
            raise ProtocolError(
                "device identity matches multiple UIP package IDs; explicit package selection is required"
            )

        package_id = next(iter(package_ids))
        try:
            active = self.registry.get_active(package_id)
        except ProtocolError as exc:
            raise ProtocolError(
                f"matching UIP package {package_id} has no explicitly activated version"
            ) from exc

        if active not in matches:
            raise ProtocolError("active UIP version does not declare this device model")
        result = evaluate_package_compatibility(active, descriptor.compatibility_facts(self.sdk_version, self.sdk_capabilities))
        if result["status"] != "COMPATIBLE":
            raise ProtocolError(
                f"active UIP package is not compatible ({result['status']}): {result['checks']}"
            )
        return PackageResolution(active, result)


class RuntimeManager:
    """Own multiple DeviceRuntime instances with explicit package/compatibility gates."""

    def __init__(
        self,
        registry,
        transport_factory: Callable,
        *,
        model_schema,
        sdk_version,
        runtime_factory=DeviceRuntime,
        trace=None,
        sdk_capabilities=None,
    ):
        if not callable(transport_factory) or not callable(runtime_factory):
            raise ProtocolError("transport_factory and runtime_factory must be callable")
        if not isinstance(sdk_version, str) or not sdk_version:
            raise ProtocolError("sdk_version must be a non-empty string")
        self.registry = registry
        self.resolver = PackageResolver(registry, sdk_version=sdk_version, sdk_capabilities=sdk_capabilities)
        self.transport_factory = transport_factory
        self.runtime_factory = runtime_factory
        self.model_schema = model_schema
        self.sdk_version = sdk_version
        self.trace = trace
        self._lock = RLock()
        self._runtimes = {}
        self._connecting = set()

    def connect(self, descriptor: DeviceDescriptor, *, timeout=10.0):
        descriptor = DeviceDescriptor.from_mapping(descriptor)
        with self._lock:
            if descriptor.device_id in self._runtimes or descriptor.device_id in self._connecting:
                raise ProtocolError(f"device is already connected or connecting: {descriptor.device_id}")
            self._connecting.add(descriptor.device_id)
        runtime = None
        if self.trace is not None:
            self.trace.record("RUNTIME", "CONNECT", device_id=descriptor.device_id, outcome="REQUESTED")
        try:
            resolution = self.resolver.resolve(descriptor)
            transport = self.transport_factory(descriptor)
            if self.trace is not None:
                transport = TracingTransportAdapter(transport, self.trace, device_id=descriptor.device_id)
            runtime_kwargs = {"model_schema": self.model_schema}
            if self.trace is not None:
                runtime_kwargs["trace"] = self.trace
            runtime = self.runtime_factory(transport, **runtime_kwargs)
            model = runtime.connect(
                descriptor.device_id,
                timeout=timeout,
                integration_package=resolution.package,
            )
            identity = model.document.get("identity", {})
            if identity.get("vendor_id") != descriptor.vendor_id or identity.get("model_id") != descriptor.model_id:
                raise ProtocolError("bootstrapped device identity does not match discovery descriptor")
            with self._lock:
                self._runtimes[descriptor.device_id] = runtime
            if self.trace is not None:
                self.trace.record("RUNTIME", "READY", device_id=descriptor.device_id,
                                  outcome="SUCCESS", detail=f"{resolution.package.package_id}@{resolution.package.package_version}")
            return runtime
        except Exception as exc:
            if self.trace is not None:
                self.trace.record("RUNTIME", "CONNECT_FAILED", device_id=descriptor.device_id,
                                  outcome="ERROR", detail=str(exc))
            if runtime is not None:
                try:
                    runtime.disconnect()
                except Exception:
                    pass
            raise
        finally:
            with self._lock:
                self._connecting.discard(descriptor.device_id)

    def get(self, device_id):
        with self._lock:
            runtime = self._runtimes.get(device_id)
            if runtime is None:
                raise ProtocolError(f"device runtime is not managed: {device_id}")
            return runtime

    def list_connected(self):
        with self._lock:
            return dict(self._runtimes)

    def disconnect(self, device_id):
        with self._lock:
            runtime = self._runtimes.pop(device_id, None)
        if runtime is None:
            return False
        try:
            runtime.disconnect()
        finally:
            if self.trace is not None:
                self.trace.record("RUNTIME", "CLOSED", device_id=device_id, outcome="DISCONNECTED")
        return True

    def disconnect_all(self):
        with self._lock:
            devices = list(self._runtimes)
        errors = {}
        for device_id in devices:
            try:
                self.disconnect(device_id)
            except Exception as exc:
                errors[device_id] = str(exc)
        return errors
