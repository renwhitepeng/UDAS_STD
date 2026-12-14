import CoreBluetooth
import Foundation

/// Configured UDAS GATT identifiers. UUIDs are injected from the approved profile;
/// this adapter intentionally does not allocate or freeze standard UUID values.
public struct IOSUdasGattProfile {
    public let service: CBUUID
    public let controlPoint: CBUUID
    public let data: CBUUID
    public let protocolInfo: CBUUID

    public init(service: CBUUID, controlPoint: CBUUID, data: CBUUID, protocolInfo: CBUUID) {
        self.service = service
        self.controlPoint = controlPoint
        self.data = data
        self.protocolInfo = protocolInfo
    }
}

public enum IOSUdasGattError: Error, LocalizedError {
    case bluetoothUnavailable(CBManagerState)
    case invalidLifecycle(String)
    case connectionFailed(String)
    case missingServiceOrCharacteristic(String)
    case unsupportedCharacteristic(String)
    case operationInProgress
    case operationRejected(String)
    case operationTimedOut(String)
    case disconnected

    public var errorDescription: String? {
        switch self {
        case .bluetoothUnavailable(let state): return "CoreBluetooth is unavailable (state: \(state.rawValue))"
        case .invalidLifecycle(let detail): return detail
        case .connectionFailed(let detail): return detail
        case .missingServiceOrCharacteristic(let detail): return detail
        case .unsupportedCharacteristic(let detail): return detail
        case .operationInProgress: return "A UDAS GATT operation is already in progress"
        case .operationRejected(let detail): return detail
        case .operationTimedOut(let detail): return "Timed out waiting for \(detail)"
        case .disconnected: return "The CoreBluetooth peripheral disconnected"
        }
    }
}

/// Callback-based native iOS GATT transport. All CoreBluetooth state is confined to one
/// private serial queue. GATT procedures are serialized; delegate callbacks never block.
///
/// CoreBluetooth does not expose the negotiated ATT MTU. Use maximumWriteValueLength
/// (the actual with-response write payload limit) for fragment sizing; do not infer MTU.
public final class IOSUdasGattTransport: NSObject, CBCentralManagerDelegate, CBPeripheralDelegate {
    public typealias VoidCompletion = (Result<Void, Error>) -> Void
    public typealias DataCompletion = (Result<Data, Error>) -> Void

    private enum OperationKind {
        case readProtocolInfo
        case writeControlPoint(Data)
        case enableDataNotifications
    }

    private struct Operation {
        let kind: OperationKind
        let completion: (Result<Data?, Error>) -> Void
    }

    private let queue = DispatchQueue(label: "org.udas.ios.gatt")
    private let profile: IOSUdasGattProfile
    private let operationTimeout: TimeInterval
    private var central: CBCentralManager!
    private var peripheral: CBPeripheral?
    private var service: CBService?
    private var controlPoint: CBCharacteristic?
    private var dataCharacteristic: CBCharacteristic?
    private var protocolInfoCharacteristic: CBCharacteristic?
    private var connectCompletion: VoidCompletion?
    private var disconnectCompletion: VoidCompletion?
    private var notificationHandler: ((Data) -> Void)?
    private var disconnectHandler: ((Error?) -> Void)?
    private var waitingForBluetoothPower = false
    private var connected = false
    private var closing = false
    private var operations: [Operation] = []
    private var activeOperation: Operation?
    private var operationTimeoutWork: DispatchWorkItem?
    private var connectTimeoutWork: DispatchWorkItem?

    public init(profile: IOSUdasGattProfile, operationTimeout: TimeInterval = 10.0) {
        precondition(operationTimeout > 0)
        self.profile = profile
        self.operationTimeout = operationTimeout
        super.init()
        central = CBCentralManager(delegate: self, queue: queue)
    }

    /// Connects an already selected peripheral and discovers/validates the UDAS GATT profile.
    /// Scanning and user permission UX intentionally remain in the host application.
    public func connectAndDiscover(peripheral target: CBPeripheral, completion: @escaping VoidCompletion) {
        queue.async {
            guard self.peripheral == nil, self.connectCompletion == nil, !self.closing else {
                completion(.failure(IOSUdasGattError.invalidLifecycle("Transport is already connected, connecting, or closing")))
                return
            }
            self.peripheral = target
            self.connectCompletion = completion
            self.waitingForBluetoothPower = true
            let timeout = DispatchWorkItem { [weak self] in
                guard let self, self.connectCompletion != nil else { return }
                self.failConnect(IOSUdasGattError.operationTimedOut("CoreBluetooth connection and service discovery"))
            }
            self.connectTimeoutWork = timeout
            self.queue.asyncAfter(deadline: .now() + self.operationTimeout, execute: timeout)
            if self.central.state == .poweredOn {
                self.beginConnect()
            } else if self.central.state != .unknown && self.central.state != .resetting {
                self.failConnect(IOSUdasGattError.bluetoothUnavailable(self.central.state))
            }
        }
    }

