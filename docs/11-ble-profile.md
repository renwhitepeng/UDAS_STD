# 11 UDAS BLE Profile 1.0（提案）

**状态：Profile Design Proposal**  
**适用范围：** UDAS Device 作为 GATT Server、UDAS Controller 作为 GATT Client 的 Bluetooth LE 连接。  
**规范性用语：** 本文中的“必须 / MUST”“不得 / MUST NOT”“应该 / SHOULD”“可以 / MAY”用于表达要求等级；在本提案冻结前均不构成正式一致性要求。

## 11.1 设计目标与边界

本 Profile 定义 UDAS 在 Bluetooth LE GATT 上的最小互操作承载。它不重新定义 GAP、ATT、GATT、SMP 或 L2CAP，也不把手机操作系统的 BLE API 行为写成协议保证。

目标：

1. 任何符合规范的 Controller 均可发现 UDAS Device、读取协议基础信息、建立数据通道并交换 UDAS 消息。
2. 设备侧可在资源受限的 MCU 上实现。
3. 普通固件升级不应导致 GATT 属性数据库无必要变化。
4. 传输层写入成功、UDAS 请求接受和设备操作完成必须具有不同语义。
5. 不支持可选特性的设备仍可与基础 Controller 互操作。

非目标：

- 规定 GAP 广播间隔、连接间隔、发射功率等射频参数；
- 替代 Bluetooth 配对、认证、加密和密钥管理；
- 保证所有设备具有相同吞吐量、时延或后台运行能力；
- 定义特定产品的业务操作。

## 11.2 角色

| UDAS 角色 | GATT 角色 | 责任 |
|---|---|---|
| UDAS Device | GATT Server | 暴露 UDAS 服务，接收请求，发送响应和事件 |
| UDAS Controller | GATT Client | 发现服务，读取信息，发送请求，订阅响应和事件 |

GAP Central/Peripheral 与 GATT Client/Server 是不同维度。常见手机直连场景可以由手机作为 GAP Central + GATT Client，设备作为 GAP Peripheral + GATT Server；但实现不得把这一常见组合当作 UDAS 的角色定义。

## 11.3 GATT 服务与特征

UDAS Device 必须暴露一个 UDAS Primary Service。UUID 使用项目管理的 128-bit UUID；在注册表批准前不分配最终值。

| 特征名称 | GATT 属性 | 方向 | 基础要求 | 说明 |
|---|---|---|---|---|
| UDAS Control Point | Write | Controller → Device | 必须 | 发送 UDAS 请求或控制消息 |
| UDAS Data | Notify | Device → Controller | 必须 | 发送响应、事件和协议消息 |
| UDAS Protocol Info | Read | Device → Controller | 必须 | 提供协议/Profile 基础信息 |

可选属性：

- Control Point 的 Write Without Response：仅在实现应用层流控和过载保护后启用。
- Data 的 Indicate：可作为特定场景的传输选项，但不能替代 UDAS 事件确认语义。

每个特征的属性位、权限、UUID、最大长度及安全要求必须在最终 UUID/字段注册表中逐项固定。不得通过同一个 UUID 在不同厂商实现中赋予不同语义。

## 11.4 发现与引导流程

Controller 应按以下逻辑执行：

1. 通过平台 BLE API 连接设备。
2. 发现 UDAS Primary Service；不得仅凭设备名称或广播名称认定设备符合 UDAS。
3. 在 UDAS Service 内发现 Control Point、Data 和 Protocol Info。
4. 检查必需特征是否存在，以及属性是否满足 Profile 要求；缺少任一必需特征应报告 Profile 不兼容。
5. 读取 Protocol Info，验证协议主版本、Profile 版本和最低兼容要求。
6. 配置 Data 特征的 CCCD，以启用 Notify；如果双方协商使用 Indicate，则按相应配置启用。
7. 等待平台确认订阅配置成功后，才发送依赖异步响应通道的 UDAS 请求。
8. 根据 Protocol Info 完成基础兼容性验证；仅当所选 Profile 明确要求时执行最小握手。随后通过通用 REQUEST/RESPONSE 读取 well-known model Property 获取设备模型。
9. 完成上述步骤后，向上层报告 UDAS Session Ready。

设备端必须允许 Controller 重复执行服务发现和订阅配置。重复配置不得导致设备进入错误状态。

Controller 不得把“已连接”直接等同于“UDAS Session Ready”。

## 11.5 Protocol Info

Protocol Info 是只读特征，用于在任何 UDAS 消息交换前提供最小兼容性信息。基础格式为 8 octets：

