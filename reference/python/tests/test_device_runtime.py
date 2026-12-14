"""Tests for the platform-neutral UDAS DeviceRuntime."""
from pathlib import Path
import unittest

from udas_sdk import (
    DeviceModel, DeviceRuntime, PropertyBinding, ResourceServer,
    RuntimeState, SecurityContext, SecurityContextStore, DiagnosticTrace,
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
            operations={
                "org.udas.operation.calibrate": lambda arguments, token: {},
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

    def test_runtime_trace_correlates_state_protocol_and_resource_events(self):
        trace = DiagnosticTrace(capture_raw=False)
        runtime = DeviceRuntime(
            LoopbackTransport(self.make_server()),
            model_schema=ROOT / "schemas" / "device-model.schema.json",
            trace=trace,
        )
        runtime.connect("sensor-traced")
        runtime.property_read("org.udas.property.temperature")
        with self.assertRaises(ProtocolError):
            runtime.property_read("org.udas.property.missing")
        events = trace.snapshot(device_id="sensor-traced")
        categories = {item["category"] for item in events}
        self.assertTrue({"RUNTIME", "PROTOCOL", "RESOURCE"}.issubset(categories))
        self.assertTrue(any(item["event"] == "STATE" and item["outcome"] == "READY" for item in events))
        self.assertTrue(any(item["event"] == "RESPONSE_RECEIVED" for item in events))
        self.assertTrue(any(item["event"] == "PROPERTY_READ" and item["outcome"] == "COMPLETED" for item in events))
        self.assertTrue(any(item["event"] == "PROPERTY_READ" and item["outcome"] == "ERROR" for item in events))
        self.assertTrue(all("raw_hex" not in item for item in events))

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


    def test_operation_invoke_uses_request_token_and_decodes_result(self):
        transport = LoopbackTransport(self.make_server())
        runtime = DeviceRuntime(
            transport,
            model_schema=ROOT / "schemas" / "device-model.schema.json",
        )
        runtime.connect("sensor-001")
        response = runtime.operation_invoke(
            "org.udas.operation.calibrate",
            {"reference_temperature": 22.0},
            request_token=bytes([1]) * 16,
        )
        self.assertEqual(response.result, {})
        self.assertEqual(len(transport.writes), 2)

    def test_event_listener_receives_decoded_device_event(self):
        server = self.make_server()
        transport = LoopbackTransport(server)
        runtime = DeviceRuntime(
            transport,
            model_schema=ROOT / "schemas" / "device-model.schema.json",
        )
        runtime.connect("sensor-001")
        received = []
        runtime.add_event_listener("org.udas.event.threshold_alarm", received.append)
        frame = server.emit_event(
            "org.udas.event.threshold_alarm",
            {"sensor": "sensor-001", "value": 23.5, "threshold": 30.0},
            epoch=1,
            sequence=7,
        )
        transport.receiver(frame)
        self.assertEqual(len(received), 1)
        self.assertEqual(received[0].sequence, 7)
        self.assertEqual(received[0].payload["sensor"], "sensor-001")

    def test_bootstrap_transaction_id_must_be_nonzero_u32(self):
        with self.assertRaisesRegex(ProtocolError, "non-zero U32"):
            DeviceRuntime(LoopbackTransport(), model_schema="unused", bootstrap_transaction_id=0)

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
