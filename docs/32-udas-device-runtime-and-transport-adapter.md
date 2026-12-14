# UDAS Device Runtime 与 Transport Adapter 契约

**状态：Reference SDK MVP**

本文定义 Python Reference SDK 中 DeviceRuntime 与平台传输适配器的边界。它们复用既有 Device Model、ResourceClient、UDAS Codec 和安全上下文生命周期机制，不引入第二套资源协议。

## 1. 目标与非目标

目标：
- 每个 Runtime 实例对应一个设备连接；
- 可从已安装 UIP Registry 选择指定版本，并将设备 bootstrap 得到的 Device Model 与包内模型进行精确匹配；
- 统一连接状态、Device Model bootstrap、Transaction ID 分配与 RESPONSE 关联；
- 向应用暴露 Property Read/Write、Operation Invoke 和 Event 回调；
- 传输层可替换，资源访问 API 不随 BLE 平台变化；
- 断连时清理在途请求、设备模型和连接安全上下文。

当前非目标：
- 不实现 Android/iOS/桌面 BLE API；
- 不实现 GATT 扫描、配对、加密协商、MTU 协商；
- 不实现 BLE 分片/重组；TransportAdapter 必须交付完整逻辑 UDAS 消息；
- 不实现 Session 握手、Event Subscribe/ACK/Replay、Operation 状态轮询；
- 不把 GATT Write 成功解释为 UDAS Operation 完成。

## 2. 组件职责

| 组件 | 职责 |
|---|---|
| TransportAdapter | 建立/关闭底层连接，发送完整逻辑消息，向 Runtime 回调接收数据与断连 |
| DeviceRuntime | 单连接生命周期、bootstrap、事务 ID、并发请求关联、超时和 Event 分发 |
| ResourceClient | 按 Device Model 构建 Property/Operation 请求并解析 RESPONSE/EVENT |
| DeviceModel | 资源、Capability 和 Schema 的索引及校验 |
| SecurityContextStore | 保存可信连接安全上下文；断连时由 Runtime invalidate |

TransportAdapter 的 write() 只表示底层发送接口接受了数据。业务完成必须以对应 UDAS RESPONSE 状态为准。

## 3. TransportAdapter 接口

平台实现必须提供：
- set_receiver(on_data, on_disconnect)：连接前注册回调；
- connect(device_id)；
- write(logical_message)：发送完整 UDAS 逻辑消息；
- disconnect()。

on_data 收到的内容必须是一条完整 UDAS 逻辑消息。若底层 BLE 使用多个 GATT 包承载一条消息，分片、重组、超长帧限制和传输错误应在 Adapter 内完成，并遵守协议定义的边界。

Transport 失败应抛出 TransportError 或触发断连回调。不得静默把部分帧交给 Runtime。

## 4. Runtime 状态机

DISCONNECTED → CONNECTING → CONNECTED → BOOTSTRAPPING → READY

异常路径进入 FAILED；显式 disconnect() 最终回到 DISCONNECTED。

只有 READY 状态允许资源 API。连接后 Runtime 使用保留的 org.udas.core.device_model bootstrap Property 读取并校验 Device Model，成功后才创建 ResourceClient。

每个 Runtime 对应单个连接。重连建议创建新的 Runtime 实例，禁止将旧连接的 pending request、Device Model 或安全上下文带入新连接。

## 5. 请求与响应关联

- 每个 REQUEST 分配非零 U32 Transaction ID；
- pending waiter 在调用 TransportAdapter.write() 前注册，避免同步/快速响应竞态；
- RESPONSE 按 Transaction ID 路由；
- RECEIVED 是中间状态，不代表业务完成；Runtime 继续等待后续终态 RESPONSE；
- 超时返回 TimeoutError，语义为结果可能未知（尤其非幂等 Operation），不自动重试；
- 迟到响应在对应 pending 请求清理后不再交给已超时调用方；
- EVENT 的 Transaction ID 为零，通过 Event listener 分发。

Property 和 Operation 的语义、参数 Schema、状态版本及 REQUEST_TOKEN 规则仍由 ResourceClient/Device Model 执行。

## 6. Event 边界

