# 12 UDAS 消息帧与编码提案

**状态：Message Framing Proposal（提案，尚未冻结）**

本章定义 UDAS 逻辑消息的边界、类型、事务关联和负载编码。逻辑消息与 BLE GATT 单次特征值传输分离；BLE 分片属于承载层，不改变逻辑消息语义。

## 12.1 设计目标与决策

候选基线：固定基础头 + TLV 负载；多字节整数统一小端序；消息类型区分 Request、Response、Event、Control；Request/Response 使用 Transaction ID 关联；资源标识及业务参数放入消息负载 Schema，而不塞入通用头。

这些选择以 MCU 易实现、跨语言可解析、可扩展和低额外开销为优先。本文所有字段宽度及数值均为候选设计，完成参考实现与互操作测试前不构成正式兼容性要求。

## 12.2 基础消息头

建议基础消息头长度为 12 octets：

| 偏移 | 字段 | 长度 | 说明 |
|---:|---|---:|---|
| 0 | Protocol Major | 1 | UDAS 协议主版本 |
| 1 | Message Type | 1 | 消息类型 |
| 2 | Flags | 1 | 消息标志；未定义位发送端置 0 |
| 3 | Header Length | 1 | 头长度；基础值 12 |
| 4–5 | Payload Length | 2 | 负载长度，不含头 |
| 6–9 | Transaction ID | 4 | 请求/响应关联标识 |
| 10–11 | Reserved | 2 | 发送端置 0，接收端不得赋予私有语义 |

所有多字节整数使用小端序。基础版本发送端和接收端 MUST 使用 Header Length = 12；在定义并协商正式头扩展机制前，任何其他值 MUST 被拒绝。Flags 当前所有位均保留，发送端 MUST 置零，接收端 MUST 拒绝非零值。Reserved MUST 置零，接收端 MUST 拒绝非零值。接收端必须先验证头长度、负载长度及实际接收长度，再访问负载。未来扩展不得改变既有字段偏移和含义。

候选 Message Type：

| 值 | 类型 | 典型方向 | Transaction ID |
|---:|---|---|---|
| 0x01 | REQUEST | Controller → Device | 非 0 |
| 0x02 | RESPONSE | Device → Controller | 回显请求 ID |
| 0x03 | EVENT | Device → Controller | 0 |
| 0x04 | CONTROL | 双向 | 基础握手控制使用 0；其他控制操作的关联规则按第 17 章定义，未定义前不得自行假设 |

基础 Protocol Major 必须与已验证的 Protocol Info 主版本一致；UDAS 1.x 基础解码器遇到非 1 的 Protocol Major MUST 以 VERSION 错误拒绝，不得尝试按 1.x 结构解释。未知 Message Type 同样不得被误解释为已知类型。

## 12.3 Transaction ID

- Controller 在一个会话内为每个新 Request 分配非 0 的 32-bit Transaction ID。
- 同一会话中，活动事务不得复用 ID；回绕时必须跳过仍活动的 ID。
- Response 必须原样回显对应 Request 的 Transaction ID。
- 基础 BEST_EFFORT Event 不使用 Event Sequence；仅声明 SEQUENCED/REPLAYABLE 可选扩展时使用其定义的序号，且不得借用 Transaction ID。
- Transaction ID 仅用于事务关联，不是设备操作 ID，也不能单独作为跨会话幂等去重键。
- 会话结束后，未决事务的最终结果可能未知；恢复行为由会话与操作生命周期规范定义。

## 12.4 TLV 负载编码

建议负载由连续 TLV 项组成：

| 字段 | 长度 | 说明 |
|---|---:|---|
| Type | 2 octets | 字段标识，小端序 |
| Length | 2 octets | Value 字节长度，小端序 |
| Value | Length octets | 由消息 Schema 定义 |

规则：

1. TLV 连续排列，不允许隐式填充；字段顺序默认无语义。
2. 接收端必须验证 TLV 头和值均未越过 Payload 边界。
3. Schema 标记为必需的字段缺失时，消息无效。
4. 未知可选字段可跳过；未知必需语义不得静默忽略。
5. 除非 Schema 明确允许重复，同一字段不得重复。当前标准注册字段均不允许重复；解码器 MUST 在交付上层前拒绝标准字段重复。扩展字段的重复规则由对应扩展 Schema 决定。
6. 字符串、数组、嵌套结构、时间和数值的具体编码由数据类型章节统一定义。
7. 标准字段与厂商扩展字段必须通过注册表隔离，不能由厂商私自重定义标准 Type。


## 12.4.1 TLV Type 的关键位语义（补充提案）

