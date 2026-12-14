# 变更记录

## Unreleased

### 架构重置

- 明确 UDAS_STD 从零进行技术标准设计，不继承既有命令编号、帧格式或设备模型。
- 将 Bluetooth LE 定位为首个承载映射；UDAS 不替代 GAP、ATT、GATT、SMP 或 L2CAP。
- 提出分层架构：Bluetooth LE、GATT 承载、UDAS 会话与消息、设备模型、跨平台集成 API。
- 提出设备模型：Identity、Capability、Property、Operation、Event。
- 提出 GATT Profile：UDAS Primary Service、Control Point、Data、Protocol Info。
- 明确 GATT Write Response 不等于 UDAS 操作完成；Notify/Indicate 不等于应用级可靠事件交付。
- 移除历史 CMD 数值区间作为新标准的既定约束；命令/操作标识须基于设备模型重新设计。

### 规范状态

本阶段文档均为架构提案。尚未冻结 UUID、帧字段、编码、分片参数、能力注册表、错误码或安全级别。
