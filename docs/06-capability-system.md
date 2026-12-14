# 06 设备能力系统

**状态：Capability Model Proposal（提案，尚未冻结）**

## 6.1 目的

Capability 是设备实际支持能力的机器可读声明。UDAS 定义 Capability 的描述、发现、版本和互操作机制；具体业务能力及其语义由厂商定义。Controller 必须以设备实际发布的能力清单为执行依据，不得仅凭型号、广播名称或厂商 SDK 推断支持范围。

UDAS 不维护温度、亮度、工作模式等产品业务功能目录。厂商通过 Vendor Extension 定义这些业务能力，详见 [《UDAS 厂商扩展规范》](21-vendor-extension-specification.md)。

## 6.2 能力对象

当前机器可读 Device Model 中，每项 Capability 必须包含 `capability_id` 和 `version`；可选包含 `required` 与 `constraints`。若省略 `required`，按 `false`（可选能力）处理；只有明确为 `true` 时，未知该能力的 Controller 才必须阻止依赖它的操作。资源通过各 Resource 的 `capability_refs` 显式关联，不在 Capability 中重复维护资源清单。`model_version` 属于整个 Device Model，不存在单独的 `capability_version` 字段。人类可读描述、依赖说明、引入版本和弃用迁移说明由厂商配套文档提供，不是当前模型的必需线缆字段。

UDAS 核心只注册具有稳定跨品类资源语义的核心 Capability convention（当前包括可选逻辑 Power）。协议版本、会话握手、BLE 分片等传输/协议机制由 Protocol Info、Profile 或单独定义的协议扩展管理，不作为设备业务 Capability。产品业务 Capability 使用厂商命名空间；厂商不得定义或覆盖 UDAS 核心标识。

## 6.3 发现与兼容性

Controller 先读取 Protocol Info 并完成协议/Profile 兼容性校验。所有符合 UDAS BLE Base Profile 的设备必须暴露只读 well-known model Property `org.udas.core.device_model`；Controller 再通过通用 REQUEST/RESPONSE 读取该 Property，获得一份完整且有界的设备模型。基础路径不进行独立 Capability 协商，也不要求分页；模型超出单消息上限时返回 MESSAGE_TOO_LARGE，不得静默截断。只有实际设备测量证明单消息上限不足时，才可另行定义可选分页扩展。Protocol Info 只承载建立兼容性所需的基础信息，不承载完整业务模型。

Controller 对未知可选能力必须忽略；未知必需能力意味着 Controller 无法保证完整互操作，必须阻止依赖该能力的操作，并向应用报告不兼容。

## 6.4 能力约束

当前基础 Profile 通过 Protocol Info 声明最大逻辑消息长度；Device Model 可在具体 Operation 上声明 `max_concurrent`、`rate_limit` 等资源级约束。当前 Schema 不定义通用设备级并发事务数或订阅数，不得要求设备提供未标准化的限制字段。事件缓存、去重缓存和可选传输特性仅在设备支持相应扩展时声明。

## 6.5 动态能力与缓存

同一固件版本的静态能力不应无故变化。若能力受配置、附件或运行状态影响，厂商应在配套说明中描述其可用条件及产品级观察方式。基础 Profile 不定义通用模型变更通知机制；需要动态更新时，必须由单独的 Profile 或厂商扩展定义通知/刷新行为。Controller 可按设备身份和 `model_version` 缓存模型，并在重新连接或产品策略要求时重新读取。

## 6.6 模型关联

设备身份、资源对象和模型演进规则见 [第 13 章设备资源模型](13-device-resource-model.md)。机器可读格式见 schemas/device-model.schema.json。
