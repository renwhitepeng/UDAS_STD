# 变更记录

## Unreleased

### 消息帧与编码提案

- 新增第 12 章，提出 12-octet 逻辑消息基础头、Request/Response/Event/Control 类型和会话内 Transaction ID。
- 提出 TLV 负载编码、小端序、未知字段处理和消息长度安全规则。
- 明确逻辑消息与 BLE 分片承载分离；分片参数及最大消息长度仍待原型验证。
- 明确 ACCEPTED 不等于 COMPLETED，断连时未决操作结果可能为 UNKNOWN。
- 补充跨语言 golden vectors、MCU 资源占用和异常输入测试作为冻结条件。

### BLE Profile 提案

- 新增 UDAS BLE Profile 1.0 设计提案，定义 Device/GATT Server 与 Controller/GATT Client 角色。
- 定义基础 GATT 服务结构：Control Point（Write）、Data（Notify）、Protocol Info（Read）。
- 明确发现引导、CCCD 订阅恢复、MTU/分片、安全映射、断连恢复和互操作测试矩阵。
- 明确 GATT 数据库稳定性与 Service Changed / Database Hash 缓存一致性要求。
- 完善设备发现、身份模型和协议/Profile/设备模型/固件版本区分。

### 架构重置

- 明确 UDAS_STD 从零进行技术标准设计，不继承既有命令编号、帧格式或设备模型。
- 将 Bluetooth LE 定位为首个承载映射；UDAS 不替代 GAP、ATT、GATT、SMP 或 L2CAP。
- 提出分层架构：Bluetooth LE、GATT 承载、UDAS 会话与消息、设备模型、跨平台集成 API。
- 提出设备模型：Identity、Capability、Property、Operation、Event。
- 提出 GATT Profile：UDAS Primary Service、Control Point、Data、Protocol Info。
- 明确 GATT Write Response 不等于 UDAS 操作完成；Notify/Indicate 不等于应用级可靠事件交付。
- 移除历史 CMD 数值区间作为新标准的既定约束；命令/操作标识须基于设备模型重新设计。

### 规范状态

本阶段文档为架构、Profile 和消息帧提案。尚未冻结 UUID、最终线上编码、分片参数、能力注册表、错误码或完整安全策略；互操作原型尚未完成。
