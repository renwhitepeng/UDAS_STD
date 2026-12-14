# 03 通信协议与 BLE 承载映射

**状态：Transport Profile Proposal（承载提案；逻辑帧见第 12 章）**

## 3.1 分层职责

- GATT 负责属性发现、读写和通知/指示。
- ATT 负责属性协议 PDU 与 ATT 层请求响应。
- UDAS 协议层负责逻辑消息、事务关联、设备语义、操作结果和跨平台一致行为；应用级流控仅属于有明确需求的可选扩展。
- BLE 承载分片不得改变 UDAS 逻辑消息的语义。
- 不得把 ATT MTU、连接间隔或厂商 SDK 的内部行为写成跨平台固定常量。

## 3.2 BLE GATT 承载映射（提案）

UDAS Device 暴露 UDAS Primary Service：

| 特征 | 属性 | 方向 | 用途 |
|---|---|---|---|
| Control Point | Write（必选）；Write Without Response（可选） | Controller → Device | 发送 UDAS 消息或消息分片 |
| Data | Notify（必选）；Indicate（可选） | Device → Controller | 传送响应、事件和协议控制消息 |
| Protocol Info | Read（必选） | Device → Controller | 读取协议/Profile 版本和基础信息 |

CCCD 用于配置 Data 特征的通知/指示。Service UUID 和 Characteristic UUID 使用项目 UUID 注册表管理的 128-bit UUID；在注册表批准前不分配最终值。

### 3.2.1 写入语义

- GATT Write Response 仅代表属性写入操作得到 ATT 层成功响应。
- 它不代表消息已通过 UDAS 校验、授权或设备动作已完成。
- UDAS 请求处理结果必须由 Data 特征返回的 UDAS Response 表达，并通过 Transaction ID 关联。
- Write Without Response 不属于基础必需路径；只有定义并验证应用层流控和过载保护后才可启用。

### 3.2.2 上行语义

- Notification 不触发 ATT 确认，不能单独提供应用级可靠交付保证。
- Indication 需要 ATT Confirmation，但该确认不代表控制端应用已持久化或处理事件。
- 只有声明可靠事件扩展的资源才需要事件序号、确认、去重或补取机制；基础 BEST_EFFORT Event 不要求这些机制。

## 3.3 MTU 与消息长度

- ATT 默认 MTU 为 23 octets；协商后实际 MTU 可能不同。
- 对普通 Handle Value Notification/Indication 及 Write Request/Command，单个 Attribute Value 的常见数据上限为 ATT_MTU - 3 octets。
- UDAS 不得假定应用数据固定为 20 bytes，也不得假定 MTU 协商一定成功。
- 逻辑消息长度与单次 GATT 特征值传输长度必须分离。
- 接收端必须验证长度和边界，禁止依据未验证长度进行无界内存分配。

## 3.4 分片与重组

第 12 章定义逻辑消息头、Message Type、Transaction ID 和 TLV 负载。BLE 分片只负责承载完整逻辑消息的字节流片段，不得把每个分片解释为独立逻辑消息。

分片头布局与重组规则见 [第 19 章](19-ble-fragmentation.md)。具体参数须经 MCU、Android、iOS 原型验证后冻结。

基础 Profile 优先采用 GATT 特征值上的 UDAS 应用层分片，以减少平台特定长写 API 依赖。L2CAP Connection-oriented Channel 可作为未来高吞吐可选承载独立评估，不纳入基础 Profile 强制要求。

## 3.5 请求、响应和事件

逻辑消息至少区分 Request、Response、Event 和 Control。字段布局及语义以第 12 章为准。

请求处理必须区分：
- 承载层写入已完成；
- 可选的 UDAS RECEIVED（基础帧/TLV 已校验）；
- Property Read/Write 或同步 Operation 的终结状态 COMPLETED/FAILED/UNKNOWN；
- 异步 Operation 的 ACCEPTED（终结本次 Request 事务，后续结果由关联的 Event/Property 表达）；
- 因断连/恢复边界而结果未知。

Property Write 在协议层同步完成，不使用 ACCEPTED；需要长时间执行的产品动作应建模为 Operation。不得把 ATT Write Response、UDAS RECEIVED、ACCEPTED 和 COMPLETED 混为同一“成功”。

## 3.6 超时、重试与幂等性

- 超时表示在约定期限内未观察到期望结果，不等于设备一定未执行。
- 对非幂等操作，发送方不得仅因超时就盲目重发。
- 仅当资源声明跨重试去重能力时，才定义请求去重标识、缓存期限和重复请求响应行为；未声明时不得假定设备具备去重。
- Transaction ID 用于会话内请求/响应关联，不得单独作为跨会话幂等去重依据。
- 断连后，未完成事务的结果应标记为未知或按明确恢复流程查询。
- 每项 Operation 必须声明幂等性和 timeout_ms；重试由幂等性、错误语义和可选去重声明共同决定，不要求额外的独立重试策略字段。

## 3.7 ATT/EATT 与平台差异

- 基础 Profile 不强制依赖 EATT；EATT 可作为经能力协商后的优化。
- 若支持 EATT，必须明确多 bearer 下事务关联、并发限制和跨 bearer 顺序语义。
- SDK 应抽象 Android/iOS/桌面平台 GATT API 差异，但不能假设各系统提供相同连接参数、MTU 或写入队列能力。

## 3.8 参考规范

- [Bluetooth LE Primer](https://www.bluetooth.com/bluetooth-le-primer/)
- [Bluetooth Core Specification — ATT, Core 5.4](https://www.bluetooth.com/wp-content/uploads/Files/Specification/HTML/Core-54/out/en/host/attribute-protocol--att-.html)
- [Bluetooth Core Specification — GATT, Core 7.0](https://www.bluetooth.com/wp-content/uploads/Files/Specification/HTML/Core_v7.0/out/en/host/genericattribute-profile-gatt--specification.html)

具体规范版本应与产品声明的 Bluetooth Core 版本保持一致。