| Offset | 字段 | 编码 | 说明 |
|---:|---|---|---|
| 0 | format_version | U8 | 当前为 1 |
| 1 | record_length | U8 | 整条 Protocol Info 记录长度；必须等于本次读取值长度且不小于 8 |
| 2 | protocol_major | U8 | UDAS Protocol 主版本，0 保留 |
| 3 | protocol_minor | U8 | UDAS Protocol 次版本 |
| 4 | profile_major | U8 | BLE Profile 主版本，0 保留 |
| 5 | profile_minor | U8 | BLE Profile 次版本 |
| 6–7 | max_logical_message | U16 LE | Device 可发送和接收的最大完整逻辑消息长度，包含 12-octet UDAS Header |

格式规则：

- format_version=1 时，前 8 octets 必须按上表解释；record_length 必须与实际读取字节数完全一致。
- record_length 大于 8 时，尾部字节是当前版本不认识的可选扩展数据；旧实现可忽略。改变前 8 octets 的含义或引入基础必需语义必须提升 format_version。
- protocol_major 和 profile_major 不得为 0。基础 UDAS BLE Profile 1.x 要求 protocol_major=1、profile_major=1。
- 当前工程提案建议 Base Profile 的 max_logical_message 至少为 4096 octets，以容纳完整模型 bootstrap 响应；该数值尚未冻结。在 MCU、Android、iOS 资源测量和互操作验证完成前，不得将其表述为已发布的最终符合性门槛。该上限同时适用于 Device 发送和接收方向。
- protocol_minor/profile_minor 在相同主版本内只能增加可选语义；需要强制新语义时必须提升主版本。Controller 不得仅因次版本较高就假定设备支持某项可选能力。
- 8-octet 基础记录小于默认 ATT Read 可承载长度，不需要为 Protocol Info 单独分片。

Protocol Info 不承载完整能力清单或 Feature Bitmap。完整设备模型通过通用 REQUEST/RESPONSE 读取 well-known model Property 获取，不使用必需的独立 Capability CONTROL 事务。

字段宽度、字节序、保留位、未知位处理和长度演进规则必须在数据类型与编码章节统一定义，不在本章节各自发明。

## 11.6 数据通道和写入行为

### 11.6.1 Control Point

基础互操作路径使用 GATT Write Request（特征属性 Write）。Controller 应等待 ATT 层写入结果。

ATT Write Response 仅表示 ATT/GATT 属性写入操作成功，不代表 UDAS 已完成消息校验、授权或设备操作。设备的最终处理结果必须通过 UDAS Data 通道发送 UDAS Response，并通过事务标识与请求关联。

Write Without Response 不作为基础 Profile 的必需能力。只有在双方确认支持对应流控能力、设备有明确接收缓存上限、Controller 能处理拥塞与丢弃时，才可使用该路径。

### 11.6.2 Data

基础路径使用 GATT Notification 传送 UDAS Response、Event 和必要的协议控制消息。

Notification 没有 ATT 层确认。即使底层链路具备链路层重传，也不能据此推断 Controller 应用已收到、持久化或处理事件。

Indication 具有 ATT Confirmation，但该确认只表示 ATT 层确认，不代表 UDAS 应用已处理事件。可靠事件语义由 UDAS 会话层单独定义。

### 11.6.3 CCCD 与订阅恢复

Controller 每次建立连接后，都应通过平台 API 确认 Data 通道订阅状态；不得假设所有系统、所有绑定状态和所有固件都以相同方式保留 CCCD 配置。

订阅失败时，Controller 不得发送依赖 Data 通道返回结果的请求。应返回明确的本地连接/订阅错误，并允许按策略重试。

## 11.7 MTU、长度与分片

1. Profile 不得假设 ATT_MTU 固定为某个值。
2. 双方应使用平台 API 获取实际可用的传输长度；不得将平台请求的 MTU 视为协商成功。
3. UDAS 逻辑消息长度与单次 GATT 特征写入/通知长度必须分离。
4. 超出单次承载长度的逻辑消息，使用 UDAS 层定义的有界分片/重组机制。
5. 分片规范必须定义消息关联标识、分片序号或偏移、总长度/结束条件、重组超时、并发重组数、最大逻辑消息长度和资源上限。
6. 接收端必须验证每个分片的边界、长度和顺序约束；异常分片不得导致越界访问或无界内存分配。
7. 分片头字段和参数见 [第 19 章](19-ble-fragmentation.md)，须在 MCU、Android、iOS 互操作原型验证后冻结。

基础实现优先采用 GATT 特征值上的 UDAS 应用层分片，以减少对平台特定长写 API 的依赖。是否引入 L2CAP Connection-oriented Channel 作为高吞吐可选承载，留待独立性能评估，不纳入基础 Profile 的强制要求。

