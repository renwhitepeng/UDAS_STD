# 18 跨平台 SDK 接口契约提案

**状态：SDK Contract Proposal（接口契约提案，尚未冻结）**

本章规定 Controller SDK 对上层暴露的统一概念和行为。Android、iOS、Windows、Linux SDK 可采用符合平台习惯的 API 形式，但必须保持相同的状态、错误和事务语义。

## 18.1 SDK 分层

| 模块 | 责任 |
|---|---|
| Transport Adapter | BLE 扫描、连接、GATT 服务发现、读写、订阅 |
| UDAS Protocol | 帧编解码、Protocol Info 兼容性检查、事务关联、按需分片重组 |
| Device Model | Identity、Capability、Property、Operation、Event Schema |
| Security Adapter | BLE 安全状态、应用授权状态和访问控制 |
| Public API | 统一设备对象、资源访问、事件流和错误类型 |

平台适配器不得把平台 GATT 错误直接暴露为协议设备错误；应保留原始平台诊断，同时映射到稳定的 SDK 本地错误类别。

## 18.2 核心对象

- UdasClient：SDK 入口，负责扫描和设备连接。
- UdasDevice：设备实例，包含身份、能力、连接状态和会话状态。
- UdasSession：协议兼容性验证后的会话上下文，负责事务关联；可选扩展能力按需挂载。
- UdasResource：Property、Operation 或 Event 的统一元数据描述。
- UdasOperationHandle：仅用于设备模型声明为异步的 Operation；其是否包含 operation_instance_id 由对应扩展语义决定。
- UdasEvent：事件资源标识、载荷及可选时间/状态版本/Operation Instance 关联信息；只有声明可靠性扩展时才包含 event_epoch/sequence。
- UdasError：错误域、错误码、基于注册表/资源幂等性推导的重试建议、诊断信息和原始平台错误；重试建议不是基础 RESPONSE 线缆字段。

## 18.3 最小 API 能力

| API 能力 | 输入 | 结果 |
|---|---|---|
| scan | 扫描过滤条件、超时 | 候选设备流 |
| connect | 设备引用、连接选项 | 连接状态及 Session Ready |
| getDeviceInfo | 无 | Identity、版本和能力摘要 |
| listCapabilities | 无 | 从已读取的完整设备模型返回能力清单；分页仅作为按需扩展 |
| readProperty | resource_id | 按资源 Schema 解码的 Property 值；状态版本为可选元数据 |
| writeProperty | resource_id、值、前置条件 | 已接受/已应用结果 |
| invokeOperation | resource_id、参数；按需提供 request_token | 同步结果；仅异步 Operation 返回 Operation Handle |
| subscribeEvent | resource_id | 基础 BEST_EFFORT 事件流；序号/恢复选项仅对声明相应扩展的资源开放 |
| disconnect | 设备引用 | 断开底层连接并释放会话资源；基础 Profile 不要求独立 SESSION_CLOSE |

具体语言 API 可以使用 Future/Promise、async/await、Flow、AsyncSequence 或回调，但必须遵守相同语义。

## 18.4 连接与就绪状态

SDK 至少暴露 SCANNING、CONNECTING、DISCOVERING_PROFILE、SUBSCRIBING、READY、RECONNECTING、DISCONNECTED、FAILED 等状态。只有 Profile 明确要求显式握手时才暴露 NEGOTIATING。READY 在必需 GATT 特征可用、Protocol Info 兼容性验证通过且 Data 订阅成功后报告；不要求所有设备完成 SESSION_HELLO。

应用不得通过 BLE Connected 事件推断 UDAS Ready。会话断开后 SDK 必须使旧 Session 失效，并将未决非幂等操作报告为结果未知；只有对应 Operation 明确声明异步状态查询时，SDK 才提供状态查询句柄。

## 18.5 并发与线程安全

- SDK 必须遵循 Protocol Info、Profile 或设备模型声明的并发/资源限制；未协商的可选流控不构成基础要求。
- Transaction ID 分配和事务表必须线程安全。
- 同一设备的 GATT 操作队列必须适配平台串行/并发约束，不得让平台回调顺序成为协议语义。
- 事件回调不得阻塞 BLE 接收线程；SDK 应提供有界缓冲和背压策略。
- 应用取消 Future/Task 不等于设备 Operation 已取消。只有资源明确声明 cancellable 且协议扩展定义取消交互时，SDK 才提供设备端取消操作。

## 18.6 Property API 语义

readProperty 按设备模型中的 Schema 解码并返回值；单位等元数据来自资源 Schema，状态版本仅在资源声明时返回。对于 state_versioned Property，SDK/设备端适配器必须从同一原子快照取得值和 STATE_VERSION；写入处理器必须原子比较 expected STATE_VERSION 并提交写入，成功响应中的值和新版本必须对应同一次提交。不得通过先读取版本、再单独读取值的非原子流程伪造一致性。writeProperty 在资源层同步完成，成功时返回 COMPLETED；若返回值包含当前值或 STATE_VERSION，必须对应同一次已提交写入。物理过程可能在写入后继续，但需要进度/最终结果的长时动作应通过 invokeOperation 表达。若属性为只读、权限不足或 Schema 校验失败，应返回明确的 SDK/UDAS 错误，不得静默忽略。

