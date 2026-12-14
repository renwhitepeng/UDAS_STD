import CoreBluetooth
import Foundation

/// A locally registered CoreBluetooth peripheral handle for one live GATT connection.
/// App code creates the connection ID; never populate this registry from UDAS frames.
public protocol IOSPeripheralHandle {
    var identifier: UUID { get }
}

/// Production wrapper around CoreBluetooth's CBPeripheral.
public struct CoreBluetoothPeripheralHandle: IOSPeripheralHandle {
    public let peripheral: CBPeripheral
    public init(_ peripheral: CBPeripheral) { self.peripheral = peripheral }
    public var identifier: UUID { peripheral.identifier }
}

/// Thread-safe registry scoped by app-generated opaque connection identifiers.
public final class IOSGattConnectionRegistry {
    private let lock = NSLock()
    private var peripherals: [String: IOSPeripheralHandle] = [:]
    public init() {}

    public func register(connectionID: String, peripheral: IOSPeripheralHandle) {
        precondition(!connectionID.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty,
                     "connectionID must not be blank")
        lock.lock()
        defer { lock.unlock() }
        peripherals[connectionID] = peripheral
    }

    public func unregister(connectionID: String) {
        lock.lock()
        defer { lock.unlock() }
        peripherals.removeValue(forKey: connectionID)
    }

    public func peripheral(for connectionID: String) -> IOSPeripheralHandle? {
        lock.lock()
        defer { lock.unlock() }
        return peripherals[connectionID]
    }
}

/// Unknown link facts default to false. Providers must use trusted, local evidence.
public struct IOSLinkSecurityFacts: Equatable {
    public let encrypted: Bool
    public let authenticated: Bool
    public init(encrypted: Bool = false, authenticated: Bool = false) {
        self.encrypted = encrypted
        self.authenticated = authenticated
    }
}

public struct IOSPrincipalFacts {
    public let principalID: String?
    public let roles: Set<String>
    public init(principalID: String?, roles: Set<String> = []) {
        self.principalID = principalID
        self.roles = roles
    }
}

public protocol IOSTrustedLinkSecurityProviding {
    func facts(connectionID: String, peripheral: IOSPeripheralHandle) throws -> IOSLinkSecurityFacts?
}

public protocol IOSTrustedPrincipalProviding {
    func principal(connectionID: String) throws -> IOSPrincipalFacts?
}

/// Normalized snapshot matching UDAS SecurityContext dimensions.
/// bonded is always false because CoreBluetooth does not expose a supported
/// public per-peripheral bond-state API. Do not infer bonding from connection state.
public struct IOSPlatformSecuritySnapshot: Equatable {
    public let linkEncrypted: Bool
    public let linkAuthenticated: Bool
    public let bonded: Bool = false
    public let principalID: String?
    public let roles: Set<String>

    public init(linkEncrypted: Bool, linkAuthenticated: Bool,
                principalID: String?, roles: Set<String>) {
        self.linkEncrypted = linkEncrypted
        self.linkAuthenticated = linkAuthenticated
        self.principalID = principalID
        self.roles = roles
    }
}

/// iOS-facing trusted source. Missing provider evidence fails closed.
public final class IOSPlatformSecuritySource {
    private let connections: IOSGattConnectionRegistry
    private let linkSecurity: IOSTrustedLinkSecurityProviding?
    private let principals: IOSTrustedPrincipalProviding

    public init(connections: IOSGattConnectionRegistry,
                linkSecurity: IOSTrustedLinkSecurityProviding? = nil,
                principals: IOSTrustedPrincipalProviding) {
        self.connections = connections
        self.linkSecurity = linkSecurity
        self.principals = principals
    }

    public func snapshot(connectionID: String) -> IOSPlatformSecuritySnapshot? {
        guard let peripheral = connections.peripheral(for: connectionID) else { return nil }
        let linkFacts = try? linkSecurity?.facts(connectionID: connectionID, peripheral: peripheral)
        let principal = try? principals.principal(connectionID: connectionID)
        return IOSPlatformSecuritySnapshot(
            linkEncrypted: linkFacts?.encrypted == true,
            linkAuthenticated: linkFacts?.authenticated == true,
            principalID: principal?.principalID,
            roles: principal?.roles ?? []
        )
    }
}


/// Thread-safe, connection-scoped store for normalized iOS security facts.
/// A generation token prevents callbacks from an invalidated lifecycle from rebinding.
public final class IOSSecurityContextStore {
    private let lock = NSLock()
    private var current: IOSPlatformSecuritySnapshot?
    private var currentGeneration: UInt64 = 0

