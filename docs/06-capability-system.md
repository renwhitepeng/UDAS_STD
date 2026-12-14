# 06 设备能力系统

**状态：Capability Model Proposal（提案，尚未冻结）**

## 6.1 目的

Capability 是设备实际支持能力的机器可读声明。UDAS 定义 Capability 的描述、发现、版本和互操作机制；具体业务能力及其语义由厂商定义。Controller 必须以设备实际发布的能力清单为执行依据，不得仅凭型号、广播名称或厂商 SDK 推断支持范围。

UDAS 不维护温度、亮度、工作模式等产品业务功能目录。厂商通过 Vendor Extension 定义这些业务能力，详见 [《UDAS 厂商扩展规范》](21-vendor-extension-specification.md)。

## 6.2 能力对象

每项能力至少包含：
- 全局唯一 capability_id；
- capability_version；
- required 标志；
- 可选约束和依赖；
- 所关联的 Property、Operation、Event 资源；
- 引入版本及弃用状态。

UDAS 核心协议能力（例如会话协商、分片或事件补取）使用 UDAS 保留标识空间；产品业务 Capability 使用厂商命名空间。厂商不得定义或覆盖 UDAS 核心协议标识。

## 6.3 发现与协商

Controller 通过通用 REQUEST/RESPONSE 读取 well-known model Property，获得完整且有界的设备模型。小型模型应一次返回；只有实际模型大小超过单消息上限时，才考虑可选分页/分块，并在启用前定义相应边界和一致性规则。Protocol Info 只承载建立兼容性所需的基础信息，不承载完整业务模型。

Controller 对未知可选能力必须忽略；未知必需能力意味着 Controller 无法保证完整互操作，必须阻止依赖该能力的操作，并向应用报告不兼容。

## 6.4 能力约束

设备模型或 Protocol Info 应声明通用交互确实需要且设备能够兑现的限制，例如最大逻辑消息长度和适用的并发/订阅上限。事件缓存深度、去重缓存和可选传输特性仅在设备支持相应扩展时声明。

## 6.5 动态能力与缓存

同一固件版本的静态能力不应无故变化。若能力受配置、附件或运行状态影响，必须声明动态变化规则和变更通知机制。Controller 应缓存能力清单，但必须根据设备身份、模型版本、固件版本及能力修订号决定缓存有效性。

## 6.6 模型关联

设备身份、资源对象和模型演进规则见 [第 13 章设备资源模型](13-device-resource-model.md)。机器可读格式见 schemas/device-model.schema.json。
