## Unreleased

### UDAS Studio Windows BLE Discovery MVP

- 新增 Windows 专用 btleplug 0.13.5 BLE 扫描适配器，枚举系统 BLE Adapter，执行限时扫描并读取系统发现的广播设备属性。
- 新增原生 BLE 连接/断开命令、15 秒连接与 GATT 发现超时、宿主进程内连接注册表，以及服务/特征值/Descriptor 属性展示。
- Devices 页面新增真实扫描入口、扫描中/错误状态、设备名称、地址、RSSI、TX Power 和广播 Service UUID 展示。
- 扫描结果明确标记为 DISCOVERED；不表示设备已连接、GATT 已发现或 UDAS 握手成功。
- 新增 Windows GitHub Actions job 编译并测试 Tauri Native Host，以覆盖 Windows 专属 BLE 代码。
- 当前只选择系统枚举的第一个 BLE Adapter；尚未实现适配器选择、Notify、Read、Write、权限引导或真机互操作测试。


### UDAS Studio 原生 SQLite 会话持久化

- Tauri Rust Host 新增 SQLite 会话存储命令，使用应用数据目录中的 udas-studio.sqlite3，启用 WAL，并创建版本化会话表。
- Studio 桌面端“保存会话/恢复会话”改为调用 Rust Host，不再将默认会话快照写入 WebView localStorage；JSON 导入/导出继续保留。
- SQLite 写入校验 payload 大小、JSON 格式、Schema 版本和 savedAt；恢复后仍由前端 Session Schema validator 二次校验。
- 修复 Session domain 文件中的重复 validator/type 常量声明，并收紧 messageType 校验。
- 当前只提供一个 default session slot；尚无多会话管理、加密静态存储、敏感字段自动脱敏、保留策略或数据库迁移升级机制。浏览器预览不提供原生 SQLite 命令。
- Rust/前端 CI 尚待本次提交后的实际运行结果；不将代码提交等同于构建通过。


### UDAS Studio 交互时间线与诊断日志

- 新增离线 Interaction Timeline：记录 Inspector 解析观察，按 Transaction ID 关联当前工作区内的 REQUEST / RESPONSE；未匹配 RESPONSE 明确标记，不伪装成设备响应。
- 新增可单元测试的 Transaction ID 关联函数，覆盖同 ID 匹配、不同 ID 不匹配和 EVENT 独立观察。
- Activity Log 增加稳定记录 ID、级别、分类、Transaction ID、诊断码和消息；最多保留 500 条，支持分类/事务/诊断码搜索。
- 新增 Logs 页面，可检索完整的当前内存日志集合。
- 新增 HEX / Protocol Tree / Semantic View 字段联动选择和字节范围高亮。
- 当前时间线和日志仍为内存态离线观察；真实设备/session 关联、持久化、导出、敏感字段脱敏和真机验证尚未完成。


### UDAS Studio 桌面 MVP 启动

- 新增 `studio/`：Tauri 2 + React + TypeScript 桌面应用工程骨架。
- 新增离线 HEX 输入校验、字节偏移/HEX/ASCII 视图、工作区导航和有界本地活动日志。
- 新增 UDAS v1 12 字节消息头/TLV 离线解码、字段消息类型/关键字段/重复字段校验与 Protocol Tree。
- Tauri Rust Host 通过 C ABI 编译并调用仓库内的 C 参考 Codec；Inspector 增加原生 C 解码调用及 TypeScript/C 结果对照入口。
- 增加 Rust FFI 单元测试、C/TypeScript 共用结构向量 `tests/vectors/studio-structural-parity.json` 和 `studio-native` CI job；跨平台 CI 与更完整的语义向量覆盖待验证。
- 明确当前未接入 BLE、官方 UDAS Codec、Device Model/VES、真实交互、测试执行和报告；未实现模块仅为导航占位。
- 新增 Studio MVP 实施记录，明确构建、验收和后续阶段边界。
- 当前提交位于 `feature/udas-studio-mvp` 分支，尚未合并主分支，也未完成桌面构建或真机验证。


### Python Bleak 异步 GATT 适配器

- 新增 `BleakAsyncTransportAdapter`，通过 Bleak 接入 Windows WinRT/macOS CoreBluetooth BLE 后端。
- 完成服务/特征校验、Protocol Info 检查、Notify 启动、ATT MTU 分片、通知重组和异步 Write Request。
- 增加远端断连回调、单连接实例、写入串行化、失败清理和 no-retry 语义。
- 使用 fake Bleak client 测试；真实 Windows 驱动/控制器和设备互操作仍待验证。


### 原生 iOS CoreBluetooth GATT 适配器

- 新增 `IOSUdasGattTransport`，支持选定 CBPeripheral 连接、服务/特征发现与属性校验。
- 串行化 CoreBluetooth GATT 读写和 Notify enable 操作，增加连接/操作超时与失败清理。
- 等待 notification-state callback 确认 Notify 生效；明确区分 GATT Write 完成与 UDAS Operation 完成。
- 暴露 with-response 最大写入 payload，不虚构 CoreBluetooth 不公开的 ATT MTU。
- UUID 继续由宿主注入；扫描、权限 UX、协议分片层、自动重连及真机互操作仍待完成。


### 原生 Android BLE GATT 适配器

- 新增 Android `BluetoothGatt` transport adapter，接入共享 Kotlin `UdasGattIo` / `UdasGattSession`。
- 串行化 GATT 操作，校验 UDAS Service/Characteristic 属性，协商 ATT MTU，并提供 MTU 23 安全回退。
- 增加 CCCD 订阅确认屏障：必须收到 Descriptor Write callback 后 UDAS Session 才进入 READY。
- 断连时清理活动/排队操作，超时不盲目重试 Control Point fragment。
- UUID 仍由配置注入；扫描、权限 UX、自动重连和真机互操作尚未实现/验证。

## 2026-12-14 — Python AsyncDeviceRuntime MVP

