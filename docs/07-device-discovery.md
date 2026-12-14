# 07 设备发现与身份

**状态：Discovery Proposal**

本章节定义 Controller 如何发现 UDAS Device、确认其 Profile 能力并进入可通信会话。设备身份、用户身份和业务账户必须保持概念分离。

## 7.1 发现原则

- BLE 广播用于发现候选设备，不作为设备符合 UDAS 标准的充分证明。
- Controller 必须在连接后发现 UDAS Primary Service，并验证必需特征。
- 不得仅凭设备名称、广播名称、厂商自定义 Manufacturer Data 或 RSSI 判断设备类型或授权状态。
- 广播数据应尽量精简，不应默认携带可直接识别个人的稳定标识。
- UDAS Device 的 GATT Server 角色不要求其在所有产品形态中必须采用某一种 GAP 角色组合。

## 7.2 建议的发现与引导流程

1. Controller 扫描并筛选候选设备。若广播包含 UDAS Service UUID，可用于初筛，但仍须连接后验证。
2. Controller 建立 BLE 连接。
3. Controller 发现 UDAS Primary Service。
4. Controller 发现 Control Point、Data、Protocol Info 三个必需特征。
5. Controller 验证特征属性及 Protocol Info 中的协议/Profile 版本。
6. Controller 配置 Data 特征 CCCD，启用异步下行数据。
7. Controller 读取 Protocol Info 并完成协议/Profile 兼容性校验；只有所选 Profile 明确要求且 Protocol Info 不足以判断兼容性时，才执行最小握手。
8. Controller 通过通用 REQUEST/RESPONSE 读取 well-known model Property，解析其中的设备身份、Capability 和 Resource。基础路径不进行独立 Capability CONTROL 协商。
9. 身份校验和必要授权通过后，向上层报告可用设备。

任一步骤失败，都必须产生可区分的错误状态；不得将 BLE 已连接报告为 UDAS 已就绪。

## 7.3 身份模型

建议区分以下标识：

| 标识 | 目的 | 要求 |
|---|---|---|
| Vendor ID | 厂商命名空间 | 使用标准注册或 UDAS 注册治理流程 |
| Device Type ID | 设备类型描述标识 | 稳定、可版本化；当前不由 UDAS 穷举设备类别，也不得代替 Capability/Resource 判断具体功能 |
| Model ID | 厂商产品型号 | 不承担唯一设备身份功能 |
| Device Instance ID | 单台设备实例 | 需评估隐私与可追踪风险 |
| Protocol/Profile Version | 协议兼容性 | 不得用固件版本替代 |

设备实例标识是否在广播中公开、是否使用可解析私有地址或应用层匿名标识，应结合隐私威胁模型另行定义。不得将用户账户 ID、手机号或其他个人信息写入广播。

## 7.4 GATT 服务发现与缓存

- Controller 应使用操作系统 BLE API 完成服务发现，并遵守平台提供的缓存机制。
- Attribute Handle 只在对应 GATT 数据库上下文中有效，不得作为 UDAS 设备模型的持久标识。
- 固件升级优先保持 GATT 数据库结构不变；新增功能优先通过 UDAS Capability Model 暴露。
- 如果 GATT 数据库确实变化，Device 必须遵循 Bluetooth GATT 对 Service Changed、Database Hash 和缓存一致性的要求。
- Controller 必须能够在缓存失效时重新发现 UDAS Service 和特征。
- 不得假设所有手机平台都允许应用自行清除系统 GATT 缓存。

## 7.5 绑定与信任

绑定（Bonding）是 Bluetooth 安全关系，不等同于 UDAS 业务账户绑定或应用授权。规范应分别定义：

- BLE 配对/绑定状态；
- 链路加密与认证状态；
- UDAS 设备身份确认状态；
- 应用或用户授权状态。

解绑、恢复出厂设置和设备所有权转移的完整流程，须在安全章节进一步定义。

## 7.6 待后续冻结

- UDAS 广播数据格式及 Service UUID 广播策略；
- Vendor ID、Device Type ID、Model ID 的注册治理；
- Device Instance ID 生成、轮换和隐私保护；
- 多台同型号设备的区分和选择；
- 身份证明与所有权转移流程；
- 发现缓存有效期和跨平台行为差异。
