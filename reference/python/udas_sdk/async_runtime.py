"""Async connection-scoped UDAS runtime for event-driven transports."""
from __future__ import annotations

import asyncio
import time

from .async_transport import AsyncTransportAdapter, AsyncTransportError
from .client import ResourceClient
from .codec import MessageType, ProtocolError, decode_message
from .device_model import DeviceModel
from .integration_package import IntegrationPackage
from .runtime import RuntimeState


class AsyncDeviceRuntime:
    """Async counterpart of DeviceRuntime; one instance owns one connection.

    Native transport callbacks are marshalled onto the owning asyncio loop.
    The runtime reuses ResourceClient, DeviceModel and the canonical codec.
    """

    def __init__(
        self,
        transport: AsyncTransportAdapter,
        *,
        model_schema,
        bootstrap_transaction_id=1,
        max_logical_message=4096,
        security_context_store=None,
        trace=None,
    ):
        if not isinstance(transport, AsyncTransportAdapter):
            raise ProtocolError("transport must implement AsyncTransportAdapter")
        if (not isinstance(bootstrap_transaction_id, int)
                or isinstance(bootstrap_transaction_id, bool)
                or not 1 <= bootstrap_transaction_id <= 0xFFFFFFFF):
            raise ProtocolError("bootstrap_transaction_id must be a non-zero U32")
        if (not isinstance(max_logical_message, int)
                or isinstance(max_logical_message, bool)
                or not 1 <= max_logical_message <= 0xFFFF):
            raise ProtocolError("max_logical_message must be in range 1..65535")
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
        self._loop = None
        self._generation = 0
        self._used = False
        self._pending = {}
        self._event_handlers = {}
        self._state_handlers = []
        self._next_transaction_id = 1 if bootstrap_transaction_id == 0xFFFFFFFF else bootstrap_transaction_id + 1
        self._lifecycle_lock = asyncio.Lock()

    def add_state_listener(self, callback):
        self._state_handlers.append(callback)

    def _record(self, category, event, **fields):
        if self.trace is not None:
            self.trace.record(category, event, device_id=self.device_id, **fields)

    def _set_state(self, state):
        self.state = RuntimeState(state)
        self._record("RUNTIME", "STATE", outcome=self.state.value)
        for callback in tuple(self._state_handlers):
            try:
                callback(self.state)
            except Exception:
                continue

    def _schedule_data(self, generation, raw):
        loop = self._loop
        if loop is not None and not loop.is_closed():
            try:
                payload = bytes(raw)
                loop.call_soon_threadsafe(self._handle_data, generation, payload)
            except (TypeError, ValueError, RuntimeError) as exc:
                try:
                    loop.call_soon_threadsafe(
                        self._record, "PROTOCOL", "CALLBACK_INPUT_REJECTED",
                        outcome="IGNORED", detail=str(exc),
                    )
                except RuntimeError:
                    pass

    def _schedule_disconnect(self, generation, reason=None):
        loop = self._loop
        if loop is not None and not loop.is_closed():
            try:
                loop.call_soon_threadsafe(self._handle_disconnect, generation, reason)
            except RuntimeError:
                pass

    async def connect(self, device_id, *, timeout=10.0, integration_package=None):
        async with self._lifecycle_lock:
            if self._used or self.state != RuntimeState.DISCONNECTED:
                raise ProtocolError("AsyncDeviceRuntime is connection-scoped; create a new instance to reconnect")
            if integration_package is not None:
                if not isinstance(integration_package, IntegrationPackage):
                    raise ProtocolError("integration_package must be a validated IntegrationPackage")
                integration_package.assert_validated()
            if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) or timeout <= 0:
                raise ProtocolError("timeout must be a positive number")
            self._used = True
            self._loop = asyncio.get_running_loop()
            self._generation += 1
            generation = self._generation
            self.device_id = str(device_id)
            self._set_state(RuntimeState.CONNECTING)
            try:
                self.transport.set_receiver(
                    lambda raw: self._schedule_data(generation, raw),
                    lambda reason=None: self._schedule_disconnect(generation, reason),
                )
                await self.transport.connect(self.device_id)
                if self.state == RuntimeState.FAILED:
                    raise AsyncTransportError("transport disconnected during connect")
                self._set_state(RuntimeState.CONNECTED)
                self._set_state(RuntimeState.BOOTSTRAPPING)
                frame = ResourceClient.build_model_read(self.bootstrap_transaction_id)
                response = await self._exchange(frame, self.bootstrap_transaction_id, timeout)
                model = DeviceModel.from_bootstrap_response(
                    response, self.model_schema, self.bootstrap_transaction_id,
                    max_logical_message=self.max_logical_message,
                )
                if integration_package is not None and integration_package.device_model.document != model.document:
                    raise ProtocolError("connected device Device Model does not exactly match selected UIP package")
                self.model = model
                self.resource_client = ResourceClient(model)
                self.integration_package = integration_package
                self._set_state(RuntimeState.READY)
                return model
            except BaseException as exc:
                try:
                    await self.transport.disconnect()
                except BaseException:
                    pass
                self._fail_connection(exc, generation)
                raise

    async def connect_registered_package(
        self, device_id, registry, package_id, package_version, *, timeout=10.0
    ):
        """Connect using a specific package version already admitted by Registry."""
        package = registry.get(package_id, package_version)
        return await self.connect(
            device_id, timeout=timeout, integration_package=package
        )

    async def _exchange(self, frame, transaction_id, timeout):
        if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) or timeout <= 0:
            raise ProtocolError("timeout must be a positive number")
        queue = asyncio.Queue()
        if transaction_id in self._pending:
            raise ProtocolError(f"duplicate in-flight Transaction ID {transaction_id}")
        self._pending[transaction_id] = queue
        try:
            self._record("PROTOCOL", "REQUEST_SUBMIT", transaction_id=transaction_id, outcome="SUBMITTED", raw=frame)
            try:
                await self.transport.write(bytes(frame))
            except Exception as exc:
                self._record("PROTOCOL", "REQUEST_SEND_FAILED", transaction_id=transaction_id, outcome="ERROR", detail=str(exc))
                raise AsyncTransportError(f"transport write failed: {exc}") from exc
            deadline = time.monotonic() + timeout
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    self._record("PROTOCOL", "REQUEST_TIMEOUT", transaction_id=transaction_id, outcome="RESULT_UNKNOWN")
                    raise TimeoutError(f"UDAS request timed out; result may be unknown (Transaction ID {transaction_id})")
                try:
                    item = await asyncio.wait_for(queue.get(), timeout=remaining)
                except asyncio.TimeoutError as exc:
                    self._record("PROTOCOL", "REQUEST_TIMEOUT", transaction_id=transaction_id, outcome="RESULT_UNKNOWN")
                    raise TimeoutError(f"UDAS request timed out; result may be unknown (Transaction ID {transaction_id})") from exc
                if isinstance(item, BaseException):
                    raise AsyncTransportError(f"transport disconnected while request was in flight: {item}")
                message = decode_message(item)
                if message.message_type != MessageType.RESPONSE:
                    raise ProtocolError("pending request received a non-RESPONSE message")
                if message.fields[6].value[0] == 0x01:
                    self._record("PROTOCOL", "RESPONSE_RECEIVED", transaction_id=transaction_id, outcome="INTERIM", raw=item)
                    continue
                self._record("PROTOCOL", "RESPONSE_RECEIVED", transaction_id=transaction_id, outcome="TERMINAL", raw=item)
                return item
        finally:
            self._pending.pop(transaction_id, None)

    def _handle_data(self, generation, raw):
        if generation != self._generation or self.state in (RuntimeState.CLOSING, RuntimeState.DISCONNECTED, RuntimeState.FAILED):
            return
        try:
            if len(raw) > self.max_logical_message:
                raise ProtocolError("incoming logical message exceeds runtime limit")
            message = decode_message(raw)
            if message.message_type == MessageType.EVENT:
                if self.resource_client is None:
                    raise ProtocolError("Event received before Device Model bootstrap completed")
                event = self.resource_client.decode_event(raw)
                handlers = tuple(self._event_handlers.get(event.resource_id, ()))
                self._record("RESOURCE", "EVENT", resource_id=event.resource_id, outcome="RECEIVED", raw=raw)
                for callback in handlers:
                    try:
                        callback(event)
                    except Exception:
                        continue
                return
            if message.message_type != MessageType.RESPONSE:
                raise ProtocolError("runtime accepts RESPONSE and EVENT messages only")
            queue = self._pending.get(message.transaction_id)
            if queue is not None:
                queue.put_nowait(raw)
            else:
                self._record("PROTOCOL", "UNMATCHED_RESPONSE", transaction_id=message.transaction_id, outcome="IGNORED", raw=raw)
        except Exception as exc:
            self._record("PROTOCOL", "FRAME_REJECTED", outcome="IGNORED", detail=str(exc), raw=raw)

    def _handle_disconnect(self, generation, reason=None):
        if generation != self._generation or self.state in (RuntimeState.CLOSING, RuntimeState.DISCONNECTED, RuntimeState.FAILED):
            return
        self._fail_connection(reason or "transport disconnected", generation)

    def _fail_connection(self, reason=None, generation=None):
        if generation is not None and generation != self._generation:
            return
        pending = tuple(self._pending.values())
        self._pending.clear()
        self.model = None
        self.resource_client = None
        self.integration_package = None
        if self.security_context_store is not None:
            self.security_context_store.invalidate()
        for queue in pending:
            queue.put_nowait(AsyncTransportError(str(reason or "connection closed")))
        self._record("RUNTIME", "CONNECTION_FAILED", outcome="FAILED", detail=str(reason) if reason is not None else None)
        self._set_state(RuntimeState.FAILED)

    def _allocate_transaction_id(self):
        for _ in range(0xFFFFFFFF):
            candidate = self._next_transaction_id
            self._next_transaction_id = 1 if candidate >= 0xFFFFFFFF else candidate + 1
            if candidate not in self._pending and candidate != self.bootstrap_transaction_id:
                return candidate
        raise ProtocolError("no free UDAS Transaction ID is available")

    def _require_ready(self):
        if self.state != RuntimeState.READY or self.resource_client is None:
            raise ProtocolError(f"device runtime is not READY (state={self.state.value})")
        return self.resource_client

    async def _request(self, build, timeout):
        client = self._require_ready()
        transaction_id = self._allocate_transaction_id()
        frame = build(client, transaction_id)
        response = await self._exchange(frame, transaction_id, timeout)
        return response, transaction_id

    async def property_read(self, resource_id, *, timeout=10.0):
        self._record("RESOURCE", "PROPERTY_READ", resource_id=resource_id, outcome="STARTED")
        try:
            client = self._require_ready()
            response, tx = await self._request(lambda c, t: c.build_property_read(resource_id, t), timeout)
            result = client.decode_response(response, resource_id, tx, "read")
            self._record("RESOURCE", "PROPERTY_READ", transaction_id=tx, resource_id=resource_id, outcome="COMPLETED")
            return result
        except Exception as exc:
            self._record("RESOURCE", "PROPERTY_READ", resource_id=resource_id, outcome="ERROR", detail=str(exc))
            raise

    async def property_write(self, resource_id, value, *, expected_state_version=None, timeout=10.0):
        self._record("RESOURCE", "PROPERTY_WRITE", resource_id=resource_id, outcome="STARTED")
        try:
            client = self._require_ready()
            response, tx = await self._request(
                lambda c, t: c.build_property_write(resource_id, value, t, expected_state_version), timeout
            )
            result = client.decode_response(response, resource_id, tx, "write")
            self._record("RESOURCE", "PROPERTY_WRITE", transaction_id=tx, resource_id=resource_id, outcome="COMPLETED")
            return result
        except Exception as exc:
            self._record("RESOURCE", "PROPERTY_WRITE", resource_id=resource_id, outcome="ERROR", detail=str(exc))
            raise

    async def operation_invoke(self, resource_id, arguments, *, request_token=None, timeout=10.0):
        self._record("RESOURCE", "OPERATION_INVOKE", resource_id=resource_id, outcome="STARTED")
        try:
            client = self._require_ready()
            response, tx = await self._request(
                lambda c, t: c.build_operation_invoke(resource_id, arguments, t, request_token), timeout
            )
            result = client.decode_response(response, resource_id, tx, "invoke")
            self._record("RESOURCE", "OPERATION_INVOKE", transaction_id=tx, resource_id=resource_id, outcome="COMPLETED")
            return result
        except Exception as exc:
            self._record("RESOURCE", "OPERATION_INVOKE", resource_id=resource_id, outcome="ERROR", detail=str(exc))
            raise

    def add_event_listener(self, resource_id, callback):
        self._require_ready().model.get_resource(resource_id, "event")
        self._event_handlers.setdefault(resource_id, []).append(callback)

    def remove_event_listener(self, resource_id, callback):
        handlers = self._event_handlers.get(resource_id, [])
        self._event_handlers[resource_id] = [item for item in handlers if item is not callback]
        if not self._event_handlers[resource_id]:
            self._event_handlers.pop(resource_id, None)

    async def disconnect(self):
        async with self._lifecycle_lock:
            if self.state == RuntimeState.DISCONNECTED:
                return
            self._set_state(RuntimeState.CLOSING)
            self._generation += 1
            if self.security_context_store is not None:
                self.security_context_store.invalidate()
            pending = tuple(self._pending.values())
            self._pending.clear()
            for queue in pending:
                queue.put_nowait(AsyncTransportError("connection closed by local caller"))
            self.model = None
            self.resource_client = None
            self.integration_package = None
            try:
                await self.transport.disconnect()
            finally:
                self._set_state(RuntimeState.DISCONNECTED)


