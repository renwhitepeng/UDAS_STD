import XCTest
@testable import UDASIOSAdapter

private struct TestPeripheral: IOSPeripheralHandle {
    let identifier: UUID
}
private struct LinkProvider: IOSTrustedLinkSecurityProviding {
    let value: IOSLinkSecurityFacts?
    func facts(connectionID: String, peripheral: IOSPeripheralHandle) -> IOSLinkSecurityFacts? { value }
}
private struct PrincipalProvider: IOSTrustedPrincipalProviding {
    let value: IOSPrincipalFacts?
    func principal(connectionID: String) -> IOSPrincipalFacts? { value }
}
private struct ThrowingLinkProvider: IOSTrustedLinkSecurityProviding {
    func facts(connectionID: String, peripheral: IOSPeripheralHandle) throws -> IOSLinkSecurityFacts? {
        throw NSError(domain: "test", code: 1)
    }
}
private struct ThrowingPrincipalProvider: IOSTrustedPrincipalProviding {
    func principal(connectionID: String) throws -> IOSPrincipalFacts? {
        throw NSError(domain: "test", code: 2)
    }
}

final class IOSPlatformSecuritySourceTests: XCTestCase {
    func testRegistryIsolatesAndUnregistersConnections() {
        let registry = IOSGattConnectionRegistry()
        let first = TestPeripheral(identifier: UUID())
        let second = TestPeripheral(identifier: UUID())
        registry.register(connectionID: "app-c1", peripheral: first)
        registry.register(connectionID: "app-c2", peripheral: second)
        XCTAssertEqual(registry.peripheral(for: "app-c1")?.identifier, first.identifier)
        XCTAssertEqual(registry.peripheral(for: "app-c2")?.identifier, second.identifier)
        registry.unregister(connectionID: "app-c1")
        XCTAssertNil(registry.peripheral(for: "app-c1"))
        XCTAssertEqual(registry.peripheral(for: "app-c2")?.identifier, second.identifier)
    }

    func testMissingConnectionHasNoSnapshot() {
        let source = IOSPlatformSecuritySource(
            connections: IOSGattConnectionRegistry(),
            principals: PrincipalProvider(value: IOSPrincipalFacts(principalID: "user"))
        )
        XCTAssertNil(source.snapshot(connectionID: "unknown"))
    }

    func testMissingLinkEvidenceFailsClosedAndBondingIsNeverInferred() {
        let registry = IOSGattConnectionRegistry()
        registry.register(connectionID: "c1", peripheral: TestPeripheral(identifier: UUID()))
        let source = IOSPlatformSecuritySource(
            connections: registry,
            linkSecurity: LinkProvider(value: nil),
            principals: PrincipalProvider(value: nil)
        )
        let snapshot = source.snapshot(connectionID: "c1")
        XCTAssertEqual(snapshot?.linkEncrypted, false)
        XCTAssertEqual(snapshot?.linkAuthenticated, false)
        XCTAssertEqual(snapshot?.bonded, false)
        XCTAssertNil(snapshot?.principalID)
        XCTAssertEqual(snapshot?.roles, [])
    }

    func testTrustedFactsAndPrincipalAreCopiedIntoSnapshot() {
        let registry = IOSGattConnectionRegistry()
        registry.register(connectionID: "c1", peripheral: TestPeripheral(identifier: UUID()))
        let source = IOSPlatformSecuritySource(
            connections: registry,
            linkSecurity: LinkProvider(value: IOSLinkSecurityFacts(encrypted: true, authenticated: true)),
            principals: PrincipalProvider(value: IOSPrincipalFacts(principalID: "user-1", roles: ["owner"]))
        )
        let snapshot = source.snapshot(connectionID: "c1")
        XCTAssertEqual(snapshot?.linkEncrypted, true)
        XCTAssertEqual(snapshot?.linkAuthenticated, true)
        XCTAssertEqual(snapshot?.bonded, false)
        XCTAssertEqual(snapshot?.principalID, "user-1")
        XCTAssertEqual(snapshot?.roles, ["owner"])
    }

    func testThrowingTrustedProvidersFailClosed() {
        let registry = IOSGattConnectionRegistry()
        registry.register(connectionID: "c1", peripheral: TestPeripheral(identifier: UUID()))
        let source = IOSPlatformSecuritySource(
            connections: registry,
            linkSecurity: ThrowingLinkProvider(),
            principals: ThrowingPrincipalProvider()
        )
        let snapshot = source.snapshot(connectionID: "c1")
        XCTAssertEqual(snapshot?.linkEncrypted, false)
        XCTAssertEqual(snapshot?.linkAuthenticated, false)
        XCTAssertNil(snapshot?.principalID)
        XCTAssertEqual(snapshot?.roles, [])
        XCTAssertEqual(snapshot?.bonded, false)
    }

