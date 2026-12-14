package org.udas

import org.junit.jupiter.api.Assertions.*
import org.junit.jupiter.api.Test
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicReference

class PlatformSecurityAdapterManagerTest {
    @Test
    fun newConnectionStartsUnauthorisedAndRefreshBindsTrustedSnapshot() {
        val manager = PlatformSecurityAdapterManager(
            PlatformSecuritySource { SecurityContext(linkEncrypted = true, principalId = "owner-A") }
        )
        val store = manager.onConnectionEstablished("conn-1")
        val provider = manager.providerFor("conn-1")!!
        assertNull(store.snapshot())
        assertFalse(provider().linkEncrypted)

        assertTrue(manager.onLinkSecurityChanged("conn-1"))
        assertTrue(provider().linkEncrypted)
        assertEquals("owner-A", provider().principalId)
    }

    @Test
    fun unavailableOrThrowingSourceLeavesContextInvalidated() {
        var available = true
        val manager = PlatformSecurityAdapterManager(
            PlatformSecuritySource { if (available) SecurityContext(linkEncrypted = true) else null }
        )
        val store = manager.onConnectionEstablished("conn-1")
        assertTrue(manager.refresh("conn-1"))
        available = false
        assertFalse(manager.onPrincipalAuthenticated("conn-1"))
        assertNull(store.snapshot())
        assertFalse(store.asProvider()().linkEncrypted)

        val throwing = PlatformSecurityAdapterManager(
            PlatformSecuritySource { throw IllegalStateException("platform state unavailable") }
        )
        val failedStore = throwing.onConnectionEstablished("conn-2")
        assertFalse(throwing.refresh("conn-2"))
        assertNull(failedStore.snapshot())
    }

    @Test
    fun disconnectInvalidatesOldProviderAndReconnectGetsNewStore() {
        val manager = PlatformSecurityAdapterManager(
            PlatformSecuritySource { SecurityContext(linkEncrypted = true) }
        )
        val oldStore = manager.onConnectionEstablished("conn-1")
        assertTrue(manager.refresh("conn-1"))
        val oldProvider = oldStore.asProvider()
        assertTrue(manager.onDisconnected("conn-1"))
        assertFalse(oldProvider().linkEncrypted)
        assertNull(manager.storeFor("conn-1"))

        val newStore = manager.onConnectionEstablished("conn-1")
        assertNotSame(oldStore, newStore)
        assertNull(newStore.snapshot())
        assertEquals(1, manager.activeConnectionCount())
    }

    @Test
    fun credentialRevocationInvalidatesMatchingPrincipalAcrossConnections() {
        val manager = PlatformSecurityAdapterManager(
            PlatformSecuritySource { id ->
                SecurityContext(linkEncrypted = true, principalId = if (id == "a" || id == "b") "principal-A" else "principal-B")
            }
        )
        val a = manager.onConnectionEstablished("a")
        val b = manager.onConnectionEstablished("b")
        val c = manager.onConnectionEstablished("c")
        listOf("a", "b", "c").forEach { assertTrue(manager.refresh(it)) }

        assertEquals(2, manager.onCredentialRevoked("principal-A"))
        assertNull(a.snapshot())
        assertNull(b.snapshot())
        assertNotNull(c.snapshot())
    }

    @Test
    fun ownershipChangeAndFactoryResetInvalidateAllSessions() {
        val manager = PlatformSecurityAdapterManager(
            PlatformSecuritySource { SecurityContext(linkEncrypted = true) }
        )
        val stores = listOf("a", "b").map {
            manager.onConnectionEstablished(it).also { _ -> assertTrue(manager.refresh(it)) }
        }
        assertEquals(2, manager.onOwnershipChanged())
        stores.forEach { assertNull(it.snapshot()) }

        stores.forEachIndexed { index, store ->
            assertTrue(manager.refresh(if (index == 0) "a" else "b"))
            assertTrue(store.snapshot()!!.linkEncrypted)
        }
        assertEquals(2, manager.onFactoryReset())
        stores.forEach { assertNull(it.snapshot()) }
    }

    @Test
    fun lateSnapshotCannotRebindAfterDisconnect() {
        val enteredSource = CountDownLatch(1)
        val releaseSource = CountDownLatch(1)
        val manager = PlatformSecurityAdapterManager(
            PlatformSecuritySource {
                enteredSource.countDown()
                check(releaseSource.await(2, TimeUnit.SECONDS))
                SecurityContext(linkEncrypted = true, principalId = "stale")
            }
        )
        val store = manager.onConnectionEstablished("race")
        val result = AtomicReference<Boolean>()
        val worker = Thread { result.set(manager.refresh("race")) }
        worker.start()
        assertTrue(enteredSource.await(2, TimeUnit.SECONDS))
        assertTrue(manager.onDisconnected("race"))
        releaseSource.countDown()
        worker.join(2000)

        assertFalse(result.get())
        assertNull(store.snapshot())
    }
    @Test
    fun credentialRevocationWinsAgainstInFlightSnapshotBeforePrincipalIsBound() {
        val enteredSource = CountDownLatch(1)
        val releaseSource = CountDownLatch(1)
        val manager = PlatformSecurityAdapterManager(
            PlatformSecuritySource {
                enteredSource.countDown()
                check(releaseSource.await(2, TimeUnit.SECONDS))
                SecurityContext(linkEncrypted = true, principalId = "revoked-principal")
            }
        )
        val store = manager.onConnectionEstablished("revocation-race")
        val result = AtomicReference<Boolean>()
        val worker = Thread { result.set(manager.refresh("revocation-race")) }
        worker.start()
        assertTrue(enteredSource.await(2, TimeUnit.SECONDS))

        // No principal is bound yet, but revocation must still invalidate the pending snapshot.
        assertEquals(0, manager.onCredentialRevoked("revoked-principal"))
        releaseSource.countDown()
        worker.join(2000)

        assertFalse(result.get())
        assertNull(store.snapshot())
    }


    @Test
    fun ownershipChangeAndFactoryResetRejectInFlightSnapshots() {
        listOf("ownership", "factory-reset").forEach { transition ->
            val enteredSource = CountDownLatch(1)
            val releaseSource = CountDownLatch(1)
            val manager = PlatformSecurityAdapterManager(
                PlatformSecuritySource {
                    enteredSource.countDown()
                    check(releaseSource.await(2, TimeUnit.SECONDS))
                    SecurityContext(linkEncrypted = true, principalId = "old-owner")
                }
            )
            val store = manager.onConnectionEstablished("global-transition-race")
            val result = AtomicReference<Boolean>()
            val worker = Thread { result.set(manager.refresh("global-transition-race")) }
            worker.start()
            assertTrue(enteredSource.await(2, TimeUnit.SECONDS))

            if (transition == "ownership") {
                assertEquals(1, manager.onOwnershipChanged())
            } else {
                assertEquals(1, manager.onFactoryReset())
            }
            releaseSource.countDown()
            worker.join(2000)

            assertFalse(result.get())
            assertNull(store.snapshot())
        }
    }


}