为使未知字段的处理规则可由线上字节直接判断，TLV Type 的 bit 15 定义为 Critical 标志，bit 0–14 为 Field ID。Critical=0 表示未知字段可跳过；Critical=1 表示接收端不认识该字段时必须拒绝整条逻辑消息，并返回 UNKNOWN_REQUIRED_FIELD。Field ID=0 保留，不得分配。标准与厂商字段的 ID 分配范围由注册表管理。发送端不得仅在带外 JSON 中声明 critical，而必须在 Type 的最高位编码该语义。

TLV Type 与 Length 均为 U16 little-endian。解码器先提取 Critical=(Type & 0x8000)!=0，再提取 Field ID=(Type & 0x7FFF)。
标准 Field ID、Resource Kind、Result Status 和 Control Opcode 的候选分配见 [第 17 章注册表](17-field-and-control-registry.md)。在注册表冻结前，这些编号仍为提案。

### 12.4.2 基础解码器强制检查

基础 Profile 解码器 MUST 在向上层交付消息前检查：基础头长度和保留位；Message Type 与 Transaction ID 的基础约束；所有 TLV 的边界；标准 Field ID 是否允许出现在当前 Message Type；标准字段是否重复；未知 Critical 字段是否存在；CONTROL 消息是否恰好包含一个长度为 2 octets 的 CONTROL_OPCODE。未知 non-critical 字段可跳过，但仍须验证长度边界。消息特定必需字段、字段值范围和跨字段约束由消息 Schema 验证层检查。

当前 C 参考解码器实现上述基础结构检查；厂商扩展字段的注册表感知验证由上层扩展验证器完成。

## 12.5 消息类型语义

### REQUEST

基础 REQUEST 必须且只能包含一个 RESOURCE_KIND 和一个 RESOURCE_ID。ARGUMENTS 是否存在由资源类型和操作决定：PROPERTY Read 不携带 ARGUMENTS；PROPERTY Write 携带按该 Property 的 value_schema 编码的 ARGUMENTS；OPERATION Invoke 必须携带按 input_schema 编码的 ARGUMENTS（无参数时使用空对象 Schema）。REQUEST_TOKEN 仅在资源明确声明 request_token_required 时携带；STATE_VERSION 等条件字段仅在资源 Schema 声明时使用。

### RESPONSE

每条 RESPONSE 必须且只能包含一个 RESULT_STATUS。Property Read/Write 成功响应必须为 COMPLETED；Read 必须携带按 value_schema 编码的 RESULT，Write 的 RESULT 可选（如携带则为写入后 Property 值）。同步 Operation 成功响应必须为 COMPLETED 并携带按 result_schema 编码的 RESULT。异步 Operation 的 ACCEPTED 响应结束本次 Request 事务，可不携带 RESULT，并可按资源声明携带 OPERATION_INSTANCE_ID；后续执行结果通过关联该实例 ID 的 Event/Property 表达，不再对原 Transaction ID 发送第二个终结 RESPONSE。FAILED 或 UNKNOWN 必须同时包含 ERROR_DOMAIN 和 ERROR_CODE，不得把本地平台错误伪装为线上错误。基础错误响应不要求 retryable 或 retry_after_ms 线缆字段。

| 状态 | 含义 |
|---|---|
| RECEIVED | UDAS 已接收并完成基础帧校验 |
| ACCEPTED | 语义、权限和前置条件检查通过，设备接受执行 |
| COMPLETED | 操作已完成 |
| FAILED | 操作未能按定义完成 |
| UNKNOWN | 断连或恢复边界导致无法确认最终结果 |

状态语义与转移规则见第 15 章：RECEIVED 仅为可选的非终结接收确认；同步请求随后以一个 COMPLETED、FAILED 或 UNKNOWN RESPONSE 终结。异步 Operation 以 ACCEPTED 终结本次 Request 事务，后续 Operation 生命周期通过 OPERATION_INSTANCE_ID 关联的 Event/Property 表达。Property 不使用 ACCEPTED。不能把 ACCEPTED 当作 COMPLETED。

### EVENT

基础 EVENT 必须包含 RESOURCE_ID 和 EVENT_PAYLOAD；EVENT_PAYLOAD 按对应 Event 的 payload_schema 编码。EVENT_ID 仅在资源定义了独立事件子类型时使用。EVENT_EPOCH、EVENT_SEQUENCE 和 TIMESTAMP_UTC_MS 均为条件字段；基础 BEST_EFFORT Event 不得携带 EVENT_EPOCH/EVENT_SEQUENCE，也不要求确认或补取；只有明确声明 SEQUENCED/REPLAYABLE 扩展时才允许使用对应序号字段。

