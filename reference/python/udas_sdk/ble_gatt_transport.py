"""Synchronous backend-driven BLE GATT TransportAdapter for UDAS.

This is a platform-neutral orchestration layer. A native backend supplies OS
BLE APIs; official UUID values remain configuration because the BLE profile
UUID registry is not yet frozen.
"""
from __future__ import annotations

from dataclasses import dataclass
from threading import RLock

from .ble_fragmentation import FragmentError, FragmentReassembler, fragment_message
from .codec import ProtocolError, parse_protocol_info
from .transport import TransportAdapter, TransportError


@dataclass(frozen=True)
class BleGattProfile:
    service_uuid: str
    control_point_uuid: str
    data_uuid: str
    protocol_info_uuid: str
    protocol_major: int = 1
    profile_major: int = 1

    def __post_init__(self):
        values = (
            self.service_uuid, self.control_point_uuid,
            self.data_uuid, self.protocol_info_uuid,
        )
        if any(not isinstance(value, str) or not value.strip() for value in values):
            raise ProtocolError("BLE profile UUIDs must be non-empty strings")
        normalized = [value.strip().lower() for value in values]
        if len(set(normalized)) != 4:
            raise ProtocolError("BLE service and characteristic UUIDs must be distinct")
        for value in values:
            if len(value.strip()) not in (4, 8, 36):
                raise ProtocolError(f"invalid Bluetooth UUID representation: {value!r}")
        if self.protocol_major != 1 or self.profile_major != 1:
            raise ProtocolError("this adapter currently implements UDAS Protocol/Profile major 1")


