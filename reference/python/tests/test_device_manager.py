import unittest
import copy
from types import SimpleNamespace

from udas_sdk import ProtocolError
from udas_sdk.device_manager import DeviceDescriptor, DeviceDiscovery, PackageResolver, RuntimeManager
from udas_sdk.diagnostics import DiagnosticTrace, TracingTransportAdapter


class FakePackage:
    package_id = "com.example.sensor"
    package_version = "1.0.0"
    manifest = {
        "publisher": {"vendor_id": "com.example"},
        "product": {"model_numbers": ["ENV-01"], "firmware_compatibility": ">=1.0.0"},
        "sdk_compatibility": {"minimum_sdk_version": "0.1.0", "maximum_sdk_exclusive": "1.0.0"},
        "udas": {
            "profile_id": "org.udas.ble",
            "profile_version": "1.0",
            "protocol_version": "1.0",
        },
        "entrypoints": {},
    }
    artifacts = {}

    def __init__(self):
        self.manifest = copy.deepcopy(type(self).manifest)
        self.artifacts = {}
        self.device_model = SimpleNamespace(identity={"vendor_id": "com.example", "model_id": "env-sensor-01"})

    def assert_validated(self):
        return self


class FakeRegistry:
    def __init__(self, packages, active=None):
        self.packages = packages
        self.active = active

    def list_installed(self):
        return list(self.packages)

    def get_active(self, package_id):
        if self.active is None:
            raise ProtocolError("no active version")
        return self.active


class FakeRuntime:
    def __init__(self, transport, *, model_schema, trace=None):
        self.transport = transport
        self.model_schema = model_schema
        self.trace = trace
        self.integration_package = None
        self.connected = False
        self.disconnected = False

    def connect(self, device_id, *, timeout, integration_package):
        self.device_id = device_id
        self.integration_package = integration_package
        self.connected = True
        return SimpleNamespace(document={"identity": {"vendor_id": "com.example", "model_id": "env-sensor-01"}})

    def disconnect(self):
        self.disconnected = True


class FakeTransport:
    def __init__(self):
        self.connected = False


def descriptor(**overrides):
    values = {
        "device_id": "ble-001",
        "vendor_id": "com.example",
        "model_id": "env-sensor-01",
        "platform": "windows",
        "transport": "ble",
        "profile_id": "org.udas.ble",
        "profile_version": "1.0",
        "protocol_version": "1.0",
        "firmware_version": "1.2.0",
        "capabilities": [],
    }
    values.update(overrides)
    return DeviceDescriptor(**values)


class DeviceDiscoveryTests(unittest.TestCase):
    def test_normalizes_and_deduplicates_scan_results(self):
        item = descriptor()
        trace = DiagnosticTrace()
        discovery = DeviceDiscovery(lambda timeout: [item, item], trace=trace)
        self.assertEqual(discovery.scan(), [item])
        self.assertTrue(any(event["category"] == "DISCOVERY" and event["outcome"] == "COMPLETED" for event in trace.snapshot()))

    def test_rejects_unknown_descriptor_fields(self):
        discovery = DeviceDiscovery(lambda timeout: [{"device_id": "x", "unexpected": True}])
        with self.assertRaisesRegex(ProtocolError, "unknown device descriptor"):
            discovery.scan()

    def test_rejects_malformed_optional_descriptor_fields(self):
        with self.assertRaisesRegex(ProtocolError, "capabilities must be an array"):
            DeviceDescriptor.from_mapping({**descriptor().__dict__, "capabilities": "not-an-array"})
        with self.assertRaisesRegex(ProtocolError, "model_number"):
            descriptor(model_number="")

    def test_rejects_invalid_timeout(self):
        discovery = DeviceDiscovery(lambda timeout: [])
        with self.assertRaises(ProtocolError):
            discovery.scan(timeout=0)


class PackageResolverTests(unittest.TestCase):
    def test_resolves_only_active_compatible_package(self):
        package = FakePackage()
        result = PackageResolver(FakeRegistry([package], active=package), sdk_version="0.1.0").resolve(descriptor())
        self.assertIs(result.package, package)
        self.assertEqual(result.compatibility["status"], "COMPATIBLE")

    def test_optional_product_model_number_is_an_additional_identity_constraint(self):
        package = FakePackage()
        registry = FakeRegistry([package], active=package)
        with self.assertRaisesRegex(ProtocolError, "no installed UIP matches"):
            PackageResolver(registry, sdk_version="0.1.0").resolve(
                descriptor(model_number="WRONG")
            )
        result = PackageResolver(registry, sdk_version="0.1.0").resolve(
            descriptor(model_number="ENV-01")
        )
        self.assertIs(result.package, package)

    def test_requires_explicit_active_version(self):
        package = FakePackage()
        with self.assertRaisesRegex(ProtocolError, "no explicitly activated"):
            PackageResolver(FakeRegistry([package]), sdk_version="0.1.0").resolve(descriptor())

    def test_does_not_guess_between_package_ids(self):
        first = FakePackage()
        second = FakePackage()
        second.package_id = "com.example.sensor.alt"
        with self.assertRaisesRegex(ProtocolError, "multiple UIP package IDs"):
            PackageResolver(FakeRegistry([first, second], active=first), sdk_version="0.1.0").resolve(descriptor())

    def test_required_capability_is_checked_against_host_sdk(self):
        package = FakePackage()
        package.manifest["sdk_compatibility"]["required_capabilities"] = ["resource.read"]
        registry = FakeRegistry([package], active=package)
        with self.assertRaisesRegex(ProtocolError, "INDETERMINATE"):
            PackageResolver(registry, sdk_version="0.1.0").resolve(descriptor())
        result = PackageResolver(
            registry, sdk_version="0.1.0", sdk_capabilities=["resource.read"]
        ).resolve(descriptor())
        self.assertEqual(result.compatibility["status"], "COMPATIBLE")

    def test_rejects_malformed_host_sdk_capability_list(self):
        with self.assertRaisesRegex(ProtocolError, "sdk_capabilities"):
            PackageResolver(FakeRegistry([]), sdk_version="0.1.0", sdk_capabilities="resource.read")

    def test_incompatible_firmware_is_blocked(self):
        package = FakePackage()
        with self.assertRaisesRegex(ProtocolError, "INCOMPATIBLE"):
            PackageResolver(FakeRegistry([package], active=package), sdk_version="0.1.0").resolve(
                descriptor(firmware_version="0.9.0")
            )