- 新增 `AsyncDeviceRuntime`，复用同步 Runtime 使用的 ResourceClient、Device Model、协议编解码和结果语义，支持异步连接/模型引导、Property Read/Write、Operation Invoke、Event 解码投递、Transaction ID 关联。
- 原生线程回调通过 `loop.call_soon_threadsafe` 回到所属 asyncio loop；连接代际隔离迟到回调。
- 支持 RECEIVED 中间响应、超时 RESULT_UNKNOWN 且不自动重试、断连时失败在途请求、安全上下文失效和资源绑定清理。
- 新增 fake async loopback 测试；未实现 Async Operation 实例跟踪、Event Subscribe/Replay、原生平台 GATT 后端和真机互操作。

## 2026-12-14 — Asynchronous Native Transport Contract

- 新增 Python `AsyncTransportAdapter` / `AsyncTransportError` 接口，明确事件驱动原生 API 的异步连接、完整逻辑消息发送、断连和回调契约。
- 新增异步接口生命周期测试，并导出 SDK 公共接口。
- 新增 Android Kotlin suspend/continuation、iOS Swift async/actor、Windows await/serialized GATT 操作的映射约束；禁止阻塞 UI/OS BLE callback thread。
- 明确同步 `DeviceRuntime` 不因异步 Transport 接口而自动具备异步安全性；AsyncDeviceRuntime 和原生 GATT backend 仍未实现。本次不宣称完成原生 BLE 或真机互操作。

## 2026-12-14 — Python BLE GATT Transport Adapter Reference

- 新增 `BleGattProfile` 与 `BleGattTransportAdapter`：以平台 backend 契约编排 GATT 服务/特征发现、必需属性检查、Protocol Info 主版本校验、实际 ATT MTU 获取、Data Notify 订阅、Control Point Write Request 分片及 Data 通知重组。
- 新增 fake backend 测试，覆盖缺失特征、版本不兼容、MTU 分片、通知重组、写入失败断连和重组状态清理。
- 官方 GATT UUID 尚未冻结，故由宿主配置注入；本次不宣称完成 Windows/Android/iOS 原生 BLE 后端或真机互操作。
- 明确 GATT 写入失败不自动重试，避免非幂等逻辑消息重复执行；Transfer ID 允许使用 0xFFFF 作为重连前最后一个值。

## 2026-12-14 — Device Discovery、UIP Resolver、多设备 Runtime 与诊断追踪

- 新增 `DeviceDescriptor` / `DeviceDiscovery`：规范化平台扫描适配器提供的可信设备身份与 UDAS Profile/Protocol 事实，并按设备 ID 去重；不伪称 SDK 核心实现原生 BLE 扫描。
- 新增 `PackageResolver`：按 publisher.vendor_id + UIP Device Model identity.model_id 匹配 UIP；可选 product model number 作为额外约束。只接受明确激活且兼容性为 COMPATIBLE 的版本；多 package_id 歧义、无活动版本、INCOMPATIBLE/INDETERMINATE 均 fail closed，不自动挑最新版本。
- 新增 `RuntimeManager`：多设备 Runtime 创建/登记/查询/断开管理；bootstrap 后再次核对设备真实 vendor_id/model_id，身份不一致时断开并拒绝登记。
- 新增有界线程安全 `DiagnosticTrace` 与 `TracingTransportAdapter`；默认不记录原始字节，显式启用后才记录 HEX。
- DeviceRuntime 增加 RUNTIME 状态、PROTOCOL 请求/响应/超时/帧拒绝及 RESOURCE Read/Write/Invoke/Event 诊断事件。
- 新增发现去重、输入校验、UIP 版本策略、兼容性门禁、多 package 歧义、身份不匹配 fail-closed、多设备管理和诊断追踪测试。
- Manifest 的 `required_capabilities` 由宿主 SDK 能力集提供（RuntimeManager 的 `sdk_capabilities`），不使用远端设备广告能力代替；缺少宿主能力事实时兼容性结果为 INDETERMINATE。
- 修正 PackageResolver 测试夹具的 Manifest 共享状态，确保能力约束测试互不污染、与执行顺序无关。
- 未验证的 UIP 对象在打开 Transport 前即被拒绝；DeviceRuntime Trace 测试验证 RUNTIME/PROTOCOL/RESOURCE 三类事件关联，默认不记录 HEX。
- 明确原生 Android/iOS/Windows BLE Scanner/GATT Adapter、连接前 Protocol Info 读取、MTU/分片、Notify 订阅及真机互操作仍属平台交付项；本阶段只完成平台无关 Python SDK 编排层。

## 2026-12-14 — UIP Registry 与 DeviceRuntime 连接绑定

- DeviceRuntime 新增 `connect(..., integration_package=...)` 与 `connect_registered_package(...)`，可从已安装 Registry 指定版本绑定设备连接。
- Runtime 完成设备 Device Model bootstrap 后，要求设备模型与所选 UIP 内模型文档精确匹配；不匹配时断连、进入 FAILED，不暴露可用 ResourceClient。
- 显式断连时在途请求以 TransportError 结束，不再向等待方投递空字节帧；断连/失败清理当前 UIP 绑定。
- 新增 Loopback 测试覆盖匹配成功、模型不匹配 fail-closed、非 IntegrationPackage 对象拒绝和断连清理。
- 明确兼容性评估仍由宿主在连接前单独执行；该改动未实现真实 BLE Adapter 或真机互操作。

## 2026-12-14 — DeviceRuntime 与 TransportAdapter MVP

- 新增平台无关 TransportAdapter 抽象和单连接 DeviceRuntime。
- Runtime 负责 Device Model bootstrap、Transaction ID 分配/关联、RECEIVED 中间响应处理、Property Read/Write、Operation Invoke 和 Event 本地回调。
- 超时不自动重试并明确结果可能未知；断连清理 pending requests、Device Model 和连接安全上下文。
- 新增 Loopback Transport 测试，覆盖 bootstrap、资源读取、READY 前拒绝调用、超时和断连安全上下文失效。
- 明确 BLE 分片/重组、MTU、Session 握手、Event Subscribe/ACK/Replay、异步 Operation 追踪及真机 BLE Adapter 尚未实现。

## 2026-12-14 — Persistent UIP Registry 与兼容性评估 MVP

- 新增 PersistentPackageRegistry：SQLite 事务持久化元数据、内容哈希归档、启动时重新校验、同一包多版本并存；数据库连接显式提交/回滚并关闭。
- 新增显式 activate/get_active/rollback；安装新版本不会自动切换，活动版本不能直接卸载。
- 新增 evaluate_package_compatibility：检查 SDK SemVer 范围、UDAS Profile/Protocol 版本、平台/传输、必需能力和固件版本约束；缺少必要运行事实返回 INDETERMINATE。
- 新增持久化重启恢复、哈希篡改、版本回滚及兼容性正负向测试；支持按 package_id 列出版本，并处理内容寻址归档在并发写入时的引用安全。

