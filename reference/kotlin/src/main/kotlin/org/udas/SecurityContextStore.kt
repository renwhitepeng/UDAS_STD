package org.udas

/**
 * Thread-safe, connection-scoped holder for trusted platform security state.
 *
 * Create one instance per live transport connection. Invalidate it before
 * reconnect, security renegotiation, logout, credential revocation or owner
 * transfer. This class does not discover BLE security facts or cancel handlers
 * that have already been dispatched.
 */
class SecurityContextStore(initialContext: SecurityContext? = null) {
    private val lock = Any()
    private var current: SecurityContext? = null
    private var currentGeneration: Long = 0

    init {
        if (initialContext != null) bind(initialContext)
    }

    val generation: Long
        get() = synchronized(lock) { currentGeneration }

    /**
     * Bind a fresh trusted snapshot. A supplied generation prevents delayed
     * callbacks from a previous connection lifecycle from restoring authority.
     */
    fun bind(context: SecurityContext, expectedGeneration: Long? = null): Long =
        synchronized(lock) {
            if (expectedGeneration != null && expectedGeneration != currentGeneration) {
                throw IllegalStateException("stale connection generation")
            }
            current = context.copy(roles = context.roles.toSet())
            currentGeneration += 1
            currentGeneration
        }

    /** Clear authority and advance the generation. */
    fun invalidate(): Long = synchronized(lock) {
        current = null
        currentGeneration += 1
        currentGeneration
    }

    /** Invalidate only when the active context belongs to the revoked principal. */
    fun revokePrincipal(principalId: String): Boolean = synchronized(lock) {
        if (current?.principalId != principalId) return@synchronized false
        current = null
        currentGeneration += 1
        true
    }

    /** Invalidate connection-scoped authority after device ownership changes. */
    fun invalidateForOwnershipChange(): Long = invalidate()

    /** Return the current immutable-by-convention snapshot, or null if invalidated. */
    fun snapshot(): SecurityContext? = synchronized(lock) { current }

    /** Provider form compatible with ResourceServer; absent context has all trust flags false. */
    fun asProvider(): () -> SecurityContext = { snapshot() ?: SecurityContext() }

    /** Nullable snapshot for adapter lifecycle decisions. */
    operator fun invoke(): SecurityContext? = snapshot()
}