    /// Actual maximum payload accepted by CoreBluetooth for a Write Request.
    /// This is not an ATT MTU and must not be reported as one.
    public func maximumWriteValueLengthWithResponse(completion: @escaping (Result<Int, Error>) -> Void) {
        queue.async {
            guard self.connected, let peripheral = self.peripheral else {
                completion(.failure(IOSUdasGattError.invalidLifecycle("Peripheral is not connected")))
                return
            }
            completion(.success(peripheral.maximumWriteValueLength(for: .withResponse)))
        }
    }

    public func readProtocolInfo(completion: @escaping DataCompletion) {
        enqueue(Operation(kind: .readProtocolInfo) { result in
            switch result {
            case .success(let data):
                if let data { completion(.success(data)) }
                else { completion(.failure(IOSUdasGattError.operationRejected("Protocol Info read returned no data"))) }
            case .failure(let error): completion(.failure(error))
            }
        })
    }

    /// Completion means CoreBluetooth acknowledged the GATT Write Request, not that
    /// the remote UDAS request or Operation has completed.
    public func writeControlPoint(_ data: Data, withResponse: Bool = true, completion: @escaping VoidCompletion) {
        guard withResponse else {
            completion(.failure(IOSUdasGattError.operationRejected("UDAS Control Point requires Write Request with response")))
            return
        }
        enqueue(Operation(kind: .writeControlPoint(data)) { result in
            completion(result.map { _ in () })
        })
    }

    /// CoreBluetooth manages the CCCD write internally. Success is reported only after
    /// didUpdateNotificationStateFor confirms isNotifying == true.
    public func enableDataNotifications(handler: @escaping (Data) -> Void, completion: @escaping VoidCompletion) {
        queue.async { self.notificationHandler = handler }
        enqueue(Operation(kind: .enableDataNotifications) { result in
            completion(result.map { _ in () })
        })
    }

    /// Installs a lifecycle callback for remote or local disconnect. Callback runs on the private serial queue.
    public func setDisconnectHandler(_ handler: ((Error?) -> Void)?) {
        queue.async { self.disconnectHandler = handler }
    }

    public func disconnect(completion: @escaping VoidCompletion) {
        queue.async {
            guard let peripheral = self.peripheral else {
                completion(.success(()))
                return
            }
            self.closing = true
            self.notificationHandler = nil
            self.failPending(IOSUdasGattError.disconnected)
            self.disconnectCompletion = completion
            self.central.cancelPeripheralConnection(peripheral)
            self.queue.asyncAfter(deadline: .now() + 2.0) {
                if self.disconnectCompletion != nil {
                    self.finishDisconnect(nil)
                }
            }
        }
    }

    // MARK: Swift Concurrency facade

    /// Async facade over the callback API. Cancellation of the calling Task does not cancel
    /// an in-flight CoreBluetooth procedure; use disconnect() to terminate the connection.
    public func connectAndDiscover(peripheral target: CBPeripheral) async throws {
        try await withCheckedThrowingContinuation { (continuation: CheckedContinuation<Void, Error>) in
            connectAndDiscover(peripheral: target) { continuation.resume(with: $0) }
        }
    }

    public func maximumWriteValueLengthWithResponse() async throws -> Int {
        try await withCheckedThrowingContinuation { (continuation: CheckedContinuation<Int, Error>) in
            maximumWriteValueLengthWithResponse { continuation.resume(with: $0) }
        }
    }

    public func readProtocolInfo() async throws -> Data {
        try await withCheckedThrowingContinuation { (continuation: CheckedContinuation<Data, Error>) in
            readProtocolInfo { continuation.resume(with: $0) }
        }
    }

    public func writeControlPoint(_ data: Data) async throws {
        try await withCheckedThrowingContinuation { (continuation: CheckedContinuation<Void, Error>) in
            writeControlPoint(data, withResponse: true) { continuation.resume(with: $0) }
        }
    }

    public func enableDataNotifications(handler: @escaping (Data) -> Void) async throws {
        try await withCheckedThrowingContinuation { (continuation: CheckedContinuation<Void, Error>) in
            enableDataNotifications(handler: handler) { continuation.resume(with: $0) }
        }
    }