    public init() {}

    public var generation: UInt64 {
        lock.lock(); defer { lock.unlock() }
        return currentGeneration
    }

    @discardableResult
    public func invalidate() -> UInt64 {
        lock.lock(); defer { lock.unlock() }
        current = nil
        currentGeneration &+= 1
        return currentGeneration
    }

    @discardableResult
    public func bind(_ snapshot: IOSPlatformSecuritySnapshot,
                     expectedGeneration: UInt64) -> Bool {
        lock.lock(); defer { lock.unlock() }
        guard expectedGeneration == currentGeneration else { return false }
        current = IOSPlatformSecuritySnapshot(
            linkEncrypted: snapshot.linkEncrypted,
            linkAuthenticated: snapshot.linkAuthenticated,
            principalID: snapshot.principalID,
            roles: snapshot.roles
        )
        currentGeneration &+= 1
        return true
    }

    public func snapshot() -> IOSPlatformSecuritySnapshot? {
        lock.lock(); defer { lock.unlock() }
        return current
    }

    @discardableResult
    public func revokePrincipal(_ principalID: String) -> Bool {
        lock.lock(); defer { lock.unlock() }
        guard current?.principalID == principalID else { return false }
        current = nil
        currentGeneration &+= 1
        return true
    }
}

/// Coordinates per-connection iOS security context lifecycle and revocation races.
/// It mirrors the Kotlin/Python platform-neutral manager semantics; the host must
/// still enforce the same generation at its UDAS dispatch/commit boundary.
public final class IOSPlatformSecurityAdapterManager {
    private let lock = NSRecursiveLock()
    private let source: IOSPlatformSecuritySource
    private var stores: [String: IOSSecurityContextStore] = [:]
    private var revocationEpoch: UInt64 = 0

    public init(source: IOSPlatformSecuritySource) { self.source = source }

    @discardableResult
    public func onConnectionEstablished(_ connectionID: String) -> IOSSecurityContextStore {
        precondition(!connectionID.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty,
                     "connectionID must not be blank")
        lock.lock(); defer { lock.unlock() }
        stores.removeValue(forKey: connectionID)?.invalidate()
        let store = IOSSecurityContextStore()
        stores[connectionID] = store
        return store
    }

    @discardableResult
    public func refresh(_ connectionID: String) -> Bool {
        lock.lock()
        guard let store = stores[connectionID] else { lock.unlock(); return false }
        let observedEpoch = revocationEpoch
        lock.unlock()

        let expectedGeneration = store.invalidate()
        guard let snapshot = source.snapshot(connectionID: connectionID) else { return false }

        lock.lock(); defer { lock.unlock() }
        guard stores[connectionID] === store, revocationEpoch == observedEpoch else { return false }
        return store.bind(snapshot, expectedGeneration: expectedGeneration)
    }

    @discardableResult
    public func onLinkSecurityChanged(_ connectionID: String) -> Bool { refresh(connectionID) }

    @discardableResult
    public func onPrincipalAuthenticated(_ connectionID: String) -> Bool { refresh(connectionID) }

    @discardableResult
    public func onDisconnected(_ connectionID: String) -> Bool {
        lock.lock()
        let store = stores.removeValue(forKey: connectionID)
        lock.unlock()
        guard let store else { return false }
        store.invalidate()
        return true
    }

    @discardableResult
    public func onCredentialRevoked(_ principalID: String) -> Int {
        lock.lock()
        revocationEpoch &+= 1
        let activeStores = Array(stores.values)
        lock.unlock()
        return activeStores.reduce(0) { $0 + ($1.revokePrincipal(principalID) ? 1 : 0) }
    }

    @discardableResult
    public func onOwnershipChanged() -> Int { invalidateAll() }

    @discardableResult
    public func onFactoryReset() -> Int { invalidateAll() }

    public func store(for connectionID: String) -> IOSSecurityContextStore? {
        lock.lock(); defer { lock.unlock() }
        return stores[connectionID]
    }

    public var activeConnectionCount: Int {
        lock.lock(); defer { lock.unlock() }
        return stores.count
    }

    private func invalidateAll() -> Int {
        lock.lock()
        // Reject every source snapshot already in flight before invalidating stores.
        revocationEpoch &+= 1
        let activeStores = Array(stores.values)
        lock.unlock()
        activeStores.forEach { $0.invalidate() }
        return activeStores.count
    }
}
