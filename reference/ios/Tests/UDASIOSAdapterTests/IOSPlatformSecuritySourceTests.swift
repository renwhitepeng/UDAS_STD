import XCTest
@testable import UDASIOSAdapter

private struct TestPeripheral: IOSPeripheralHandle {
    let identifier: UUID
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
}
