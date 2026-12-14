"""Connection-scoped UDAS DeviceRuntime over a pluggable transport."""
from __future__ import annotations

from enum import Enum
from queue import Queue, Empty
from threading import RLock
import time

from .client import ResourceClient
from .codec import MessageType, ProtocolError, decode_message
from .device_model import DeviceModel
from .integration_package import IntegrationPackage
from .transport import TransportError


class RuntimeState(str, Enum):
    DISCONNECTED = "DISCONNECTED"
    CONNECTING = "CONNECTING"
    CONNECTED = "CONNECTED"
    BOOTSTRAPPING = "BOOTSTRAPPING"
    READY = "READY"
    CLOSING = "CLOSING"
    FAILED = "FAILED"


class DeviceRuntime:
    """Owns one transport connection, bootstrap and request correlation.

    A runtime instance represents exactly one remote connection. Create a new
    instance for a reconnect; never reuse stale pending requests or security
    context from an earlier connection generation.
    """

    def __init__(
        self,
        transport,
        *,
        model_schema,
        bootstrap_transaction_id=1,
        max_logical_message=4096,
        security_context_store=None,
        trace=None,
    ):
        if (not isinstance(bootstrap_transaction_id, int)
                or isinstance(bootstrap_transaction_id, bool)
                or not 1 <= bootstrap_transaction_id <= 0xFFFFFFFF):
            raise ProtocolError("bootstrap_transaction_id must be a non-zero U32")
        self.transport = transport
        self.model_schema = model_schema
        self.bootstrap_transaction_id = bootstrap_transaction_id
        self.max_logical_message = max_logical_message
        self.security_context_store = security_context_store
        self.trace = trace
        self.state = RuntimeState.DISCONNECTED
        self.device_id = None
        self.model = None
        self.resource_client = None
        self.integration_package = None
        self._lock = RLock()
        self._next_transaction_id = 1 if bootstrap_transaction_id == 0xFFFFFFFF else bootstrap_transaction_id + 1
        self._pending = {}
        self._event_handlers = {}
        self._state_handlers = []

    def add_state_listener(self, callback):
        with self._lock:
            self._state_handlers.append(callback)

    def _record(self, category, event, **fields):
        if self.trace is not None:
            self.trace.record(category, event, device_id=self.device_id, **fields)

    def _set_state(self, state):
        with self._lock:
            self.state = RuntimeState(state)
            current_state = self.state
            listeners = tuple(self._state_handlers)
        self._record("RUNTIME", "STATE", outcome=current_state.value)
        for callback in listeners:
            try:
                callback(self.state)
            except Exception:
                # Observability callbacks must not break the protocol runtime.
                continue

    def connect(self, device_id, *, timeout=10.0, integration_package=None):
        if integration_package is not None:
            if not isinstance(integration_package, IntegrationPackage):
                raise ProtocolError("integration_package must be a validated IntegrationPackage")
            integration_package.assert_validated()
        with self._lock:
            if self.state != RuntimeState.DISCONNECTED:
                raise ProtocolError(f"connect is invalid in state {self.state.value}")
            self.device_id = str(device_id)
            self._set_state(RuntimeState.CONNECTING)
        try:
            self.transport.set_receiver(self._on_data, self._on_disconnect)
            self.transport.connect(self.device_id)
            self._set_state(RuntimeState.CONNECTED)
            self._set_state(RuntimeState.BOOTSTRAPPING)
            frame = self.resource_client_build_model_read(self.bootstrap_transaction_id)
            response = self._exchange(frame, self.bootstrap_transaction_id, timeout)
            model = DeviceModel.from_bootstrap_response(
                response,
                self.model_schema,
                self.bootstrap_transaction_id,
                max_logical_message=self.max_logical_message,
            )
            if integration_package is not None:
                packaged_model = integration_package.device_model
                if packaged_model.document != model.document:
                    raise ProtocolError(
                        "connected device Device Model does not exactly match the selected UIP package"
                    )
            with self._lock:
                self.model = model
                self.resource_client = ResourceClient(model)
                self.integration_package = integration_package
            self._set_state(RuntimeState.READY)
            return model
        except Exception:
            try:
                self.transport.disconnect()
            except Exception:
                pass
            self._fail_connection("connect/bootstrap failed")
            raise

    def connect_registered_package(
        self, device_id, registry, package_id, package_version, *, timeout=10.0
    ):
        """Connect only when the device's bootstrapped model matches an installed UIP.

        The registry performs package trust/integrity checks during installation
        and restoration. This method deliberately does not bypass that policy.
        """
        package = registry.get(package_id, package_version)
        return self.connect(device_id, timeout=timeout, integration_package=package)

    @staticmethod
    def resource_client_build_model_read(transaction_id):
        return ResourceClient.build_model_read(transaction_id)

    def _allocate_transaction_id(self):
        with self._lock:
            for _ in range(0xFFFFFFFF):
                candidate = self._next_transaction_id
                self._next_transaction_id = 1 if candidate >= 0xFFFFFFFF else candidate + 1
                if candidate not in self._pending and candidate != self.bootstrap_transaction_id:
                    return candidate
        raise ProtocolError("no free UDAS Transaction ID is available")

    def _exchange(self, frame, transaction_id, timeout):
        queue = Queue()
        with self._lock:
            if transaction_id in self._pending:
                raise ProtocolError(f"duplicate in-flight Transaction ID {transaction_id}")
            self._pending[transaction_id] = queue
        try:
            self._record("PROTOCOL", "REQUEST_SUBMIT", transaction_id=transaction_id, outcome="SUBMITTED", raw=frame)
            self.transport.write(bytes(frame))
        except Exception as exc:
            with self._lock:
                self._pending.pop(transaction_id, None)
            self._record("PROTOCOL", "REQUEST_SEND_FAILED", transaction_id=transaction_id,
                         outcome="ERROR", detail=str(exc))
            raise TransportError(f"transport write failed: {exc}") from exc

        deadline = time.monotonic() + timeout
        try:
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    self._record("PROTOCOL", "REQUEST_TIMEOUT", transaction_id=transaction_id, outcome="RESULT_UNKNOWN")
                    raise TimeoutError(
                        f"UDAS request timed out; result may be unknown (Transaction ID {transaction_id})"
                    )
                try:
                    response = queue.get(timeout=remaining)
                except Empty as exc:
                    self._record("PROTOCOL", "REQUEST_TIMEOUT", transaction_id=transaction_id, outcome="RESULT_UNKNOWN")
                    raise TimeoutError(
                        f"UDAS request timed out; result may be unknown (Transaction ID {transaction_id})"
                    ) from exc
                if isinstance(response, Exception):
                    self._record("PROTOCOL", "REQUEST_INTERRUPTED", transaction_id=transaction_id,
                                 outcome="ERROR", detail=str(response))
                    raise TransportError(f"transport disconnected while request was in flight: {response}")
                message = decode_message(response)
                if message.message_type != MessageType.RESPONSE:
                    raise ProtocolError("pending request received a non-RESPONSE message")
                # RECEIVED is an interim transport/application receipt, not completion.
                if message.fields[6].value[0] == 0x01:
                    self._record("PROTOCOL", "RESPONSE_RECEIVED", transaction_id=transaction_id, outcome="INTERIM", raw=response)
                    continue
                self._record("PROTOCOL", "RESPONSE_RECEIVED", transaction_id=transaction_id, outcome="TERMINAL", raw=response)
                return response
        finally:
            with self._lock:
                self._pending.pop(transaction_id, None)

    def _on_data(self, raw):
        try:
            frame = bytes(raw)
            if len(frame) > self.max_logical_message:
                raise ProtocolError("incoming logical message exceeds runtime limit")
            message = decode_message(frame)
            if message.message_type == MessageType.EVENT:
                with self._lock:
                    client = self.resource_client
                    handlers = tuple(self._event_handlers.get(
                        message.fields[3].value.decode("utf-8"), ()
                    ))
                if client is None:
                    raise ProtocolError("Event received before Device Model bootstrap completed")
                event = client.decode_event(frame)
                self._record("RESOURCE", "EVENT", resource_id=event.resource_id, outcome="RECEIVED", raw=frame)
                for callback in handlers:
                    try:
                        callback(event)
                    except Exception:
                        continue
                return
            if message.message_type != MessageType.RESPONSE:
                raise ProtocolError("runtime accepts RESPONSE and EVENT from transport only")
            with self._lock:
                pending = self._pending.get(message.transaction_id)
            if pending is not None:
                pending.put(frame)
            else:
                self._record("PROTOCOL", "UNMATCHED_RESPONSE", transaction_id=message.transaction_id,
                             outcome="IGNORED", raw=frame)
        except Exception as exc:
            self._record("PROTOCOL", "FRAME_REJECTED", outcome="IGNORED", detail=str(exc), raw=raw)
            # A malformed or uncorrelated frame is ignored by the runtime. A host
            # may wrap the transport with a diagnostic observer for raw-frame logs.
            return

    def _on_disconnect(self, reason=None):
        self._fail_connection(reason)

    def _fail_connection(self, reason=None):
        with self._lock:
            pending = tuple(self._pending.values())
            self._pending.clear()
            self.model = None
            self.resource_client = None
            self.integration_package = None
        for queue in pending:
            queue.put(TransportError(str(reason or "connection closed")))
        if self.security_context_store is not None:
            self.security_context_store.invalidate()
        self._record("RUNTIME", "CONNECTION_FAILED", outcome="FAILED", detail=str(reason) if reason is not None else None)
        self._set_state(RuntimeState.FAILED)

    def disconnect(self):
        with self._lock:
            if self.state == RuntimeState.DISCONNECTED:
                return
            self._set_state(RuntimeState.CLOSING)
        if self.security_context_store is not None:
            self.security_context_store.invalidate()
        try:
            self.transport.disconnect()
        finally:
            with self._lock:
                pending = tuple(self._pending.values())
                self._pending.clear()
                self.model = None
                self.resource_client = None
                self.integration_package = None
            for queue in pending:
                queue.put(TransportError("connection closed by local caller"))
            self._set_state(RuntimeState.DISCONNECTED)

    def _require_ready(self):
        with self._lock:
            if self.state != RuntimeState.READY or self.resource_client is None:
                raise ProtocolError(f"device runtime is not READY (state={self.state.value})")
            return self.resource_client

    def _request(self, build, timeout):
        client = self._require_ready()
        transaction_id = self._allocate_transaction_id()
        frame = build(client, transaction_id)
        response = self._exchange(frame, transaction_id, timeout)
        return response, transaction_id

    def property_read(self, resource_id, *, timeout=10.0):
        self._record("RESOURCE", "PROPERTY_READ", resource_id=resource_id, outcome="STARTED")
        try:
            client = self._require_ready()
            response, transaction_id = self._request(
                lambda c, tx: c.build_property_read(resource_id, tx), timeout
            )
            result = client.decode_response(response, resource_id, transaction_id, "read")
            self._record("RESOURCE", "PROPERTY_READ", transaction_id=transaction_id,
                         resource_id=resource_id, outcome="COMPLETED")
            return result
        except Exception as exc:
            self._record("RESOURCE", "PROPERTY_READ", resource_id=resource_id,
                         outcome="ERROR", detail=str(exc))
            raise

    def property_write(self, resource_id, value, *, expected_state_version=None, timeout=10.0):
        self._record("RESOURCE", "PROPERTY_WRITE", resource_id=resource_id, outcome="STARTED")
        try:
            client = self._require_ready()
            response, transaction_id = self._request(
                lambda c, tx: c.build_property_write(
                    resource_id, value, tx, expected_state_version
                ), timeout
            )
            result = client.decode_response(response, resource_id, transaction_id, "write")
            self._record("RESOURCE", "PROPERTY_WRITE", transaction_id=transaction_id,
                         resource_id=resource_id, outcome="COMPLETED")
            return result
        except Exception as exc:
            self._record("RESOURCE", "PROPERTY_WRITE", resource_id=resource_id,
                         outcome="ERROR", detail=str(exc))
            raise

    def operation_invoke(self, resource_id, arguments, *, request_token=None, timeout=10.0):
        self._record("RESOURCE", "OPERATION_INVOKE", resource_id=resource_id, outcome="STARTED")
        try:
            client = self._require_ready()
            response, transaction_id = self._request(
                lambda c, tx: c.build_operation_invoke(
                    resource_id, arguments, tx, request_token
                ), timeout
            )
            result = client.decode_response(response, resource_id, transaction_id, "invoke")
            self._record("RESOURCE", "OPERATION_INVOKE", transaction_id=transaction_id,
                         resource_id=resource_id, outcome="COMPLETED")
            return result
        except Exception as exc:
            self._record("RESOURCE", "OPERATION_INVOKE", resource_id=resource_id,
                         outcome="ERROR", detail=str(exc))
            raise

    def add_event_listener(self, resource_id, callback):
        self._require_ready().model.get_resource(resource_id, "event")
        with self._lock:
            self._event_handlers.setdefault(resource_id, []).append(callback)

    def remove_event_listener(self, resource_id, callback):
        with self._lock:
            handlers = self._event_handlers.get(resource_id, [])
            self._event_handlers[resource_id] = [item for item in handlers if item is not callback]
            if not self._event_handlers[resource_id]:
                self._event_handlers.pop(resource_id, None)