class BleGattTransportAdapter(TransportAdapter):
    """Compose native GATT operations with UDAS Protocol Info and fragments.

    Backend contract:
      connect(device_id)
      discover_characteristics(service_uuid) -> {uuid: iterable(properties)}
      read_characteristic(uuid) -> bytes
      start_notify(uuid, callback)
      write_characteristic(uuid, bytes, response=True)
      get_mtu() -> negotiated ATT_MTU
      disconnect()

    All backend calls are synchronous. Platform integrations with async APIs
    must provide a serialized synchronous bridge or a dedicated backend worker.
    """

    def __init__(self, backend, profile: BleGattProfile, *, max_logical_message=4096,
                 reassembly_timeout=5.0, trace=None):
        if backend is None:
            raise ProtocolError("BLE GATT backend is required")
        if not isinstance(profile, BleGattProfile):
            raise ProtocolError("profile must be a BleGattProfile")
        if isinstance(max_logical_message, bool) or not isinstance(max_logical_message, int) or not 1 <= max_logical_message <= 0xFFFF:
            raise ProtocolError("max_logical_message must be a positive integer")
        self.backend = backend
        self.profile = profile
        self.max_logical_message = max_logical_message
        self.reassembly_timeout = reassembly_timeout
        self.trace = trace
        self._lock = RLock()
        self._receiver = None
        self._disconnect_receiver = None
        self._connected = False
        self._mtu = None
        self._device_max_message = None
        self._tx_transfer_id = 0
        self._reassembler = None
        self._subscribed = False
        self._device_id = None

    @property
    def negotiated_mtu(self):
        return self._mtu

    @property
    def device_max_logical_message(self):
        return self._device_max_message

    def set_receiver(self, on_data, on_disconnect):
        if not callable(on_data) or not callable(on_disconnect):
            raise ProtocolError("transport receiver callbacks must be callable")
        with self._lock:
            self._receiver = on_data
            self._disconnect_receiver = on_disconnect

    def _record(self, event, *, outcome=None, detail=None, raw=None):
        if self.trace is not None:
            self.trace.record("BLE_GATT", event, device_id=self._device_id,
                              outcome=outcome, detail=detail, raw=raw)

    def _fail(self, message, cause=None):
        self._record("ERROR", outcome="ERROR", detail=message)
        try:
            self.backend.disconnect()
        except Exception:
            pass
        with self._lock:
            was_connected = self._connected
            self._connected = False
            self._subscribed = False
            self._reassembler = None
            callback = self._disconnect_receiver
        if was_connected and callback is not None:
            try:
                callback(message)
            except Exception:
                pass
        error = TransportError(message)
        if cause is not None:
            raise error from cause
        raise error

    def connect(self, device_id):
        with self._lock:
            if self._connected:
                raise TransportError("BLE GATT adapter is already connected")
            if self._receiver is None or self._disconnect_receiver is None:
                raise TransportError("set_receiver must be called before connect")
            self._device_id = str(device_id)
            self._tx_transfer_id = 0
        self._record("CONNECT", outcome="STARTED")
        try:
            connected = self.backend.connect(device_id)
            if connected is False:
                raise TransportError("native backend rejected BLE connection")
            characteristics = self.backend.discover_characteristics(self.profile.service_uuid)
            if not isinstance(characteristics, dict):
                raise TransportError("GATT discovery must return a characteristic mapping")
            normalized = {str(key).lower(): {str(p).lower() for p in value}
                          for key, value in characteristics.items()}
            required = {
                self.profile.control_point_uuid.lower(): "write",
                self.profile.data_uuid.lower(): "notify",
                self.profile.protocol_info_uuid.lower(): "read",
            }
            for uuid, prop in required.items():
                if uuid not in normalized:
                    raise TransportError(f"required UDAS GATT characteristic missing: {uuid}")
                if prop not in normalized[uuid]:
                    raise TransportError(f"required GATT property {prop!r} missing for {uuid}")

            info = parse_protocol_info(self.backend.read_characteristic(self.profile.protocol_info_uuid))
            if info.protocol_major != self.profile.protocol_major or info.profile_major != self.profile.profile_major:
                raise TransportError(
                    f"incompatible UDAS Protocol/Profile major: {info.protocol_major}/{info.profile_major}"
                )
            if info.max_logical_message > self.max_logical_message:
                # Host buffer cap is authoritative; device may advertise a larger limit.
                device_limit = self.max_logical_message
            else:
                device_limit = info.max_logical_message
            mtu = self.backend.get_mtu()
            if isinstance(mtu, bool) or not isinstance(mtu, int) or not 23 <= mtu <= 0xFFFF:
                raise TransportError("backend must report a valid negotiated ATT_MTU >= 23")

            self._mtu = mtu
            self._device_max_message = device_limit
            self._reassembler = FragmentReassembler(
                max_logical_message=device_limit, timeout=self.reassembly_timeout
            )
            # Notify is enabled before the Runtime sends its bootstrap request.
            subscribed = self.backend.start_notify(self.profile.data_uuid, self._on_notification)
            if subscribed is False:
                raise TransportError("native backend failed to subscribe to Data notifications")
            with self._lock:
                self._connected = True
                self._subscribed = True
            self._record("READY", outcome="SUBSCRIBED",
                         detail=f"ATT_MTU={mtu}; max_logical_message={device_limit}")
        except Exception as exc:
            try:
                self.backend.disconnect()
            except Exception:
                pass
            with self._lock:
                self._connected = False
                self._subscribed = False
                self._reassembler = None
            if isinstance(exc, TransportError):
                raise
            if isinstance(exc, (ProtocolError, FragmentError)):
                raise TransportError(f"UDAS GATT bootstrap rejected: {exc}") from exc
            raise TransportError(f"BLE GATT connect/bootstrap failed: {exc}") from exc

    def _on_notification(self, packet):
        with self._lock:
            if not self._connected or not self._subscribed or self._reassembler is None:
                return
            receiver = self._receiver
            reassembler = self._reassembler
        try:
            logical = reassembler.feed(packet)
            if logical is None:
                return
            if len(logical) > self._device_max_message:
                raise FragmentError("reassembled message exceeds negotiated Protocol Info limit")
            self._record("RX_LOGICAL", outcome="COMPLETE", detail=f"{len(logical)} bytes", raw=logical)
            if receiver is not None:
                receiver(logical)
        except Exception as exc:
            # Native notification callbacks must not leak Python exceptions into
            # an OS BLE dispatch thread; _fail still closes the link and notifies Runtime.
            try:
                self._fail(f"invalid UDAS Data notification: {exc}", exc)
            except TransportError:
                return

    def write(self, logical_message):
        message = bytes(logical_message)
        with self._lock:
            if not self._connected or not self._subscribed or self._mtu is None:
                raise TransportError("BLE GATT transport is not READY")
            if len(message) > self._device_max_message or len(message) > self.max_logical_message:
                raise TransportError("logical message exceeds negotiated/configured device limit")
            if self._tx_transfer_id >= 0xFFFF:
                raise TransportError("BLE Transfer ID exhausted; reconnect before next message")
            self._tx_transfer_id += 1
            transfer_id = self._tx_transfer_id
            mtu = self._mtu
        try:
            packets = fragment_message(message, att_mtu=mtu, transfer_id=transfer_id)
            for packet in packets:
                # ATT Write Request response confirms this fragment only.
                accepted = self.backend.write_characteristic(
                    self.profile.control_point_uuid, packet, response=True
                )
                if accepted is False:
                    raise TransportError("native backend rejected a Control Point Write Request")
            self._record("TX_SUBMITTED", outcome="GATT_WRITES_ACCEPTED",
                         detail=f"transfer_id={transfer_id}; fragments={len(packets)}",
                         raw=message)
        except Exception as exc:
            self._fail(f"BLE GATT Control Point write failed: {exc}", exc)

    def disconnect(self):
        with self._lock:
            if not self._connected:
                self._reassembler = None
                self._subscribed = False
                return
            self._connected = False
            self._subscribed = False
            self._reassembler = None
            callback = self._disconnect_receiver
        try:
            try:
                self.backend.stop_notify(self.profile.data_uuid)
            except Exception:
                pass
            self.backend.disconnect()
            self._record("DISCONNECT", outcome="CLOSED")
        except Exception as exc:
            self._record("DISCONNECT", outcome="ERROR", detail=str(exc))
            raise TransportError(f"BLE GATT disconnect failed: {exc}") from exc
        finally:
            if callback is not None:
                callback("local disconnect")