## 2026-12-14 — Python SDK UIP Loader MVP

- 新增 `reference/python/udas_sdk/integration_package.py`，提供 `IntegrationPackage.from_file()` 和进程内 `PackageRegistry`。
- Loader 校验 ZIP 路径/大小/压缩比/重复文件、Manifest、artifact SHA-256、入口、Device Model 和可选 VES 的 Schema 引用、厂商 namespace/Capability 约束、资源引用及 REPLAYABLE Event 约束。
- 未签名包默认拒绝；开发者必须显式设置 `allow_unsigned=True`，Registry 也必须显式允许 unsigned。含签名或声明 `signature_required` 的包因密码学验证尚未实现而拒绝加载。
- 新增 SDK Loader/Registry 测试，覆盖基础 Device Model、VES 包加载、unsigned 策略、签名未验证拒绝和 Registry 生命周期。当前 Registry 仅内存，不提供持久化安装、升级迁移或设备运行时 Transport 绑定。

## 2026-12-14 — Python PSA-010 测试 Schema 修正

- 修正远端伪造安全声明回归测试中的输入 Schema：为测试注入的 `link_encrypted` 和 `roles` 字段补齐合法的 UDAS wire annotations 与 member IDs。测试目的仍是验证远端 payload 声明不能覆盖可信本地安全上下文。

## 2026-12-14 — UIP Builder、Manifest Schema 与 Validator MVP

- 新增 `schemas/udas-integration-package.schema.json`，定义 UIP 0.1.0 Manifest 的机器可读结构。
- 新增 `tools/validate_integration_package.py`，检查 ZIP 路径安全、文件数量/大小/压缩比、重复项、未声明文件、必需文件、SHA-256、入口引用、Device Model Schema、可选 VES Schema 与语义一致性。
- 新增 `tests/test_integration_package.py`，覆盖有效包、哈希篡改、路径穿越、未声明/缺失文件、设备厂商身份不匹配、非法模型和签名策略边界。
- 新增 `tools/build_integration_package.py` 和 `examples/uip/` 输入示例，提供 CLI 打包及打包后自动验证；加入 Builder 端到端测试。UIP 测试已加入 `udas-reference.yml`。签名文件目前仅检测存在性，不执行密码学验证；无签名包只可标记为 unsigned warning，不能视为发布者可信。

## 2026-12-14 — Studio 页面交互契约与 Integration Package 提案

- 新增 `docs/30-udas-studio-interaction-contract.md`，定义全局动作、连接状态机、页面级动作契约、统一操作结果与诊断模型、日志/Trace 关联、安全交互和自动化验收要求。
- 新增 `docs/31-udas-integration-package-specification.md`，提出 `.uip` 包目录、Manifest、Device Model/VES/Profile/GATT 映射、兼容性、测试证据等级、完整性校验、签名信任、SDK 加载契约和 Studio 导出向导。
- 新增 `tools/build_integration_package.py`，支持从 Device Model、Profile、Defaults、Compatibility 及可选 VES/GATT/测试证据生成 `.uip`，并在原子替换输出前自动调用验证器。新增 `examples/uip/` 示例输入和 Builder 端到端测试。当前仍为开发版：Studio 图形化导出向导、签名密码学验证、SDK Loader 和生产信任策略尚未实现。

## 2026-12-14 — UDAS Studio 低保真线框与交互规范

- 新增 `docs/29-udas-studio-wireframes.md`，采用低保真线框明确 Studio 主窗口、Devices、Inspector、Interactions、Resources、Tests、Logs、Reports 和后续 Simulator 的页面布局与交互。
- 明确 HEX/Protocol Tree/Semantic View 联动、Host/Device/Simulator 来源区分、异常状态、日志关联、脱敏导出、新手/专家模式及关键调试流程。
- 明确线框仅用于指导后续页面实现，不代表高保真视觉设计或桌面客户端已实现；未实现功能不得显示为可用。

## 2026-12-14 — UDAS Studio 产品与技术架构提案

- 新增 `docs/28-udas-studio-specification.md`，定义 UDAS 官方桌面开发工作台的目标、角色、功能边界、成熟产品参考、协议分析器、交互追踪、容错诊断、日志回放、一致性测试、报告和分期路线图。
- 明确协议分析器必须保留原始字节，并提供 HEX、协议字段树和资源语义视图；区分 Message Type、CONTROL_OPCODE、Field ID 与 Resource ID。
- 明确交互追踪必须区分本机观测与设备端 trace；GATT Write/ATT Write Response 不得冒充 UDAS 操作完成。
- 明确重试必须遵循幂等性与结果未知语义；离线回放与真实设备重放分离；测试报告不得把模拟/单元测试描述为真实互操作或认证。
- 提出 Tauri 2 + React/TypeScript + Rust 桌面技术基线，Windows BLE MVP 优先；本次仅新增产品规范，尚未实现桌面客户端。

## 2026-12-14 — PSA-011 受保护 Event 撤销后停止交付测试

- Python ResourceServer 新增回归测试：主体授权有效时允许受保护 Event 编码；主体凭据撤销后，后续 Event Delivery 必须拒绝并返回授权拒绝，不产生新的交付帧。
- PSA 跨平台证据矩阵将 Python PSA-011 从 host-contract-only 更新为 automated；其他平台仍按各自宿主契约/平台范围如实标注。
- 该测试覆盖的是 ResourceServer 生成交付帧前的授权边界，不代表已经入队或进入 BLE Notify 的在途帧会被自动撤回；实际发送队列仍须在提交/发送边界检查连接代际与授权状态。

## 2026-12-14 — C 固件平台安全适配器参考实现

- 新增 C99 平台安全适配器，提供可信 BLE 链路状态、Bonding、主体身份、凭证状态及连接代际的回调接口。
- 新增四维 Resource 安全策略独立检查及应用授权回调，区分加密、认证、Bonding、凭证过期和应用授权拒绝。
- 新增 C 主机单元测试，并纳入严格 C99 warnings-as-errors CI。
- 明确该实现是可移植边界参考，不是具体 BLE Host/SMP 驱动；MCU/RTOS 构建、芯片绑定、硬件安全行为及真机互操作尚未验证。

