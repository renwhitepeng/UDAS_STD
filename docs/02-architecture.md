# 02 总体架构与技术基线

**状态：Architecture Proposal（架构提案，尚待互操作原型验证）**

## 2.1 架构目标

UDAS 的目标不是替代 Bluetooth LE 协议栈，也不是把所有设备能力压缩成一组任意 CMD。UDAS 应定义跨厂商、跨设备、跨操作系统稳定一致的设备语义和集成契约；Bluetooth LE 负责发现、连接、链路传输、属性访问和链路安全。

架构必须同时满足：

- 设备固件可在资源受限的 MCU 上实现；
- Android、iOS、Windows、Linux 等平台可使用原生 BLE API 接入；
- 相同设备能力在不同厂商实现中具有相同语义；
- 上层模型不依赖某一种 BLE 特征句柄或某一家 SDK；
- 可通过自动化测试验证互操作性。

## 2.2 分层模型

| 层 | 名称 | 责任边界 |
|---|---|---|
| L5 | 集成 API 层 | 跨平台 SDK、统一 API、设备生命周期、应用适配 |
| L4 | 设备模型层 | 设备身份、属性、操作、事件、状态、能力模型 |
| L3 | UDAS 会话与消息层 | 消息类型、事务关联、错误语义、分片；可选会话/可靠性扩展 |
| L2 | 承载适配层 | BLE GATT Profile；未来可定义其他承载映射 |
| L1 | Bluetooth LE 栈 | GAP、ATT、GATT、SMP、L2CAP、Controller/PHY |

各层不得越权：

- 设备模型不依赖 ATT Handle、Characteristic UUID 或 BLE 连接角色。
- UDAS 命令完成语义不得等同于 GATT Write Response。
- GATT Notify/Indicate 不直接等同于业务事件是否已被应用处理。
- SDK 不得把链路断开、超时、权限不足等错误伪装成设备业务错误。

## 2.3 BLE 角色与 UDAS 角色

UDAS BLE Profile 建议采用：

- **UDAS Device**：实现 GATT Server，暴露 UDAS 服务。
- **UDAS Controller**：实现 GATT Client，发现服务、读写特征并订阅上行数据。

这是 UDAS Profile 的角色约定，不是对 GAP Central/Peripheral 的重新定义。GATT Client/Server 与 GAP Central/Peripheral 是不同角色维度，规范不得混为一谈。

典型手机直连场景通常由手机承担 GAP Central + GATT Client，设备承担 GAP Peripheral + GATT Server；但架构和术语仍应以 GATT 角色为准。

## 2.4 建议的 GATT Profile 结构

首个 BLE 承载 Profile 建议定义一个 UDAS Primary Service，使用项目分配的 128-bit UUID。具体 UUID 应进入注册表后再冻结，不在架构草案中随意写入。

| 特征 | GATT 属性 | 方向 | 目的 |
|---|---|---|---|
| UDAS Control Point | Write；可选 Write Without Response | Controller → Device | 传入 UDAS 请求消息 |
| UDAS Data | Notify；可选 Indicate | Device → Controller | 返回响应、主动事件及协议控制消息 |
| UDAS Protocol Info | Read | Device → Controller | 读取协议版本、Profile 版本及基础实现信息 |

要求：

1. Control Point 的 Write Request 成功，仅表示 GATT 属性写入已被接受，不表示 UDAS 命令已经执行成功。
2. UDAS 命令的最终结果必须通过 UDAS 响应消息返回，并以事务标识关联请求。
3. Controller 必须在接收 UDAS Data 数据前完成 CCCD 配置；订阅状态和断连后的恢复行为应由 Profile 明确。
4. Notify 不提供 ATT 层确认或流控；Indicate 有确认机制但同一 bearer 上存在顺序约束。不得把两者视为可互换的“可靠消息”。
5. 只有设备声明可选的可靠事件扩展时，才定义事件序号、确认、重放/补取及去重规则；基础 BEST_EFFORT Event 不要求这些机制。
6. 不得假定所有平台都支持相同的 MTU、Write Without Response 吞吐、EATT 或并发能力。

