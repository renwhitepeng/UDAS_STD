"""Async transport contract for native event-driven UDAS platform APIs.

This contract deliberately stops at complete UDAS logical messages. Native BLE
callbacks must be marshalled onto the adapter's owning event loop before invoking
the receiver; they must never block an OS callback/UI thread.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable


class AsyncTransportAdapter(ABC):
    """One connection-scoped asynchronous transport.

    Lifecycle:
      1. set_receiver() exactly once before connect().
      2. await connect(device_id); return only when transport is ready to carry
         logical UDAS messages (GATT discovery, Protocol Info, MTU and Notify
         setup belong inside a BLE implementation).
      3. await write(message) for one complete logical message.
      4. await disconnect() to stop callbacks and release native resources.

    A write completion confirms local transport acceptance only, never a UDAS
    RESPONSE or Operation completion. Implementations must not silently retry
    messages or fragments. Reconnect creates a fresh adapter/connection scope.
    """

    @abstractmethod
    def set_receiver(
        self,
        on_data: Callable[[bytes], None],
        on_disconnect: Callable[[BaseException | None], None],
    ) -> None:
        """Register complete-message and terminal-disconnect callbacks."""

    @abstractmethod
    async def connect(self, device_id: str) -> None:
        """Connect and finish transport bootstrap, or raise TransportError."""

    @abstractmethod
    async def write(self, logical_message: bytes) -> None:
        """Send one complete logical message, or raise TransportError."""

    @abstractmethod
    async def disconnect(self) -> None:
        """Idempotently close and release the current connection."""


class AsyncTransportError(ConnectionError):
    """An asynchronous transport-level failure; no UDAS result is implied."""