## 2026-12-14 — iOS CoreBluetooth 安全适配器参考实现

- 新增 Swift Package Manager 模块 reference/ios，提供 app-generated connection registry、CoreBluetooth peripheral wrapper、可信应用主体提供器、可选可信链路状态提供器及 UDAS 安全上下文归一化快照。
- 明确 CoreBluetooth 不提供可公开、可移植的每外设 SMP 全量状态；适配器不从 connected 状态或 UI 推断加密/认证，Bonding 固定报告为 false，未知事实 fail closed。
- 新增 Swift 单元测试，覆盖连接隔离/注销、未知连接、链路事实缺失、可信事实映射及不推断 Bonding。
- 新增 macOS GitHub Actions Swift 测试任务。该参考包仅提供 Swift 侧快照，不包含 Kotlin/Swift bridge，也不代表 iOS 真机或 BLE/SMP 互操作已验证。

## 2026-12-14 — Android BLE 安全适配器专项测试

- 增加 Android 本地单元测试，覆盖连接注册表隔离/注销、空连接 ID、未知连接、Bonding 映射、未知 SMP 状态 fail-closed、可信主体和链路事实、角色集合快照隔离、Provider 异常及生命周期撤销/断连。
- Android Bonding 状态读取遇到权限或状态异常时按未 Bonded 处理；链路安全和主体 Provider 异常时按不可用处理，拒绝受保护访问。
- Android CI 从单纯编译升级为 `testDebugUnitTest assembleDebug`。
- 测试使用模拟 Android Framework 对象，不代表真实 BLE 控制器/SMP 状态或 OEM 真机互操作已验证。

# 变更记录

## Unreleased

### iOS 安全上下文生命周期管理

- 新增 `IOSSecurityContextStore` 和 `IOSPlatformSecurityAdapterManager`，按连接独立管理上下文，提供 generation-guarded bind、断连失效、主体撤销、所有权变更和恢复出厂失效。
- 新增 manager-wide revocation epoch，拒绝凭据撤销期间尚未完成的可信主体快照迟到绑定；新增 Swift 测试覆盖 stale generation 和 pre-bind revocation race。
- iOS 适配器的生命周期语义与 Python/Kotlin 管理器对齐；Swift Package CI 仍只验证 macOS 上的源码/单元测试，不等于 iOS 真机 BLE 安全验证或 Kotlin/Swift bridge。


### Android BLE 安全状态来源适配器

- 新增 Android 侧 `AndroidPlatformSecuritySource` 和线程安全 `InMemoryAndroidGattConnectionRegistry`，从本地活动 GATT 连接注册表取得 BluetoothDevice，从 Android bondState 读取 Bonding，并通过显式可信提供器取得链路加密/认证事实和应用主体/角色。
- 新增 `AndroidUdasSecurityLifecycle`，将连接、链路安全变化、主体认证、断连、凭据撤销、所有权变更和恢复出厂事件桥接到通用管理器。
- 不从 BOND_BONDED、GATT 连接成功、配对 UI 或 UDAS 报文推断链路加密/认证；未知事实按 false 处理。Android SDK 编译和真机验证尚未执行，iOS/固件适配仍待完成。

### Python/Kotlin 平台安全适配管理层一致性

- 平台安全适配共享向量由 PSA-001…PSA-012 扩展至 PSA-001…PSA-013，新增凭据撤销发生在主体上下文绑定之前时拒绝迟到快照的竞态场景；Python 与 Kotlin 均校验共享向量注册表。

- Python 参考 SDK 新增 `PlatformSecurityAdapterManager`，并从 `udas_sdk` 对外导出；与 Kotlin 版本采用一致的连接生命周期管理语义。
- Python 新增自动化测试，覆盖可信快照刷新、来源不可用/异常、断连重连隔离、跨连接主体撤销、所有权/恢复出厂失效，以及断连/凭据撤销与迟到快照的竞态。
- Python/Kotlin 均使用管理器级 revocation epoch，防止凭据尚未绑定时发生撤销、随后异步快照又恢复旧身份。
- 同步更新 Python SDK 使用说明、平台安全适配契约和核心审计。具体 Android/iOS/固件适配器及真机验证仍未完成。

### Kotlin 平台安全适配管理层

- 新增平台无关的 `PlatformSecuritySource`，作为 Kotlin 运行时获取可信 BLE 链路状态和应用身份状态的唯一输入边界；来源不可用或抛出异常时保持 fail closed。
- 新增 `PlatformSecurityAdapterManager`，按活动连接独立管理 `SecurityContextStore`，统一处理连接建立、链路安全变化、主体认证、断连、凭据撤销、所有权变更和恢复出厂。
- 安全状态刷新严格先 invalidate、再读取可信快照、最后使用 generation guard 绑定；断连/重连时旧 Provider 保持失效，新连接获得全新的 Store。
- 新增 Kotlin 自动化测试，覆盖初始未授权、可信快照绑定、来源不可用/异常、断连重连隔离、跨连接主体撤销、所有权/恢复出厂失效，以及断连/凭据撤销与迟到异步快照的竞态。
- 增加管理器级 revocation epoch，并在持有管理器锁时完成 generation 校验和绑定，防止凭据尚未绑定时发生撤销、随后迟到快照又恢复旧身份。
- 明确该管理层不依赖 Android/iOS API，也不自动取消已经进入 handler 的在途 Operation；具体平台 BLE/SMP 状态采集、应用身份提供器和真机验证仍待完成。

### Kotlin 安全上下文生命周期参考实现

- Kotlin 新增线程安全、按连接隔离的 `SecurityContextStore`，支持 generation guarded bind、invalidate、principal revocation 和 ownership-change invalidation。
- 提供 `asProvider()` 接入通用 ResourceServer；无上下文或已失效时返回全 false 的安全状态，受保护资源 fail closed。
- 新增 Kotlin 测试覆盖重连代际、旧回调拒绝、主体撤销、所有权转移、共享 PSA 向量加载和失效后的 provider 行为。
- 明确该组件不采集平台 BLE 状态，也不自动取消已经派发的在途 Operation；具体 Android/iOS/固件适配仍未实现。

