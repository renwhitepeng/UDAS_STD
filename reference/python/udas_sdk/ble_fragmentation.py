"""UDAS BLE application-fragment sender and bounded reassembler.

Wire format follows docs/19-ble-fragmentation.md (7-byte header).
"""
from __future__ import annotations

from dataclasses import dataclass
import time


class FragmentError(ValueError):
    """Malformed or out-of-session UDAS BLE fragment."""


START = 0x01
END = 0x02
HEADER_SIZE = 7


@dataclass
class _Transfer:
    transfer_id: int
    total_length: int
    started_at: float
    data: bytearray
    covered: bytearray
    covered_count: int = 0


class FragmentReassembler:
    """One-transfer, bounded, per-direction reassembly state.

    The caller must create one instance per connection and direction and call
    reset() on disconnect. No partial data is ever delivered to the runtime.
    """

    def __init__(self, *, max_logical_message=4096, timeout=5.0, clock=None):
        if isinstance(max_logical_message, bool) or not isinstance(max_logical_message, int) or max_logical_message < 1 or max_logical_message > 0xFFFF:
            raise ValueError("max_logical_message must be an integer in 1..65535")
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0:
            raise ValueError("timeout must be positive")
        self.max_logical_message = max_logical_message
        self.timeout = float(timeout)
        self._clock = clock or time.monotonic
        self._active = None
        self._last_transfer_id = 0

    @property
    def active_transfer_id(self):
        return self._active.transfer_id if self._active else None

    def reset(self):
        self._active = None
        self._last_transfer_id = 0

    def expire(self):
        if self._active is not None and self._clock() - self._active.started_at >= self.timeout:
            self._active = None
            return True
        return False

    def feed(self, packet):
        raw = bytes(packet)
        if len(raw) <= HEADER_SIZE:
            raise FragmentError("fragment must contain a header and non-empty data")
        flags = raw[0]
        if flags & 0xFC:
            raise FragmentError("reserved fragment flag bits must be zero")
        transfer_id = int.from_bytes(raw[1:3], "little")
        total = int.from_bytes(raw[3:5], "little")
        offset = int.from_bytes(raw[5:7], "little")
        chunk = raw[HEADER_SIZE:]
        end = offset + len(chunk)
        if transfer_id == 0:
            raise FragmentError("Transfer ID zero is reserved")
        if total == 0 or total > self.max_logical_message:
            raise FragmentError("Total Length is outside the configured limit")
        if end > total:
            raise FragmentError("fragment range exceeds Total Length")
        if bool(flags & START) != (offset == 0):
            raise FragmentError("START must appear exactly when Offset is zero")
        if bool(flags & END) != (end == total):
            raise FragmentError("END must appear exactly at Total Length")

        now = self._clock()
        if self._active is not None and now - self._active.started_at >= self.timeout:
            self._active = None
        if transfer_id < self._last_transfer_id:
            raise FragmentError("old or regressing Transfer ID")
        if transfer_id > self._last_transfer_id:
            self._last_transfer_id = transfer_id
            self._active = _Transfer(
                transfer_id, total, now, bytearray(total), bytearray(total)
            )
        elif self._active is None:
            # A timed-out/aborted ID is consumed and cannot be reused.
            raise FragmentError("Transfer ID has already been consumed")
        transfer = self._active
        if transfer is None or transfer.transfer_id != transfer_id:
            raise FragmentError("no active transfer for this Transfer ID")
        if transfer.total_length != total:
            self._active = None
            raise FragmentError("Total Length changed within a transfer")

        for index, value in enumerate(chunk, offset):
            if transfer.covered[index]:
                if transfer.data[index] != value:
                    self._active = None
                    raise FragmentError("conflicting overlapping fragment data")
            else:
                transfer.data[index] = value
                transfer.covered[index] = 1
                transfer.covered_count += 1

        if transfer.covered_count == transfer.total_length:
            result = bytes(transfer.data)
            self._active = None
            return result
        return None


def fragment_message(logical_message, *, att_mtu, transfer_id):
    """Split one logical message into ATT_MTU-3 value payloads."""
    message = bytes(logical_message)
    if not message:
        raise FragmentError("logical message must not be empty")
    if isinstance(att_mtu, bool) or not isinstance(att_mtu, int) or att_mtu < 23 or att_mtu > 0xFFFF:
        raise FragmentError("ATT_MTU must be an integer >= 23")
    if isinstance(transfer_id, bool) or not isinstance(transfer_id, int) or not 1 <= transfer_id <= 0xFFFE:
        raise FragmentError("Transfer ID must be in 1..65534; reconnect before wrap")
    if len(message) > 0xFFFF:
        raise FragmentError("logical message exceeds U16 Total Length")
    chunk_size = att_mtu - 10
    if chunk_size <= 0:
        raise FragmentError("ATT_MTU cannot carry a UDAS fragment")
    packets = []
    for offset in range(0, len(message), chunk_size):
        chunk = message[offset:offset + chunk_size]
        flags = (START if offset == 0 else 0) | (END if offset + len(chunk) == len(message) else 0)
        header = bytes([flags]) + transfer_id.to_bytes(2, "little") + len(message).to_bytes(2, "little") + offset.to_bytes(2, "little")
        packets.append(header + chunk)
    return packets
