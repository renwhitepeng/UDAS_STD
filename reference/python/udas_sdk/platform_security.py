"""Platform-neutral connection security lifecycle coordination.

Platform code supplies only trusted snapshots from its local BLE stack and
application identity subsystem. UDAS wire fields and UI claims are never inputs.
"""
from threading import RLock

from .security import SecurityContext, SecurityContextStore


class PlatformSecurityAdapterManager:
    """Own one fail-closed SecurityContextStore per active connection."""

    def __init__(self, source):
        if not callable(source):
            raise TypeError("source must be callable")
        self._source = source
        self._lock = RLock()
        self._stores = {}
        self._revocation_epoch = 0

    def on_connection_established(self, connection_id):
        if not isinstance(connection_id, str) or not connection_id.strip():
            raise ValueError("connection_id must be a non-empty string")
        with self._lock:
            previous = self._stores.pop(connection_id, None)
            if previous is not None:
                previous.invalidate()
            store = SecurityContextStore()
            self._stores[connection_id] = store
            return store

    def refresh(self, connection_id):
        with self._lock:
            store = self._stores.get(connection_id)
            if store is None:
                return False
            observed_revocation_epoch = self._revocation_epoch

        expected_generation = store.invalidate()
        try:
            snapshot = self._source(connection_id)
        except Exception:
            snapshot = None
        if snapshot is None:
            return False

        # Hold the manager lock through bind. This serializes bind against
        # disconnect/replacement and the manager-wide credential revocation epoch.
        with self._lock:
            if (
                self._stores.get(connection_id) is not store
                or self._revocation_epoch != observed_revocation_epoch
            ):
                return False
            try:
                store.bind(snapshot, expected_generation=expected_generation)
                return True
            except (RuntimeError, TypeError):
                return False

    def on_link_security_changed(self, connection_id):
        return self.refresh(connection_id)

    def on_principal_authenticated(self, connection_id):
        return self.refresh(connection_id)

    def on_disconnected(self, connection_id):
        with self._lock:
            store = self._stores.pop(connection_id, None)
        if store is None:
            return False
        store.invalidate()
        return True

    def on_credential_revoked(self, principal_id):
        with self._lock:
            # A context may not yet be bound while its trusted source read is in
            # flight. The epoch prevents that callback from binding after revoke.
            self._revocation_epoch += 1
            stores = tuple(self._stores.values())
        return sum(store.revoke_principal(principal_id) for store in stores)

    def on_ownership_changed(self):
        return self._invalidate_all()

    def on_factory_reset(self):
        return self._invalidate_all()

    def store_for(self, connection_id):
        with self._lock:
            return self._stores.get(connection_id)

    def provider_for(self, connection_id):
        store = self.store_for(connection_id)
        return store.as_provider() if store is not None else None

    def active_connection_count(self):
        with self._lock:
            return len(self._stores)

    def _invalidate_all(self):
        with self._lock:
            # Reject trusted source snapshots already in flight across owner/reset transitions.
            self._revocation_epoch += 1
            stores = tuple(self._stores.values())
        for store in stores:
            store.invalidate()
        return len(stores)
