# 03 通信协议与 BLE 承载映射

**状态：Transport Profile Proposal（承载提案，帧格式尚未冻结）**

## 3.1 设计原则

UDAS 消息协议运行在 GATT Characteristic Value 之上，但不复制 ATT/GATT 已经提供的功能。

- GATT 负责属性发现、读写和上行数据传递。
- ATT 负责属性协议 PDU、请求响应和通知/指示传输。
- UDAS 负责设备语义、事务关联、命令执行结果、应用级流控和跨平台一致行为。
- 不得把 ATT MTU、连接间隔或厂商 SDK 的内部行为写成跨平台固定常量。

## 3.2 BLE GATT 承载映射（提案）

UDAS Device 暴露 UDAS Primary Service：

| 特征 | 属性 | 方向 | 用途 |
|---|---|---|---|
| Control Point | Write（必选）；Write Without Response（可选） | Controller → Device | 发送完整 UDAS 消息或消息分片 |
| Data | Notify（必选）；Indicate（可选） | Device → Controller | 传送响应、事件和协议控制消息 |
| Protocol Info | Read（必选） | Device → Controller | 读取协议/Profile 版本和基础信息 |

CCCD 用于配置 Data 特征的通知/指示。Service UUID 和 Characteristic UUID 均应使用由项目 UUID 注册表管理的 128-bit UUID；在注册表和测试向量完成前，不分配最终值。

### 3.2.1 写入语义

- GATT Write Response 仅代表属性写入操作得到 ATT 层成功响应。
- 它不代表命令已通过 UDAS 校验，更不代表设备动作已完成。
- UDAS 命令结果必须由 Data 特征返回的 UDAS Response 表达。
- Write Without Response 可能没有 ATT 层流控或响应；只有在 UDAS 应用层流控机制定义并验证后，才可作为可选高吞吐路径。

### 3.2.2 上行语义

- Notification 不触发 ATT 确认，适合低延迟数据推送，但不能单独提供应用级可靠交付保证。
- Indication 需要 ATT Confirmation，且同一 ATT bearer 上的 indication 具有顺序约束；它仍不等同于控制端应用已持久化或处理该事件。
- UDAS 若要求可靠事件，应定义应用层事件编号、确认与补取机制。

## 3.3 MTU 与消息长度

- ATT 默认 MTU 为 23 octets；协商后实际 MTU 可能不同。
- 对普通 Handle Value Notification/Indication 及 Write Request/Command，单个 Attribute Value 可承载的数据上限受协商 ATT_MTU 和 PDU 操作码/句柄开销约束，常见上限为 ATT_MTU - 3 octets。
- UDAS 不得假定应用数据固定为 20 bytes，也不得假定 MTU 协商一定成功。
- UDAS 必须定义自身最大逻辑消息长度、分片格式、分片超时、重组缓存上限和资源耗尽保护。
- 接收端必须验证长度和边界，禁止依据未验证长度分配不受限内存。

## 3.4 分片与重组（待定）

需要比较并验证两种方案：

1. **GATT/ATT 长属性过程**：适合特定读写场景，但对 Notify/Indicate 的大消息传输并非通用替代方案。
2. **UDAS 应用层分片**：每个分片包含消息关联信息、分片序号/偏移和必要的完整性上下文；接收端按有界缓存重组。

当前倾向采用 UDAS 应用层分片作为跨平台基线，具体字段、窗口、乱序处理、重传与最大消息长度必须通过 MCU 和主流手机平台原型验证后确定。

## 3.5 请求、响应和事件（概念模型）

消息语义至少应区分：

- **Request**：Controller 发起的操作或读取请求。
- **Response**：Device 对 Request 的协议结果，包含事务关联信息和结果状态。
- **Event**：Device 主动发布的状态变化、告警或异步结果。
- **Flow Control**：双方用于协调发送速率、缓存和接收能力的协议控制消息（若采用应用层流控）。

一个 Request 的处理至少区分：
- 未被承载层接收；
- 已被 UDAS 接收但尚未接受执行；
- 已接受执行；
- 已完成或失败。

不得将上述状态压缩为单一“成功/失败”。

## 3.6 超时、重试与幂等性

- 超时表示在约定期限内未观察到期望结果，不等于设备一定未执行。
- 对非幂等操作，发送方不得仅因超时就盲目重发。
- 如需安全重试，应由 UDAS 定义请求去重标识、缓存期限和重复请求响应行为。
- 断连后，未完成事务的结果应标记为未知或按明确恢复流程查询，不得伪造失败或成功。
- 每条操作应声明幂等性、超时策略和重试策略。

## 3.7 ATT/EATT 与平台差异

- 基础 Profile 不应强制依赖 EATT；EATT 可作为经能力协商后的优化。
- 即使支持 EATT，也必须明确多 bearer 下事务关联、并发限制和跨 bearer 顺序语义。
- SDK 应抽象 Android/iOS/桌面平台的 GATT API 差异，但不能假设各系统提供相同的连接参数、MTU 或写入队列能力。

## 3.8 待冻结的协议字段

以下字段在完成传输原型前不分配具体宽度或位布局：

- Protocol Version、Message Type、Flags；
- Transaction ID、Command/Operation ID；
- Payload Length；
- Fragment ID、Fragment Index/Offset、Fragment Count；
- Event Sequence；
- Status/Error Code；
- Flow-control Window/Credit（若需要）。

## 3.9 参考规范

- [Bluetooth LE Primer](https://www.bluetooth.com/bluetooth-le-primer/)
- [Bluetooth Core Specification — ATT, Core 5.4](https://www.bluetooth.com/wp-content/uploads/Files/Specification/HTML/Core-54/out/en/host/attribute-protocol--att-.html)
- [Bluetooth Core Specification — GATT, Core 7.0](https://www.bluetooth.com/wp-content/uploads/Files/Specification/HTML/Core_v7.0/out/en/host/genericattribute-profile-gatt--specification.html)
- [Bluetooth Core Specification — GATT, Core 6.3](https://www.bluetooth.com/wp-content/uploads/Files/Specification/HTML/Core_v6.3/out/en/host/generic-attribute-profile--gatt-.html)

具体规范版本应与产品声明的 Bluetooth Core 版本保持一致。