### 平台安全适配器契约

- 新增独立的 UDAS Platform Security Adapter Contract，定义 BLE 平台/固件可信状态与 UDAS 安全运行时之间的平台无关接口边界。
- 明确加密、链路认证、Bonding、应用 Principal/Role 与 Credential State 必须分别取自本地可信来源；未知状态按未满足处理，禁止从 UDAS 消息或 UI 推断。
- 规范连接代际、断连/重连、链路安全变化、凭据撤销、所有权变更和恢复出厂的上下文失效与重新绑定顺序。
- 补充 Android、iOS、嵌入式固件的适配职责，明确移动平台不保证暴露全部底层 SMP 状态；不可观测事实不得伪造为已满足。
- 增加 13 项平台适配一致性向量，并明确 SecurityContextStore 失效不自动取消已进入 handler 的在途 Operation，危险操作需定义串行化、取消或提交点策略。
- 新增机器可读平台安全适配器向量 `tests/vectors/platform-security-adapter.json`，覆盖连接、状态变化、代际、撤销、所有权转移、未知状态和在途操作竞态；Python 新增对应参考测试。
- 当前仅完成平台无关契约与部分 Python 生命周期参考测试；具体 Android/iOS/固件适配器、真实 BLE 安全状态采集和硬件验证仍未完成。

### 安全执行策略与会话生命周期

- 新增 `SecurityContextStore`：提供线程安全、按连接隔离的可信上下文存储；支持断连/所有权转移失效、主体撤销、连接代际递增，以及通过 `expected_generation` 拒绝过期异步回调重新绑定。
- 新增重连、撤销、所有权转移及旧代际拒绝绑定测试。该组件只管理上下文生命周期，不代替 BLE Stack 状态采集、身份认证或应用操作取消。

### 安全执行策略实现

- Python ResourceServer 已接入 ResourceSecurityPolicy，在 Property Read/Write、Operation Invoke 和 Event delivery 路径执行资源级安全检查；可信上下文由宿主 security_context_provider 注入，不接受远端消息自报状态。
- 分别检查链路加密、链路认证、Bonding 和应用授权；新增 SECURITY 0x0406 BONDING_REQUIRED，避免把 Bonding 缺失错误映射为认证失败。
- vendor_defined 授权回调异常时 fail closed；新增 Bonding 拒绝及授权异常负向测试，并断言处理器不会执行。
- 新增线程安全 SecurityContextStore，按连接管理可信上下文；支持断连、所有权变更、主体撤销和 generation-guarded rebind，拒绝旧连接的迟到回调。仍需真实 BLE Stack/应用身份适配和硬件安全验证。


### 厂商接入实施指南

- 新增独立的 UDAS 厂商接入实施指南，按 Base Profile 实现、Device Model 引导、Capability/Resource 建模、VES Package 生成、自动校验、通用资源处理器集成和硬件互操作测试组织厂商交付流程。
- 明确区分机器可读包校验与真实固件行为验证，避免将 JSON/CI 通过误认为设备互操作认证。
- 更新 README 文档导航，便于厂商从独立 VES 规范进入实际接入流程。


### 协议版本一致性

- UDAS 1.x C 基础解码器与 Python Golden Vector 验证器均拒绝非 Protocol Major 1 的逻辑消息，并报告版本不兼容；新增 C 负向测试和跨实现消息向量，避免将未知主版本误按 1.x 结构解析；Python Host Parser 与 Python SDK 均不再对所有 CONTROL opcode 擅自假设 Transaction ID 必须为 0，控制关联规则按具体 Opcode/Profile 定义；新增 SDK 负向/正向测试。GitHub Actions run 49264119895 全部检查通过。


### 规范一致性与注册表校验

- 统一概述与资源模型对 Event 标识/触发语义的表述；将 4096-octet 逻辑消息值明确为待 MCU/Android/iOS 验证的工程提案，不再提前写成已冻结要求。
- 更新核心审计：撤回先进 CONTROL 候选编号，记录 Base Profile 的最小 CONTROL 分配及最新 CI Run #479（17 项 C smoke、18 项协议向量、25 组消息/Protocol Info/分片向量、52 项 Python SDK 测试，以及 Schema/VES/Registry/JSON 检查全部通过）。
- 收敛 CONTROL_OPCODE 注册表：仅保留三个可选 Session Handshake 候选；撤回 CAPABILITY_READ/DATA、EVENT_ACK/REPLAY、OPERATION_STATUS、FLOW_CONTROL、SESSION_CLOSE 的未完成候选分配，0x0004–0x000A 不分配；同步限定握手字段与事件确认字段的 Profile 适用范围，并增加注册表防回归测试。
- 修正核心总规范中 Event 序号与 BEST_EFFORT 基线冲突的描述，明确 Event 使用 Transaction ID=0，序号仅用于声明 SEQUENCED/REPLAYABLE 的可选扩展。
- 同步 CONTROL 注册表对 `org.udas.core.device_model` / `UTF8_JSON` 引导 Property 的描述，并明确仍属待互操作验证的提案。
- 新增 C 解码器 Field ID / Message Type 掩码与机器可读注册表的一致性检查，防止手写 C switch 与 JSON 注册表漂移。
- 统一保留 TLV Field ID 0x7FFF（包括嵌套 Schema-local member ID），将所有 TLV 层级有效范围收敛为 1..0x7FFE，并同步 C、Python SDK、Golden Vectors、注册表和负向测试。
- 同步 CONTROL 事务关联规则：仅 SESSION_HELLO / ACCEPT / REJECT 基础握手 Opcode 强制 Transaction ID=0；其他 CONTROL Opcode 由各自 Profile 定义，不在通用解析器中一刀切。


### Device Model / VES 规范一致性

