# 17 UDAS 协议标识符与控制操作注册表

**文档标识：** UDAS-IDR  
**版本：** 0.2.0-draft.2  
**状态：** Registry Proposal — Public Review, Not Frozen

本注册表是 UDAS 核心协议标识符的集中分配来源。所有编号在正式冻结前均为提案；实现不得将提案编号宣称为已发布的最终兼容性承诺。

## 17.1 设计原则与术语

Protocol Info 是 GATT Read 特征上的独立固定记录，不属于 UDAS 逻辑消息 TLV；Protocol Info 字段不分配本注册表的 Field ID。第 17 章中允许出现在 CONTROL 的版本/上限字段仅适用于未来显式握手扩展。

UDAS 不维护产品业务功能命令目录。温度、亮度、工作模式、自清洁、睡眠曲线等均为厂商业务资源，由厂商通过 UDAS-VES 定义。

标准文本区分以下概念：

- **Message Type**：消息外层类别，区分 REQUEST、RESPONSE、EVENT、CONTROL。
- **CONTROL_OPCODE**：CONTROL 消息中的 U16 操作标识，仅用于不能由 Protocol Info 或通用资源交互表达的协议/会话控制；高级机制为可选扩展。
- **Field ID**：TLV Type 中的字段标识，描述消息负载中的字段。
- **Resource Kind**：资源类别 PROPERTY、OPERATION、EVENT。
- **Resource ID**：设备模型中资源的稳定标识，由资源定义方管理。
- **Capability ID**：设备能力契约的标识，由能力定义方管理。
- **Transaction ID**：当前会话内 Request/Response 的关联标识。
- **REQUEST_TOKEN**：跨事务/重试场景用于请求去重的独立令牌，不等同于 Transaction ID。
- **OPERATION_INSTANCE_ID**：一次已接受操作实例的稳定标识。

上述编号空间相互独立，不得互相替代或复用。

## 17.2 消息类型注册表

Message Type 是消息头中的 U8，不是 CONTROL_OPCODE，也不是 Field ID。

| 值 | 名称 | 方向 | Transaction ID 规则 |
|---:|---|---|---|
| 0x01 | REQUEST | Controller → Device | 非零；由 Controller 分配 |
| 0x02 | RESPONSE | Device → Controller | 必须回显对应 Request 的非零 ID |
| 0x03 | EVENT | Device → Controller | 必须为 0；基础 BEST_EFFORT 不要求事件序号 |
| 0x04 | CONTROL | 双向 | 基础会话控制使用 0；其他控制操作须按本注册表定义 |

未知 Message Type 不得按已知类型解释。接收端按协议错误规则拒绝，不得静默将其解释为另一消息类型。

## 17.3 标准 TLV Field ID 注册表

TLV Type 为 U16 little-endian：bit 15 为 Critical，bits 0–14 为 Field ID。Field ID=0 和 0x7FFF 保留；所有 TLV 层级（包括 Schema-local Nested TLV）统一使用 1..0x7FFE。下表中的 Field ID 不包含 Critical 位。

