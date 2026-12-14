# UDAS 通用接入架构决策

**Document:** UDAS-GAD  
**Version:** 0.1.0-draft.1  
**Status:** Architecture Decision — Public Review, Not Frozen  
**Date:** 2026-12-14

## 1. 决策摘要

UDAS 的首要工程目标是降低跨厂商、跨品类设备接入的重复开发成本。

**一次实现通用能力，多次复用设备接入。**

UDAS Core 统一通信、消息、数据类型、资源交互和设备模型；UDAS-VES 承载厂商业务差异。新设备接入应优先通过读取机器可读设备模型完成配置化接入，而不是新增设备型号专用协议解析和业务控制代码。

本决策适用于核心规范、VES、Schema、注册表、参考实现、SDK 和一致性测试。若已有提案与本决策冲突，应按本决策重新评估；本决策不把尚未验证的线缆格式自动变成冻结标准。

## 2. 核心与厂商扩展边界

### 2.1 UDAS Core 负责

- BLE 承载映射及必要连接/会话引导；
- 固定、可验证的消息头、消息类型、TLV 和事务关联；
- 通用数据类型、编码、边界、单位和错误表达；
- Device Model、Capability、Resource 的通用描述结构；
- Property Read/Write、Operation Invoke、Event 接收的统一交互；
- 必要的兼容性、安全边界和基础一致性规则；
- 可复用的协议解析器、模型解析器和资源交互 SDK 契约。

### 2.2 UDAS Core 不负责

- 按设备品类建立业务功能目录；
- 为温度、亮度、按摩档位、工作模式、定时、自清洁等业务功能分配专用 CONTROL_OPCODE；
- 为某一厂商或某一产品线定义业务参数、枚举、算法和流程；
- 强制所有设备实现其不具备的能力；
- 为追求理论上的零代码接入而引入复杂通用工作流、规则引擎或状态机。

### 2.3 UDAS-VES 负责

厂商通过 Capability、Property、Operation、Event 和 Schema 描述自己的业务能力、输入输出、枚举、单位、访问权限、安全要求、执行语义和事件行为。资源 ID 是不透明标识；通用解析器不得根据产品型号、名称或 ID 前缀推断业务含义。

厂商扩展不得重新定义核心消息、Field ID、Resource Kind、事务规则、错误语义或安全规则。

## 3. 标准电源语义

UDAS 定义一个跨品类、可选实现的通用逻辑电源 Property：

| 项目 | 标准约定 |
|---|---|
| Capability ID | `org.udas.core.power` |
| Resource ID | `org.udas.core.power.state` |
| Resource Kind | PROPERTY |
| Logical Type | Boolean |
| Wire Type | U8：0=false，1=true |
| Access | 可读；是否可写由设备声明 |
| Required | 否，设备按实际能力声明 |
| Observable | 可选，由设备声明 |
| Meaning | 设备逻辑运行/待机电源状态 |

约束：

1. 该语义表示设备逻辑上的开启或关闭，不代表物理断电。
2. 设备不支持电源控制时，不必声明该 Capability 或 Resource。
3. 只读设备可声明 readable=true、writable=false；支持控制的设备可声明 writable=true。
4. 读写均通过通用 Property 交互完成，不增加 POWER_ON、POWER_OFF 等专用命令或 CONTROL_OPCODE。
5. Power 状态不推导关机时其他业务资源的处理方式；设备应在自身业务描述中说明必要行为。
6. 厂商可以在同一资源语义上增加产品说明，但不得改变 Boolean 值含义。

## 4. 最小通用接入路径

基础互操作路径限定为：

1. 建立 BLE GATT 连接并发现 UDAS Profile；
2. 读取 Protocol Info，完成必要的版本/Profile 兼容性检查；
3. 建立最小 UDAS 会话（仅在 Protocol Info 无法独立确认兼容性时使用最小握手）；
4. 获取并验证完整设备模型；
5. 使用统一 REQUEST/RESPONSE 完成 Property Read/Write 和同步 Operation Invoke；
6. 接收基础 Event；
7. 对失败返回统一、可解析的错误结果。