add_event_listener(resource_id, callback) 仅注册本地接收回调。它不发送设备端订阅请求，也不保证设备已启用 Notify。实际订阅控制必须由未来 Profile/Transport Session 层实现；只有底层订阅建立后到达的 EVENT 才会被分发。

Event 回调异常不会中断 Runtime 的其他回调。事件可靠性、去重、序列缺口、ACK 和 replay 策略仍按相应 Profile 扩展实现。

## 7. 安全生命周期

Runtime 可接收一个连接专属 SecurityContextStore。显式断连或传输断连时调用 invalidate()。新连接必须重新从可信平台 BLE 状态和应用会话源建立安全上下文。

Runtime 不从 UDAS 报文或设备声明中推导本地安全状态。TransportAdapter 负责提供可信平台状态给宿主安全适配层；本 Runtime MVP 不读取或推断 BLE 加密、认证、Bonding 状态。

## 8. UIP 包绑定

`DeviceRuntime.connect(..., integration_package=package)` 可选接收已通过 `IntegrationPackage` Loader 验证的包。Runtime 完成设备端 Device Model bootstrap 后，会将设备模型文档与 UIP 内模型做精确相等比较；不匹配时断开连接、进入 FAILED，不创建可用 ResourceClient。该严格策略避免仅凭厂商/型号字符串就把不匹配的资源定义绑定到设备。

`connect_registered_package(device_id, registry, package_id, package_version)` 从 Registry 取得指定安装版本，再执行同样的连接和模型匹配。它不会自动选择最新版本，也不会绕过 Registry 的信任策略。成功后 `runtime.integration_package` 指向当前连接绑定的包；断连或失败时清空。

这一步只完成包与连接的模型绑定，不代表兼容性自动评估或真实 BLE 连接已实现。宿主仍应在连接前调用 `evaluate_package_compatibility()`，并由平台 TransportAdapter 提供真实连接。

## 9. 当前成熟度与后续工作

已实现：
- 平台无关 TransportAdapter 抽象；
- 从 Package Registry 选择指定 UIP 版本并与设备 bootstrap 模型精确匹配；
- UIP 与远端模型不匹配时 fail-closed 断连；
- DeviceRuntime 状态机和 Device Model bootstrap；
- Transaction ID 分配、并发请求关联、RECEIVED 中间状态处理；
- Property Read/Write、Operation Invoke 和 Event 本地回调；
- 超时不自动重试、断连清理 pending requests 和安全上下文；
- Loopback Transport 的参考测试。

仍需实现：
- Android/iOS/桌面真实 BLE Adapter；
- BLE 分片/重组与 MTU 协商；
- UDAS Session handshake 与能力协商；
- Event Subscribe/Unsubscribe、ACK/Replay；
- Operation 异步状态追踪/取消；
- transport 层发送提交点与安全撤销竞态控制；
- 多平台真机互操作测试。

该 MVP 证明 SDK 的通用资源调用路径可在抽象传输上运行，不构成 BLE 真机互操作或 UDAS 认证结论。


## 10. Discovery、UIP 自动匹配与多设备 Runtime 管理

Python SDK 新增 `DeviceDescriptor`、`DeviceDiscovery`、`PackageResolver` 和 `RuntimeManager`。

- `DeviceDiscovery` 只规范化平台扫描适配器返回的设备信息，并按 device_id 去重；它本身不调用操作系统 BLE API。
- `DeviceDescriptor` 必须包含设备 ID、厂商 ID、型号 ID、平台/承载及从可信设备信息读取的 UDAS Profile/Protocol 版本。设备身份不能由 UIP 反向推断。
- `PackageResolver` 按 publisher.vendor_id + UIP Device Model identity.vendor_id/model_id 精确匹配；若发现端还提供产品型号编号，则额外要求其命中 product.model_numbers。只接受 Registry 已显式激活的版本，不按版本号自动挑最新包。
- 多个不同 package_id 命中同一设备身份时拒绝自动选择；无活动版本、固件不兼容、SDK/Profile/Protocol 不兼容或事实不足（INDETERMINATE）均阻止连接。Manifest 的 required_capabilities 是宿主 SDK 能力要求，由 RuntimeManager 的 sdk_capabilities 提供，不能拿设备广播的能力冒充宿主能力。
- `RuntimeManager` 管理多台设备的 Runtime 实例，连接成功后才登记，失败时清理临时 Runtime；bootstrap 后还会把设备真实 Device Model 的 vendor_id/model_id 与发现描述再次比对，不匹配立即断开；支持单设备断开、全部断开及连接列表。
- `transport_factory(descriptor)` 由宿主提供，负责返回具体平台的 TransportAdapter。Android/iOS/Windows 扫描、GATT 读取和连接仍属于平台适配器实现范围。