| Field ID | 名称 | 允许消息 | Value 编码 | 重复 |
|---:|---|---|---|---|
| 0x0001 | CONTROL_OPCODE | CONTROL | U16 LE | 否 |
| 0x0002 | RESOURCE_KIND | REQUEST | U8 enum | 否 |
| 0x0003 | RESOURCE_ID | REQUEST/RESPONSE/EVENT | UTF-8 | 否 |
| 0x0004 | ARGUMENTS | REQUEST | Nested TLV | 否 |
| 0x0005 | RESULT | RESPONSE | Nested TLV | 否 |
| 0x0006 | RESULT_STATUS | RESPONSE | U8 enum | 否 |
| 0x0007 | ERROR_DOMAIN | RESPONSE | U8 enum | 否 |
| 0x0008 | ERROR_CODE | RESPONSE | U16 LE | 否 |
| 0x0009 | REQUEST_TOKEN | REQUEST | 16 octets | 否 |
| 0x000A | OPERATION_INSTANCE_ID | RESPONSE/EVENT | 16 octets | 否 |
| 0x000B | EVENT_ID | EVENT | UTF-8 | 否 |
| 0x000C | EVENT_EPOCH | EVENT | U32 LE | 否 |
| 0x000D | EVENT_SEQUENCE | EVENT | U32 LE | 否 |
| 0x000E | TIMESTAMP_UTC_MS | RESPONSE/EVENT | U64 LE | 否 |
| 0x000F | STATE_VERSION | REQUEST/RESPONSE/EVENT | U32 LE | 否 |
| 0x0010 | PROTOCOL_MINOR | CONTROL | U8 | 否 |
| 0x0011 | PROFILE_VERSION | CONTROL | U16 packed | 否 |
| 0x0012 | MAX_LOGICAL_MESSAGE | CONTROL | U16 LE | 否 |
| 0x0013 | MAX_INFLIGHT_REQUESTS | CONTROL | U8 | 否 |
| 0x0014 | FEATURE_BITMAP | CONTROL | U32 LE | 否 |
| 0x0015 | MODEL_VERSION | CONTROL | UTF-8 | 否 |
| 0x0016 | CAPABILITY_REVISION | CONTROL | U32 LE | 否 |
| 0x0017 | EVENT_ACK_SEQUENCE | CONTROL | U32 LE | 否 |
| 0x0018 | DETAIL | RESPONSE | UTF-8 | 否 |
| 0x0019 | EVENT_PAYLOAD | EVENT | NESTED_TLV | 否 |


`STATE_VERSION` 仅用于声明 `state_versioned=true` 的 Property 状态版本；REQUEST 中表示 expected-version 前置条件，RESPONSE/EVENT 中表示当前状态版本。具体比较和冲突语义见第 20 章。

`EVENT_EPOCH` 与 `EVENT_SEQUENCE` 仅用于声明 SEQUENCED/REPLAYABLE 的 Event。BEST_EFFORT Event MUST NOT 携带这两个字段；序列作用域由 Event Resource ID 与模型中的 `sequence_scope` 确定，不定义额外的全局 EVENT_STREAM_ID。

### 17.3.1 Field 编码规则

1. 标准字段默认 Critical=1；仅当字段定义明确允许接收端忽略时，发送端才可使用 Critical=0。
2. 未知 Critical 字段必须拒绝整条逻辑消息，并按错误注册表报告 UNKNOWN_REQUIRED_FIELD。
3. 未知 non-critical 字段可跳过；接收端仍必须验证 TLV 长度和边界。
4. 同一字段默认不得重复，除非该字段未来的规范定义明确允许重复。
5. 字段是否必需由对应 Message/Control Opcode 的消息结构定义；“注册表中存在”不代表每条消息都必须携带。
6. 数值多字节字段使用 little-endian。字符串使用 UTF-8，长度按编码后的 octets 计算。
7. Nested TLV 必须受最大嵌套深度、最大字段数和总消息长度约束，不得直接传输平台结构体内存布局。
8. ARGUMENTS/RESULT/EVENT_PAYLOAD 内的 Schema-local member ID 由资源 Schema 定义，属于局部命名空间，不进入本表顶层注册；但使用相同的 1..0x7FFE 编码范围，0x7FFF 在所有层级均保留。具体规则见第 20 章。

## 17.4 Resource Kind 注册表

| 值 | 名称 | 说明 |
|---:|---|---|
| 0x01 | PROPERTY | 可读取/写入/观察的资源值 |
| 0x02 | OPERATION | 由 Controller 请求执行、具有生命周期的动作 |
| 0x03 | EVENT | Device 主动发布的事件资源 |

Resource Kind 只表示资源类别，不表示具体业务功能。

## 17.5 Result Status 注册表

| 值 | 名称 | 语义 |
|---:|---|---|
| 0x01 | RECEIVED | 完成基础帧及 TLV 结构校验 |
| 0x02 | ACCEPTED | 通过适用的 Schema、安全、前置条件和资源检查，已接受处理 |
| 0x03 | COMPLETED | 操作已按定义成功完成 |
| 0x04 | FAILED | 操作以失败终结 |
| 0x05 | UNKNOWN | 当前无法确定最终结果 |

