"""Conformance checks for the asynchronous transport interface."""
import asyncio
import unittest

from udas_sdk.async_transport import AsyncTransportAdapter


class FakeAsyncTransport(AsyncTransportAdapter):
    def __init__(self):
        self.receiver = None
        self.disconnect_receiver = None
        self.connected = False
        self.sent = []

    def set_receiver(self, on_data, on_disconnect):
        self.receiver = on_data
        self.disconnect_receiver = on_disconnect

    async def connect(self, device_id):
        if self.receiver is None:
            raise RuntimeError("receiver must be registered before connect")
        self.connected = True

    async def write(self, logical_message):
        if not self.connected:
            raise RuntimeError("not connected")
        self.sent.append(bytes(logical_message))

    async def disconnect(self):
        self.connected = False


class AsyncTransportContractTests(unittest.IsolatedAsyncioTestCase):
    async def test_lifecycle_and_complete_message_delivery(self):
        transport = FakeAsyncTransport()
        received = []
        disconnected = []
        transport.set_receiver(received.append, disconnected.append)
        await transport.connect("device-1")
        await transport.write(b"\x01\x02")
        self.assertEqual(transport.sent, [b"\x01\x02"])
        transport.receiver(b"\x03\x04")
        self.assertEqual(received, [b"\x03\x04"])
        transport.disconnect_receiver(None)
        self.assertEqual(disconnected, [None])
        await transport.disconnect()
        self.assertFalse(transport.connected)

    async def test_disconnect_is_idempotent(self):
        transport = FakeAsyncTransport()
        transport.set_receiver(lambda _: None, lambda _: None)
        await transport.connect("device-1")
        await transport.disconnect()
        await transport.disconnect()
        self.assertFalse(transport.connected)


if __name__ == "__main__":
    unittest.main()