示例：

```python
from udas_sdk import (
    DeviceDiscovery, RuntimeManager, PersistentPackageRegistry,
    DiagnosticTrace,
)

discovery = DeviceDiscovery(platform_scanner.scan)
devices = discovery.scan(timeout=8.0)
trace = DiagnosticTrace(capacity=4000, capture_raw=False)
registry = PersistentPackageRegistry("./udas-package-store", allow_unsigned=True)
manager = RuntimeManager(
    registry,
    transport_factory=lambda descriptor: platform_transport_factory(descriptor),
    model_schema="schemas/device-model.schema.json",
    sdk_version="0.1.0",
    sdk_capabilities=["resource.read", "resource.write", "operation.invoke", "event.receive"],
    trace=trace,
)

runtime = manager.connect(devices[0])
try:
    temperature = runtime.property_read("org.udas.property.temperature")
finally:
    manager.disconnect(devices[0].device_id)

diagnostics = trace.snapshot(device_id=devices[0].device_id)
```

诊断说明：

- `DiagnosticTrace` 是有界线程安全记录器，默认不记录原始负载；只有显式 `capture_raw=True` 才保存 HEX。
- `TracingTransportAdapter` 记录 Transport CONNECT/TX/RX/DISCONNECT 与错误；DeviceRuntime 同时记录 RUNTIME 状态、PROTOCOL 请求/响应/超时/帧拒绝和 RESOURCE Read/Write/Invoke/Event 生命周期；TX ACCEPTED 仅代表底层写接口接受，不代表 UDAS 业务完成。
- 日志 detail 不应写入凭据、密钥或未经脱敏的个人数据。生产宿主还应配置文件权限、保留期限和导出脱敏策略。
- 本版没有声称提供跨平台 BLE Scanner/GATT Adapter，也没有将协议日志伪装成设备端 Trace。

## 11. 当前成熟度与剩余平台工作

通用 Python 层已提供发现结果契约、确定性 UIP Resolver、多设备 Runtime Manager 和基础 Transport Trace。剩余平台工作包括 Android/iOS/Windows 原生 BLE Scanner/GATT backend、连接前可信设备身份采集、OS 权限与错误映射、真实设备 MTU/分片/Notify/重连验证及真机互操作。Python 后端驱动参考实现不替代原生平台适配。只有平台 Adapter 和硬件证据通过后，才能宣称对应平台设备接入完成。
\n\n## 12. Python BLE GATT Transport reference implementation\n\nThe Python SDK now provides `BleGattProfile` and `BleGattTransportAdapter` in `reference/python/udas_sdk/ble_gatt_transport.py`. This is a backend-driven orchestration implementation, not an operating-system BLE backend. It performs required characteristic/property checks, reads and validates Protocol Info before UDAS traffic, obtains actual ATT_MTU from the backend, subscribes to Data Notify before Runtime bootstrap, fragments Control Point Write Requests, reassembles Data notifications and clears reassembly state on disconnect.\n\nThe native backend contract is synchronous and platform-neutral. OS permissions, scan/connect APIs, service cache behavior, callback threading and native error translation remain the backend's responsibility. UUIDs are injected because the official registry has not yet been frozen. A failed GATT write is not retried; the connection is terminated to avoid unsafe duplicate logical requests.\n\nThe fake backend tests validate orchestration only. Native Windows/Android/iOS backends and hardware interoperability remain outstanding. See [Python BLE GATT Transport Reference](34-udas-ble-gatt-transport-python-reference.md).\n