RECEIVED 与 ACCEPTED 语义不同，实现可以合并发送时机，但不得将两者解释为同一状态。UNKNOWN 不表示“未执行”，客户端不得据此盲目重试非幂等操作。属性读取/写入的响应状态应按资源语义解释，不得把 Operation 生命周期机械套用到所有 Property。

## 17.6 CONTROL_OPCODE 注册表

CONTROL_OPCODE 是 Field ID 0x0001 的 U16 little-endian Value。它仅出现在 CONTROL 消息中。下表是当前提案分配：

| Opcode | 名称 | 方向 | 用途 |
|---:|---|---|---|
| 0x0001 | SESSION_HELLO | Controller → Device | 发起会话协商，提交版本范围、Profile、接收上限和特性支持 |
| 0x0002 | SESSION_ACCEPT | Device → Controller | 接受协商并返回所选版本及会话参数 |
| 0x0003 | SESSION_REJECT | Device → Controller | 拒绝协商并返回标准错误信息 |
| 0x0004 | CAPABILITY_READ | Controller → Device | 请求能力/设备模型清单或指定分页 |
| 0x0005 | CAPABILITY_DATA | Device → Controller | 返回能力/设备模型数据块 |
| 0x0006 | EVENT_ACK | Controller → Device | 确认事件流中已连续处理的序号 |
| 0x0007 | EVENT_REPLAY | Controller → Device | 请求从指定事件流位置补取历史事件 |
| 0x0008 | OPERATION_STATUS | Controller → Device | 查询 Operation Instance 或 Request Token 对应的结果 |
| 0x0009 | FLOW_CONTROL | 双向 | 通知发送窗口、接收额度或背压状态 |
| 0x000A | SESSION_CLOSE | 双向 | 有序关闭 UDAS 会话 |

### 17.6.1 CONTROL 消息公共规则

1. 每条 CONTROL 消息必须且只能包含一个 CONTROL_OPCODE 字段。
2. CONTROL_OPCODE 的编码为 U16 little-endian；未注册值不得被解释为已知操作。
3. 除本节明确规定外，CONTROL 消息不得携带业务 Resource ID 或业务参数。
4. CONTROL 消息的字段必需性、参数布局、错误响应和幂等规则必须由对应 Opcode 的定义补充；未定义的字段不得由实现自行赋予跨厂商语义。
5. 只有 Profile 要求显式握手时，SESSION_HELLO、SESSION_ACCEPT、SESSION_REJECT 才使用 Transaction ID=0；它们不得成为所有设备的强制握手流程。
6. EVENT_ACK、EVENT_REPLAY、OPERATION_STATUS、FLOW_CONTROL 和 SESSION_CLOSE 均不是基础 Profile 必需操作。任何实现若声明支持其中一项，必须遵循该扩展单独定义并验证的字段、状态、关联和错误规则；本注册表当前提案不足以作为完整线缆定义。
7. CAPABILITY_READ/CAPABILITY_DATA 不构成基础模型发现机制。基础模型发现使用通用 REQUEST/RESPONSE 读取 well-known model Property；其当前提案标识为 `org.udas.core.device_model`，编码为 UTF8_JSON；具体内容和边界见第 13 章及 `schemas/core-resource-conventions.json`。该提案仍须经 MCU、Android、iOS 互操作验证后冻结。
8. CONTROL 操作不得用于绕过 Property/Operation/Event 资源模型执行厂商业务动作。

### 17.6.2 操作细则状态

| Opcode | 最小 Profile 处置 | 状态/限制 |
|---|---|---|
| SESSION_HELLO | 仅当 Protocol Info 不足且 Profile 要求时使用 | 可选握手候选；线缆 Schema 待定义 |
| SESSION_ACCEPT | 对应 SESSION_HELLO 的接受结果 | 可选握手候选；线缆 Schema 待定义 |
| SESSION_REJECT | 对应 SESSION_HELLO 的拒绝结果 | 可选握手候选；错误负载待定义 |
| CAPABILITY_READ | 不用于基础模型发现；改用通用模型 Property Read | 保留编号提案，不得作为基础实现要求 |
| CAPABILITY_DATA | 不用于基础模型发现；模型通过通用 RESPONSE 返回 | 保留编号提案，不得作为基础实现要求 |
| EVENT_ACK | 仅可选可靠事件扩展使用 | BEST_EFFORT 不实现；完整扩展定义待补 |
| EVENT_REPLAY | 仅可选可重放事件扩展使用 | 仅 REPLAYABLE 资源适用；完整扩展定义待补 |
| OPERATION_STATUS | 不用于同步 Operation | 仅异步状态资源明确需要时才考虑 |
| FLOW_CONTROL | 不用于基础 Profile | 需有实际背压证据及独立扩展定义 |
| SESSION_CLOSE | 不用于基础 Profile | 断连/超时为基础终止方式；优雅关闭仅可选 |

