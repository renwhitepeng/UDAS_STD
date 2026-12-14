# 16 UDAS 一致性与互操作测试提案

**状态：Conformance Test Plan（测试计划提案，非认证计划）**

## 16.1 测试目标

验证独立实现是否遵循相同的线上编码、会话状态机、设备资源语义、安全边界和错误处理。单元测试通过不等于跨厂商互操作通过；仿真测试不能替代真实 BLE 控制器/操作系统组合测试。

## 16.2 参考实现矩阵

| 实现 | 语言/平台 | 责任 |
|---|---|---|
| Device Codec | C99 / MCU | 消息解析、资源校验、事务与事件发布 |
| Controller A | Kotlin / Android | GATT 发现、订阅、会话和消息解析 |
| Controller B | Swift / iOS | GATT 发现、订阅、会话和消息解析 |
| Host Test Harness | Python | Golden vectors、模糊测试、协议回归 |

至少一个设备端和两种独立控制端必须通过同一套向量和行为测试。若目标包含 Windows/Linux，应增加相应平台控制端矩阵。

## 16.3 帧编码测试

Schema 值编码黄金向量必须覆盖 Boolean、无符号/有符号整数、定点数、UTF-8、BYTES、嵌套对象、数组、空对象/空数组和 UTF8_JSON bootstrap。参考 SDK 的输出必须与 `tests/vectors/value-encoding.json` 字节级一致。

- 正常最小消息、空负载和多 TLV 消息；
- U16/U32 边界值和小端序；
- 非法协议版本、未知消息类型、非法 Header Length；
- Payload Length 小于/大于实际长度；
- TLV 头截断、Value 截断、Field ID=0、重复字段；
- 未知非关键字段跳过；未知关键字段拒绝；
- 非法 UTF-8、非法布尔值、数值越界；
- 最大消息长度和超限拒绝；
- 随机畸形输入及长时间模糊测试。

## 16.4 会话与事务测试

- Protocol Info 兼容性通过/拒绝；仅对声明显式握手的 Profile 测试握手成功、版本无交集和拒绝行为；
- 并发事务达到上限、Transaction ID 冲突和回绕；
- RECEIVED/ACCEPTED/COMPLETED/FAILED 状态语义；
- 超时后操作仍完成、未知结果处理；仅对声明异步状态查询或 Request Token 去重的资源测试对应查询、重复 Token、参数不一致、缓存过期和设备重启；
- 断连时未决事务、重连后新会话和旧响应迟到。

## 16.5 BLE Profile 测试

- 首次服务发现和缺少必需特征；
- CCCD 订阅成功、失败、断连后恢复；
- 默认 ATT_MTU 与协商后的不同 MTU；
- GATT Write Response 与 UDAS Response 的区分；
- BEST_EFFORT Notification 丢失/应用未处理；仅对声明可靠事件扩展的资源测试序号、ACK/Replay 和恢复；
- Indication Confirmation；
- 服务缓存、Service Changed/Database Hash 变化；
- Android/iOS 不同系统版本、不同芯片和固件组合。

## 16.6 分片测试

- 单片、首片、中间片、末片；
- 乱序、完全重复、相同字节重叠、冲突重叠、缺失、越界偏移和零长度分片；
- 单方向单活动重组、较新 Transfer ID 丢弃未完成旧传输、旧/回退 ID 拒绝、前向跳号恢复和 0xFFFF 后重连；
- 重组超时、缓冲/覆盖位图上限、ATT_MTU 过小无法承载分片；
- 断连中断重组及重连后旧分片注入；
- 不同 ATT_MTU、Write Queue 背压和 Notify 节流。

## 16.7 安全测试

- 未加密访问受保护资源；
- 已加密但未认证、已绑定但未授权；
- 权限撤销、凭据过期、恢复出厂；
- 协议/链路重放攻击；仅对明确启用 Request Token 去重的 Operation 测试重复 Token、参数不一致和去重窗口行为；
- 畸形长度、洪泛、超大 TLV 数量及内存耗尽；
- 错误日志中不得出现凭据或敏感载荷。

## 16.8 性能与资源测试

记录设备 MCU 的 Flash/RAM、峰值重组内存、CPU 周期、吞吐、端到端延迟、事件延迟、功耗和断连恢复时间。测试报告必须记录芯片、Bluetooth Controller、协议栈、固件版本、手机型号、操作系统版本、ATT_MTU、连接参数和测试环境。

## 16.9 通过标准

候选规范进入冻结评审前必须满足：
1. 所有强制 golden vectors 在 C、Kotlin/Android、Swift/iOS 三套实现中结果一致；
2. 所有强制负向测试按规定拒绝，且无崩溃、越界或资源无界增长；
3. 设备端与至少两个独立 Controller 完成双向真实 BLE 互操作；
4. 断连、重连、事件缺口和重复非幂等请求行为符合规范；
5. 安全测试无已知阻断级问题；
6. 性能和内存指标满足目标设备类别的声明约束；
7. 测试报告、固件/SDK 版本和已知限制公开归档。

## 16.10 测试状态

当前仓库已包含初始 C 语言头/TLV 解析器、C 冒烟测试、JSON Schema 和初始测试向量，并由 GitHub Actions 自动编译和运行。Android/iOS 参考 SDK、真实 BLE 设备矩阵、模糊测试及性能数据尚未完成，因此不得声明 UDAS 1.0 已通过互操作认证。
