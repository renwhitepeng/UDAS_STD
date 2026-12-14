package org.udas.android

import android.bluetooth.BluetoothDevice
import org.junit.Assert.*
import org.junit.Test
import org.mockito.Mockito
import org.udas.PlatformSecurityAdapterManager

class AndroidPlatformSecuritySourceTest {
    private fun device(bondState: Int): BluetoothDevice =
        Mockito.mock(BluetoothDevice::class.java).also {
            Mockito.`when`(it.bondState).thenReturn(bondState)
        }

    @Test
    fun registryKeepsOpaqueConnectionScopesIndependentAndUnregisters() {
        val registry = InMemoryAndroidGattConnectionRegistry()
        val first = device(BluetoothDevice.BOND_BONDED)
        val second = device(BluetoothDevice.BOND_NONE)

        registry.register("app-connection-1", first)
        registry.register("app-connection-2", second)

        assertSame(first, registry.deviceFor("app-connection-1"))
        assertSame(second, registry.deviceFor("app-connection-2"))
        registry.unregister("app-connection-1")
        assertNull(registry.deviceFor("app-connection-1"))
        assertSame(second, registry.deviceFor("app-connection-2"))
    }

    @Test(expected = IllegalArgumentException::class)
    fun registryRejectsBlankConnectionId() {
        InMemoryAndroidGattConnectionRegistry().register(" ", device(BluetoothDevice.BOND_NONE))
    }

    @Test
    fun missingConnectionReturnsNoSecuritySnapshot() {
        val source = AndroidPlatformSecuritySource(
            InMemoryAndroidGattConnectionRegistry(),
            AndroidTrustedLinkSecurityProvider { _, _ -> AndroidLinkSecurityFacts(true, true) },
            AndroidTrustedPrincipalProvider { AndroidPrincipalFacts("principal") }
        )
        assertNull(source.snapshot("unknown"))
    }

    @Test
    fun missingLinkEvidenceAndPrincipalFailClosedButBondingIsReadLocally() {
        val registry = InMemoryAndroidGattConnectionRegistry()
        registry.register("c1", device(BluetoothDevice.BOND_BONDED))
        val source = AndroidPlatformSecuritySource(
            registry,
            AndroidTrustedLinkSecurityProvider { _, _ -> null },
            AndroidTrustedPrincipalProvider { null }
        )

        val snapshot = source.snapshot("c1")!!
        assertFalse(snapshot.linkEncrypted)
        assertFalse(snapshot.linkAuthenticated)
        assertTrue(snapshot.bonded)
        assertNull(snapshot.principalId)
        assertTrue(snapshot.roles.isEmpty())
    }

    @Test
    fun trustedLinkAndPrincipalFactsAreCopiedIntoSnapshot() {
        val registry = InMemoryAndroidGattConnectionRegistry()
        registry.register("c1", device(BluetoothDevice.BOND_NONE))
        val roles = mutableSetOf("owner")
        val source = AndroidPlatformSecuritySource(
            registry,
            AndroidTrustedLinkSecurityProvider { _, _ -> AndroidLinkSecurityFacts(true, true) },
            AndroidTrustedPrincipalProvider { AndroidPrincipalFacts("user-1", roles) }
        )

        val snapshot = source.snapshot("c1")!!
        roles.add("admin")

        assertTrue(snapshot.linkEncrypted)
        assertTrue(snapshot.linkAuthenticated)
        assertFalse(snapshot.bonded)
        assertEquals("user-1", snapshot.principalId)
        assertEquals(setOf("owner"), snapshot.roles)
    }

    @Test
    fun providerExceptionsFailClosed() {
        val registry = InMemoryAndroidGattConnectionRegistry()
        registry.register("c1", device(BluetoothDevice.BOND_NONE))
        val source = AndroidPlatformSecuritySource(
            registry,
            AndroidTrustedLinkSecurityProvider { _, _ -> throw IllegalArgumentException("unavailable") },
            AndroidTrustedPrincipalProvider { throw IllegalArgumentException("session unavailable") }
        )

        val snapshot = source.snapshot("c1")!!
        assertFalse(snapshot.linkEncrypted)
        assertFalse(snapshot.linkAuthenticated)
        assertNull(snapshot.principalId)
        assertTrue(snapshot.roles.isEmpty())
    }

    @Test
    fun lifecycleBridgeRefreshesRevokesAndDisconnects() {
        val registry = InMemoryAndroidGattConnectionRegistry()
        registry.register("c1", device(BluetoothDevice.BOND_BONDED))
        val source = AndroidPlatformSecuritySource(
            registry,
            AndroidTrustedLinkSecurityProvider { _, _ -> AndroidLinkSecurityFacts(true, true) },
            AndroidTrustedPrincipalProvider { AndroidPrincipalFacts("user-1", setOf("owner")) }
        )
        val manager = PlatformSecurityAdapterManager(source)
        val lifecycle = AndroidUdasSecurityLifecycle(manager)
        val store = lifecycle.onConnectionEstablished("c1")

        assertTrue(lifecycle.onPrincipalAuthenticated("c1"))
        assertEquals("user-1", store.snapshot()?.principalId)
        assertTrue(lifecycle.onLinkSecurityChanged("c1"))
        assertEquals("user-1", store.snapshot()?.principalId)

        assertEquals(1, lifecycle.onCredentialRevoked("user-1"))
        assertNull(store.snapshot())

        registry.unregister("c1")
        assertTrue(lifecycle.onDisconnected("c1"))
        assertEquals(0, manager.activeConnectionCount())
        assertNull(store.snapshot())
    }
    @Test
    fun unavailableBondStatePermissionFailsClosed() {
        val registry = InMemoryAndroidGattConnectionRegistry()
        val denied = Mockito.mock(BluetoothDevice::class.java)
        Mockito.`when`(denied.bondState).thenThrow(SecurityException("Bluetooth permission denied"))
        registry.register("c1", denied)
        val source = AndroidPlatformSecuritySource(
            registry,
            AndroidTrustedLinkSecurityProvider { _, _ -> AndroidLinkSecurityFacts(true, true) },
            AndroidTrustedPrincipalProvider { AndroidPrincipalFacts("user-1") }
        )

        val snapshot = source.snapshot("c1")!!
        assertFalse(snapshot.bonded)
        assertTrue(snapshot.linkEncrypted)
        assertTrue(snapshot.linkAuthenticated)
    }

}
