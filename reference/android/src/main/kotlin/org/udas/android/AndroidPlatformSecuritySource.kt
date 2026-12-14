package org.udas.android

import android.bluetooth.BluetoothDevice
import org.udas.PlatformSecuritySource
import org.udas.SecurityContext

/**
 * The host view of an active Android GATT connection. The device must come from
 * the application live GATT registry, never from a UDAS frame or peer-supplied address.
 */
interface AndroidGattConnectionRegistry {
    fun deviceFor(connectionId: String): BluetoothDevice?
}

/** Unknown link facts are false (fail closed); providers must use trusted evidence. */
data class AndroidLinkSecurityFacts(
    val encrypted: Boolean = false,
    val authenticated: Boolean = false
)

fun interface AndroidTrustedLinkSecurityProvider {
    fun factsFor(connectionId: String, device: BluetoothDevice): AndroidLinkSecurityFacts?
}

data class AndroidPrincipalFacts(
    val principalId: String?,
    val roles: Set<String> = emptySet()
)

fun interface AndroidTrustedPrincipalProvider {
    fun principalFor(connectionId: String): AndroidPrincipalFacts?
}

/**
 * Android implementation of the platform-neutral UDAS security source.
 * Bonding is read from the local BluetoothDevice bond state. Android public APIs
 * do not expose portable per-connection SMP encryption/authentication flags, so
 * those facts require an explicit trusted provider and are never inferred from bond state.
 */
class AndroidPlatformSecuritySource(
    private val connections: AndroidGattConnectionRegistry,
    private val linkSecurity: AndroidTrustedLinkSecurityProvider,
    private val principals: AndroidTrustedPrincipalProvider
) : PlatformSecuritySource {
    override fun snapshot(connectionId: String): SecurityContext? {
        val device = connections.deviceFor(connectionId) ?: return null
        val linkFacts = try { linkSecurity.factsFor(connectionId, device) }
            catch (_: SecurityException) { null }
            catch (_: IllegalStateException) { null }
        val principal = try { principals.principalFor(connectionId) }
            catch (_: SecurityException) { null }
            catch (_: IllegalStateException) { null }
        return SecurityContext(
            linkEncrypted = linkFacts?.encrypted == true,
            linkAuthenticated = linkFacts?.authenticated == true,
            bonded = device.bondState == BluetoothDevice.BOND_BONDED,
            principalId = principal?.principalId,
            roles = principal?.roles?.toSet() ?: emptySet()
        )
    }
}

/** Thin bridge for Android GATT callbacks and trusted identity events. */
class AndroidUdasSecurityLifecycle(
    private val manager: org.udas.PlatformSecurityAdapterManager
) {
    fun onConnectionEstablished(connectionId: String) =
        manager.onConnectionEstablished(connectionId)
    fun onLinkSecurityChanged(connectionId: String): Boolean =
        manager.onLinkSecurityChanged(connectionId)
    fun onPrincipalAuthenticated(connectionId: String): Boolean =
        manager.onPrincipalAuthenticated(connectionId)
    fun onDisconnected(connectionId: String): Boolean = manager.onDisconnected(connectionId)
    fun onCredentialRevoked(principalId: String): Int = manager.onCredentialRevoked(principalId)
    fun onOwnershipChanged(): Int = manager.onOwnershipChanged()
    fun onFactoryReset(): Int = manager.onFactoryReset()
}
