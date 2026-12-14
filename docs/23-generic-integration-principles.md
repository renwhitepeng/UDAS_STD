# UDAS 通用接入与最小实现原则

**Document:** UDAS-GIP  
**Version:** 0.1.0-draft.1  
**Status:** Design Principle Proposal — Public Review, Not Frozen  
**适用范围：** UDAS Core、UDAS-VES、参考 SDK、设备端实现和平台接入实现

## 1. 目标

UDAS 的工程目标不仅是统一设备通信格式，更是减少设备接入过程中的重复开发。

**一次实现通用能力，多次复用设备接入。**

UDAS 应使设备接入从“针对每个型号重新开发通信和控制逻辑”，转变为：

1. 使用统一的通信承载和协议解析；
2. 读取并验证设备的机器可读模型；
3. 根据模型中的资源定义执行通用读、写、调用和事件处理；
4. 仅对模型无法表达的特殊行为增加必要适配。

新设备接入应优先是配置和数据模型工作，而不是重新开发一套协议栈或设备专用控制框架。

## 2. 设计边界

UDAS 分离以下职责：

| 层次 | 统一或负责的内容 | 不应承担的内容 |
|---|---|---|
| 传输适配 | BLE GATT 收发、连接、通知订阅及平台差异 | 产品业务语义 |
| 协议引擎 | 帧解析、编码、字段校验、事务关联、错误处理 | 按设备型号分支解析 |
| 通用资源引擎 | Property、Operation、Event 的通用交互 | 为每个业务功能新增协议命令 |
| 设备模型 | 能力、资源、类型、范围、枚举、访问和行为约束 | 隐式依赖设备型号或 UI 硬编码 |
| 厂商扩展 | 产品业务定义和厂商差异 | 重定义 UDAS 核心传输及协议语义 |
| 应用平台 | 根据模型展示资源、组织交互和业务体验 | 将平台界面规则反向强加给核心协议 |

## 3. 最小通用接入基线

普通 UDAS 实现应优先只依赖以下通用能力：

- 建立和关闭底层连接；
- 读取协议基础信息并完成必要的兼容性检查；
- 编解码 UDAS 基础消息及 TLV；
- 验证消息边界、字段类型和基本约束；
- 发现并解析设备模型；
- 按统一资源模型执行 Property Read/Write、Operation Invoke 和 Event 接收；
- 处理通用响应、错误和超时；
- 根据设备声明的能力决定可用功能。

不应将事件历史补取、复杂流控、跨重连幂等去重、异步操作恢复、能力分页等高级机制默认设为所有设备的实现前提。确有需求时，设备和控制端再按明确的可选能力或扩展约定启用。

## 4. 数据驱动原则

### 4.1 业务差异优先表达为数据

设备业务差异应优先通过 Capability、Resource、Schema、枚举、范围、单位、访问属性和明确的行为声明表达。

协议引擎应将 Resource ID 视为不透明标识，不得通过产品名称、设备型号或 Resource ID 前缀推断业务含义。

### 4.2 通用交互优先于专用命令

Property Read/Write、Operation Invoke 和 Event 发布使用统一消息及资源交互机制。

不得仅因为出现新的设备业务功能，就新增 CONTROL_OPCODE、Message Type 或核心 Field ID。只有协议自身生命周期或跨设备通用互操作确实需要的机制，才可进入核心注册表。

### 4.3 模型必须足以支持安全的通用处理

模型应明确表达通用引擎执行资源交互所必需的信息，包括资源类型、Schema、访问能力、安全要求及适用的生命周期语义。

若某种业务行为无法被当前模型准确表达，不得让客户端猜测或根据型号硬编码其含义。应由厂商提供明确扩展或必要适配。

### 4.4 描述信息与协议语义分离

人类可读名称、说明、图标提示和界面分组属于描述或应用呈现信息，不应改变协议行为。当前 Device Model / Vendor Extension Package Schema 不提供通用自由 metadata 字段；此类信息应放在配套厂商文档或应用资源中，不得向严格 Schema 注入任意字段。通用协议解析器不得依赖描述信息才能完成消息解析和资源交互。

## 5. 通用电源语义

UDAS 可以定义跨品类通用的电源状态语义，作为核心层可识别的标准资源约定。

- 标准语义表达设备逻辑上的开启或关闭状态；
- 设备是否支持该资源必须由设备模型明确声明；
- 不支持电源控制的设备无需实现该资源；
- 该语义不等同于物理断电，也不推导关机时其他业务资源的具体行为；
- 通过通用 Property 交互机制读写，不为开机和关机分别增加 CONTROL_OPCODE。

