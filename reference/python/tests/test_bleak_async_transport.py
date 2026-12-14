import asyncio
import unittest

from udas_sdk.async_transport import AsyncTransportError
from udas_sdk.ble_fragmentation import fragment_message
from udas_sdk.ble_gatt_transport import BleGattProfile
from udas_sdk.bleak_async_transport import BleakAsyncTransportAdapter


SERVICE = "12345678-1234-5678-1234-56789abcdef0"
CONTROL = "12345678-1234-5678-1234-56789abcdef1"
DATA = "12345678-1234-5678-1234-56789abcdef2"
INFO = "12345678-1234-5678-1234-56789abcdef3"
PROTOCOL_INFO = bytes([1, 8, 1, 0, 1, 0, 0, 16])


class FakeCharacteristic:
    def __init__(self, properties):
        self.properties = properties


class FakeService:
    def __init__(self):
        self.characteristics = {
            CONTROL: FakeCharacteristic(["write"]),
            DATA: FakeCharacteristic(["notify"]),
            INFO: FakeCharacteristic(["read"]),
        }

    def get_characteristic(self, uuid):
        return self.characteristics.get(str(uuid).lower())


class FakeServices:
    def get_service(self, uuid):
        return FakeService() if str(uuid).lower() == SERVICE else None


class FakeBleakClient:
    def __init__(self, address, *, timeout, disconnected_callback):
        self.address = address
        self.timeout = timeout
        self.disconnected_callback = disconnected_callback
        self.services = FakeServices()
        self.mtu_size = 64
        self.is_connected = False
        self.notify_callback = None
        self.writes = []
        self.fail_write = False
        self.stopped_notify = False

    async def connect(self):
        self.is_connected = True
        return True

    async def read_gatt_char(self, uuid):
        self.read_uuid = uuid
        return PROTOCOL_INFO

    async def start_notify(self, uuid, callback):
        self.notify_uuid = uuid
        self.notify_callback = callback

    async def stop_notify(self, uuid):
        self.stopped_notify = True
        self.notify_callback = None

    async def write_gatt_char(self, uuid, data, *, response):
        if self.fail_write:
            raise OSError("simulated Write Request failure")
        self.writes.append((uuid, bytes(data), response))

    async def disconnect(self):
        self.is_connected = False

    def emit(self, data):
        self.notify_callback(DATA, bytearray(data))

    def drop(self):
        self.is_connected = False
        self.disconnected_callback(self)


class BleakAsyncTransportTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.profile = BleGattProfile(SERVICE, CONTROL, DATA, INFO)
        self.clients = []

        def factory(address, *, timeout, disconnected_callback):
            client = FakeBleakClient(
                address, timeout=timeout, disconnected_callback=disconnected_callback
            )
            self.clients.append(client)
            return client

        self.factory = factory

    def make_adapter(self):
        return BleakAsyncTransportAdapter(self.profile, client_factory=self.factory)

    async def test_connect_validates_profile_reads_info_and_subscribes(self):
        adapter = self.make_adapter()
        received = []
        adapter.set_receiver(received.append, lambda error: None)
        await adapter.connect("sensor-address")
        client = self.clients[0]
        self.assertTrue(client.is_connected)
        self.assertEqual(client.read_uuid, INFO)
        self.assertEqual(client.notify_uuid, DATA)
        self.assertEqual(adapter.negotiated_mtu, 64)
        self.assertEqual(adapter.device_max_logical_message, 4096)

    async def test_write_fragments_and_uses_write_request(self):
        adapter = self.make_adapter()
        adapter.set_receiver(lambda _: None, lambda _: None)
        await adapter.connect("sensor")
        message = bytes(range(100))
        await adapter.write(message)
        client = self.clients[0]
        expected = fragment_message(message, att_mtu=64, transfer_id=1)
        self.assertEqual([packet for _, packet, _ in client.writes], expected)
        self.assertTrue(all(uuid == CONTROL and response for uuid, _, response in client.writes))

    async def test_notification_reassembles_before_delivery(self):
        adapter = self.make_adapter()
        received = []
        adapter.set_receiver(received.append, lambda _: None)
        await adapter.connect("sensor")
        message = bytes(range(100))
        for packet in fragment_message(message, att_mtu=23, transfer_id=1):
            self.clients[0].emit(packet)
        await asyncio.sleep(0)
        self.assertEqual(received, [message])

    async def test_write_failure_disconnects_without_retry(self):
        disconnected = []
        adapter = self.make_adapter()
        adapter.set_receiver(lambda _: None, disconnected.append)
        await adapter.connect("sensor")
        client = self.clients[0]
        client.fail_write = True
        with self.assertRaisesRegex(AsyncTransportError, "write failed"):
            await adapter.write(b"one logical message")
        self.assertEqual(client.writes, [])
        self.assertFalse(client.is_connected)
        self.assertTrue(disconnected)
        self.assertTrue(client.stopped_notify)

    async def test_remote_disconnect_notifies_runtime(self):
        disconnected = []
        adapter = self.make_adapter()
        adapter.set_receiver(lambda _: None, disconnected.append)
        await adapter.connect("sensor")
        self.clients[0].drop()
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        self.assertEqual(len(disconnected), 1)
        with self.assertRaises(AsyncTransportError):
            await adapter.write(b"\x01")

    async def test_invalid_notification_fails_closed(self):
        disconnected = []
        adapter = self.make_adapter()
        adapter.set_receiver(lambda _: None, disconnected.append)
        await adapter.connect("sensor")
        self.clients[0].emit(b"invalid")
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        self.assertFalse(self.clients[0].is_connected)
        self.assertTrue(disconnected)

    async def test_receiver_registration_is_exactly_once(self):
        adapter = self.make_adapter()
        adapter.set_receiver(lambda _: None, lambda _: None)
        with self.assertRaisesRegex(AsyncTransportError, "exactly once"):
            adapter.set_receiver(lambda _: None, lambda _: None)

    async def test_disconnect_is_idempotent_and_clears_notify(self):
        adapter = self.make_adapter()
        disconnected = []
        adapter.set_receiver(lambda _: None, disconnected.append)
        await adapter.connect("sensor")
        client = self.clients[0]
        await adapter.disconnect()
        await adapter.disconnect()
        self.assertFalse(client.is_connected)
        self.assertTrue(client.stopped_notify)
        self.assertEqual(disconnected, [None])

    async def test_reconnect_requires_new_adapter_instance(self):
        adapter = self.make_adapter()
        adapter.set_receiver(lambda _: None, lambda _: None)
        await adapter.connect("sensor")
        await adapter.disconnect()
        with self.assertRaisesRegex(AsyncTransportError, "single-use"):
            await adapter.connect("sensor-2")


if __name__ == "__main__":
    unittest.main()
