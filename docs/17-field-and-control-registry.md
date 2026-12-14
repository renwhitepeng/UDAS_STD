# 17 标准字段与控制操作注册表提案

**状态：Registry Proposal（提案，尚未冻结）**

本章为消息负载字段和协议控制操作提供唯一编号来源。第 12 章 TLV Type 的 bit 15 为 Critical，低 15 bit 为 Field ID；Field ID=0 保留。以下编号仅在本提案中预分配，冻结前需完成注册表评审。

## 17.1 标准 Field ID

| Field ID | 名称 | 允许消息 | Value 编码 | 重复 |
|---:|---|---|---|---|
| 0x0001 | CONTROL_OPCODE | CONTROL | U16 | 否 |
| 0x0002 | RESOURCE_KIND | REQUEST | U8 enum | 否 |
| 0x0003 | RESOURCE_ID | REQUEST/RESPONSE/EVENT | UTF-8 | 否 |
| 0x0004 | ARGUMENTS | REQUEST | 复合字段序列 | 否 |
| 0x0005 | RESULT | RESPONSE | 复合字段序列 | 否 |
| 0x0006 | RESULT_STATUS | RESPONSE | U8 enum | 否 |
| 0x0007 | ERROR_DOMAIN | RESPONSE | U8 enum | 否 |
| 0x0008 | ERROR_CODE | RESPONSE | U16 | 否 |
| 0x0009 | REQUEST_TOKEN | REQUEST | 16 octets | 否 |
| 0x000A | OPERATION_INSTANCE_ID | RESPONSE/EVENT | 16 octets | 否 |
| 0x000B | EVENT_ID | EVENT | UTF-8 | 否 |
| 0x000C | EVENT_EPOCH | EVENT | U32 | 否 |
| 0x000D | EVENT_SEQUENCE | EVENT | U32 | 否 |
| 0x000E | TIMESTAMP_UTC_MS | RESPONSE/EVENT | U64 | 否 |
| 0x000F | STATE_VERSION | REQUEST/RESPONSE/EVENT | U32 | 否 |
| 0x0010 | PROTOCOL_MINOR | CONTROL | U8 | 否 |
| 0x0011 | PROFILE_VERSION | CONTROL | U16 major/minor packed | 否 |
| 0x0012 | MAX_LOGICAL_MESSAGE | CONTROL | U16 | 否 |
| 0x0013 | MAX_INFLIGHT_REQUESTS | CONTROL | U8 | 否 |
| 0x0014 | FEATURE_BITMAP | CONTROL | U32 | 否 |
| 0x0015 | MODEL_VERSION | CONTROL | UTF-8 | 否 |
| 0x0016 | CAPABILITY_REVISION | CONTROL | U32 | 否 |
| 0x0017 | EVENT_ACK_SEQUENCE | CONTROL | U32 | 否 |
| 0x0018 | DETAIL | RESPONSE | UTF-8 | 否 |

标准字段默认 Critical=1。未来定义为可选提示或可忽略扩展的字段可使用 Critical=0，但不得改变既有 Field ID 的语义。字段 Value 长度由 TLV Length 给出；多字节数值使用小端序。

## 17.2 RESOURCE_KIND

| 值 | 名称 |
|---:|---|
| 0x01 | PROPERTY |
| 0x02 | OPERATION |
| 0x03 | EVENT |

## 17.3 RESULT_STATUS

| 值 | 名称 | 说明 |
|---:|---|---|
| 0x01 | RECEIVED | 完成基础帧/TLV 校验 |
| 0x02 | ACCEPTED | 权限、Schema、前置条件通过并接受执行 |
| 0x03 | COMPLETED | 操作完成 |
| 0x04 | FAILED | 操作失败 |
| 0x05 | UNKNOWN | 结果无法确认 |

RECEIVED 和 ACCEPTED 可以在实现中合并发送，但不能合并语义。UNKNOWN 不代表设备未执行。

## 17.4 CONTROL_OPCODE

| 值 | 名称 | 方向 | 说明 |
|---:|---|---|---|
| 0x0001 | SESSION_HELLO | Controller → Device | 提供版本、Profile、接收上限和特性支持 |
| 0x0002 | SESSION_ACCEPT | Device → Controller | 选择协商参数 |
| 0x0003 | SESSION_REJECT | Device → Controller | 拒绝协商并返回错误 |
| 0x0004 | CAPABILITY_READ | Controller → Device | 请求能力清单或分页 |
| 0x0005 | CAPABILITY_DATA | Device → Controller | 返回能力清单数据块 |
| 0x0006 | EVENT_ACK | Controller → Device | 确认已连续处理的事件序号 |
| 0x0007 | EVENT_REPLAY | Controller → Device | 请求从指定序号补取事件 |
| 0x0008 | OPERATION_STATUS | Controller → Device | 查询操作实例或请求 Token 的状态 |
| 0x0009 | FLOW_CONTROL | 双向 | 更新发送窗口/背压状态 |
| 0x000A | SESSION_CLOSE | 双向 | 有序关闭会话 |

## 17.5 参数复合编码

ARGUMENTS 和 RESULT 的内部编码应继续使用嵌套 TLV，不得直接传递平台结构体内存。嵌套 TLV 使用相同的 Type/Length/Value 规则；实现必须限制最大嵌套深度，建议基础 Profile 深度不超过 2。数组必须显式携带元素数量或使用重复字段（仅在 Schema 明确允许时）。

## 17.6 厂商扩展范围

Field ID 是 UDAS 线上 TLV 字段类型编号，不是厂商业务 Capability ID 或 Resource ID。Field ID 0x0001–0x3FFF 由 UDAS 标准注册表分配；0x4000–0x7FFE 为未来协议级厂商/组织 TLV 字段扩展预留，具体分配和 Vendor ID 绑定规则尚待冻结；0x7FFF 保留。Critical 位不参与编号空间分配。

厂商定义温度设置、亮度、工作模式等业务功能时，通常只需使用 UDAS 已定义的 RESOURCE_ID、ARGUMENTS、RESULT 等标准字段承载厂商命名空间下的资源和数据，不需要为每个业务功能申请或分配新的 Field ID。业务资源标识遵循 [《UDAS 厂商扩展规范》](21-vendor-extension-specification.md)。

## 17.7 冻结要求

每个字段必须有定义、适用消息、编码、长度约束、重复规则、必需/可选语义、首次版本和测试向量。编号发布后不得重新分配或改变语义。
