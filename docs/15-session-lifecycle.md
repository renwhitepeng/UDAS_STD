# 15 UDAS 会话生命周期提案

**状态：Session Lifecycle Proposal（提案，尚未冻结）**

## 15.1 目标

会话层将底层 GATT 连接转化为具有明确版本、能力、事务窗口和恢复语义的 UDAS 通信上下文。GATT Connected 不等于 UDAS Session Ready。

## 15.2 状态机

| 状态 | 含义 | 允许的动作 |
|---|---|---|
| DISCONNECTED | 无 GATT 连接 | 建立连接 |
| GATT_CONNECTED | GATT 已连接，服务尚未就绪 | 服务发现 |
| PROFILE_READY | 必需特征已发现且 Data 已订阅 | 会话协商 |
| NEGOTIATING | 正在版本/能力协商 | 仅允许握手 CONTROL |
| SESSION_READY | 会话参数确定 | Request、Event、Control |
| CLOSING | 正在关闭或清理会话 | 结束已有事务、释放资源 |

断连必须立即使当前会话失效，并清除未完成分片重组状态。未决事务不得默认为失败或未执行；调用方应收到本地 SESSION_LOST/RESULT_UNKNOWN 结果。

## 15.3 握手流程

1. Controller 完成 GATT 服务发现、Protocol Info 读取和 Data CCCD 订阅。
2. Controller 根据 Protocol Info 验证协议主版本、Profile 版本及必要的传输限制。
3. 只有 Protocol Info 不足以确定兼容性且所选 Profile 要求显式握手时，Controller 才发送最小 SESSION_HELLO；Device 返回 SESSION_ACCEPT 或 SESSION_REJECT。
4. 不启用显式握手时，兼容性验证成功即可进入可用状态；不得为交换非必要特性位图而强制增加握手。
5. 设备模型通过通用模型 Property 的 REQUEST/RESPONSE 读取；不使用独立的必需 Capability CONTROL 事务。

SESSION_HELLO 与 SESSION_ACCEPT 必须使用 CONTROL 消息，Transaction ID 为 0。Control Opcode 和字段 ID 的候选值见 [第 17 章注册表](17-field-and-control-registry.md)。

## 15.4 协商参数

至少协商：
- 协议主版本和次版本；
- BLE Profile 版本；
- 最大逻辑消息长度（双方接收上限的较小值）；
- 最大并发 Request 数（双方限制的较小值）；
- 支持的可选特性：应用层分片、事件补取、Write Without Response、EATT 等；
- 设备模型版本及能力清单修订号。

未协商的可选特性必须视为关闭。协商值不得超出任一端的资源上限。对必需特性无交集时，握手必须失败并报告 UNSUPPORTED_FEATURE。

## 15.5 事务生命周期

Controller 为每个 Request 分配当前会话内唯一的非零 U32 Transaction ID。接收端完成帧/TLV 校验后可返回 RECEIVED；通过权限、Schema 和前置条件检查后返回 ACCEPTED；操作终结后返回 COMPLETED 或 FAILED。实现可合并 RECEIVED 与 ACCEPTED 的发送时机，但不得混淆其语义。

每个事务必须有本地超时。超时不取消设备操作，除非资源定义明确支持取消且已成功完成取消握手。Transaction ID 在终结响应或本地超时后的保留隔离期内不得复用。建议隔离期至少覆盖最大消息往返时间和设备重复响应缓存窗口。

## 15.6 重复请求与幂等

Transaction ID 仅在当前会话关联 Response。跨会话重试必须使用 Operation 定义的 request_token。设备必须声明去重窗口、去重缓存容量和重启后的持久性。相同 token、相同资源、相同参数应返回原操作实例/结果；相同 token 但参数不同必须拒绝。

## 15.7 事件序列与恢复

事件流由 event_stream_id 或 event_epoch 标识，Event Sequence 在该流内单调递增。Controller 发现序号缺口时：BEST_EFFORT 事件重新读取相关 Property；SEQUENCED 事件记录缺口并重新同步状态；REPLAYABLE 事件按最后连续确认序号请求补取。

事件确认表示 Controller 应用已接收并处理到指定序号，不等同于 ATT Notification/Indication 的链路层语义。设备必须声明事件缓存深度和确认保留规则。缓存已过期时必须返回明确的 EVENT_GAP/RESYNC_REQUIRED 语义，不得伪造完整历史。

## 15.8 断连与重连

- 每次新 GATT 连接均执行服务/订阅状态检查；若会话状态不确定，重新执行握手。
- 新会话使用新的事务空间；旧 Transaction ID 不得用于恢复旧事务。
- Controller 对未决非幂等操作先查询 operation_instance_id 或 request_token 对应结果，不得盲目重发。
- Event 恢复使用 event_stream_id、event_epoch 和最后连续处理序号。
- 重组缓冲区、会话流控额度和临时事务表在断连后释放。

## 15.9 资源上限

设备必须声明最大并发事务、最大逻辑消息长度、最大重组缓存、最大并发重组数、事件缓存深度和去重 token 缓存容量。超限时返回 BUSY 或 RESOURCE_EXHAUSTED，不得静默丢弃仍被确认接收的请求。

## 15.10 待验证事项

握手字段编码、Control Opcode 注册、事务隔离期、事件确认粒度、重连后跨会话操作查询以及不同平台后台重连行为，需通过 C/Android/iOS 参考实现与设备实测后冻结。


## 15.11 Minimum session profile

The minimum integration profile MUST NOT require a general-purpose negotiation state machine beyond what is needed to establish protocol compatibility.

The Controller first reads UDAS Protocol Info and validates the advertised protocol/profile version and basic limits. If this information is sufficient for both endpoints to determine compatibility, the Controller MAY proceed without SESSION_HELLO. If an explicit exchange is required, use only the minimal SESSION_HELLO / SESSION_ACCEPT or SESSION_REJECT exchange. Optional feature negotiation MUST NOT be imposed on devices that do not advertise those features.

A BLE disconnect or bounded inactivity/session timeout is sufficient to terminate the baseline session. SESSION_CLOSE is not required. A new connection starts a new transaction scope; outstanding transactions from the previous session are reported as outcome unknown where appropriate.

Event replay, cross-session operation recovery, mandatory flow control and model snapshot negotiation are not part of the minimum session profile. They are optional only when explicitly supported by both endpoints. This section supersedes any earlier wording in this chapter that implies those advanced mechanisms are mandatory for every device.

See [UDAS Generic Access Architecture Decision](24-generic-access-architecture-decision.md).