设备模型较小时，应以一个有界模型文档返回。分页、快照、游标、摘要和模型增量同步均为按需可选能力，不得成为小型设备的基础实现义务。

模型引导复用通用资源读取路径。所有符合 UDAS BLE Base Profile 的设备 MUST 暴露只读 well-known bootstrap Property `org.udas.core.device_model`，通过普通 PROPERTY Read 返回完整设备模型；该 Property 不属于厂商业务 Capability，也不重复出现在返回的模型文档中。逻辑值为 Device Model 对象，线上编码为 UTF8_JSON（严格 UTF-8 JSON 字节），并按第 20 章根值包装规则放入 RESPONSE RESULT。模型必须符合 `schemas/device-model.schema.json`。当前工程上限提案为 JSON 文档 4000 octets、逻辑消息 4096 octets；仍须通过 MCU/Android/iOS 测试后冻结。基础路径一次返回完整模型，不强制分页。不得同时强制实现独立 Capability CONTROL 事务系统。

## 5. CONTROL 操作的最小化决策

CONTROL 只承载无法用通用资源模型表达的协议自身生命周期行为。现有编号是未冻结提案，按以下方式处理：

| 当前提案 | 决策 | 基础实现要求 |
|---|---|---|
| SESSION_HELLO (0x0001) | 保留为最小会话握手候选；Protocol Info 足够时可不启用 | 可选，启用时只协商必要版本/Profile |
| SESSION_ACCEPT (0x0002) | 与 HELLO 配套 | 仅在启用握手时使用 |
| SESSION_REJECT (0x0003) | 与 HELLO 配套 | 仅在握手无法建立时使用明确拒绝结果 |
| CAPABILITY_READ (0x0004) | 不纳入基础路径，后续弃用候选 | 使用标准模型 Property Read |
| CAPABILITY_DATA (0x0005) | 不纳入基础路径，后续弃用候选 | 使用标准 RESPONSE |
| EVENT_ACK (0x0006) | 可选可靠事件扩展 | BEST_EFFORT 基线不实现 |
| EVENT_REPLAY (0x0007) | 可选可靠事件扩展 | 仅 REPLAYABLE 事件需要 |
| OPERATION_STATUS (0x0008) | 不纳入基础路径 | 同步 Operation 不需要；异步状态按资源定义表达 |
| FLOW_CONTROL (0x0009) | 不纳入基础路径 | 使用有界消息、队列和传输约束；证明确有背压需求再定义可选机制 |
| SESSION_CLOSE (0x000A) | 不纳入基础路径 | BLE 断开和会话超时完成基础终止 |

为避免破坏既有草案编号和造成错误复用，本次不重新分配或回收这些编号。除前三项按需握手外，其余操作在本决策下均不得被描述为基础 Profile 的必需实现；将来的正式弃用/保留状态必须通过注册表版本变更治理。

## 6. 高级机制的可选化

| 机制 | 基础 Profile | 仅在以下情况启用 |
|---|---|---|
| Request Token | 不要求 | 非幂等请求需要跨重试去重 |
| Operation Instance ID | 不要求 | 异步 Operation 生命周期超出初始响应 |
| Event Epoch/Sequence | 不要求 | 设备/应用确实需要检测事件缺口或排序 |
| Event ACK/Replay | 不要求 | 需要可靠事件确认或断线历史补取 |
| Model Pagination/Snapshot | 不要求 | 完整模型超过设备或传输可承受的单消息上限 |
| FLOW_CONTROL | 不要求 | 有界队列和传输约束仍不能解决真实背压 |
| Application Fragmentation | 按消息长度和承载限制触发 | 逻辑消息超过单次 GATT 传输能力 |
| SESSION_CLOSE | 不要求 | 已证明断开/超时不能满足资源清理要求 |

可选能力必须有明确启用声明、边界、未实现时的行为和对应测试。未声明即视为不支持；控制端不得假定设备实现了可选机制。

### 6.1 Model defaults for advanced lifecycle metadata

The machine-readable Device Model Schema MUST NOT force every resource to carry advanced reliability metadata:

