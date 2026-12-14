"""DeviceRuntime integration tests for validated UIP package binding."""
import unittest
from types import SimpleNamespace

from udas_sdk import DeviceRuntime, IntegrationPackage, ProtocolError, RuntimeState
from udas_sdk.codec import FieldID, MessageType, TLVField, decode_message, encode_message
from udas_sdk.integration_package import _VALIDATION_TOKEN


class LoopbackTransport:
    def __init__(self, response_model):
        self.response_model = response_model
        self.receiver = None
        self.disconnect_receiver = None
        self.connected = False
        self.disconnected = False

    def set_receiver(self, on_data, on_disconnect):
        self.receiver = on_data
        self.disconnect_receiver = on_disconnect

    def connect(self, device_id):
        self.connected = True

    def write(self, logical_message):
        request = decode_message(logical_message)
        response = encode_message(
            MessageType.RESPONSE,
            request.transaction_id,
            [TLVField(FieldID.RESULT_STATUS, b"\x03")],
        )
        self.receiver(response)

    def disconnect(self):
        self.disconnected = True
        self.connected = False


class RuntimePackageBindingTests(unittest.TestCase):
    def setUp(self):
        self.device_model = SimpleNamespace(document={
            "model_version": "1.0",
            "identity": {"vendor_id": "com.example", "model": "sensor"},
            "capabilities": [],
            "resources": [],
        })
        self.package = object.__new__(IntegrationPackage)
        self.package.device_model = self.device_model
        self.package.package_id = "com.example.sensor"
        self.package.package_version = "1.0.0"
        self.package.manifest = {"package_id": self.package.package_id, "package_version": self.package.package_version}
        self.package.artifacts = {}
        self.package.trust_status = "UNSIGNED"
        self.package._validated = True
        self.package._validation_token = _VALIDATION_TOKEN
        self.package._integrity_digest = self.package._calculate_integrity_digest()

    def test_connect_registered_package_binds_matching_model(self):
        transport = LoopbackTransport(self.device_model)
        registry = SimpleNamespace(get=lambda package_id, version: self.package)
        runtime = DeviceRuntime(transport, model_schema="unused")

        # Bootstrap parsing is independently covered by DeviceModel tests. Here
        # the test isolates package-to-device identity binding and lifecycle.
        from unittest.mock import patch
        with patch(
            "udas_sdk.runtime.DeviceModel.from_bootstrap_response",
            return_value=self.device_model,
        ):
            model = runtime.connect_registered_package(
                "sensor-01", registry, self.package.package_id, self.package.package_version
            )

        self.assertIs(model, self.device_model)
        self.assertIs(runtime.integration_package, self.package)
        self.assertEqual(runtime.state, RuntimeState.READY)
        runtime.disconnect()
        self.assertIsNone(runtime.integration_package)
        self.assertEqual(runtime.state, RuntimeState.DISCONNECTED)

    def test_mismatched_device_model_fails_closed(self):
        remote_model = SimpleNamespace(document={
            **self.device_model.document,
            "identity": {"vendor_id": "com.other", "model": "different"},
        })
        transport = LoopbackTransport(remote_model)
        runtime = DeviceRuntime(transport, model_schema="unused")

        from unittest.mock import patch
        with patch(
            "udas_sdk.runtime.DeviceModel.from_bootstrap_response",
            return_value=remote_model,
        ):
            with self.assertRaisesRegex(ProtocolError, "does not exactly match"):
                runtime.connect("sensor-02", integration_package=self.package)

        self.assertTrue(transport.disconnected)
        self.assertEqual(runtime.state, RuntimeState.FAILED)
        self.assertIsNone(runtime.model)
        self.assertIsNone(runtime.integration_package)

    def test_unvalidated_package_object_is_rejected(self):
        runtime = DeviceRuntime(LoopbackTransport(self.device_model), model_schema="unused")
        with self.assertRaisesRegex(ProtocolError, "validated IntegrationPackage"):
            runtime.connect("sensor-03", integration_package=SimpleNamespace(device_model=self.device_model))
        self.assertFalse(runtime.transport.connected)


if __name__ == "__main__":
    unittest.main()