    func testLifecycleManagerRefreshesAndInvalidatesOnDisconnect() {
        let registry = IOSGattConnectionRegistry()
        registry.register(connectionID: "c1", peripheral: TestPeripheral(identifier: UUID()))
        let source = IOSPlatformSecuritySource(
            connections: registry,
            linkSecurity: LinkProvider(value: IOSLinkSecurityFacts(encrypted: true, authenticated: true)),
            principals: PrincipalProvider(value: IOSPrincipalFacts(principalID: "user-1", roles: ["owner"]))
        )
        let manager = IOSPlatformSecurityAdapterManager(source: source)
        let store = manager.onConnectionEstablished("c1")
        XCTAssertNil(store.snapshot())
        XCTAssertTrue(manager.onPrincipalAuthenticated("c1"))
        XCTAssertEqual(store.snapshot()?.principalID, "user-1")
        XCTAssertEqual(manager.onCredentialRevoked("user-1"), 1)
        XCTAssertNil(store.snapshot())
        registry.unregister(connectionID: "c1")
        XCTAssertTrue(manager.onDisconnected("c1"))
        XCTAssertEqual(manager.activeConnectionCount, 0)
        XCTAssertNil(store.snapshot())
    }

    func testStoreRejectsStaleGenerationBind() {
        let store = IOSSecurityContextStore()
        let oldGeneration = store.generation
        _ = store.invalidate()
        let stale = IOSPlatformSecuritySnapshot(
            linkEncrypted: true, linkAuthenticated: true,
            principalID: "stale", roles: ["owner"]
        )
        XCTAssertFalse(store.bind(stale, expectedGeneration: oldGeneration))
        XCTAssertNil(store.snapshot())
    }

    func testCredentialRevocationWinsAgainstInFlightSnapshotRead() {
        final class BlockingPrincipalProvider: IOSTrustedPrincipalProviding {
            let started = DispatchSemaphore(value: 0)
            let release = DispatchSemaphore(value: 0)
            func principal(connectionID: String) throws -> IOSPrincipalFacts? {
                started.signal()
                _ = release.wait(timeout: .now() + 3)
                return IOSPrincipalFacts(principalID: "revoked-user", roles: ["owner"])
            }
        }

        let registry = IOSGattConnectionRegistry()
        registry.register(connectionID: "c1", peripheral: TestPeripheral(identifier: UUID()))
        let principalProvider = BlockingPrincipalProvider()
        let source = IOSPlatformSecuritySource(
            connections: registry,
            linkSecurity: LinkProvider(value: IOSLinkSecurityFacts(encrypted: true, authenticated: true)),
            principals: principalProvider
        )
        let manager = IOSPlatformSecurityAdapterManager(source: source)
        let store = manager.onConnectionEstablished("c1")
        let finished = expectation(description: "refresh finished")
        DispatchQueue.global().async {
            XCTAssertFalse(manager.refresh("c1"))
            finished.fulfill()
        }

        XCTAssertEqual(principalProvider.started.wait(timeout: .now() + 2), .success)
        XCTAssertEqual(manager.onCredentialRevoked("revoked-user"), 0)
        principalProvider.release.signal()
        wait(for: [finished], timeout: 3)
        XCTAssertNil(store.snapshot())
    }

    func testOwnershipChangeAndFactoryResetWinAgainstInFlightSnapshotRead() {
        final class BlockingPrincipalProvider: IOSTrustedPrincipalProviding {
            let started = DispatchSemaphore(value: 0)
            let release = DispatchSemaphore(value: 0)
            func principal(connectionID: String) throws -> IOSPrincipalFacts? {
                started.signal()
                _ = release.wait(timeout: .now() + 3)
                return IOSPrincipalFacts(principalID: "old-owner", roles: ["owner"])
            }
        }

        for transition in ["ownership", "factory-reset"] {
            let registry = IOSGattConnectionRegistry()
            registry.register(connectionID: "c1", peripheral: TestPeripheral(identifier: UUID()))
            let provider = BlockingPrincipalProvider()
            let source = IOSPlatformSecuritySource(connections: registry, principals: provider)
            let manager = IOSPlatformSecurityAdapterManager(source: source)
            let store = manager.onConnectionEstablished("c1")
            let finished = expectation(description: "\(transition) refresh finished")
            DispatchQueue.global().async {
                XCTAssertFalse(manager.refresh("c1"))
                finished.fulfill()
            }

            XCTAssertEqual(provider.started.wait(timeout: .now() + 2), .success)
            if transition == "ownership" {
                XCTAssertEqual(manager.onOwnershipChanged(), 1)
            } else {
                XCTAssertEqual(manager.onFactoryReset(), 1)
            }
            provider.release.signal()
            wait(for: [finished], timeout: 3)
            XCTAssertNil(store.snapshot())
        }
    }

}