- Kotlin/JVM 通用参考实现扩展为双角色平台无关 BLE 核心：Controller/GATT Client Session 负责连接发现、Protocol Info、MTU、分片写入和 Notification 重组；Device/GATT Server Session 负责 Protocol Info Read、Control Point 请求重组、ResourceServer 分发及 Data Notification RESPONSE/Event 发送。具体 Android/iOS GATT Client/Server Adapter 仍待平台实现。
- Kotlin Resource Server 增加 state_versioned Property 原子值/版本快照与 expected-version compare-write 测试；Handler 必须在一次原子读取中返回值和版本，并原子比较后提交写入。
- 新增第三品类 Lighting Device Model 示例；- 新增 `tools/validate_device_model.py` 独立 CLI，厂商可直接对 Device Model JSON 执行 Schema、Capability 引用和资源值 Schema 校验；纳入 CI 并验证传感器/照明示例。新增可复用硬件互操作报告模板。
- 厂商集成指南增加 SDK 复现命令和硬件互操作证据清单，区分自动化单元测试与真实 BLE 设备/Controller 验收；明确新增品类优先只增加 Device Model / VES，不增加品类专用解析分支。
Python 与 Kotlin 通用 Client/Server 均通过亮度 Property Write、场景 Operation 和状态 Event 测试，不增加品类专用解析分支。
- Protocol Info 的 Base Profile 版本兼容性统一按 protocol_major/profile_major 判定；`max_logical_message` 是每设备声明的传输上限，不再把未冻结的 4096-octet 工程目标误作所有设备的最低兼容门槛。Python、Kotlin 和 Golden Vector 校验已同步。
- 最新 GitHub Actions Run #617 全部通过：18 项 C smoke、18 项协议向量、25 项消息向量、9 项 Protocol Info 向量、5 项 BLE 分片向量、74 项 Python SDK、21 项 Kotlin 测试，以及 Device Model CLI/Schema/VES/Registry/JSON 检查。
- 完成当前 Base Profile 的 P0 仓库级收敛检查点：统一 Property 同步写入与异步 Operation ACCEPTED 生命周期，明确 4096-octet 消息目标尚未冻结，并在核心审计中记录已完成项与外部互操作门槛。下一阶段转向独立 SDK/平台实现，不扩张推测性协议机制。
- 明确响应生命周期：Property Read/Write 与同步 Operation 使用 COMPLETED；RECEIVED 为可选非终结确认；异步 Operation 的 ACCEPTED 终结初始事务，后续通过 Operation Instance 关联的 Event/Property 表达，不在原 Transaction ID 上追加终结 RESPONSE。同步核心总规范、消息帧、会话、资源模型、SDK 行为和注册表。
- 修正第 13 章对资源必需字段的过度描述，使其与 `device-model.schema.json` 的实际结构一致；名称、类别、触发器和运行时说明不再被误写成当前核心模型的必需线缆字段。
- 修正 VES 对 Capability 必需信息、资源归属和动态可用性的描述，明确当前模型通过 `capability_refs` 建立关系，不依赖命名空间前缀。
- 明确基础模型发现为单个有界模型响应；UDAS BLE Base Profile 设备必须暴露只读 `org.udas.core.device_model` bootstrap Property；分页仅属于单独定义的可选扩展，BLE 分片不等同于模型分页。
- 明确当前 Device Model / Package Schema 不提供任意自由 metadata 字段；描述性标签放在配套厂商文档或应用资源中，不允许向严格 Schema 注入未知字段。
- 同步第 06、07、09 章：Capability 条目只要求当前 Schema 支持的标识和版本；省略 required 时默认为可选。基础发现通过 Protocol Info 兼容性校验及通用模型 Property Read，不引入独立 Capability 协商或协议特性 Capability 清单。
- 明确 Base Profile 必需模型 Property、state_versioned Property 的原子值/版本快照与原子比较写入要求，并同步 Python Resource Server 参考实现和测试。

### 通用资源值编码与最小互操作规则收敛

- 将 BEST_EFFORT Event、同步 Operation、无握手基础会话及可选高级生命周期机制统一到核心规范、VES、SDK 契约和一致性测试要求。
- 定义 ARGUMENTS、RESULT、EVENT_PAYLOAD 的 Schema-local 嵌套 TLV 映射，增加对象成员 x-udas-field-id / x-udas-critical 和 ARRAY 编码规则。
- 新增顶层 Field ID 0x0019 EVENT_PAYLOAD，并同步 C 参考解码器、字段注册表和负向/正向测试。
- 定义保留 bootstrap Property org.udas.core.device_model 的 UTF8_JSON 载荷方案；
- 定义 Protocol Info v1 的 8-octet 固定记录与主版本兼容规则；
- 增加 C 参考 BLE 分片重组器：调用方提供缓冲区/覆盖位图，单方向单活动传输，支持乱序、重复、重叠校验、前向 Transfer ID 恢复及超时清理；不要求 ACK/Replay。
- 新增 Python 通用参考 SDK：Device Model 加载与校验、Schema 驱动的标量/对象/数组/嵌套 TLV 编解码、通用 Property/Operation/Event Resource Client；以传感器与空调模型验证同一解析路径。
- Python SDK 增加通用设备侧 Resource Server，使用应用提供的 Property/Operation 处理器完成请求分派、状态版本前置检查、错误响应和 Event 发布；加入控制端/设备端端到端回环测试。
- Python SDK 增加 Device Model bootstrap RESPONSE 解析（UTF8_JSON、事务关联、文档/逻辑消息长度限制），并支持可选 STATE_VERSION 前置条件与事件/响应状态版本元数据。
- 明确 BEST_EFFORT Event 不得携带 EVENT_SEQUENCE/EVENT_EPOCH；REPLAYABLE Event 必须声明正数保留能力，并同步 Device Model Schema、VES 校验器、Python Client/Server 和负向测试。
- 明确 F32 窄化转换必须精确可表示或声明 `x-udas-resolution`，并定义与 `multipleOf` 的解码归一化规则；新增 binary32 Golden Vector。
- 将 state_versioned Property 读写处理器改为原子 `PropertyReadResult` / `PropertyWriteResult`，避免值与版本分开读取造成快照不一致。
- 新增 Schema 值编码黄金向量，覆盖 Boolean、整数、定点数、UTF-8、BYTES、嵌套对象、数组、空值容器和 UTF8_JSON bootstrap；Python SDK 按字节验证。
增加 C 参考解析器、基础兼容判定和 golden vectors，基础路径不再依赖强制 SESSION_HELLO。
模型 4000 octets / 逻辑消息 4096 octets 仍为待硬件验证的工程候选值。
- UDAS-VES 更新为 0.3.0-draft.4；对象 Schema 的嵌套成员标识统一命名为 x-udas-member-id，以区别顶层全局 Field ID；Vendor Extension Package 格式仍为 1.1。

