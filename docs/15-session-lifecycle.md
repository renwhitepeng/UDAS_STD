# 15 UDAS 会话生命周期提案

**状态：Session Lifecycle Proposal（提案，尚未冻结）**

## 15.1 目标

会话层为 UDAS 通信提供协议兼容性上下文和会话内事务关联。GATT Connected 不等于 UDAS Profile Ready；基础 Profile 不要求通用特性协商或复杂会话状态机。

## 15.2 状态机

| 状态 | 含义 | 允许的动作 |
|---|---|---|
| DISCONNECTED | 无 GATT 连接 | 建立连接 |
| GATT_CONNECTED | GATT 已连接，服务尚未就绪 | 服务发现 |
| PROFILE_READY | 必需特征已发现、Protocol Info 已读取且 Data 已订阅 | 验证协议/Profile 兼容性 |
| SESSION_READY | 兼容性验证通过 | Request、Response、Event；必要时使用已声明的可选 Control |
| NEGOTIATING (optional) | Profile 要求显式握手时使用 | 仅允许最小握手 CONTROL |

断连必须立即使当前会话失效，并清除未完成分片重组状态。未决事务不得默认为失败或未执行；调用方应收到本地 SESSION_LOST/RESULT_UNKNOWN 结果。

## 15.3 握手流程

1. Controller 完成 GATT 服务发现、Protocol Info 读取和 Data CCCD 订阅。
2. Controller 根据 Protocol Info 的 protocol_major、profile_major 和 max_logical_message 验证基础兼容性；同主版本次版本差异按第 09 章处理。
3. 只有 Protocol Info 不足以确定兼容性且所选 Profile 要求显式握手时，Controller 才发送最小 SESSION_HELLO；Device 返回 SESSION_ACCEPT 或 SESSION_REJECT。
4. 不启用显式握手时，兼容性验证成功即可进入可用状态；不得为交换非必要特性位图而强制增加握手。
5. 设备模型通过通用模型 Property 的 REQUEST/RESPONSE 读取；不使用独立的必需 Capability CONTROL 事务。

SESSION_HELLO、SESSION_ACCEPT 和 SESSION_REJECT 仅属于显式握手 Profile 的候选控制消息，使用 CONTROL 消息和 Transaction ID=0。它们不是基础 Profile 必需流程；完整线缆 Schema 在对应 Profile 采用握手前必须另行冻结。Control Opcode 候选值见 [第 17 章注册表](17-field-and-control-registry.md)。

## 15.4 协商参数

仅当所选 Profile 使用显式 SESSION_HELLO 时，才协商该 Profile 明确列出的必要参数。不得要求所有设备协商可选特性位图、模型修订号、事件补取、EATT 或并发窗口。协议/Profile 兼容性和基础消息上限应优先通过 Protocol Info 与本地已知 Profile 规则确定。任何可选特性只有在双方明确支持且完成相应协商时才能启用。

## 15.5 事务生命周期

Controller 为每个 Request 分配当前会话内唯一的非零 U32 Transaction ID。接收端可在完成帧/TLV 校验后返回非终结 RECEIVED。Property Read/Write 与同步 Operation 随后必须以一个 COMPLETED、FAILED 或 UNKNOWN RESPONSE 终结。异步 Operation 在通过权限、Schema 和前置条件检查后以 ACCEPTED 终结本次 Request 事务；其后续进度/完成通过带 OPERATION_INSTANCE_ID 的 Event 或可读 Property 表达，不得再对原 Transaction ID 发送第二个终结 RESPONSE。Property 不使用 ACCEPTED。实现可省略 RECEIVED，但不得混淆各状态语义。

每个事务必须有本地超时。超时不取消设备操作，除非资源定义明确支持取消且已成功完成取消。Controller 不得在对应事务仍活动时复用 Transaction ID；终结后的具体复用策略由实现按会话内无歧义关联要求管理，不强制统一的额外隔离窗口。

## 15.6 重复请求与幂等

Transaction ID 仅在当前会话关联 Response。跨重试去重 Token 为可选机制；只有 Operation 明确声明 request_token_required 时，才要求双方实现相应去重规则并携带 16-octet REQUEST_TOKEN。未声明该机制的 Operation，Controller MUST NOT 发送 REQUEST_TOKEN；Device MUST 拒绝意外携带的 Token。未声明该机制的资源不得被假定具备跨会话去重或结果恢复能力。

## 15.7 事件序列与恢复

基础 BEST_EFFORT Event MUST NOT 携带 EVENT_SEQUENCE/EVENT_EPOCH，不使用事件流序号、确认或历史补取。Controller 如需当前状态，可读取相关 Property。

只有明确声明 SEQUENCED/REPLAYABLE 可选可靠性扩展的设备，才使用序号机制。当前以 Event Resource ID 与模型声明的 sequence_scope 确定序列作用域；epoch/序号规则按该作用域解释，不要求额外的全局 EVENT_STREAM_ID。REPLAYABLE 还必须声明缓存保留和补取规则。ACK 仅在 Profile 明确启用时使用；ACK 表示 Controller 应用层已处理到指定位置，不等同于 ATT Notification/Indication 确认。

## 15.8 断连与重连

- 每次新 GATT 连接均重新执行服务发现、Protocol Info 和订阅状态检查；仅当所选 Profile 要求显式握手时才重新握手。
- 新会话使用新的事务空间；旧 Transaction ID 不得用于恢复旧事务。
- 对未决非幂等操作，Controller 必须将结果视为未知；只有资源明确提供状态查询或 Request Token 去重时，才可使用该机制恢复，不得盲目重发。
- 只有启用可选事件可靠性扩展时，才执行事件序号/历史恢复。
- 清除该连接的重组缓冲区和临时事务状态；不要求实现独立会话流控额度。

## 15.9 资源上限

设备必须遵守其 Protocol Info、Profile 或已声明扩展所公布的最大逻辑消息长度及必要资源上限。只有启用事件缓存、Request Token 去重或其他可选资源机制时，才声明对应的缓存/容量限制。基础 Profile 不要求设备提供事件历史缓存或去重 Token 缓存。超出已公布上限时按适用错误规则拒绝，不得静默接受后丢弃请求。

## 15.10 待验证事项

可选握手字段编码、Control Opcode 注册、事务隔离期、可选 Event ACK 粒度、重连后跨会话操作查询以及不同平台后台重连行为，需通过 C/Android/iOS 参考实现与设备实测后冻结。基础 Profile 不依赖这些可选机制。


## 15.11 Minimum session profile

The minimum integration profile MUST NOT require a general-purpose negotiation state machine beyond what is needed to establish protocol compatibility.

The Controller first reads UDAS Protocol Info and validates the advertised protocol/profile version and basic limits. If this information is sufficient for both endpoints to determine compatibility, the Controller MAY proceed without SESSION_HELLO. If an explicit exchange is required, use only the minimal SESSION_HELLO / SESSION_ACCEPT or SESSION_REJECT exchange. Optional feature negotiation MUST NOT be imposed on devices that do not advertise those features.

A BLE disconnect or bounded inactivity/session timeout is sufficient to terminate the baseline session. SESSION_CLOSE is not required. A new connection starts a new transaction scope; outstanding transactions from the previous session are reported as outcome unknown where appropriate.

Event replay, cross-session operation recovery, mandatory flow control and model snapshot negotiation are not part of the minimum session profile. They are optional only when explicitly supported by both endpoints. This section supersedes any earlier wording in this chapter that implies those advanced mechanisms are mandatory for every device.

See [UDAS Generic Access Architecture Decision](24-generic-access-architecture-decision.md).
