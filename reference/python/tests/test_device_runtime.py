"""Tests for the platform-neutral UDAS DeviceRuntime."""
from pathlib import Path
import unittest

from udas_sdk import (
    DeviceModel, DeviceRuntime, PropertyBinding, ResourceServer,
    RuntimeState, SecurityContext, SecurityContextStore,
)
from udas_sdk.codec import ProtocolError


ROOT = Path(__file__).resolve().parents[3]


class LoopbackTransport:
    def __init__(self, server=None, *, drop_responses=False):
        self.server = server
        self.drop_responses = drop_responses
        self.receiver = None
        self.disconnect_receiver = None
        self.connected = False
        self.writes = []

    def set_receiver(self, on_data, on_disconnect):
        self.receiver = on_data
        self.disconnect_receiver = on_disconnect

    def connect(self, device_id):
        self.connected = True
        self.device_id = device_id

    def write(self, logical_message):
        self.writes.append(bytes(logical_message))
        if self.drop_responses:
            return
        response = self.server.handle_request(logical_message)
        self.receiver(response)

    def disconnect(self):
        self.connected = False
        if self.disconnect_receiver:
            self.disconnect_receiver("local disconnect")


class DeviceRuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = DeviceModel.from_file(
            ROOT / "examples" / "device-model-sensor.json",
            ROOT / "schemas" / "device-model.schema.json",
        )

    def make_server(self):
        return ResourceServer(
            self.model,
            properties={
                "org.udas.property.temperature": PropertyBinding(read=lambda: 23.5),
            },
            security_context_provider=lambda: SecurityContext(link_encrypted=True),
            bootstrap_authorizer=lambda context: context.link_encrypted,
        )

    def test_connect_bootstraps_model_then_reads_property(self):
        transport = LoopbackTransport(self.make_server())
        runtime = DeviceRuntime(
            transport,
            model_schema=ROOT / "schemas" / "device-model.schema.json",
        )
        model = runtime.connect("sensor-001")
        self.assertEqual(runtime.state, RuntimeState.READY)
        self.assertEqual(model.identity["model_id"], "env-sensor-01")
        response = runtime.property_read("org.udas.property.temperature")
        self.assertEqual(response.result, 23.5)
        self.assertEqual(len(transport.writes), 2)

    def test_resource_calls_are_rejected_before_bootstrap(self):
        runtime = DeviceRuntime(
            LoopbackTransport(self.make_server()),
            model_schema=ROOT / "schemas" / "device-model.schema.json",
        )
        with self.assertRaisesRegex(ProtocolError, "not READY"):
            runtime.property_read("org.udas.property.temperature")

    def test_disconnect_invalidates_connection_security_context(self):
        store = SecurityContextStore(SecurityContext(link_encrypted=True))
        runtime = DeviceRuntime(
            LoopbackTransport(self.make_server()),
            model_schema=ROOT / "schemas" / "device-model.schema.json",
            security_context_store=store,
        )
        runtime.connect("sensor-001")
        generation = store.generation
        self.assertIsNotNone(store())
        runtime.disconnect()
        self.assertEqual(runtime.state, RuntimeState.DISCONNECTED)
        self.assertIsNone(store())
        self.assertGreater(store.generation, generation)
        self.assertIsNone(runtime.model)

    def test_timeout_does_not_claim_operation_failure_or_retry(self):
        transport = LoopbackTransport(self.make_server(), drop_responses=True)
        runtime = DeviceRuntime(
            transport,
            model_schema=ROOT / "schemas" / "device-model.schema.json",
        )
        # Bootstrap cannot complete when the peer does not return a response.
        with self.assertRaises(TimeoutError):
            runtime.connect("silent-sensor", timeout=0.01)
        self.assertEqual(len(transport.writes), 1)
        self.assertEqual(runtime.state, RuntimeState.FAILED)


if __name__ == "__main__":
    unittest.main()
