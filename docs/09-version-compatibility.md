# 09 版本与兼容性

**状态：Compatibility Proposal**

## 9.1 版本维度

UDAS 至少区分以下版本，不得混用：

| 版本 | 说明 |
|---|---|
| UDAS Protocol Version | 会话层消息语义与编码版本 |
| UDAS BLE Profile Version | GATT 服务结构及 BLE 承载行为版本 |
| Device Model Schema Version | Identity、Capability、Property、Operation、Event 模型版本 |
| Firmware Version | 厂商固件发布版本，不代表协议兼容性 |

## 9.2 兼容原则

- 协议主版本不兼容时，双方不得建立正常 UDAS 会话。
- 次版本新增能力必须具有可忽略或可协商的兼容策略。
- 未知可选字段、未知可选能力和未知扩展标识的处理规则必须明确。
- 标准对象的既有语义不得在兼容版本中悄然改变。
- 厂商扩展不得占用标准注册命名空间。
- 固件版本不能替代 Protocol Version 或 Profile Version。

## 9.3 BLE Profile 兼容

Controller 应验证 UDAS Service 中必需特征是否存在、属性是否满足要求，并读取 Protocol Info。

- 缺少必需特征：Profile 不兼容。
- 主版本不兼容：拒绝建立 UDAS Session。
- 次版本高于 Controller：仅在消息/字段规则允许安全忽略未知扩展时继续。
- 可选特征缺失：不得直接判定基础 Profile 不兼容。
- GATT Attribute Handle 不属于跨版本稳定标识，不得持久化为设备模型 ID。

UDAS GATT 服务结构应尽量保持稳定。新增设备功能优先通过 Capability Model 表达，避免每次功能迭代都改变 GATT 数据库。

## 9.4 能力协商

Protocol/Profile 兼容性校验只回答双方是否能使用同一套基础协议语义；Device Model discovery 则回答当前设备实际声明了哪些 Capability 和 Resource。基础 Profile 不要求独立的 Capability 协商事务。

Controller 不得仅因设备报告较高协议版本，就推断其支持所有可选功能。每项可选能力必须在读取到的 Device Model 中明确声明，并按其版本和约束决定是否可用。

## 9.5 变更分类

| 变更类型 | 兼容性要求 |
|---|---|
| 新增可选能力 | 不影响旧 Controller 解析未知能力 |
| 新增可选字段 | 旧实现可按规则忽略 |
| 改变既有字段含义 | 不兼容变更 |
| 删除必需字段/特征 | 不兼容变更 |
| 修改必需操作行为 | 不兼容变更 |
| 新增厂商私有扩展 | 必须使用独立厂商命名空间 |

## 9.6 待冻结事项

基础兼容性通过 Protocol Info 的 protocol_major/profile_major 判定；两者必须与 Controller 支持的主版本一致。相同主版本内的 protocol_minor/profile_minor 差异按向后兼容规则处理，未知可选字段/能力可忽略，未知 Critical 语义必须拒绝。`max_logical_message` 是设备在当前连接/Profile 下声明的实际逻辑消息上限，必须大于 0；它是传输能力参数，不是协议主版本兼容性条件。Controller 必须遵守设备声明的上限，不得假定所有设备都支持相同长度。当前 Base Profile 工程目标为 4096 octets，以容纳较完整的模型 bootstrap 响应；该数值尚未冻结，也不是当前所有设备的强制最低门槛。若设备模型超过设备声明的单消息上限，Device 必须返回 MESSAGE_TOO_LARGE，不得截断或静默分页。显式握手仅在 Protocol Info 无法建立兼容性且 Profile 明确要求时使用，见 [第 15 章](15-session-lifecycle.md)。能力声明见 [第 06 章](06-capability-system.md) 和 [第 13 章](13-device-resource-model.md)。