当前候选标识、Boolean/U8 编码和逻辑电源语义已记录在 `schemas/core-resource-conventions.json`；在真实设备互操作验证和正式冻结前，仍保持 Proposal 状态。

## 6. 可选能力与按需复杂度

核心规范必须区分：

- **基础必需：** 完成最小连接、消息解析、模型发现和通用资源交互所不可缺少的行为；
- **可选能力：** 只有设备确实提供相应功能时才实现；
- **扩展能力：** 为特定可靠性、性能或产品需求定义，不能成为普通设备的隐含义务；
- **厂商业务：** 由厂商通过 UDAS-VES 描述，不进入核心业务功能目录。

每个可选机制必须说明启用条件、未实现时的行为和互操作影响。不得仅因某机制“可能有用”就将其设为基础必需。

## 7. SDK 与平台的目标行为

通用 SDK 至少应提供以下稳定接口概念：

- Transport：连接、断开、发送和接收；
- Codec：消息编码、解码及结构校验；
- Model：设备模型加载、验证和资源索引；
- Resource Client：Property、Operation、Event 的通用交互；
- Session：必要的会话状态和事务关联；
- Error：统一错误表示。

这些是职责边界，不要求 SDK 必须拆成六个独立软件包或服务。

平台应能够基于设备模型枚举资源，并通过统一 API 发起交互。增加一种新设备时，不应要求平台为其新增一套 BLE 消息解析器或复制一套资源交互代码。

如果平台需要生成通用控制界面，可使用 Schema 和可选描述元数据；界面生成规则属于平台能力，不构成 UDAS 核心协议的强制要求。

## 8. 新设备接入验收目标

新增设备接入时，应检查：

1. 是否复用了现有传输和协议解析实现；
2. 是否通过机器可读模型描述业务资源；
3. 是否复用了通用 Property、Operation、Event 交互接口；
4. 是否存在仅因设备型号不同而新增的协议解析分支；
5. 每个新增适配是否有明确且无法由现有模型表达的理由；
6. 未声明的可选能力是否被正确处理，而不是被假定存在；
7. 设备模型是否通过 Schema 和语义验证；
8. 设备端与控制端是否通过对应一致性测试。

目标不是承诺所有设备零代码接入，而是持续减少每增加一个设备所需的专用代码和重复工作。

## 9. 核心设计审查规则

任何拟新增的核心字段、命令、状态、资源类型或机制，必须回答：

1. 它解决的是跨设备的协议互操作问题，还是某个产品的业务需求？
2. 现有通用资源模型或字段能否表达？
3. 它是否会增加所有基础实现的成本？
4. 能否改为可选能力或厂商扩展？
5. 不实现它是否会阻断最小通用接入？

如果现有模型可以表达，或需求只属于个别产品，不得仅为方便某个设备而扩充核心协议。

## 10. 与现有规范的关系

本文确立工程目标和设计审查原则，不替代核心协议、UDAS-VES、Schema 或注册表中的具体线缆格式定义。

当本文原则与尚未冻结的提案设计发生冲突时，应重新评估该提案是否属于基础必需、可选能力或厂商扩展。任何线缆格式变更必须同步更新规范、机器可读定义、参考实现和测试向量。

## 11. 变更记录

- 0.1.0-draft.1：建立以减少重复开发为目标的通用接入原则，明确最小实现基线、数据驱动边界、可选复杂度和通用电源语义。


## 12. Architecture decision alignment — 2026-12-14

The binding architecture decision is [UDAS Generic Access Architecture Decision](24-generic-access-architecture-decision.md).

The generic integration target is **one transport adapter + one protocol codec + one model parser + one resource client**, reused across device categories. Product-specific behavior remains data in UDAS-VES unless the current model cannot safely express it.

The standard Power convention is optional:
- Capability ID: `org.udas.core.power`
- Resource ID: `org.udas.core.power.state`
- Kind: PROPERTY; logical type Boolean; wire representation U8 (0=false, 1=true).
- A device declares it only when supported. Read/write access and observability are declared by the device model.
- It represents logical power state, not physical disconnection or a guaranteed hardware power cut.

Every UDAS BLE Base Profile device MUST expose the well-known model bootstrap Property `org.udas.core.device_model`; its current wire proposal is `UTF8_JSON`, with a 4000-octet document bound inside a 4096-octet logical message. These limits remain provisional pending MCU/Android/iOS validation and must not be treated as frozen.