## 11.8 GATT 数据库与缓存策略

UDAS 服务定义应尽量保持稳定。新增可选设备能力优先通过 UDAS Capability Model 表达，不应为每个能力或产品型号动态增删 GATT 特征。

如果设备在其生命周期内不会改变 GATT 服务定义，则不应无必要地实现动态服务数据库变更机制。若固件升级或配置确实可能改变 GATT 服务定义，设备必须遵循 Bluetooth GATT 关于 Service Changed、Database Hash 和属性缓存一致性的适用要求。

Controller 应优先使用操作系统 BLE/GATT API 提供的服务发现和缓存管理能力，不得自行假设 Attribute Handle 在不同设备、固件版本或重新配对后保持不变。

实现必须覆盖以下情况：

- 首次连接和首次服务发现；
- 同一设备正常断开后重连；
- 设备固件升级后重连；
- GATT 数据库发生变化；
- 缓存失效或服务发现结果不完整；
- 设备恢复出厂设置、绑定关系变化。

协议不得把 Attribute Handle 写入 UDAS 设备模型、能力定义或跨设备持久化配置。

## 11.9 安全要求映射

UDAS 不自定义 BLE 配对流程。设备应使用 Bluetooth SMP 和适用的链路安全机制。

每项 Operation 和敏感 Property 必须声明所需安全等级。规范至少区分：

- 无加密访问；
- 加密链路；
- 经认证的加密链路；
- 已绑定设备；
- UDAS 应用层授权通过。

这些状态不得互相等同。已加密不自动代表用户/应用有权执行所有操作；已绑定也不自动代表业务授权永久有效。

GATT 特征的 ATT 权限应与 UDAS 操作安全策略保持一致。若某一特征承载不同安全级别的多种消息，设备仍必须在 UDAS 层逐项授权，不能只依赖特征级权限。

## 11.10 断连与恢复

断连后：

- 未完成事务的最终结果可能未知，不得自动推断为失败；
- Controller 应清理本次连接的临时分片重组状态；
- 新连接必须重新确认服务、特征和 Data 订阅状态；
- UDAS 会话状态按会话规范重新建立；
- 事件是否可补取、事务是否可查询，按 UDAS 会话与事件可靠性规范执行；
- 不得在新连接中盲目重放非幂等操作。

## 11.11 基础互操作测试矩阵

| 编号 | 场景 | 预期结果 |
|---|---|---|
| BLE-001 | 发现含完整 UDAS 服务的设备 | Controller 识别为符合基础 Profile |
| BLE-002 | 缺少任一必需特征 | 明确报告 Profile 不兼容 |
| BLE-003 | Protocol Info 主版本不兼容 | 拒绝建立 UDAS Session，给出版本错误 |
| BLE-004 | Data CCCD 配置成功 | 才允许依赖异步响应的请求 |
| BLE-005 | Control Point 写入成功但 UDAS 请求失败 | ATT 写入成功与 UDAS 错误响应分别可见 |
| BLE-006 | Notification 丢失或应用未处理 | 不误报为应用级可靠交付 |
| BLE-007 | MTU 维持默认值 | 基础通信仍可工作，必要时正确分片 |
| BLE-008 | 较小 MTU 与较大逻辑消息 | 分片重组成功或按上限明确拒绝 |
| BLE-009 | 断连时存在执行中操作 | 结果标记未知或按恢复流程查询 |
| BLE-010 | 重连后 CCCD 未启用 | Controller 重新订阅后才进入 Ready |
| BLE-011 | 固件升级但 GATT 数据库不变 | 缓存与服务发现行为正常 |
| BLE-012 | GATT 数据库变更 | 遵循 Bluetooth GATT 缓存失效和重新发现要求 |
| BLE-013 | 未授权调用受保护操作 | 设备拒绝操作且返回标准化安全错误 |
| BLE-014 | 超长/畸形分片 | 安全拒绝，不崩溃、不无界分配 |

## 11.12 冻结前必须完成的验证

- 至少一种 MCU/嵌入式 GATT Server 实现；
- Android GATT Client 实现；
- iOS GATT Client 实现；
- 至少两种不同 BLE 芯片/协议栈组合；
- 默认 MTU、协商 MTU、连接中断、重连和固件升级测试；
- 长时间事件推送、拥塞、通知队列耗尽和应用后台恢复测试；
- 本文测试矩阵的自动化测试向量。

在以上验证完成前，本章节保持 Proposal 状态，不宣称 UDAS BLE Profile 1.0 已正式发布。