## 17.7 通用资源交互映射

业务资源交互使用 REQUEST/RESPONSE/EVENT 消息，不为每项业务资源分配 CONTROL_OPCODE。

| 交互 | 消息 | 核心字段 | 说明 |
|---|---|---|---|
| Property Read | REQUEST → RESPONSE | RESOURCE_KIND=PROPERTY、RESOURCE_ID、可选条件；RESULT/RESULT_STATUS | 读取资源当前值 |
| Property Write | REQUEST → RESPONSE | RESOURCE_KIND=PROPERTY、RESOURCE_ID、ARGUMENTS；RESULT_STATUS | 写入资源值；响应语义由 write_semantics 决定 |
| Operation Invoke | REQUEST → RESPONSE | RESOURCE_KIND=OPERATION、RESOURCE_ID、ARGUMENTS、适用时 REQUEST_TOKEN | 调用厂商定义的操作 |
| Operation Progress/Completion | EVENT | OPERATION_INSTANCE_ID、事件标识和载荷 | 发布异步操作进度或结果 |
| Resource Event | EVENT | RESOURCE_ID、EVENT_PAYLOAD；可选 EVENT_ID/时间/序号 | 发布基础 BEST_EFFORT 事件；序号字段仅用于声明了对应可选可靠性扩展的事件 |

具体 Property/Operation/Event 的参数、Schema、范围、单位、安全和业务行为均由资源定义方声明，并遵循 UDAS-VES。上述表格是交互模式，不是对业务功能的标准化。

## 17.8 编号空间与分配治理

| 编号空间 | 宽度 | 当前分配规则 | 归属/治理 |
|---|---:|---|---|
| Message Type | U8 | 0x01–0x04 为当前提案值 | UDAS |
| CONTROL_OPCODE | U16 | 0x0001–0x3FFF 标准分配；其余暂保留 | UDAS 注册表 |
| TLV Field ID | 15 bit | 0x0000 保留；0x0001–0x3FFF 标准；0x4000–0x7FFE 厂商/组织扩展候选范围；0x7FFF 保留 | UDAS 注册表及扩展治理 |
| Resource Kind | U8 | 0x01–0x03 当前提案值 | UDAS |
| Resource ID | UTF-8 标识 | 厂商/规范命名空间，设备模型内唯一 | 资源定义方 |
| Capability ID | UTF-8 标识 | 厂商/规范命名空间 | 能力定义方 |
| Transaction ID | U32 | 每会话分配，0 保留给无事务消息 | Controller |
| Request Token | 128-bit | 按资源幂等策略生成与保留 | 请求发起方/设备去重实现 |
| Operation Instance ID | 128-bit | 操作被接受时由 Device 分配 | Device |

**注意：** CONTROL_OPCODE 与 Field ID 是不同空间。CONTROL_OPCODE 取值 0x0001 不意味着其 TLV Type 是 0x0001；CONTROL_OPCODE 字段在线上使用 Field ID=0x0001，其 Value 才是 Opcode。

### 17.8.1 保留与分配原则

- 未登记的编号不得被实现私自占用为标准语义。
- 已发布编号不得重新分配、改变语义或缩窄既有兼容行为。
- 厂商业务资源不得占用 CONTROL_OPCODE 或标准 Field ID 空间。
- 厂商 TLV 扩展范围的具体分配方式、Vendor ID 绑定和 Critical 位使用规则仍待治理决策；在冻结前不得假定任意厂商都可无冲突地分配。
- 废弃编号保留墓碑记录，不得回收复用。
- 新增编号必须同时更新本文、机器可读注册表、测试向量和变更记录。

