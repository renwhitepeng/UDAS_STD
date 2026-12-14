# 13 UDAS 设备资源模型提案

**状态：Resource Model Proposal（提案，尚未冻结）**

本章定义可机器读取的设备资源。Property、Operation、Event 是模型对象；其标识不绑定 GATT Handle，也不等同于 GATT Characteristic。

## 13.1 共同标识

每个资源必须具有稳定的 resource_id，在设备模型命名空间内唯一。推荐反向域名风格的 UTF-8 标识，例如 com.example.sensor.temperature。标识大小写敏感，发布后不得改变语义或复用。高频传输可由注册表分配紧凑数值别名，但别名必须映射到规范标识。

每项机器可读资源必须提供 `resource_id`、非空 `capability_refs`、`kind` 和 `security`；并按资源类型提供对应 Schema 与该类型要求的访问/执行字段。`capability_refs` 中的每个引用必须指向同一设备模型中已声明的 `capability_id`，不得通过 `resource_id` 前缀推断归属。Property 使用 `value_schema`；Operation 使用 `input_schema` / `result_schema`；Event 使用 `payload_schema`。名称、类别、适用条件和生命周期说明不是当前核心 Device Model Schema 的必需线缆字段；厂商可在配套文档中说明，但不得要求通用解析器依赖这些描述字段。值类型、范围、单位和精度遵循 [第 20 章](20-value-semantics.md)。产品业务资源由厂商定义，必须使用其拥有或获授权使用的独立命名空间，不得占用 UDAS 核心协议命名空间。

## 13.2 Property

Property 表示可读取、写入或观察的设备状态。最小定义包括 value_schema、readable、writable、observable 和适用的安全策略；value_schema 按需定义类型、范围、单位和精度。update_mode、cache_ttl_ms、state_versioned、默认值及 write_semantics 等元数据仅在对该资源有意义时声明，不要求每个 Property 重复携带无实际用途的字段。

Property Write 在 UDAS 资源层是同步写入：成功响应使用 COMPLETED，表示目标 Property 值已按其 write_semantics 接受并应用到设备状态/配置；这不保证由该值触发的物理过程已经结束。若产品动作本身需要长时间执行、进度或最终结果，应定义 Operation，并通过 Property/Event 暴露后续状态；不得让 Property Write 复用异步 Operation 生命周期。

## 13.3 Operation

Operation 表示通过通用 REQUEST/RESPONSE 调用的设备动作。最小定义必须包括 input_schema、result_schema、execution（同步或异步）、idempotency 和 timeout_ms，以便通用客户端理解执行方式、重试风险和超时边界。只有实际需要时才声明 progress_schema、preconditions、effects、request_token_required、max_concurrent、rate_limit、cancellable、result_retention_ms 等高级元数据；未声明的高级元数据不得被解释为设备支持相应机制。

同步 Operation 通过对应 RESPONSE 返回最终结果。异步 Operation 仅在设备模型明确声明时使用 ACCEPTED、operation_instance_id，以及进度/完成 Event 或状态资源。不得要求只支持同步操作的设备实现操作实例跟踪。

Request Token 是可选机制，仅当资源明确要求跨重试去重时使用。启用时，设备必须定义 Token 的作用域、去重窗口和重复参数处理；相同 Token 对应不同资源或参数必须拒绝。Transaction ID 始终只负责当前会话内 Request/Response 关联，不替代 Request Token。

## 13.4 Event

Event 表示设备主动发布的事实，不是可写属性。每项 Event 必须在设备模型中声明 `payload_schema`；其业务触发条件由厂商说明定义，不要求增加当前核心 Device Model Schema 尚未定义的触发器字段。BEST_EFFORT 是基础事件交付方式，允许丢失，不得携带 EVENT_EPOCH/EVENT_SEQUENCE，也不要求事件缓存、确认或补取机制；需要恢复当前状态时，Controller 可读取对应 Property。

只有声明 SEQUENCED 或 REPLAYABLE 等可靠性扩展时，才需要定义 sequence_scope、序号及 epoch/reset 规则；当前以 Event Resource ID 与 sequence_scope 确定序列作用域，不要求额外的全局 EVENT_STREAM_ID。REPLAYABLE 还必须声明有限保留策略、补取方式和缓存过期行为。timestamp_quality 在事件确实携带时间戳时声明。基础设备不得因支持普通 Event 而被要求实现事件历史存储。

事件序号、回绕、重启后的 epoch 和确认策略属于可选可靠性扩展；其具体线缆语义必须在相应扩展规范与测试中定义后方可声明支持。

## 13.5 Capability

Capability 描述设备声明的一组能力。UDAS 核心协议能力与厂商业务 Capability 必须在标识空间和语义上区分。当前 Device Model Schema 中，每个 Capability 条目必需包含 `capability_id` 和 `version`，并可按需包含 `required` 与 `constraints`；省略 `required` 时默认为 `false`（可选能力），只有显式 `true` 才作为未知必需能力的兼容性门槛。Capability 对应的具体资源由资源对象的 `capability_refs` 显式关联，不再重复维护第二份资源清单。设备级传输上限由 Protocol Info/Profile 表达，不要求在每个 Capability 中重复声明。未纳入当前 Schema 的扩展声明或厂商说明不得被通用解析器视为必需字段。产品业务 Capability 由厂商定义，不存在必须由 UDAS 穷举的标准业务功能目录。

未声明的可选能力视为不支持。Controller 必须忽略未知可选能力；若依赖某项未知必需能力，则不得执行相关操作。

## 13.6 状态一致性

Property 当前值与 Event 历史不是同一概念。基础 Event 允许丢失；Controller 可通过 Property Read 获取当前状态。只有资源声明状态版本、SEQUENCED 或 REPLAYABLE 等可选机制时，才适用相应的版本比较、缺口检测、重同步或历史补取规则。不得要求所有设备为普通 Event 实现序号持久化或事件缓存。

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

The well-known bootstrap Property is `org.udas.core.device_model`. Every device claiming the UDAS Base Profile MUST expose this profile-reserved read-only Property, returning the complete device model as UTF8_JSON through the generic Property Read path. It is infrastructure for generic discovery, not a business capability, and is not repeated inside the returned model. The JSON document MUST conform to schemas/device-model.schema.json. The current size proposal is at most 4000 octets for the compact UTF-8 JSON document within a 4096-octet logical message; these bounds remain provisional pending MCU/Android/iOS validation. Baseline discovery returns one complete bounded document; pagination is not required and may be defined only as a separate size-driven extension.

See [UDAS Generic Access Architecture Decision](24-generic-access-architecture-decision.md).
