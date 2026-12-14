import unittest

from udas_sdk.ble_fragmentation import fragment_message
from udas_sdk.ble_gatt_transport import BleGattProfile, BleGattTransportAdapter
from udas_sdk.transport import TransportError


SERVICE = "12345678-1234-5678-1234-56789abcdef0"
CONTROL = "12345678-1234-5678-1234-56789abcdef1"
DATA = "12345678-1234-5678-1234-56789abcdef2"
INFO = "12345678-1234-5678-1234-56789abcdef3"


class FakeGattBackend:
    def __init__(self, *, mtu=23, protocol_info=None, characteristics=None):
        self.mtu = mtu
        self.protocol_info = protocol_info or bytes([1, 8, 1, 0, 1, 0, 0, 16])
        self.characteristics = characteristics or {
            CONTROL: {"write"}, DATA: {"notify"}, INFO: {"read"},
        }
        self.writes = []
        self.notify_callback = None
        self.connected = False
        self.fail_write_at = None

    def connect(self, device_id):
        self.connected = True
        self.device_id = device_id

    def discover_characteristics(self, service_uuid):
        self.service_uuid = service_uuid
        return self.characteristics

    def read_characteristic(self, uuid):
        self.read_uuid = uuid
        return self.protocol_info

    def start_notify(self, uuid, callback):
        self.notify_uuid = uuid
        self.notify_callback = callback

    def stop_notify(self, uuid):
        self.notify_callback = None

    def get_mtu(self):
        return self.mtu

    def write_characteristic(self, uuid, value, *, response):
        if self.fail_write_at is not None and len(self.writes) == self.fail_write_at:
            raise OSError("simulated GATT write failure")
        self.writes.append((uuid, bytes(value), response))

    def disconnect(self):
        self.connected = False


class BleGattTransportTests(unittest.TestCase):
    def setUp(self):
        self.profile = BleGattProfile(SERVICE, CONTROL, DATA, INFO)

    def test_connect_discovers_reads_info_and_subscribes_before_ready(self):
        backend = FakeGattBackend(mtu=64)
        adapter = BleGattTransportAdapter(backend, self.profile)
        received = []
        adapter.set_receiver(received.append, lambda reason: None)
        adapter.connect("sensor")
        self.assertTrue(backend.connected)
        self.assertEqual(adapter.negotiated_mtu, 64)
        self.assertEqual(adapter.device_max_logical_message, 4096)
        self.assertEqual(backend.notify_uuid, DATA)
        self.assertIsNotNone(backend.notify_callback)

    def test_write_fragments_using_negotiated_mtu_and_write_request(self):
        backend = FakeGattBackend(mtu=23)
        adapter = BleGattTransportAdapter(backend, self.profile)
        adapter.set_receiver(lambda frame: None, lambda reason: None)
        adapter.connect("sensor")
        message = bytes(range(80))
        adapter.write(message)
        self.assertGreater(len(backend.writes), 1)
        self.assertTrue(all(uuid == CONTROL and response for uuid, _, response in backend.writes))
        self.assertEqual([len(packet) for _, packet, _ in backend.writes],
                         [len(packet) for packet in fragment_message(message, att_mtu=23, transfer_id=1)])

    def test_notification_fragments_are_reassembled_before_runtime_callback(self):
        backend = FakeGattBackend(mtu=23)
        adapter = BleGattTransportAdapter(backend, self.profile)
        received = []
        adapter.set_receiver(received.append, lambda reason: None)
        adapter.connect("sensor")
        message = bytes(range(100))
        for packet in fragment_message(message, att_mtu=23, transfer_id=1):
            backend.notify_callback(packet)
        self.assertEqual(received, [message])

    def test_missing_characteristic_or_property_fails_closed(self):
        backend = FakeGattBackend(characteristics={CONTROL: {"write"}, INFO: {"read"}})
        adapter = BleGattTransportAdapter(backend, self.profile)
        adapter.set_receiver(lambda frame: None, lambda reason: None)
        with self.assertRaisesRegex(TransportError, "characteristic missing"):
            adapter.connect("sensor")
        self.assertFalse(backend.connected)

    def test_protocol_major_mismatch_fails_closed(self):
        backend = FakeGattBackend(protocol_info=bytes([1, 8, 2, 0, 1, 0, 0, 16]))
        adapter = BleGattTransportAdapter(backend, self.profile)
        adapter.set_receiver(lambda frame: None, lambda reason: None)
        with self.assertRaisesRegex(TransportError, "incompatible"):
            adapter.connect("sensor")

    def test_invalid_notification_disconnects_and_notifies_runtime(self):
        backend = FakeGattBackend()
        disconnected = []
        adapter = BleGattTransportAdapter(backend, self.profile)
        adapter.set_receiver(lambda frame: None, disconnected.append)
        adapter.connect("sensor")
        backend.notify_callback(b"bad")
        self.assertFalse(backend.connected)
        self.assertTrue(disconnected)
        with self.assertRaises(TransportError):
            adapter.write(b"\x00" * 12)

    def test_write_failure_disconnects_and_never_retries(self):
        backend = FakeGattBackend()
        disconnected = []
        adapter = BleGattTransportAdapter(backend, self.profile)
        adapter.set_receiver(lambda frame: None, disconnected.append)
        adapter.connect("sensor")
        backend.fail_write_at = 0
        with self.assertRaisesRegex(TransportError, "write failed"):
            adapter.write(b"one logical frame")
        self.assertEqual(len(backend.writes), 0)
        self.assertFalse(backend.connected)
        self.assertTrue(disconnected)

    def test_disconnect_resets_reassembly_for_new_session(self):
        backend = FakeGattBackend()
        adapter = BleGattTransportAdapter(backend, self.profile)
        adapter.set_receiver(lambda frame: None, lambda reason: None)
        adapter.connect("sensor")
        backend.notify_callback(fragment_message(b"abcdefghijklmn", att_mtu=23, transfer_id=50)[0])
        adapter.disconnect()
        self.assertFalse(backend.connected)
        self.assertIsNone(adapter._reassembler)


if __name__ == "__main__":
    unittest.main()