    public func disconnect() async throws {
        try await withCheckedThrowingContinuation { (continuation: CheckedContinuation<Void, Error>) in
            disconnect { continuation.resume(with: $0) }
        }
    }

    private func beginConnect() {
        guard let peripheral, connectCompletion != nil else { return }
        waitingForBluetoothPower = false
        peripheral.delegate = self
        central.connect(peripheral, options: nil)
    }

    private func enqueue(_ operation: Operation) {
        queue.async {
            guard self.connected, self.peripheral != nil, !self.closing else {
                operation.completion(.failure(IOSUdasGattError.invalidLifecycle("UDAS GATT transport is not ready")))
                return
            }
            self.operations.append(operation)
            self.startNextOperation()
        }
    }

    private func startNextOperation() {
        guard activeOperation == nil, !closing, let peripheral, !operations.isEmpty else { return }
        let operation = operations.removeFirst()
        activeOperation = operation
        let accepted: Bool
        switch operation.kind {
        case .readProtocolInfo:
            if let characteristic = protocolInfoCharacteristic {
                peripheral.readValue(for: characteristic)
                accepted = true
            } else {
                accepted = false
            }
        case .writeControlPoint(let data):
            if let characteristic = controlPoint {
                peripheral.writeValue(data, for: characteristic, type: .withResponse)
                accepted = true
            } else {
                accepted = false
            }
        case .enableDataNotifications:
            if let characteristic = dataCharacteristic {
                peripheral.setNotifyValue(true, for: characteristic)
                accepted = true
            } else {
                accepted = false
            }
        }
        guard accepted else {
            finishActive(.failure(IOSUdasGattError.missingServiceOrCharacteristic("Required characteristic is unavailable")))
            return
        }
        let work = DispatchWorkItem { [weak self] in
            guard let self, self.activeOperation != nil else { return }
            self.abortOperations(IOSUdasGattError.operationTimedOut("CoreBluetooth GATT callback"))
        }
        operationTimeoutWork = work
        queue.asyncAfter(deadline: .now() + operationTimeout, execute: work)
    }

    private func finishActive(_ result: Result<Data?, Error>) {
        guard let operation = activeOperation else { return }
        operationTimeoutWork?.cancel()
        operationTimeoutWork = nil
        activeOperation = nil
        operation.completion(result)
        startNextOperation()
    }

    /// A timeout makes controller procedure state uncertain. Fail closed and disconnect;
    /// never start another GATT operation on a possibly desynchronized connection.
    private func abortOperations(_ error: Error) {
        failPending(error)
        guard let peripheral else {
            finishDisconnect(error)
            return
        }
        closing = true
        central.cancelPeripheralConnection(peripheral)
        queue.asyncAfter(deadline: .now() + 2.0) {
            if self.peripheral != nil { self.finishDisconnect(error) }
        }
    }

    private func failPending(_ error: Error) {
        operationTimeoutWork?.cancel()
        operationTimeoutWork = nil
        if let active = activeOperation {
            activeOperation = nil
            active.completion(.failure(error))
        }
        let queued = operations
        operations.removeAll()
        queued.forEach { $0.completion(.failure(error)) }
    }

    private func failConnect(_ error: Error) {
        connectTimeoutWork?.cancel()
        connectTimeoutWork = nil
        let completion = connectCompletion
        connectCompletion = nil
        completion?(.failure(error))
        if let peripheral { central.cancelPeripheralConnection(peripheral) }
        finishDisconnect(error)
    }

    private func finishDisconnect(_ error: Error?) {
        let hadPeripheral = peripheral != nil
        connectTimeoutWork?.cancel()
        connectTimeoutWork = nil
        connected = false
        waitingForBluetoothPower = false
        service = nil
        controlPoint = nil
        dataCharacteristic = nil
        protocolInfoCharacteristic = nil
        notificationHandler = nil
        peripheral?.delegate = nil
        peripheral = nil
        closing = false
        failPending(error ?? IOSUdasGattError.disconnected)
        if let completion = disconnectCompletion {
            disconnectCompletion = nil
            if let error { completion(.failure(error)) } else { completion(.success(())) }
        }
        if let completion = connectCompletion {
            connectCompletion = nil
            completion(.failure(error ?? IOSUdasGattError.disconnected))
        }
        if hadPeripheral { disconnectHandler?(error) }
    }

    // MARK: CBCentralManagerDelegate