### CONTROL

仅用于不能通过 Protocol Info 或通用资源交互表达的协议/会话控制。基础路径不要求独立的能力发现、流控、事件确认、事件补取、操作状态查询或会话关闭 CONTROL 操作。每条实际使用的 CONTROL 必须携带且仅携带一个 CONTROL_OPCODE 字段；该字段的 Field ID 为 0x0001，其 Value 为 U16 little-endian 操作码。CONTROL_OPCODE 与 Field ID 是不同编号空间。产品业务动作不得伪装成 CONTROL。最小握手候选 SESSION_HELLO、SESSION_ACCEPT、SESSION_REJECT 使用 Transaction ID=0；其他可选 CONTROL 扩展必须自行定义事务关联规则，未定义的候选操作不得实现为跨厂商标准行为。

## 12.6 资源值与嵌套 Schema 编码

ARGUMENTS、RESULT 和 EVENT_PAYLOAD 的 Value 均为嵌套 TLV 序列，其成员编码遵循第 20 章的 Schema-to-Wire Mapping。嵌套成员 Field ID 由对应资源 Schema 定义并限定在该 Schema 对象内，不属于顶层全局 Field ID 注册表；标量根值使用该 Schema 上下文保留的本地 Field ID=1。对象成员使用 `x-udas-member-id`，数组按单一字段的数组编码规则传输。未知非关键成员可跳过，未知关键成员必须拒绝；重复成员默认拒绝。

顶层 Field ID 只负责识别通用消息结构，嵌套成员 ID 只负责解释当前资源 Schema 的值。解析器必须先根据 Transaction ID/RESOURCE_ID 找到资源 Schema，再解释嵌套 TLV，不得脱离 Schema 将嵌套 Field ID 当作全局协议字段。

## 12.7 BLE 分片边界

逻辑消息头只出现一次。BLE ATT 特征值无法承载完整逻辑消息时，使用第 19 章定义的 7-octet 分片头进行拆分与重组，分片层不得重新解释一套逻辑消息头。

分片头字段为 Flags(U8)、Transfer ID(U16 LE)、Total Length(U16 LE)、Offset(U16 LE)，其后为分片数据。接收端按偏移重组，支持乱序与完全重复片，拒绝冲突重叠、越界和非法 START/END 标志。基础 Profile 每方向最多一个活动重组；较新的 Transfer ID 可放弃未完成旧传输。Transfer ID 不回绕，断连清理所有活动状态。

基础 Profile 当前提出至少 4096-octet 逻辑消息能力、单方向单活动重组和 5000 ms 初始超时；这些资源参数仍是 Proposal，须经 MCU/Android/iOS 实测冻结。完整线缆定义和 ATT_MTU 计算见第 19 章。

## 12.8 完整性与安全

- BLE 链路已有差错检测与重传；UDAS 不应无理由重复增加 CRC。
- 若分片或未来非 BLE 承载需要端到端完整性校验，必须定义算法、保护范围和版本协商。
- CRC 不能替代认证、加密或授权。
- 机密性、对端认证和操作授权由安全章节定义。

## 12.9 长度与资源安全

- Payload Length 的计算必须防止整数溢出和越界。
- 接收端应先检查长度和资源预算，再分配缓存。
- 超出上限必须明确拒绝，不得静默截断。
- 畸形帧不得导致越界访问、死循环、崩溃或无界内存分配。

## 12.10 待验证问题

1. 12-octet 基础头对低功耗 MCU 和高频消息的开销是否合适。
2. 16-bit TLV Type/Length 是否满足长期注册治理需求。
3. 32-bit Transaction ID 是否满足最大并发及会话寿命。
4. Header Length 扩展策略能否被 C、Kotlin/Java、Swift 一致实现。
5. 4 KiB 逻辑消息评估目标是否适合目标设备类别。
6. 高频 Property/Event 是否需要更紧凑的专用二进制 Schema。
7. 基础 Profile 不要求分片级 ACK/重传；只有真实大块传输场景证明有必要时，才定义独立可选可靠传输扩展。

## 12.11 冻结条件

冻结前至少完成 C 语言 MCU 编解码器、Python 通用参考 SDK、Kotlin/Java 与 Swift 独立解析器、跨语言 golden vectors，以及空负载、最大长度、未知 TLV、截断 TLV、重复字段、未知消息类型、非法头长度、分片乱序/重复/丢失/超时/断连和资源上限测试，并记录 RAM/Flash/CPU 开销。

在上述验证完成前，本章保持 Proposal 状态。