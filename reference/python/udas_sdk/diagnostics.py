"""Bounded, payload-safe transport diagnostics for UDAS host applications."""
from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
from threading import RLock


class DiagnosticTrace:
    """Thread-safe bounded event recorder; raw payload capture is opt-in."""

    def __init__(self, *, capacity=2000, capture_raw=False, callback=None):
        if not isinstance(capacity, int) or isinstance(capacity, bool) or capacity < 1:
            raise ValueError("capacity must be a positive integer")
        self.capacity = capacity
        self.capture_raw = bool(capture_raw)
        self.callback = callback
        self._events = deque(maxlen=capacity)
        self._lock = RLock()

    def record(self, category, event, *, device_id=None, transaction_id=None,
               resource_id=None, outcome=None, detail=None, raw=None):
        item = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "category": str(category),
            "event": str(event),
            "device_id": device_id,
            "transaction_id": transaction_id,
            "resource_id": resource_id,
            "outcome": outcome,
            "detail": detail,
        }
        if self.capture_raw and raw is not None:
            item["raw_hex"] = bytes(raw).hex()
        with self._lock:
            self._events.append(item)
        if self.callback is not None:
            try:
                self.callback(dict(item))
            except Exception:
                pass
        return dict(item)

    def snapshot(self, *, device_id=None, limit=None):
        with self._lock:
            events = list(self._events)
        if device_id is not None:
            events = [item for item in events if item["device_id"] == device_id]
        if limit is not None:
            count = max(0, int(limit))
            events = events[-count:] if count else []
        return [dict(item) for item in events]


class TracingTransportAdapter:
    """Decorator that records transport lifecycle and complete logical frames."""

    def __init__(self, adapter, trace: DiagnosticTrace, *, device_id=None):
        self.adapter = adapter
        self.trace = trace
        self.device_id = device_id

    def set_receiver(self, on_data, on_disconnect):
        def receive(raw):
            self.trace.record(
                "TRANSPORT", "RX", device_id=self.device_id,
                outcome="RECEIVED", raw=raw,
            )
            on_data(raw)

        def disconnected(reason=None):
            self.trace.record(
                "TRANSPORT", "DISCONNECT", device_id=self.device_id,
                outcome="CLOSED", detail=str(reason) if reason is not None else None,
            )
            on_disconnect(reason)

        self.adapter.set_receiver(receive, disconnected)

    def connect(self, device_id):
        self.device_id = str(device_id)
        self.trace.record("TRANSPORT", "CONNECT", device_id=self.device_id, outcome="STARTED")
        try:
            result = self.adapter.connect(device_id)
            self.trace.record("TRANSPORT", "CONNECT", device_id=self.device_id, outcome="ACCEPTED")
            return result
        except Exception as exc:
            self.trace.record("TRANSPORT", "CONNECT", device_id=self.device_id,
                              outcome="ERROR", detail=str(exc))
            raise

    def write(self, logical_message):
        frame = bytes(logical_message)
        self.trace.record("TRANSPORT", "TX", device_id=self.device_id,
                          outcome="SUBMITTED", raw=frame)
        try:
            result = self.adapter.write(frame)
            self.trace.record("TRANSPORT", "TX", device_id=self.device_id, outcome="ACCEPTED")
            return result
        except Exception as exc:
            self.trace.record("TRANSPORT", "TX", device_id=self.device_id,
                              outcome="ERROR", detail=str(exc), raw=frame)
            raise

    def disconnect(self):
        self.trace.record("TRANSPORT", "DISCONNECT", device_id=self.device_id, outcome="REQUESTED")
        try:
            return self.adapter.disconnect()
        except Exception as exc:
            self.trace.record("TRANSPORT", "DISCONNECT", device_id=self.device_id,
                              outcome="ERROR", detail=str(exc))
            raise