    public func centralManagerDidUpdateState(_ central: CBCentralManager) {
        if waitingForBluetoothPower {
            if central.state == .poweredOn {
                beginConnect()
            } else if central.state != .unknown && central.state != .resetting {
                failConnect(IOSUdasGattError.bluetoothUnavailable(central.state))
            }
            return
        }
        if central.state != .poweredOn, peripheral != nil {
            abortOperations(IOSUdasGattError.bluetoothUnavailable(central.state))
        }
    }

    public func centralManager(_ central: CBCentralManager, didConnect peripheral: CBPeripheral) {
        guard peripheral === self.peripheral, !closing else { return }
        peripheral.delegate = self
        peripheral.discoverServices([profile.service])
    }

    public func centralManager(_ central: CBCentralManager, didFailToConnect peripheral: CBPeripheral, error: Error?) {
        guard peripheral === self.peripheral else { return }
        failConnect(error ?? IOSUdasGattError.connectionFailed("CoreBluetooth failed to connect"))
    }

    public func centralManager(_ central: CBCentralManager, didDisconnectPeripheral peripheral: CBPeripheral, error: Error?) {
        guard peripheral === self.peripheral else { return }
        finishDisconnect(error)
    }

    // MARK: CBPeripheralDelegate

    public func peripheral(_ peripheral: CBPeripheral, didDiscoverServices error: Error?) {
        guard peripheral === self.peripheral, connectCompletion != nil else { return }
        if let error { failConnect(error); return }
        guard let found = peripheral.services?.first(where: { $0.uuid == profile.service }) else {
            failConnect(IOSUdasGattError.missingServiceOrCharacteristic("UDAS service was not discovered"))
            return
        }
        service = found
        peripheral.discoverCharacteristics([profile.controlPoint, profile.data, profile.protocolInfo], for: found)
    }

    public func peripheral(_ peripheral: CBPeripheral, didDiscoverCharacteristicsFor service: CBService, error: Error?) {
        guard peripheral === self.peripheral, connectCompletion != nil else { return }
        if let error { failConnect(error); return }
        guard service.uuid == profile.service,
              let characteristics = service.characteristics else {
            failConnect(IOSUdasGattError.missingServiceOrCharacteristic("UDAS characteristics were not discovered"))
            return
        }
        let cp = characteristics.first(where: { $0.uuid == profile.controlPoint })
        let data = characteristics.first(where: { $0.uuid == profile.data })
        let info = characteristics.first(where: { $0.uuid == profile.protocolInfo })
        guard let cp, let data, let info else {
            failConnect(IOSUdasGattError.missingServiceOrCharacteristic("Control Point, Data or Protocol Info characteristic is missing"))
            return
        }
        guard cp.properties.contains(.write), data.properties.contains(.notify), info.properties.contains(.read) else {
            failConnect(IOSUdasGattError.unsupportedCharacteristic("UDAS characteristics do not expose the required Write/Notify/Read properties"))
            return
        }
        controlPoint = cp
        dataCharacteristic = data
        protocolInfoCharacteristic = info
        connected = true
        connectTimeoutWork?.cancel()
        connectTimeoutWork = nil
        let completion = connectCompletion
        connectCompletion = nil
        completion?(.success(()))
    }

    public func peripheral(_ peripheral: CBPeripheral, didUpdateValueFor characteristic: CBCharacteristic, error: Error?) {
        guard peripheral === self.peripheral else { return }
        if characteristic.uuid == profile.data, let value = characteristic.value {
            notificationHandler?(value)
            return
        }
        guard characteristic.uuid == profile.protocolInfo,
              case .readProtocolInfo? = activeOperation?.kind else { return }
        if let error { finishActive(.failure(error)) }
        else { finishActive(.success(characteristic.value)) }
    }

    public func peripheral(_ peripheral: CBPeripheral, didWriteValueFor characteristic: CBCharacteristic, error: Error?) {
        guard peripheral === self.peripheral,
              characteristic.uuid == profile.controlPoint,
              case .writeControlPoint? = activeOperation?.kind else { return }
        if let error { finishActive(.failure(error)) }
        else { finishActive(.success(nil)) }
    }

    public func peripheral(_ peripheral: CBPeripheral, didUpdateNotificationStateFor characteristic: CBCharacteristic, error: Error?) {
        guard peripheral === self.peripheral,
              characteristic.uuid == profile.data,
              case .enableDataNotifications? = activeOperation?.kind else { return }
        if let error { finishActive(.failure(error)) }
        else if characteristic.isNotifying { finishActive(.success(nil)) }
        else { finishActive(.failure(IOSUdasGattError.operationRejected("CoreBluetooth did not enable Data notifications"))) }
    }
}