### 厂商资源关联模型升级

- UDAS-VES 升级为 0.3.0-draft.1，Vendor Extension Package 格式升级为 1.1。
- Device Model 为每个资源增加必需的 capability_refs，通过显式引用建立资源与一个或多个 Capability 的关系；取消依赖 Resource ID 前缀推断归属的验证逻辑。
- 增加悬空引用、资源 ID 与归属解耦、跨 Capability 共享资源的自动化测试。
- 该变更不向后兼容旧版缺少 capability_refs 的包；厂商必须迁移并更新包格式版本。

### 协议标识符与控制操作注册表统一

- 将第 17 章升级为《UDAS 协议标识符与控制操作注册表》，明确 Message Type、CONTROL_OPCODE、Field ID、Resource Kind、Resource ID、Capability ID、Transaction ID、Request Token 和 Operation Instance ID 的边界。
- 明确 CONTROL_OPCODE 是 Field ID 0x0001 的 U16 little-endian Value；它与 Field ID 本身不是同一编号空间。
- 明确不采用按设备业务功能划分的 CMD 数值区间；产品业务通过厂商 Property、Operation、Event 资源表达。
- 同步机器可读字段注册表，补充编号空间元数据和未冻结状态；修正消息帧章节中 CONTROL Transaction ID 的含糊描述。
- 补充控制操作字段布局、事件恢复、能力分页、流控及跨实现互操作的冻结准入条件。

### UDAS 核心协议对外总规范

- 新增《UDAS 核心协议规范》1.0.0-draft.1，整合通信分层、BLE GATT Profile、消息帧、事务、资源模型、数据语义、能力发现、安全、分片、版本兼容和一致性要求。
- 明确 UDAS 核心只规范技术互操作机制；温度、亮度、工作模式等产品业务语义由厂商通过 UDAS-VES 定义。
- 明确该文件为 Public Review Draft；UUID、最终帧字段、CONTROL 关联、事件序号、分片参数等未完成冻结前不得宣称正式 1.0 认证。

### 厂商扩展包机器可验证

- 新增厂商扩展包 JSON Schema，封装 UDAS 规范版本、厂商命名空间、包标识/版本及设备模型。
- 新增语义验证器，检查厂商身份与命名空间、Capability/Resource 归属、重复标识、跨资源引用、嵌入式 JSON Schema、异步操作去重 token 和可重放事件保留策略。
- 新增空调厂商扩展示例和自动化负向测试，并将验证纳入 GitHub Actions。

### UDAS 核心边界与厂商扩展规范

- 新增独立对外文档《UDAS 厂商扩展规范》（UDAS-VES 0.1.0），定义厂商命名空间、Capability/Resource 标识、Property/Operation/Event 业务资源、Schema、枚举、版本、安全、错误和一致性要求。
- 明确 UDAS 是设备通信与数据互操作技术标准，不维护温度设置、亮度、工作模式等产品业务功能目录；所有产品业务语义由厂商通过统一扩展机制定义。
- 修订命令模型、Capability 系统和设备资源模型章节，区分 UDAS 核心协议标识与厂商业务标识。
- 澄清 TLV Field ID 属于协议编码注册表，不等同于厂商业务 Capability ID 或 Resource ID。

### 值类型、范围、精度与单位语义

- 新增第 20 章，统一定义逻辑类型、线上编码、定点数 scale、数值范围、精度/步长、UCUM 单位、字符串/数组/对象限制、缺省值和跨字段约束。
- 明确 Property、Operation、Event 使用不同 Schema 入口，消除单一 schema 字段的语义歧义。
- 更新设备模型 JSON Schema 和传感器示例，温度统一使用 Cel，湿度使用百分比单位，定点数的范围按逻辑值解释。
- 将链路加密、链路认证、Bonding 和应用授权拆为独立安全维度；补充 Operation 的同步/异步、前置条件、副作用、并发、速率限制和结果保留元数据。

### BLE 分片测试与自动化验证

- 新增分片单片、乱序多片、越界和保留标志测试向量。
- Python Host Harness 自动验证逻辑消息和 BLE 分片向量；GitHub Actions 全部检查通过。

### BLE 分片与重组

- 新增第 19 章，定义 7-octet 分片头、Transfer ID、Total Length、Offset、START/END 标志和重组边界。
- 明确默认 ATT_MTU=23 时分片数据上限为 13 octets，实际值必须按协商 MTU 计算。
- 定义重复/冲突片、缺片、超时、缓存上限和断连清理规则；参数仍待目标 MCU 与手机平台实测。

### SDK 接口契约

- 新增第 18 章跨平台 SDK 接口契约，统一设备、会话、资源、操作句柄、事件流、连接状态和错误映射语义。
- 明确 Android/iOS/桌面 SDK 可以采用平台惯用 API，但不得改变 UDAS 事务、幂等、取消和事件恢复语义。

### 字段与控制操作注册表

- 新增第 17 章及机器可读注册表，提出标准 TLV Field ID、Resource Kind、Result Status 和 Session/Capability/Event 控制操作编号。
- 明确 TLV Critical 位与 Field ID 的线上编码关系，并建立标准/厂商扩展编号空间提案。

### 会话与一致性测试

- 新增第 15 章会话生命周期，定义握手、状态机、事务、请求去重、事件恢复及断连重连行为。
- 新增第 16 章一致性测试计划，覆盖帧、会话、BLE、分片、安全和性能测试。
- 增加 GitHub Actions，自动编译 C 参考解析器、运行 C 测试、校验 Python golden vectors、执行设备模型 JSON Schema 验证。
- C 解码器增强为校验完整 TLV 边界，并测试 Critical 位、畸形 TLV、非法事务号和截断消息。

### 设备模型、错误体系与参考实现

- 新增第 13 章设备资源模型，定义 Property、Operation、Event、Capability、请求去重和事件序号语义。
- 新增第 14 章错误注册表，建立通用、帧、会话、资源、安全和设备错误域。
- 新增消息与设备模型 JSON Schema，以及环境传感器示例。
- 新增初始消息测试向量和无动态内存分配的 C 语言消息头/TLV 参考解码器。
- 为 TLV Type 定义 Critical bit（bit 15）和 15-bit Field ID，避免未知必需字段语义仅存在于带外描述中。
- 补齐错误处理、能力系统和安全章节的提案正文。