- Omitted `request_token_required` means cross-retry deduplication is not required.
- Omitted `cancellable` means the Operation is not cancellable.
- BEST_EFFORT Events do not carry a sequence scope; SEQUENCED and REPLAYABLE Events declare one.
- Operation Instance IDs are only relevant to asynchronous Operations that expose an ongoing lifecycle.

These defaults are part of the minimum-model goal: ordinary devices should not need to declare or implement mechanisms they do not use.

## 7. SDK 的复用目标

通用 SDK 应提供稳定的通用职责，而不要求特定包拆分：

- Transport：连接、断开、发送、接收；
- Codec：消息编解码和结构验证；
- Model：加载、验证、索引设备模型；
- Resource Client：统一 Property、Operation、Event 交互；
- Session：必要的会话和事务关联；
- Error：统一错误映射。

SDK 不应内置按摩眼仪、按摩椅、护颈、云肩等产品型号分支。应用可以依据 Schema 和可选描述元数据生成界面；界面生成不是协议解析器的职责。

## 8. 新设备接入验收

新增设备应尽量只需：

1. 复用既有 BLE Transport 和 UDAS Codec；
2. 读取并验证设备模型；
3. 加载厂商 VES 包或设备随附模型；
4. 使用通用 Resource Client 交互；
5. 仅为模型无法表达且有明确证据的特殊行为编写适配。

验收重点不是承诺零代码，而是检查是否出现可避免的设备型号专用解析分支、重复资源交互代码或专用业务命令。

## 9. 当前参考实现

当前仓库已包含可执行的通用参考实现：

- C：12-octet 消息头/TLV 结构解码、Protocol Info v1 解析、调用方提供缓冲区的 BLE 分片重组。
- Python：Protocol Info 解析、Device Model bootstrap RESPONSE/JSON/Schema 加载、Capability/Resource 索引、Schema 驱动的标量/对象/数组/嵌套 TLV 编解码、通用 Property/Operation/Event Resource Client，以及由应用提供处理器的设备侧 Resource Server；值编码黄金向量覆盖基础数据类型和容器。
- Device Model bootstrap：Python SDK 可从普通 Property Read 的 RESPONSE RESULT 中解析 UTF8_JSON 设备模型，并执行 4000-octet 文档与 4096-octet 逻辑消息上限检查。
- 自动化验证已使用传感器模型和空调厂商扩展模型通过同一 Resource Client；不包含品类专用解析分支。

上述参考实现不包含 Android/iOS BLE API 适配，也不等于独立厂商硬件互操作完成。平台适配器应负责 GATT 连接、Protocol Info 读取、ATT MTU、Write/Notify/Indicate 和把完整逻辑消息交给通用 SDK。

## 10. 设计审查门槛

每个拟新增的核心字段、命令、状态、资源或机制必须回答：

1. 是否跨品类、跨厂商具有稳定且一致的协议语义？
2. 现有通用资源模型和字段是否无法表达？
3. 是否确实阻断最小设备完成连接、模型发现和基础资源交互？
4. 是否能作为可选能力或厂商扩展，而不损害互操作？
5. 新增复杂度由哪些实现承担，是否值得？

不能证明普遍必要性的设计，不进入基础核心标准。

## 11. 实施状态与冻结边界

本决策确定架构方向和基础/可选分类，但不宣称以下项目已经冻结或完成硬件互操作：

- BLE Service/Characteristic UUID 的正式分配；
- Protocol Info v1 的 8-octet 字节布局已形成提案；仍需 C/Android/iOS 解析一致性和真实 GATT Read 验证；
- UTF8_JSON 设备模型 Property 的 4000/4096 octets 工程上限仍需 MCU/Android/iOS 实测；
- Python 参考 SDK 的跨语言字节级一致性，以及 C/Android/iOS 平台集成验证；
- 分片参数的目标 MCU/手机实测；
- 两种独立控制端和设备端的真实互操作验证。

任何线缆格式更改必须同步规范、注册表、Schema、参考实现、Golden Vectors 和 CI。CI 通过只证明自动化检查通过，不等于真实设备互操作完成。

## 12. 变更记录

- 0.1.0-draft.1：确立以减少重复接入开发为目标的核心/扩展边界、可选 Power 语义、最小互操作路径、CONTROL 最小化和高级机制可选化。
