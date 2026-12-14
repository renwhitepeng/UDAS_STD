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
    public let bonded: Bool
    public let principalID: String?
    public let roles: Set<String>

    public init(linkEncrypted: Bool, linkAuthenticated: Bool, bonded: Bool = false,
                principalID: String?, roles: Set<String>) {
        self.linkEncrypted = linkEncrypted
        self.linkAuthenticated = linkAuthenticated
        self.bonded = bonded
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
            bonded: false,
            principalID: principal?.principalID,
            roles: principal?.roles ?? []
        )
    }
}
