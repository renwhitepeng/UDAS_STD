# 19 BLE 分片与重组格式提案

**状态：Fragmentation Proposal（提案，尚未冻结）**

## 19.1 设计选择

基础 BLE Profile 使用 UDAS 应用层分片，不依赖平台特定的 GATT Long Write 行为。分片格式只负责将一条完整逻辑消息承载到多个 GATT 特征值传输单元；完整 UDAS Header 只存在于重组后的逻辑消息开头。

## 19.2 分片头

建议每个分片使用 7-octet 固定头：

| 偏移 | 字段 | 长度 | 说明 |
|---:|---|---:|---|
| 0 | Flags | U8 | bit 0=START，bit 1=END，bit 2–7 保留且发送端置 0 |
| 1–2 | Transfer ID | U16 | 当前方向、当前 GATT 会话内按序递增的分片传输标识；发送端每方向从 1 开始；每次新的传输尝试递增 1，0 保留，0xFFFF 用尽后必须重连再开始新序列。接收端可将本会话首次观察到的任意非零 Transfer ID 作为序列起点；之后只接受严格递增的 ID，允许跳号以容忍整个先前传输尝试完全丢失，拒绝旧 ID/回退 ID |
| 3–4 | Total Length | U16 | 完整逻辑消息总字节数 |
| 5–6 | Offset | U16 | 本分片数据在逻辑消息中的起始偏移 |

分片数据紧随头部，其长度由当前特征值长度减去 7 得出，不另设 Data Length 字段。所有多字节字段小端序。Transfer ID=0 保留。Total Length 必须大于 0 且不得超过会话协商的最大逻辑消息长度。

## 19.3 标志与边界规则

- START 必须且只能出现在 Offset=0 的分片。
- END 必须且只能出现在 Offset + Fragment Data Length = Total Length 的分片。
- 非 START 分片可先于 START 到达；接收端可暂存，但不得在收到完整且无缺口的数据前交付逻辑消息。
- 任一分片的 Offset + Data Length 不得超过 Total Length；必须使用防溢出计算。
- 不允许零长度分片。
- 保留 Flags 位非零时拒绝该分片。
- 同一 Transfer ID 下，Total Length 必须一致。
- 每个方向最多一个活动重组。发送端 MUST NOT 交错发送不同 Transfer ID 的分片。
- 当前活动传输未完成时收到一个更高的 Transfer ID，接收端丢弃旧的未完成数据并开始新传输；旧 ID 或回退 ID 必须拒绝；跳号允许。该规则允许 BEST_EFFORT Notification 丢片或整个传输尝试丢失后后续消息恢复，不提供历史补取。
- 每次开始传输即消耗当前 Transfer ID；超时或冲突丢弃后，下一次尝试必须使用下一个 ID，不得复用旧 ID。接收端在超时/冲突后保留下一个期望 ID。
- 完全相同的重复分片可忽略；重叠但字节不一致的分片必须终止该传输并清理缓存。
- 所有字节范围必须恰好覆盖 [0, Total Length)，不得有缺口或冲突。
- 完整重组后必须再执行第 12 章逻辑消息头和 TLV 校验。

## 19.4 长度计算

对普通 GATT Write Request/Command 和 Handle Value Notification/Indication，单次特征值 Value 的常见上限为 ATT_MTU - 3。分片数据最大长度为 ATT_MTU - 3 - 7，即 ATT_MTU - 10。若结果小于或等于 0，该 ATT_MTU 无法承载 UDAS 分片。

ATT_MTU=23 时，特征值 Value 上限为 20 octets，分片头占 7 octets，单片数据最多 13 octets。实现必须根据实际协商 MTU 计算，不得硬编码 13 或 20。

## 19.5 资源限制候选值

| 参数 | 初始候选值 | 说明 |
|---|---:|---|
| 最大逻辑消息 | 4096 octets（工程提案） | 当前建议的基础能力目标；设备实际值由 Protocol Info 声明，最终最低门槛待 MCU/Android/iOS 测量后冻结 |
| 最大并发重组 | 1 条/方向 | 基础 Profile 不交错传输；多路并发仅作为未来可选扩展 |
| 最大重组缓存 | 4608 octets | 4096-octet 消息缓冲 + 512-octet 覆盖位图；若设备声明更大逻辑消息上限，缓冲和位图按上限同比扩展 |
| 重组超时 | 5000 ms | 超时释放缓存并报告诊断 |
| Transfer ID | U16 | 每方向每会话从 1 递增；不回绕，耗尽前重连 |

分片超时和缓存预算是 Profile 工程起点，须经实测冻结。基础 Profile 将并发重组限制为每方向 1 条，以避免 MCU 端多缓冲和流控复杂度。4096-octet 最大逻辑消息能力是当前基础 Profile 工程目标提案，尚非已冻结的最低符合性要求，须经 MCU/Android/iOS 实测后确定。Device 必须通过 Protocol Info 声明实际可支持上限；Controller 发送数据不得超过 Device 声明值。

## 19.6 可靠性与重传

Controller→Device 基础路径使用 GATT Write Request，每个分片的 ATT Write Response 只确认该次属性写入，不代表完整逻辑消息已通过 UDAS 校验。Device 必须在完整重组和帧校验后才处理 Request。

Device→Controller 基础路径使用 Notification。Notification 不提供 ATT 层确认，因此不能假设完整消息一定被应用接收。Request Response 超时后，Controller 必须将非幂等 Operation 的执行结果视为未知，不得盲目重发。只有该 Operation 明确声明状态查询或 Request Token 去重时，Controller 才可按相应资源/厂商扩展规则恢复；基础 Profile 不提供通用 Operation 状态查询。REPLAYABLE Event 仅在启用相应可选扩展时使用事件序号补取。不得仅因分片未观察到就重放非幂等 Operation。

本 Profile 暂不定义通用分片级 ACK/重传窗口。若未来产品需要高可靠大块传输，应定义独立可协商的可靠传输扩展，明确 ACK、窗口、重试次数和拥塞控制。

## 19.7 断连与安全

GATT 断连立即终止该会话所有活动 Transfer ID 并释放重组缓存。新连接不得接受旧会话分片。重组必须具备每连接和全设备资源上限，避免恶意 Transfer ID 洪泛导致内存耗尽。

分片本身不提供认证、机密性或完整性；安全性来自 BLE 链路保护及 UDAS 会话/应用授权。对畸形、重复冲突和资源耗尽分片，接收端必须拒绝且不得崩溃。

## 19.8 待验证事项

需在 ATT_MTU=23、较大协商 MTU、不同 Android/iOS GATT 队列行为及 MCU RAM 条件下测试吞吐、延迟、重组内存、重复分片和断连清理。只有测试数据支持后才能冻结最大长度、并发重组数和超时。
