package org.udas

import com.fasterxml.jackson.databind.ObjectMapper
import org.junit.jupiter.api.Assertions.*
import org.junit.jupiter.api.Test

class SecurityContextStoreTest {
    private val mapper = ObjectMapper()

    private fun repositoryRoot(): java.nio.file.Path {
        var current = java.nio.file.Path.of("").toAbsolutePath().normalize()
        while (current.parent != null) {
            if (java.nio.file.Files.exists(current.resolve("tests/vectors/platform-security-adapter.json"))) return current
            current = current.parent
        }
        throw IllegalStateException("could not locate UDAS repository root")
    }

    @Test
    fun connectionInvalidationReconnectAndGenerationGuard() {
        val store = SecurityContextStore()
        assertNull(store.snapshot())
        assertEquals(0L, store.generation)

        val firstGeneration = store.bind(
            SecurityContext(linkEncrypted = true, principalId = "principal-A")
        )
        assertNotNull(store.snapshot())

        val reconnectGeneration = store.invalidate()
        assertNull(store())
        assertTrue(reconnectGeneration > firstGeneration)
        assertThrows(IllegalStateException::class.java) {
            store.bind(
                SecurityContext(linkEncrypted = true, principalId = "principal-A"),
                expectedGeneration = firstGeneration
            )
        }

        val boundGeneration = store.bind(
            SecurityContext(linkEncrypted = true, linkAuthenticated = true, bonded = true),
            expectedGeneration = reconnectGeneration
        )
        assertTrue(boundGeneration > reconnectGeneration)
        assertTrue(store.snapshot()!!.linkAuthenticated)
    }

    @Test
    fun resourceServerProviderFailsClosedWhenStoreIsEmptyOrInvalidated() {
        val store = SecurityContextStore()
        val provider = store.asProvider()
        assertFalse(provider().linkEncrypted)
        assertNull(store.snapshot())

        store.bind(SecurityContext(linkEncrypted = true, principalId = "principal-A"))
        assertTrue(provider().linkEncrypted)

        store.invalidate()
        assertFalse(provider().linkEncrypted)
    }

    @Test
    fun principalRevocationOnlyInvalidatesMatchingContext() {
        val store = SecurityContextStore(SecurityContext(principalId = "principal-A"))
        val generation = store.generation
        assertFalse(store.revokePrincipal("principal-B"))
        assertEquals(generation, store.generation)
        assertTrue(store.revokePrincipal("principal-A"))
        assertNull(store.snapshot())
        assertTrue(store.generation > generation)
    }

    @Test
    fun ownershipChangeInvalidatesAndRejectsStaleRebind() {
        val store = SecurityContextStore(SecurityContext(principalId = "previous-owner"))
        val staleGeneration = store.generation
        val afterTransfer = store.invalidateForOwnershipChange()
        assertNull(store.snapshot())
        assertThrows(IllegalStateException::class.java) {
            store.bind(
                SecurityContext(principalId = "previous-owner"),
                expectedGeneration = staleGeneration
            )
        }
        assertTrue(afterTransfer > staleGeneration)
    }

    @Test
    fun sharedPlatformSecurityVectorRegistryIsLoaded() {
        val vectors = mapper.readTree(
            repositoryRoot().resolve("tests/vectors/platform-security-adapter.json").toFile()
        ).path("vectors")
        assertEquals(12, vectors.size())
        assertEquals("PSA-001", vectors[0].path("id").asText())
        assertEquals("PSA-012", vectors[11].path("id").asText())
        assertEquals(
            12,
            vectors.map { it.path("id").asText() }.toSet().size,
            "vector identifiers must be unique"
        )
    }
}