## 18.7 Operation API 语义

invokeOperation 必须使用资源 Schema 验证参数，并按资源定义处理幂等性和 timeout_ms。Request Token、取消和异步状态查询仅对明确声明相应能力的 Operation 提供。异步操作返回 Operation Handle；应用取消本地等待不得自动中止设备动作。

## 18.8 Event API 语义

事件 API 对基础 BEST_EFFORT Event 暴露资源标识和载荷；事件丢失后可重新读取相关 Property。仅对声明 SEQUENCED/REPLAYABLE 扩展的事件暴露序号、epoch 和恢复能力。若 Event 携带 STATE_VERSION 或 OPERATION_INSTANCE_ID，SDK 应原样解析并提供给应用。SDK 必须定义事件回调缓冲上限及溢出通知。

## 18.9 错误映射

SDK 错误至少区分 TRANSPORT、PROFILE、PROTOCOL、SESSION、RESOURCE、SECURITY、DEVICE、CANCELLED 和 RESULT_UNKNOWN。对线上 UDAS 错误必须保留原始 Error Domain/Code；本地错误不得伪装为设备线上 Response。

## 18.10 一致性要求

不同平台 SDK 必须使用相同的 golden vectors 和会话行为测试。对同一设备、同一操作和同一错误场景，SDK 对上层暴露的结果状态必须一致；平台差异只能体现在连接能力和诊断元数据，不得改变 UDAS 语义。

## 18.11 BLE GATT Adapter 边界

平台无关的 UDAS Session 可依赖以下最小 GATT Adapter 能力；Android BluetoothGatt、iOS CoreBluetooth 或其他平台实现该接口，不在协议解析器中引入平台 API：

- `connectAndDiscover()`：建立 BLE 连接、发现 UDAS Service/Characteristics，并完成 Data Notify 所需的 CCCD 订阅；完成后才允许读取 Protocol Info。
- `readProtocolInfo()`：读取 Protocol Info Characteristic 的原始记录。
- `negotiatedMtu()`：返回当前连接实际协商的 ATT MTU。
- `writeControlPoint(value, withResponse)`：向 Control Point 写入一个完整 UDAS BLE Fragment；Write Request 为基础路径，Write Without Response 仅在平台和 Profile 明确支持时使用。
- `setDataNotificationListener(listener)`：注册/移除 Data Characteristic Notification 接收回调。
- `disconnect()`：断开连接并清理平台 GATT 资源。

UDAS Session 负责 Protocol Info/Profile 兼容性检查、逻辑消息校验、分片发送、Notification 重组和完整消息解析。Host 必须周期性调用 Session 的 `tick()` 以释放无后续分片到达的超时重组缓存；断连时必须调用 `close()` 清理会话。Adapter 只负责 GATT 操作，不解释 Property/Operation/Event 业务语义。

**异步完成边界：** Adapter 的 GATT Write Response 只表示 ATT 写入已被接收，不表示 UDAS Request 已完成。Session 的发送 Future/Promise 只在本次 Fragment 写入队列完成后结束；应用请求的最终结果仍通过匹配 Transaction ID 的 UDAS RESPONSE 获取。断连时必须重置 Fragment Reassembler、使旧 Session 失效，并由 Host 使该连接的 SecurityContextStore 失效；不得盲目重发非幂等 Operation。

## 18.12 Device/GATT Server Adapter 边界

设备侧平台 Adapter 可使用连接级 `UdasGattServerSession` 将 GATT 特征值与通用 `ResourceServer` 连接：

- Protocol Info Characteristic Read 返回该设备当前 Profile 的 Protocol Info 原始记录；
- Control Point Write 收到每个 ATT 写入值后，将 Fragment 交给该连接的 Session；
- Session 完成分片重组和 UDAS REQUEST 校验后调用通用 ResourceServer，再通过 Data Notification 发送分片后的 RESPONSE；
- Event 由 ResourceServer 按资源安全策略授权后，经同一连接的 Session 发送 Data Notification；
- 每条 BLE 连接必须拥有独立的 Fragment Reassembler、Transfer ID 发送序列和可信 Security Context；不得跨连接共享活动分片或授权上下文。

**ATT 与 UDAS 响应边界：** 平台 Adapter 应在 GATT 属性写入被接收后完成 ATT Write Response，再异步处理完整 UDAS Request。ATT Write Response 不得等待或冒充 UDAS Operation 完成；最终 RESPONSE 通过 Data Notification 发送并按 Transaction ID 关联。断连时调用 Session `close()`，并使该连接的 SecurityContextStore 失效。