## 2.5 设备模型

设备能力不应只用一张 CMD 清单表达。建议采用四类模型：

- **Identity**：设备类型、型号、厂商、实例标识及标识版本。
- **Capability**：设备实际声明支持的能力、约束和扩展；不等同于 UDAS 标准化的产品业务功能目录。
- **Property**：可读取或订阅的状态值，具有类型、单位、访问权限和更新语义。
- **Operation**：可调用的设备操作，具有输入参数、执行结果、前置条件和幂等性。
- **Event**：设备主动发布的事实，具有事件标识和载荷 Schema；时序/历史恢复语义仅在声明相应可选扩展时适用。

Property、Operation、Event 是设备模型概念，不应简单等同于 GATT Characteristic、CMD 或 Notify。一个设备模型对象可以映射到一个或多个承载操作。

## 2.6 会话与事务

UDAS 会话层负责：

- 读取 Protocol Info 并完成协议/Profile 主版本兼容性校验；仅在 Profile 明确要求时执行可选握手；
- 通过通用模型 Property 读取设备 Capability/Resource 上下文；
- 将请求与响应关联，并区分“传输已接收”“操作已接受”“操作已完成”；
- 处理超时和断连；取消、跨重试去重和异步状态恢复仅在资源明确声明时启用；
- BEST_EFFORT 是基础 Event 交付；事件序号、丢失检测和历史恢复仅属于可选可靠性扩展；
- 基础实现使用已声明的消息上限和有界队列；不要求独立流控协商。资源级并发/速率限制按模型声明，通用设备级限制仅在 Profile 明确定义时适用。

事务 ID 的宽度、重用规则、并发窗口和消息格式应在通信协议章节中经原型验证后冻结。

## 2.7 安全边界

- BLE 链路安全优先使用 Bluetooth Security Manager 的配对、认证、密钥分发与链路加密机制。
- UDAS 不自行设计或替代 BLE SMP 配对算法。
- 必须区分“已加密”“已认证”“已绑定”和“应用授权”；这些状态不能互相推断。
- 设备发现和能力读取是否允许匿名访问，应与控制操作及敏感数据访问分级定义。
- 高风险操作应明确所需安全级别、授权主体和失败行为。
- 若未来非 BLE 承载无法提供等价链路安全，需单独定义该承载的安全映射；不能假定 BLE 的安全属性自动延伸到其他承载。

## 2.8 关键架构决策状态

| 决策 | 当前建议 | 状态 |
|---|---|---|
| BLE 映射 | GATT Primary Service + Control Point + Data + Protocol Info | 提案 |
| 设备/控制端角色 | Device = GATT Server；Controller = GATT Client | 提案 |
| 设备模型 | Identity / Capability / Property / Operation / Event | 提案 |
| 消息可靠性 | GATT 传输确认与 UDAS 命令完成分离 | 原则确认 |
| 大消息 | UDAS 层分片与重组，不假设固定 MTU | 原则确认 |
| EATT | 可选优化，不作为基础互操作前提 | 提案 |
| 安全 | 使用 SMP/LE 链路安全，UDAS 定义访问策略 | 原则确认 |

## 2.9 参考规范

- [Bluetooth LE Primer — GATT 与 ATT](https://www.bluetooth.com/bluetooth-le-primer/)
- [Bluetooth Core Specification — GATT, Core 7.0](https://www.bluetooth.com/wp-content/uploads/Files/Specification/HTML/Core_v7.0/out/en/host/genericattribute-profile-gatt--specification.html)
- [Bluetooth Core Specification — ATT, Core 5.4](https://www.bluetooth.com/wp-content/uploads/Files/Specification/HTML/Core-54/out/en/host/attribute-protocol--att-.html)
- [Bluetooth Core Specification — Security Manager, Core 7.0](https://www.bluetooth.com/wp-content/uploads/Files/Specification/HTML/Core_v7.0/out/en/host/securitymanager-sm--specification.html)

实现时应以 Bluetooth SIG 正式发布且适用于目标产品的规范版本为准，并在一致性声明中记录采用的 Core 版本。
