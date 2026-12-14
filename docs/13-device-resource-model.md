# 13 UDAS 设备资源模型提案

**状态：Resource Model Proposal（提案，尚未冻结）**

本章定义可机器读取的设备资源。Property、Operation、Event 是模型对象；其标识不绑定 GATT Handle，也不等同于 GATT Characteristic。

## 13.1 共同标识

每个资源必须具有稳定的 resource_id，在设备模型命名空间内唯一。推荐反向域名风格的 UTF-8 标识，例如 com.example.sensor.temperature。标识大小写敏感，发布后不得改变语义或复用。高频传输可由注册表分配紧凑数值别名，但别名必须映射到规范标识。

每项资源必须定义名称、类别、模型版本、适用条件、依赖 Capability、访问安全级别、对应类别的 Schema 和生命周期状态。机器可读设备模型必须通过非空的 `capability_refs` 数组显式声明资源所属的一个或多个 Capability；每个引用必须指向同一设备模型中已声明的 `capability_id`。不得通过 `resource_id` 前缀推断归属。Property 使用 value_schema；Operation 使用 input_schema/result_schema（可选 progress_schema）；Event 使用 payload_schema。值类型、范围、单位和精度遵循 [第 20 章](20-value-semantics.md)。产品业务资源由厂商定义，必须使用其拥有或获授权使用的独立命名空间，不得占用 UDAS 核心协议命名空间。

## 13.2 Property

Property 表示可观察或可配置的设备状态。定义至少包括 value_schema、单位和量纲、readable/writable/observable 能力、正交安全要求、范围/枚举/精度、默认值、update_mode、cache_ttl_ms、state_versioned，以及 write_semantics（state/configuration/setpoint）。

Property Write 的响应必须区分拒绝、已接受和已应用。若写入异步生效，最终状态必须通过 Property 更新或 Operation/Event 表达，不能把请求接收等同于状态已改变。

## 13.3 Operation

Operation 表示有明确生命周期的设备动作。定义必须包括 input_schema、result_schema、可选 progress_schema、execution、preconditions、effects、security、idempotency、request_token_required、max_concurrent、rate_limit、timeout_ms、cancellable、result_retention_ms 及部分副作用语义。同步/异步、并发、频率限制和副作用必须机器可读声明。

异步操作先返回 ACCEPTED，并分配稳定 operation_instance_id；进度和最终结果通过 Event 发布，或由状态查询取得。客户端超时后不得仅凭 Transaction ID 重发非幂等操作。

推荐请求去重 token 为 128-bit 随机值。设备在声明的去重窗口内，将相同 token、资源和参数视为同一逻辑调用；同 token 不同参数必须拒绝。去重窗口及持久化范围由设备能力声明。Token 用于幂等去重，Transaction ID 仅用于当前会话响应关联，两者不可混用。

## 13.4 Event

Event 表示设备主动发生的事实，不是可写属性。每项 Event 必须定义 payload_schema、触发条件、sequence_scope、reliability、replay_supported、retention_count/retention_ms 和 timestamp_quality。

建议可靠性等级：
- BEST_EFFORT：允许丢失；可通过状态读取恢复当前状态。
- SEQUENCED：带单调序号，可检测缺口，不保证历史补取。
- REPLAYABLE：保留有限事件日志，支持按序号补取，必须声明保留深度和过期行为。

Event Sequence 候选为 U32，按设备实例的事件流递增并允许回绕；比较使用模数序列规则，未确认窗口不得达到 2^31。设备重启导致序号复位时，必须递增 event_epoch 或生成新的事件流标识。此方案须经重启、回绕和断连测试验证。

## 13.5 Capability

Capability 描述设备实际实现的资源集合、可选特性、约束和依赖。UDAS 核心协议能力与厂商业务 Capability 必须在标识空间和语义上区分。能力清单至少包含模型版本、Capability 标识及版本、约束、资源引用、扩展声明和设备限制（最大消息长度、并发事务数、订阅数等）。资源到 Capability 的关联由资源的 `capability_refs` 显式表达；同一资源可以被多个 Capability 引用，但这些引用共享同一资源 Schema、安全策略和运行语义。产品业务 Capability 由厂商定义，不存在必须由 UDAS 穷举的标准业务功能目录。

未声明的可选能力视为不支持。Controller 必须忽略未知可选能力；若依赖某项未知必需能力，则不得执行相关操作。

## 13.6 状态一致性

Property 当前值与 Event 历史不是同一概念。Event 可用于增量更新，Property Read 用于重新同步。设备必须声明状态版本作用域和递增规则。检测到事件序号缺口后，Controller 应按资源策略重新读取相关 Property 或请求补取。

## 13.7 模型演进

新增可选资源和字段属于兼容扩展；改变既有资源含义、单位、范围或副作用属于不兼容变更。已发布标识不得复用。弃用资源必须说明兼容期和替代资源。厂商扩展不得覆盖 UDAS 核心协议标识或其他厂商的命名空间。机器可读 Schema 与文档必须同版本发布。

## 13.8 待验证事项

验证标识字符串在 BLE 能力清单中的开销、数值别名注册机制、事件序号持久化成本、去重缓存 RAM/Flash 需求及不同设备类别的模型复用率。


## 13.9 Standard optional Power resource convention

UDAS defines a cross-category logical Power convention without requiring every device to implement it:

- Capability ID: `org.udas.core.power`
- Resource ID: `org.udas.core.power.state`
- Kind: PROPERTY
- Logical value: Boolean
- Wire representation: U8; 0 means false/off and 1 means true/on.
- The device model declares whether the property is readable, writable and observable.

A device that has no logical power control MUST NOT be forced to implement this resource. The convention does not mean physical power disconnection and does not define product-specific behavior during shutdown. All interaction uses the ordinary Property Read/Write mechanism; no POWER_ON/POWER_OFF opcode is defined.

The well-known model-discovery resource candidate is `org.udas.core.device_model`, a read-only Property returning the complete device model. It is a bootstrap convention proposal pending final payload encoding, bounds and golden-vector validation. Small models SHOULD be returned as one bounded document; pagination is optional and only justified by actual size limits.

See [UDAS Generic Access Architecture Decision](24-generic-access-architecture-decision.md).
