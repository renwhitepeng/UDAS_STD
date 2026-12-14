package org.udas

/**
 * Trusted, local source of normalized security facts for one live transport connection.
 *
 * Implementations must read from the BLE host/OS and trusted application identity
 * subsystem. They must never derive security state from UDAS frames or UI claims.
 * Returning null (or throwing) means that no trustworthy snapshot is available.
 */
fun interface PlatformSecuritySource {
    fun snapshot(connectionId: String): SecurityContext?
}

/**
 * Coordinates one SecurityContextStore per active connection.
 *
 * The manager owns lifecycle ordering; platform-specific code only supplies
 * [PlatformSecuritySource]. A refresh always invalidates first, then reads a new
 * trusted snapshot and generation-guards the bind so late callbacks cannot
 * resurrect an obsolete session.
 */
class PlatformSecurityAdapterManager(
    private val source: PlatformSecuritySource
) {
    private val lock = Any()
    private val stores = mutableMapOf<String, SecurityContextStore>()
    // Invalidates snapshots already being loaded when a global credential revocation occurs.
    private var revocationEpoch: Long = 0

    /** Create a fresh, initially unauthorised connection scope. */
    fun onConnectionEstablished(connectionId: String): SecurityContextStore {
        require(connectionId.isNotBlank()) { "connectionId must not be blank" }
        return synchronized(lock) {
            stores.remove(connectionId)?.invalidate()
            SecurityContextStore().also { stores[connectionId] = it }
        }
    }

    /**
     * Refresh after link security or principal authentication changes.
     * Invalidation happens before consulting the source. Missing/failed source
     * data leaves the connection fail-closed and returns false.
     */
    fun refresh(connectionId: String): Boolean {
        val (store, observedRevocationEpoch) = synchronized(lock) {
            (stores[connectionId] ?: return false) to revocationEpoch
        }
        val expectedGeneration = store.invalidate()
        val snapshot = try { source.snapshot(connectionId) } catch (_: Exception) { null }
        if (snapshot == null) return false
        return synchronized(lock) {
            // Check map identity and revocation epoch while holding the manager lock
            // through bind, so a concurrent disconnect/replacement/revocation wins.
            if (stores[connectionId] !== store || revocationEpoch != observedRevocationEpoch) {
                return@synchronized false
            }
            try {
                store.bind(snapshot, expectedGeneration)
                true
            } catch (_: IllegalStateException) {
                false
            }
        }
    }

    fun onLinkSecurityChanged(connectionId: String): Boolean = refresh(connectionId)

    fun onPrincipalAuthenticated(connectionId: String): Boolean = refresh(connectionId)

    /** Invalidate then remove the connection; existing providers remain fail-closed. */
    fun onDisconnected(connectionId: String): Boolean {
        val store = synchronized(lock) { stores.remove(connectionId) } ?: return false
        store.invalidate()
        return true
    }

    /** Revoke the principal across all active connection scopes. */
    fun onCredentialRevoked(principalId: String): Int {
        val snapshot = synchronized(lock) {
            // Even a store with no bound context may have an in-flight source read.
            // Advance the epoch first so that callback cannot bind the revoked identity.
            revocationEpoch += 1
            stores.values.toList()
        }
        return snapshot.count { it.revokePrincipal(principalId) }
    }

    /** Invalidate every current session after ownership changes. */
    fun onOwnershipChanged(): Int = invalidateAll()

    /** Invalidate every current session after factory reset. */
    fun onFactoryReset(): Int = invalidateAll()

    fun storeFor(connectionId: String): SecurityContextStore? =
        synchronized(lock) { stores[connectionId] }

    fun providerFor(connectionId: String): (() -> SecurityContext)? =
        storeFor(connectionId)?.asProvider()

    fun activeConnectionCount(): Int = synchronized(lock) { stores.size }

    private fun invalidateAll(): Int {
        val snapshot = synchronized(lock) {
            // Reject source snapshots already in flight across ownership/reset transitions.
            revocationEpoch += 1
            stores.values.toList()
        }
        snapshot.forEach { it.invalidate() }
        return snapshot.size
    }
}