## 17.9 与旧命令区间方案的关系

本标准不采用按设备业务功能划分的 CMD 数值区间。任何历史上出现的 0x01–0x1F、0x51–0x5F、0x60–0x6F 等“命令分类区间”，均不得解释为本注册表中的 CONTROL_OPCODE 分配。当前有效的控制操作以本章 17.6 节及机器可读注册表为准。

## 17.10 冻结准入条件

注册表冻结前必须完成：

1. 每个 Message Type、Field ID、Resource Kind、Result Status、CONTROL_OPCODE 的规范定义与合法组合矩阵。
2. 所有 CONTROL Opcode 的完整字段布局、必需/可选字段、Transaction ID 规则、状态限制、错误映射和超时/重试规则。
3. Field ID 与 Opcode 的机器可读 Schema，及文档与 JSON 的自动一致性检查。
4. 未知 Critical/non-critical 字段、未知 Opcode、重复字段、非法方向、非法状态和越界长度测试向量。
5. C 参考实现与至少两种独立客户端实现的互操作验证。
6. 对实际纳入标准的可选扩展分别进行端到端测试（例如可靠 Event ACK/replay、模型分页或流控）；未纳入 Base Profile 的扩展不构成基础实现的冻结门槛。
7. 厂商扩展编号分配与冲突治理规则。

在以上条件完成前，本注册表保持 Public Review Proposal，不构成冻结的 UDAS 1.0 标识符分配。

## 17.11 Minimal-profile disposition — 2026-12-14

The normative architecture direction for this registry is [UDAS Generic Access Architecture Decision](24-generic-access-architecture-decision.md).

The ten opcode values listed above remain historical, unfrozen proposals; their presence in this registry does not make them mandatory. The minimum profile disposition is:

- `SESSION_HELLO`, `SESSION_ACCEPT`, `SESSION_REJECT`: retained only as a minimal optional bootstrap handshake where Protocol Info cannot establish compatibility by itself.
- `CAPABILITY_READ`, `CAPABILITY_DATA`: not used by the minimum profile. Device-model discovery uses a well-known read-only model Property through ordinary REQUEST/RESPONSE.
- `EVENT_ACK`, `EVENT_REPLAY`: optional reliability extension only; BEST_EFFORT event delivery does not require them.
- `OPERATION_STATUS`: not used for synchronous operations; asynchronous status is exposed through the Operation's declared resource/event model.
- `FLOW_CONTROL`: not required in the minimum profile; first use bounded message sizes, bounded queues and transport limits.
- `SESSION_CLOSE`: not required; BLE disconnect and bounded session timeout terminate the baseline session.

No opcode is renumbered or recycled by this decision. Until a future registry revision formally changes their lifecycle status, these values remain marked proposal for compatibility with current registry validation. Implementations MUST NOT infer that every proposal opcode must be implemented.

### 17.11.1 Optional fields and mechanisms

REQUEST_TOKEN is present only when the resource's declared idempotency contract requires cross-retry deduplication. OPERATION_INSTANCE_ID is used only for asynchronous operations whose lifecycle extends beyond the initial response. EVENT_EPOCH and EVENT_SEQUENCE are not required for BEST_EFFORT events; ACK/replay semantics are confined to an optional reliability profile. Model pagination and snapshot tokens are optional and only used when a bounded complete model cannot be transferred as one document.

The standard optional Power convention is `org.udas.core.power.state`, a Boolean PROPERTY with U8 wire encoding (0=false, 1=true). It is not a dedicated CONTROL operation and is not mandatory for devices that do not support logical power control.

## 17.12 变更记录

- 0.2.0-draft.2：新增 EVENT_PAYLOAD 顶层字段，明确 Protocol Info 是独立 GATT 记录而非 TLV 字段，并按最小 Profile 重新分类控制操作。
- 0.2.0-draft.1：统一 Message Type、CONTROL_OPCODE、Field ID、Resource Kind、Resource ID、Capability ID、Transaction ID、Request Token 和 Operation Instance ID 的边界；补充通用资源交互映射、控制操作待冻结项及编号治理。
- 0.1.0：初始字段与控制操作编号提案。
