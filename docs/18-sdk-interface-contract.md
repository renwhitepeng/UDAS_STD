# 18 跨平台 SDK 接口契约提案

**状态：SDK Contract Proposal（接口契约提案，尚未冻结）**

本章规定 Controller SDK 对上层暴露的统一概念和行为。Android、iOS、Windows、Linux SDK 可采用符合平台习惯的 API 形式，但必须保持相同的状态、错误和事务语义。

## 18.1 SDK 分层

| 模块 | 责任 |
|---|---|
| Transport Adapter | BLE 扫描、连接、GATT 服务发现、读写、订阅 |
| UDAS Protocol | 帧编解码、版本协商、事务关联、分片重组、流控 |
| Device Model | Identity、Capability、Property、Operation、Event Schema |
| Security Adapter | BLE 安全状态、应用授权状态和访问控制 |
| Public API | 统一设备对象、资源访问、事件流和错误类型 |

平台适配器不得把平台 GATT 错误直接暴露为协议设备错误；应保留原始平台诊断，同时映射到稳定的 SDK 本地错误类别。

## 18.2 核心对象

- UdasClient：SDK 入口，负责扫描和设备连接。
- UdasDevice：设备实例，包含身份、能力、连接状态和会话状态。
- UdasSession：已协商的协议会话，负责事务、流控和恢复。
- UdasResource：Property、Operation 或 Event 的统一元数据描述。
- UdasOperationHandle：异步操作实例，包含 operation_instance_id、当前状态和结果。
- UdasEvent：事件资源标识、event_epoch、sequence、时间信息和载荷。
- UdasError：错误域、错误码、是否可重试、诊断信息和原始平台错误。

## 18.3 最小 API 能力

| API 能力 | 输入 | 结果 |
|---|---|---|
| scan | 扫描过滤条件、超时 | 候选设备流 |
| connect | 设备引用、连接选项 | 连接状态及 Session Ready |
| getDeviceInfo | 无 | Identity、版本和能力摘要 |
| listCapabilities | 无/分页游标 | 能力清单 |
| readProperty | resource_id | 带状态版本的 Property 值 |
| writeProperty | resource_id、值、前置条件 | 已接受/已应用结果 |
| invokeOperation | resource_id、参数、request_token | 同步结果或 Operation Handle |
| subscribeEvent | resource_id、起始序号/可靠性选项 | 事件流和订阅句柄 |
| close | 关闭策略 | 会话关闭结果 |

具体语言 API 可以使用 Future/Promise、async/await、Flow、AsyncSequence 或回调，但必须遵守相同语义。

## 18.4 连接与就绪状态

SDK 至少暴露 SCANNING、CONNECTING、DISCOVERING_PROFILE、SUBSCRIBING、NEGOTIATING、READY、RECONNECTING、DISCONNECTED、FAILED 等状态。READY 只能在必需 GATT 特征可用、Data 订阅成功、会话握手完成后报告。

应用不得通过 BLE Connected 事件推断 UDAS Ready。会话断开后 SDK 必须使旧 Session 失效，并将未决非幂等操作报告为结果未知或提供状态查询句柄。

## 18.5 并发与线程安全

- SDK 必须声明每设备最大并发请求数，并遵循会话协商值。
- Transaction ID 分配和事务表必须线程安全。
- 同一设备的 GATT 操作队列必须适配平台串行/并发约束，不得让平台回调顺序成为协议语义。
- 事件回调不得阻塞 BLE 接收线程；SDK 应提供有界缓冲和背压策略。
- 应用取消 Future/Task 不等于设备 Operation 已取消；必须调用明确的 Operation Cancel 语义并等待结果。

## 18.6 Property API 语义

readProperty 返回值必须携带资源 Schema 版本、单位和状态版本。writeProperty 必须区分请求被接收、设备接受执行和状态已应用。若属性为只读、权限不足或 Schema 校验失败，应返回明确的 SDK/UDAS 错误，不得静默忽略。

## 18.7 Operation API 语义

invokeOperation 必须使用资源 Schema 验证参数，并按资源定义处理幂等性、超时、取消和 request_token。异步操作返回 Operation Handle；应用取消本地等待不得自动中止设备动作。SDK 必须提供查询操作状态的能力。

## 18.8 Event API 语义

事件 API 必须暴露 event_epoch 和 sequence，允许上层检测缺口。REPLAYABLE 事件应支持从最后连续处理序号恢复；BEST_EFFORT 事件丢失后应提供重新读取相关 Property 的建议。SDK 必须定义事件回调缓冲上限及溢出通知。

## 18.9 错误映射

SDK 错误至少区分 TRANSPORT、PROFILE、PROTOCOL、SESSION、RESOURCE、SECURITY、DEVICE、CANCELLED 和 RESULT_UNKNOWN。对线上 UDAS 错误必须保留原始 Error Domain/Code；本地错误不得伪装为设备线上 Response。

## 18.10 一致性要求

不同平台 SDK 必须使用相同的 golden vectors 和会话行为测试。对同一设备、同一操作和同一错误场景，SDK 对上层暴露的结果状态必须一致；平台差异只能体现在连接能力和诊断元数据，不得改变 UDAS 语义。
