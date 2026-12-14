"""Bleak-backed asynchronous BLE GATT transport for UDAS.

Bleak uses the native Windows WinRT BLE stack on Windows and the native
CoreBluetooth backend on macOS. This adapter is backend-driven and keeps all
UDAS fragmentation/reassembly inside one asyncio connection scope.
"""
from __future__ import annotations

import asyncio
from collections.abc import Callable

from .async_transport import AsyncTransportAdapter, AsyncTransportError
from .ble_fragmentation import FragmentError, FragmentReassembler, fragment_message
from .ble_gatt_transport import BleGattProfile
from .codec import ProtocolError, parse_protocol_info


class BleakAsyncTransportAdapter(AsyncTransportAdapter):
    """One-device Bleak GATT session implementing AsyncTransportAdapter.

    The adapter does not scan. device_id is passed to BleakClient and may be a
    Bluetooth address or a Bleak BLEDevice. UUIDs remain injected via profile.
    """

    def __init__(
        self,
        profile: BleGattProfile,
        *,
        max_logical_message: int = 4096,
        reassembly_timeout: float = 5.0,
        connect_timeout: float = 15.0,
        client_factory=None,
        trace=None,
    ):
        if not isinstance(profile, BleGattProfile):
            raise ProtocolError("profile must be a BleGattProfile")
        if isinstance(max_logical_message, bool) or not isinstance(max_logical_message, int) or not 1 <= max_logical_message <= 0xFFFF:
            raise ProtocolError("max_logical_message must be an integer in 1..65535")
        if isinstance(reassembly_timeout, bool) or not isinstance(reassembly_timeout, (int, float)) or reassembly_timeout <= 0:
            raise ProtocolError("reassembly_timeout must be positive")
        if isinstance(connect_timeout, bool) or not isinstance(connect_timeout, (int, float)) or connect_timeout <= 0:
            raise ProtocolError("connect_timeout must be positive")
        self.profile = profile
        self.max_logical_message = max_logical_message
        self.reassembly_timeout = float(reassembly_timeout)
        self.connect_timeout = float(connect_timeout)
        self._client_factory = client_factory
        self.trace = trace
        self._receiver: Callable[[bytes], None] | None = None
        self._disconnect_receiver: Callable[[BaseException | None], None] | None = None
        self._receiver_registered = False
        self._connect_attempted = False
        self._client = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._connected = False
        self._subscribed = False
        self._disconnect_notified = False
        self._reassembler: FragmentReassembler | None = None
        self._mtu: int | None = None
        self._device_max_message: int | None = None
        self._tx_transfer_id = 0
        self._device_id = None
        self._write_lock = asyncio.Lock()

    @property
    def negotiated_mtu(self) -> int | None:
        return self._mtu

    @property
    def device_max_logical_message(self) -> int | None:
        return self._device_max_message

    def set_receiver(self, on_data, on_disconnect) -> None:
        if self._receiver_registered:
            raise AsyncTransportError("set_receiver may be called exactly once")
        if not callable(on_data) or not callable(on_disconnect):
            raise AsyncTransportError("transport receiver callbacks must be callable")
        self._receiver = on_data
        self._disconnect_receiver = on_disconnect
        self._receiver_registered = True

    def _record(self, event: str, *, outcome=None, detail=None, raw=None) -> None:
        if self.trace is not None:
            try:
                self.trace.record(
                    "BLE_GATT", event, device_id=str(self._device_id) if self._device_id is not None else None,
                    outcome=outcome, detail=detail, raw=raw,
                )
            except Exception:
                pass

    def _make_client(self, device_id):
        if self._client_factory is not None:
            return self._client_factory(
                device_id, timeout=self.connect_timeout,
                disconnected_callback=self._backend_disconnected,
            )
        try:
            from bleak import BleakClient
        except ImportError as exc:
            raise AsyncTransportError(
                "Bleak is required for native BLE transport; install the 'bleak' package"
            ) from exc
        return BleakClient(
            device_id, timeout=self.connect_timeout,
            disconnected_callback=self._backend_disconnected,
        )

    async def connect(self, device_id: str) -> None:
        if not self._receiver_registered:
            raise AsyncTransportError("set_receiver must be called before connect")
        if self._connect_attempted or self._client is not None or self._connected:
            raise AsyncTransportError("BLE GATT adapter is single-use; create a new adapter to reconnect")
        self._connect_attempted = True
        self._loop = asyncio.get_running_loop()
        self._device_id = device_id
        self._tx_transfer_id = 0
        self._disconnect_notified = False
        self._record("CONNECT", outcome="STARTED")
        try:
            self._client = self._make_client(device_id)
            connected = await asyncio.wait_for(self._client.connect(), timeout=self.connect_timeout)
            if connected is False or not getattr(self._client, "is_connected", True):
                raise AsyncTransportError("Bleak rejected the BLE connection")

            services = getattr(self._client, "services", None)
            if services is None:
                raise AsyncTransportError("Bleak service discovery returned no services")
            service = services.get_service(self.profile.service_uuid)
            if service is None:
                raise AsyncTransportError("required UDAS GATT service is missing")

            required = (
                (self.profile.control_point_uuid, "write"),
                (self.profile.data_uuid, "notify"),
                (self.profile.protocol_info_uuid, "read"),
            )
            for uuid, required_property in required:
                characteristic = service.get_characteristic(uuid)
                if characteristic is None:
                    raise AsyncTransportError(f"required UDAS GATT characteristic is missing: {uuid}")
                properties = {str(item).lower() for item in characteristic.properties}
                if required_property not in properties:
                    raise AsyncTransportError(
                        f"GATT characteristic {uuid} lacks required property {required_property}"
                    )

            raw_info = await asyncio.wait_for(
                self._client.read_gatt_char(self.profile.protocol_info_uuid),
                timeout=self.connect_timeout,
            )
            info = parse_protocol_info(bytes(raw_info))
            if info.protocol_major != self.profile.protocol_major or info.profile_major != self.profile.profile_major:
                raise AsyncTransportError(
                    f"incompatible UDAS Protocol/Profile major: {info.protocol_major}/{info.profile_major}"
                )
            self._device_max_message = min(info.max_logical_message, self.max_logical_message)

            mtu = getattr(self._client, "mtu_size", 23)
            if isinstance(mtu, bool) or not isinstance(mtu, int) or mtu < 23:
                mtu = 23
            self._mtu = mtu
            self._reassembler = FragmentReassembler(
                max_logical_message=self._device_max_message,
                timeout=self.reassembly_timeout,
            )

            # Set the connected state before subscription because some backends can
            # deliver the first notification while start_notify is completing.
            self._connected = True
            await asyncio.wait_for(
                self._client.start_notify(self.profile.data_uuid, self._notification_callback),
                timeout=self.connect_timeout,
            )
            self._subscribed = True
            self._record(
                "READY", outcome="SUBSCRIBED",
                detail=f"ATT_MTU={self._mtu}; max_logical_message={self._device_max_message}",
            )
        except BaseException as exc:
            await self._close_client()
            self._connected = False
            self._subscribed = False
            self._reassembler = None
            self._mtu = None
            self._device_max_message = None
            self._client = None
            if isinstance(exc, asyncio.CancelledError):
                raise
            if isinstance(exc, AsyncTransportError):
                raise
            if isinstance(exc, (ProtocolError, FragmentError)):
                raise AsyncTransportError(f"UDAS GATT bootstrap rejected: {exc}") from exc
            raise AsyncTransportError(f"BLE GATT connect/bootstrap failed: {exc}") from exc

    def _backend_disconnected(self, client) -> None:
        loop = self._loop
        if loop is None:
            return
        try:
            loop.call_soon_threadsafe(
                lambda: asyncio.create_task(
                    self._fail(AsyncTransportError("BLE peripheral disconnected"))
                )
            )
        except RuntimeError:
            return

    def _notification_callback(self, sender, data) -> None:
        loop = self._loop
        if loop is None:
            return
        try:
            packet = bytes(data)
            loop.call_soon_threadsafe(self._handle_notification, packet)
        except (TypeError, ValueError, RuntimeError):
            # Never let callback conversion/scheduling exceptions escape a BLE backend thread.
            return

    def _handle_notification(self, packet: bytes) -> None:
        if not self._connected or not self._subscribed or self._reassembler is None:
            return
        try:
            logical = self._reassembler.feed(packet)
            if logical is None:
                return
            if len(logical) > (self._device_max_message or 0):
                raise FragmentError("reassembled message exceeds negotiated Protocol Info limit")
            self._record("RX_LOGICAL", outcome="COMPLETE", detail=f"{len(logical)} bytes", raw=logical)
            if self._receiver is not None:
                self._receiver(logical)
        except Exception as exc:
            self._record("ERROR", outcome="ERROR", detail=f"invalid Data notification: {exc}")
            asyncio.create_task(self._fail(AsyncTransportError(f"invalid UDAS Data notification: {exc}")))

    async def _fail(self, error: BaseException) -> None:
        was_connected = self._connected
        self._connected = False
        await self._close_client()
        self._reassembler = None
        self._client = None
        self._mtu = None
        self._device_max_message = None
        self._record("ERROR", outcome="ERROR", detail=str(error))
        if was_connected:
            self._notify_disconnect(error)

    def _notify_disconnect(self, error: BaseException | None) -> None:
        if self._disconnect_notified:
            return
        self._disconnect_notified = True
        callback = self._disconnect_receiver
        if callback is not None:
            try:
                callback(error)
            except Exception:
                pass

    async def write(self, logical_message: bytes) -> None:
        message = bytes(logical_message)
        async with self._write_lock:
            if not self._connected or not self._subscribed or self._client is None or self._mtu is None:
                raise AsyncTransportError("BLE GATT transport is not READY")
            if not message:
                raise AsyncTransportError("logical message must not be empty")
            if len(message) > (self._device_max_message or 0) or len(message) > self.max_logical_message:
                raise AsyncTransportError("logical message exceeds negotiated/configured device limit")
            if self._tx_transfer_id >= 0xFFFF:
                raise AsyncTransportError("BLE Transfer ID exhausted; reconnect before next message")
            self._tx_transfer_id += 1
            transfer_id = self._tx_transfer_id
            try:
                packets = fragment_message(message, att_mtu=self._mtu, transfer_id=transfer_id)
                for packet in packets:
                    # One acknowledged GATT Write Request per fragment; never retry.
                    await self._client.write_gatt_char(
                        self.profile.control_point_uuid, packet, response=True
                    )
                self._record(
                    "TX_SUBMITTED", outcome="GATT_WRITES_ACCEPTED",
                    detail=f"transfer_id={transfer_id}; fragments={len(packets)}", raw=message,
                )
            except asyncio.CancelledError:
                await self._fail(AsyncTransportError("BLE GATT write was cancelled; connection closed to avoid ambiguous fragment state"))
                raise
            except Exception as exc:
                error = AsyncTransportError(f"BLE GATT Control Point write failed: {exc}")
                await self._fail(error)
                raise error from exc

    async def _close_client(self) -> None:
        client = self._client
        was_subscribed = self._subscribed
        self._subscribed = False
        if client is None:
            return
        try:
            if was_subscribed:
                try:
                    await asyncio.wait_for(client.stop_notify(self.profile.data_uuid), timeout=2.0)
                except Exception:
                    pass
            if getattr(client, "is_connected", False):
                await asyncio.wait_for(client.disconnect(), timeout=5.0)
        except Exception:
            pass

    async def disconnect(self) -> None:
        async with self._write_lock:
            if self._client is None and not self._connected:
                return
            was_connected = self._connected
            self._connected = False
            await self._close_client()
            self._reassembler = None
            self._client = None
            self._mtu = None
            self._device_max_message = None
            self._record("DISCONNECT", outcome="CLOSED")
            if was_connected:
                self._notify_disconnect(None)
