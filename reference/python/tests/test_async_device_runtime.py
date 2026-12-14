"""Tests for AsyncDeviceRuntime using a deterministic async loopback transport."""
from pathlib import Path
import asyncio
import threading
import unittest

from udas_sdk import (
    AsyncDeviceRuntime, AsyncTransportAdapter, AsyncTransportError,
    PropertyBinding, ResourceServer, RuntimeState, SecurityContext,
    SecurityContextStore,
)
from udas_sdk.codec import ProtocolError


ROOT = Path(__file__).resolve().parents[3]


class AsyncLoopbackTransport(AsyncTransportAdapter):
    def __init__(self, server=None, *, drop_responses=False):
        self.server = server
        self.drop_responses = drop_responses
        self.receiver = None
        self.disconnect_receiver = None
        self.connected = False
        self.writes = []

    def set_receiver(self, on_data, on_disconnect):
        self.receiver, self.disconnect_receiver = on_data, on_disconnect

    async def connect(self, device_id):
        self.connected = True
        self.device_id = device_id

    async def write(self, logical_message):
        self.writes.append(bytes(logical_message))
        if not self.drop_responses:
            response = self.server.handle_request(logical_message)
            # Simulate a native callback arriving from a non-event-loop thread.
            thread = threading.Thread(target=lambda: self.receiver(response))
            thread.start()
            thread.join()

    async def disconnect(self):
        self.connected = False
        if self.disconnect_receiver:
            self.disconnect_receiver(AsyncTransportError("local disconnect"))


class AsyncDeviceRuntimeTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = ROOT / "schemas" / "device-model.schema.json"
        from udas_sdk import DeviceModel
        cls.model = DeviceModel.from_file(ROOT / "examples" / "device-model-sensor.json", cls.schema)

    def make_server(self):
        return ResourceServer(
            self.model,
            properties={"org.udas.property.temperature": PropertyBinding(read=lambda: 23.5)},
            operations={"org.udas.operation.calibrate": lambda arguments, token: {}},
            security_context_provider=lambda: SecurityContext(link_encrypted=True),
            bootstrap_authorizer=lambda context: context.link_encrypted,
        )

    def make_runtime(self, *, drop=False, store=None):
        transport = AsyncLoopbackTransport(self.make_server(), drop_responses=drop)
        return transport, AsyncDeviceRuntime(
            transport, model_schema=self.schema, security_context_store=store
        )

    async def test_bootstrap_and_property_read(self):
        transport, runtime = self.make_runtime()
        model = await runtime.connect("async-sensor")
        self.assertEqual(model.identity["model_id"], "env-sensor-01")
        self.assertEqual(runtime.state, RuntimeState.READY)
        result = await runtime.property_read("org.udas.property.temperature")
        self.assertEqual(result.result, 23.5)
        self.assertEqual(len(transport.writes), 2)
        await runtime.disconnect()

    async def test_operation_invoke_and_event_delivery(self):
        transport, runtime = self.make_runtime()
        await runtime.connect("async-sensor")
        result = await runtime.operation_invoke(
            "org.udas.operation.calibrate", {"reference_temperature": 22.0},
            request_token=bytes([2]) * 16,
        )
        self.assertEqual(result.result, {})
        events = []
        runtime.add_event_listener("org.udas.event.threshold_alarm", events.append)
        frame = self.make_server().emit_event(
            "org.udas.event.threshold_alarm",
            {"sensor": "async-sensor", "value": 23.5, "threshold": 30.0},
            epoch=1, sequence=8,
        )
        transport.receiver(frame)
        await asyncio.sleep(0)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].sequence, 8)
        await runtime.disconnect()

    async def test_timeout_is_unknown_and_does_not_retry(self):
        transport, runtime = self.make_runtime(drop=True)
        with self.assertRaises(TimeoutError):
            await runtime.connect("silent-async-sensor", timeout=0.01)
        self.assertEqual(len(transport.writes), 1)
        self.assertEqual(runtime.state, RuntimeState.FAILED)

    async def test_disconnect_invalidates_security_and_fails_pending(self):
        store = SecurityContextStore(SecurityContext(link_encrypted=True))
        transport, runtime = self.make_runtime(drop=True, store=store)
        # Connect with a server that answers bootstrap, then make subsequent
        # requests time out only after the bootstrap frame.
        original_write = transport.write
        count = {"value": 0}
        async def selective_write(frame):
            count["value"] += 1
            if count["value"] == 1:
                transport.drop_responses = False
                await original_write(frame)
            else:
                transport.drop_responses = True
                await original_write(frame)
        transport.write = selective_write
        await runtime.connect("async-secure-sensor")
        task = asyncio.create_task(runtime.property_read("org.udas.property.temperature", timeout=5))
        await asyncio.sleep(0)
        await runtime.disconnect()
        with self.assertRaises(AsyncTransportError):
            await task
        self.assertIsNone(store())
        self.assertEqual(runtime.state, RuntimeState.DISCONNECTED)

    async def test_resource_calls_rejected_before_ready_and_runtime_is_single_use(self):
        _, runtime = self.make_runtime()
        with self.assertRaisesRegex(ProtocolError, "not READY"):
            await runtime.property_read("org.udas.property.temperature")
        await runtime.connect("single-use")
        await runtime.disconnect()
        with self.assertRaisesRegex(ProtocolError, "connection-scoped"):
            await runtime.connect("second-use")

    async def test_late_callback_after_disconnect_is_ignored(self):
        transport, runtime = self.make_runtime()
        await runtime.connect("late-callback-sensor")
        old_receiver = transport.receiver
        await runtime.disconnect()
        old_receiver(b"not-a-valid-frame")
        await asyncio.sleep(0)
        self.assertEqual(runtime.state, RuntimeState.DISCONNECTED)
        self.assertIsNone(runtime.model)

    async def test_cancelled_request_cleans_pending_and_does_not_retry(self):
        transport, runtime = self.make_runtime(drop=True)
        original_write = transport.write
        count = {"value": 0}
        async def selective_write(frame):
            count["value"] += 1
            if count["value"] == 1:
                transport.drop_responses = False
            else:
                transport.drop_responses = True
            await original_write(frame)
        transport.write = selective_write
        await runtime.connect("cancel-sensor")
        task = asyncio.create_task(runtime.property_read("org.udas.property.temperature", timeout=5))
        await asyncio.sleep(0)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertEqual(len(runtime._pending), 0)
        self.assertEqual(len(transport.writes), 2)
        await runtime.disconnect()
