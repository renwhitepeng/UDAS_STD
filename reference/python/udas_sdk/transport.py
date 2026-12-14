"""Transport adapter contract for the platform-independent UDAS runtime."""
from abc import ABC, abstractmethod


class TransportError(ConnectionError):
    """A transport-level failure; no UDAS application result is implied."""


class TransportAdapter(ABC):
    """Adapter contract.

    Implementations deliver complete UDAS logical messages to the receiver.
    BLE GATT fragmentation/reassembly, MTU negotiation and platform permissions
    belong below this boundary. write() success is not a UDAS operation result.
    """

    @abstractmethod
    def set_receiver(self, on_data, on_disconnect):
        """Register callbacks before connect(). on_data receives bytes."""

    @abstractmethod
    def connect(self, device_id):
        """Open the platform transport connection."""

    @abstractmethod
    def write(self, logical_message):
        """Send one complete logical UDAS message or raise TransportError."""

    @abstractmethod
    def disconnect(self):
        """Close the transport connection."""