class RuntimeManagerTests(unittest.TestCase):
    def test_connect_and_disconnect_managed_runtime(self):
        package = FakePackage()
        registry = FakeRegistry([package], active=package)
        transports = []
        def factory(device):
            item = FakeTransport()
            transports.append(item)
            return item
        manager = RuntimeManager(
            registry, factory, model_schema="schema.json", sdk_version="0.1.0",
            runtime_factory=FakeRuntime,
        )
        runtime = manager.connect(descriptor())
        self.assertIs(manager.get("ble-001"), runtime)
        self.assertIs(runtime.integration_package, package)
        self.assertTrue(manager.disconnect("ble-001"))
        self.assertTrue(runtime.disconnected)
        self.assertEqual(manager.list_connected(), {})
        self.assertFalse(manager.disconnect("ble-001"))

    def test_bootstrapped_identity_mismatch_disconnects_and_is_not_registered(self):
        package = FakePackage()
        class MismatchRuntime(FakeRuntime):
            def connect(self, device_id, *, timeout, integration_package):
                self.connected = True
                self.integration_package = integration_package
                return SimpleNamespace(document={"identity": {"vendor_id": "com.other", "model_id": "other"}})
        created = []
        def factory(transport, *, model_schema, trace=None):
            runtime = MismatchRuntime(transport, model_schema=model_schema, trace=trace)
            created.append(runtime)
            return runtime
        manager = RuntimeManager(
            FakeRegistry([package], active=package), lambda device: FakeTransport(),
            model_schema="schema.json", sdk_version="0.1.0", runtime_factory=factory,
        )
        with self.assertRaisesRegex(ProtocolError, "bootstrapped device identity"):
            manager.connect(descriptor())
        self.assertTrue(created[0].disconnected)
        self.assertEqual(manager.list_connected(), {})

    def test_failed_resolution_does_not_create_runtime(self):
        manager = RuntimeManager(
            FakeRegistry([], active=None), lambda device: FakeTransport(),
            model_schema="schema.json", sdk_version="0.1.0", runtime_factory=FakeRuntime,
        )
        with self.assertRaises(ProtocolError):
            manager.connect(descriptor())
        self.assertEqual(manager.list_connected(), {})


class DiagnosticTraceTests(unittest.TestCase):
    def test_raw_capture_is_opt_in_and_buffer_is_bounded(self):
        trace = DiagnosticTrace(capacity=2)
        trace.record("TRANSPORT", "TX", raw=b"\x01")
        self.assertNotIn("raw_hex", trace.snapshot()[0])
        trace.record("RUNTIME", "READY")
        trace.record("RUNTIME", "CLOSED")
        self.assertEqual(len(trace.snapshot()), 2)
        self.assertEqual(trace.snapshot(limit=0), [])

    def test_tracing_transport_records_complete_logical_frame(self):
        class Adapter:
            def set_receiver(self, on_data, on_disconnect):
                self.on_data = on_data
                self.on_disconnect = on_disconnect
            def connect(self, device_id):
                return None
            def write(self, payload):
                self.payload = payload
            def disconnect(self):
                return None
        adapter = Adapter()
        trace = DiagnosticTrace(capture_raw=True)
        wrapped = TracingTransportAdapter(adapter, trace)
        received = []
        wrapped.set_receiver(received.append, lambda reason: None)
        wrapped.connect("ble-001")
        wrapped.write(b"\x01\x02")
        adapter.on_data(b"\x03")
        self.assertEqual(adapter.payload, b"\x01\x02")
        self.assertEqual([event["event"] for event in trace.snapshot() if event["category"] == "TRANSPORT"],
                         ["CONNECT", "CONNECT", "TX", "TX", "RX"])
        self.assertEqual(trace.snapshot()[-1]["raw_hex"], "03")


if __name__ == "__main__":
    unittest.main()