### 消息帧与编码提案

- 新增第 12 章，提出 12-octet 逻辑消息基础头、Request/Response/Event/Control 类型和会话内 Transaction ID。
- 提出 TLV 负载编码、小端序、未知字段处理和消息长度安全规则。
- 明确逻辑消息与 BLE 分片承载分离；分片参数及最大消息长度仍待原型验证。
- 明确 ACCEPTED 不等于 COMPLETED，断连时未决操作结果可能为 UNKNOWN。
- 补充跨语言 golden vectors、MCU 资源占用和异常输入测试作为冻结条件。

### BLE Profile 提案

- 新增 UDAS BLE Profile 1.0 设计提案，定义 Device/GATT Server 与 Controller/GATT Client 角色。
- 定义基础 GATT 服务结构：Control Point（Write）、Data（Notify）、Protocol Info（Read）。
- 明确发现引导、CCCD 订阅恢复、MTU/分片、安全映射、断连恢复和互操作测试矩阵。
- 明确 GATT 数据库稳定性与 Service Changed / Database Hash 缓存一致性要求。
- 完善设备发现、身份模型和协议/Profile/设备模型/固件版本区分。

### 架构重置

- 明确 UDAS_STD 从零进行技术标准设计，不继承既有命令编号、帧格式或设备模型。
- 将 Bluetooth LE 定位为首个承载映射；UDAS 不替代 GAP、ATT、GATT、SMP 或 L2CAP。
- 提出分层架构：Bluetooth LE、GATT 承载、UDAS 会话与消息、设备模型、跨平台集成 API。
- 提出设备模型：Identity、Capability、Property、Operation、Event。
- 提出 GATT Profile：UDAS Primary Service、Control Point、Data、Protocol Info。
- 明确 GATT Write Response 不等于 UDAS 操作完成；Notify/Indicate 不等于应用级可靠事件交付。
- 移除历史 CMD 数值区间作为新标准的既定约束；命令/操作标识须基于设备模型重新设计。

### 规范状态

本阶段文档为架构、Profile 和消息帧提案。尚未冻结 UUID、最终线上编码、分片参数、能力注册表、错误码或完整安全策略；互操作原型尚未完成。


### 通用接入架构决策收敛

- 新增《UDAS 通用接入架构决策》，确立“一次实现通用能力，多次复用设备接入”的工程目标。
- 明确 Core 统一通信、协议解析、设备模型和 Property/Operation/Event 交互；温度、亮度、模式、按摩档位等品类业务全部由 VES 描述。
- 定义可选的标准逻辑 Power Property：`org.udas.core.power.state`，Boolean/U8 编码；不支持的设备无需实现，不增加 POWER_ON/POWER_OFF 控制命令。
- 明确最小接入路径及 CONTROL_OPCODE 的基础/可选/延期分类；Capability Read/Data 不作为基础路径，模型发现优先复用通用 REQUEST/RESPONSE。
- 将 Request Token、Operation Instance ID、事件序号/补取、分页、流控和会话关闭等高级机制按实际需求可选化。
- 同步通用接入原则、资源模型、会话、注册表、VES、核心总规范和工程审计的架构说明。
- 本次是架构决策收敛，不代表线缆格式冻结或真实硬件互操作已完成。


### 最小设备模型字段收敛

- 调整 Device Model JSON Schema：Operation 不再强制携带 request_token_required 和 cancellable；省略分别表示不要求跨重试去重、不可取消。
- BEST_EFFORT Event 不再强制携带 sequence_scope；仅 SEQUENCED/REPLAYABLE Event 必须声明序号作用域。
- 移除异步 Operation 一律强制 Request Token 的语义验证，改为由资源实际幂等/重试需求决定。
- 增加最小模型、标准 Power 能力、BEST_EFFORT Event 和序号字段条件约束测试。

- 修正最小设备模型测试中的资源选择方式，按 Resource Kind 定位 Operation/Event，避免依赖数组顺序。

- UDAS-VES 文档版本更新为 0.3.0-draft.2，纳入标准 Power Capability 引用及最小生命周期元数据默认规则；Vendor Extension Package 格式仍为 1.1，未改变包格式版本。


### 安全生命周期全局失效竞态修复

- 修复 Python、Kotlin、iOS 安全适配器在所有权变更或恢复出厂设置期间，旧安全快照可能在失效后重新绑定的竞态。
- 所有权变更与恢复出厂设置现在先推进 manager-wide lifecycle epoch，再失效活动连接上下文；正在读取的旧快照无法通过 epoch 校验。
- 三个平台新增确定性并发测试，分别覆盖 ownership-change 与 factory-reset 两种过渡。
- 更新 PSA 契约，明确全局生命周期事件必须使在途快照失效；自动化通过不代表真实设备验证。


### PSA 跨平台一致性证据矩阵

- 新增 13 个 PSA 向量对 Python、Kotlin、Android、iOS 与 C firmware 五个目标的覆盖证据矩阵，逐项标注自动化行为测试、平台事实映射、共享核心测试、契约要求、平台限制及适配器范围外项目。
- 新增证据索引完整性校验工具，并纳入 GitHub Actions；校验全部 65 个向量/平台条目及证据文件标记。
- 明确证据索引校验不等于执行测试或完整平台一致性认证；C 生命周期管理与 iOS Bonding 能力仍有明确范围限制。


## Unreleased

- Added Windows native BLE GATT characteristic Read and Write Request with ATT MTU payload validation.
- Added Notify/Indicate subscription lifecycle and live RX/TX HEX observation in UDAS Studio.
- Added bounded notification stream cleanup on unsubscribe/disconnect and documented remaining hardware interoperability work.


## Unreleased

- Added UDAS BLE Protocol Info v1 parser and baseline session lifecycle domain model with validation tests.

- Integrated the baseline UDAS BLE Session Bootstrap into Devices with manual role mapping, Protocol Info v1 validation, and Data subscription gating.

- Added MTU-aware UDAS BLE logical-message fragmentation and bounded RX reassembly, live frame/TLV validation, Inspector HEX handoff and Transaction ID interaction logging.
