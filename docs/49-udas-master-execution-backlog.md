# UDAS 全量待执行任务清单（工程主计划）

**文档版本：** 1.0  
**盘点基线：** 2026-12-15  
**基线分支：** `feature/udas-studio-mvp`  
**盘点 HEAD：** `d7f8616e4c5e8cab10ec3d3fcbd11b93285f6131`  
**状态：** 持续维护中的主任务台账；不是完成声明，也不是认证报告。

> 本文将 UDAS 标准、参考实现、跨平台适配、UDAS Studio、测试认证和发布治理纳入同一执行清单。任务状态按仓库代码与文档证据记录。未经过 CI、硬件或第三方互操作验证的工作，不得标记为“已完成”。

## 0. 状态定义与执行原则

### 状态定义

- **DONE**：实现与对应自动化验证均有可追溯证据；仅代表该任务声明范围完成。
- **VERIFY**：代码/文档已提交，但当前基线 CI 或目标环境验证未完成。
- **PARTIAL**：已有部分实现，尚缺必要功能、边界处理或验收证据。
- **TODO**：尚未实现。
- **BLOCKED**：依赖标准决策、硬件、厂商输入、密钥/信任根或外部条件。
- **DEFERRED**：明确不纳入当前 MVP，但仍保留为后续任务。

### 重要验收纪律

1. 单元测试通过 ≠ 原生操作系统 BLE 行为通过 ≠ 真机互操作通过 ≠ UDAS 一致性认证通过。
2. GATT Write Response 只证明属性写入完成，不证明 UDAS 请求被接受或业务操作完成。
3. Session READY 只表示 BLE Profile/协议基础会话就绪，不表示 Device Model 已加载、用户已授权或设备已通过认证。
4. 不能确认的安全状态一律 fail closed；不得由连接成功、Bonded 标志或远端自报字段推断其他安全维度。
5. 非幂等操作超时后结果可能未知（RESULT_UNKNOWN），不得自动盲目重试。
6. 离线 Replay 与真实设备 Replay 必须严格区分；真实 Replay 必须显示副作用警告并要求显式确认。
7. 所有新增任务应有唯一 ID、责任模块、依赖、验收条件和测试证据。

## 1. 当前基线快照

### 1.1 已有实现（不等于产品已验收）

- UDAS 核心协议、消息头/TLV、错误注册表、资源模型、BLE Profile、分片、值语义、安全契约和一致性测试计划已有文档与机器可读资产。
- C 参考 Codec、Python SDK、Kotlin 参考核心、Android BLE GATT 连接级实现、iOS CoreBluetooth 连接级实现及 Swift 分片原语、Python Bleak/异步 GATT 参考实现已进入仓库。
- UIP Manifest Schema、ZIP 安全校验、打包 CLI、Python Loader、SQLite Registry、显式激活/回滚、兼容性评估和 Runtime/Resolver 编排已有初版实现。
- Studio 已有 Tauri 2 + React/TypeScript 工程、HEX Inspector 三视图、TS/C 结构解析对照、Windows BLE 扫描/GATT I/O、Protocol Info Bootstrap、BLE 分片收发、交互时间线、SQLite 会话快照和初版 Device Model Resource Workbench。
- Studio 已实现请求/响应关联、迟到响应、超时 RESULT_UNKNOWN、Operation Instance ID 关联、部分安全预检和资源响应解码。
- Studio Device Model 解析明确不是完整 JSON Schema Draft 2020-12 验证；Studio 尚无完整 VES/UIP 图形化导入、测试执行器、报告中心和可交付的完整桌面产品。
- BLE UUID 尚未正式冻结；当前 Studio 角色映射是临时手工配置。
- 当前分支最新 CI run：`49350812868`，对应 HEAD `d7f8616e`，盘点时仍为 **queued**。六个 Job 尚未给出通过结论：studio-frontend、c-reference、ios-adapter、android-adapter、studio-native、studio-windows-native。

## 2. P0 — 标准冻结前的核心协议闭环

### UDAS-P0-001 — 核心规范与机器可读注册表一致性
- **状态：PARTIAL**
- **范围：** 对齐核心规范、字段注册表、命令/控制操作注册表、错误码、消息类型、TLV 类型、保留位和 JSON Schema。
- **工作项：** 建立单一权威注册源；检查规范表格与 JSON 注册表双向一致；为每个字段定义长度、字节序、必选性、重复规则、未知字段处理和版本适用范围；生成文档/代码/测试向量或一致性报告。
- **验收：** CI 能检测规范与机器注册表漂移；所有已分配 ID 唯一；保留区和未知关键字段策略有机器测试。

### UDAS-P0-002 — CONTROL 命令生命周期与关联规则收口
- **状态：PARTIAL**
- **工作项：** 完成 CONTROL opcode 清单及逐项请求/响应/事件行为；定义可重复、幂等、终态、错误和超时语义；校验 Transaction ID、目标对象和关联字段；检查未定义 opcode、重复控制字段和跨会话迟到响应。
- **验收：** 每个标准 CONTROL opcode 有 schema、正反向向量、状态转换测试；设备端与至少两种控制端一致。

### UDAS-P0-003 — 帧结构与完整语义校验分层
- **状态：PARTIAL**
- **工作项：** 统一 C/Python/Kotlin/Swift/TypeScript 对 Header、Payload Length、TLV、字段重复、关键位、保留范围、最大长度、嵌套结构和错误定位的处理；明确结构解析、语义验证、资源 Schema 验证的边界。
- **验收：** 共享 golden vectors 跨语言字节级一致；畸形输入不得崩溃、越界或无界分配；差异报告纳入 CI。

### UDAS-P0-004 — Event 身份、顺序、确认与恢复语义
- **状态：PARTIAL**
- **工作项：** 明确 BEST_EFFORT、SEQUENCED、REPLAYABLE 的最低行为；定义事件身份、sequence_scope、序号回绕/重置、重复/缺口、ACK、Replay 窗口和恢复失败行为；不得把可选机制强制加给所有设备。
- **验收：** 每种可靠性等级有独立状态机和向量；没有声明 Replay 能力的 Event 不得触发虚构的 Replay 命令。

### UDAS-P0-005 — Device Model 引导读取与分页
- **状态：PARTIAL**
- **工作项：** 冻结 `org.udas.core.device_model` 的编码、4000 octet 文档上限、4096 logical message 约束及分页/分片策略；定义大模型、多能力、多资源、部分读取和版本变化时的行为。
- **验收：** MCU 内存预算有依据；Python/C/Kotlin/Swift/Studio 对同一模型读取和解析一致；超限模型安全拒绝。

### UDAS-P0-006 — Error Envelope 与错误注册表闭环
- **状态：PARTIAL**
- **工作项：** 逐项确认错误域/错误码/错误细节字段、是否可重试、是否暴露敏感信息、与 RESPONSE 状态的组合规则；统一各 SDK 错误映射。
- **验收：** 错误注册表机器校验；错误码有跨语言向量；客户端不把未知错误伪装为成功。

### UDAS-P0-007 — Capability / Resource 归属和引用规则
- **状态：PARTIAL**
- **工作项：** 检查 Capability、Property、Operation、Event 的引用、共享资源、缺失引用、重复 ID、扩展 namespace、保留 core ID 和版本兼容策略。
- **验收：** Schema + 语义校验器覆盖悬空引用、跨 namespace 冒用、冲突覆盖和共享资源合法场景。

### UDAS-P0-008 — 协议版本、Header 和兼容性策略
- **状态：PARTIAL**
- **工作项：** 最终确认 Protocol/Profile major/minor 兼容规则、未知 minor 字段、未来 major 拒绝、Header Length、可选尾部字段及能力协商行为。
- **验收：** 兼容性矩阵和向量完整；每个实现按同一规则接受/拒绝。

### UDAS-P0-009 — 标准基线与 BLE Profile 1.0 冻结
- **状态：BLOCKED**
- **工作项：** 冻结 Service/Control Point/Data/Protocol Info UUID、属性要求、CCCD 行为、Write Request/Notify/Indicate 选择、MTU/逻辑消息限制、错误处理和 Service Changed 行为。
- **验收：** 注册表、规范、Android/iOS/Windows/Python 实现和硬件固件使用同一 UUID/行为；完成跨平台互操作后才能冻结。

### UDAS-P0-010 — BLE 分片规范最终参数与边界确认
- **状态：PARTIAL**
- **工作项：** 复核 7-byte fragment header、Transfer ID 生命周期、0xFFFF 耗尽策略、单方向活动重组、乱序/重复/重叠、超时、最大内存和 MTU 计算；核对 iOS write-value limit 与 ATT MTU 语义差异。
- **验收：** C/Python/Kotlin/Swift/Studio 向量一致；在多种 MTU 和真实 BLE 栈上验证。

### UDAS-P0-011 — 安全维度和资源授权规则最终审查
- **状态：PARTIAL**
- **工作项：** 逐项复核 link_encryption、link_authentication、bonding、application_authorization 独立语义；Bootstrap 访问策略；vendor_defined authorizer；Request Token 仅去重而非认证；错误映射与 fail-closed 行为。
- **验收：** 每一维正向/负向测试；连接/断连/重连/撤销/恢复出厂竞态测试；安全审查记录。

### UDAS-P0-012 — 核心规范公开评审与变更冻结流程
- **状态：TODO**
- **工作项：** 建立 RFC/Issue 模板、提案状态、评审人、版本变更、弃用和向后兼容流程；形成规范冻结清单。
- **验收：** 所有 P0 阻断问题关闭或明确豁免；公开评审意见有记录；发布版本可追溯。

## 3. P0 — UDAS Studio MVP 产品闭环

### UDAS-ST-001 — 修正状态文档与实现事实不一致
- **状态：TODO**
- **工作项：** 更新 README、studio/README、docs/40、docs/46、docs/48 中过期描述；统一“已实现/待 CI/仅单测/未真机验证”口径；首页状态引用本主计划。
- **验收：** 文档不再声称已经实现的 BLE/资源能力仍未实现，也不把代码提交误写为真机完成。

### UDAS-ST-002 — CI 全绿与分平台构建门禁
- **状态：VERIFY**
- **工作项：** 跟踪基线 run `49350812868` 六个 Job；修复前端、C、Android、iOS、Rust Native、Windows Native 构建/测试失败；将必需检查设为合并门禁。
- **验收：** 当前 HEAD 对应的所有 required jobs 全部 success；记录 SHA、run URL、测试摘要。旧 SHA 的成功不能代替当前 HEAD。

### UDAS-ST-003 — Windows BLE 设备发现与连接稳定性
- **状态：PARTIAL**
- **工作项：** 验证扫描过滤、重复设备、设备身份稳定性、连接超时、GATT 服务缓存、断连回调、设备消失、权限/蓝牙关闭错误映射；完善设备选择和多设备隔离。
- **验收：** Windows 10/11 多种 BLE 控制器实机扫描、连接、断开和恢复测试；失败可诊断且不遗留任务/连接句柄。

### UDAS-ST-004 — BLE 会话状态机完整闭环
- **状态：PARTIAL**
- **工作项：** 将 Protocol Info、角色映射、MTU、Notify 订阅、Session Generation 和断连清理统一为会话服务；覆盖订阅失败、设备重启、Service Changed、半连接、超时和并发连接。
- **验收：** 不满足完整握手条件不得 READY；所有错误进入明确状态并释放资源；重连必须重新 bootstrap。

### UDAS-ST-005 — 官方 UUID 配置与 Profile 管理
- **状态：BLOCKED**
- **工作项：** 在 Profile 冻结后移除手工 UUID 映射；提供标准 Profile 默认值、版本管理、厂商私有 Profile 扩展及导入校验。
- **验收：** 默认 Profile 无需用户猜 UUID；错误 UUID/属性组合明确拒绝；版本可追踪。

### UDAS-ST-006 — BLE 分片 TX/RX 生产级稳定性
- **状态：PARTIAL**
- **工作项：** 验证写队列背压、Notify 洪泛、断连中途发送、并发发送、分片超时、Transfer ID 耗尽、内存上限、接收异常和 UI 线程负载；补齐统计指标和诊断上下文。
- **验收：** 压测与故障注入通过；无重复发送、无无界缓存；部分发送明确标记结果未知且不自动重试。

### UDAS-ST-007 — Inspector 完整协议检查能力
- **状态：PARTIAL**
- **工作项：** 增加 Fragment View、原始 GATT packet 与 Logical Message 关联、帧错误定位、Schema 语义错误、字段注册表解释、未知扩展字段展示、导入/导出向量。
- **验收：** Bytes / Protocol Tree / Semantic View / Fragment View 可互相定位；错误给出字节偏移、字段名、错误码和修复提示；结构合法不等于语义合法。

### UDAS-ST-008 — Interaction Timeline 事件与事务闭环
- **状态：PARTIAL**
- **工作项：** 完成 REQUEST/RESPONSE/CONTROL/EVENT 生命周期；明确 RECEIVED、ACCEPTED、COMPLETED、FAILED、UNKNOWN 的状态迁移；迟到响应、重复响应、未知 Transaction ID、Operation Instance ID、跨代隔离；支持多请求并发策略。
- **验收：** 状态机模型测试覆盖所有迁移；时间线能区分 Host observation 与设备主动事件；不把本地发送记录伪装成设备回执。

### UDAS-ST-009 — 资源请求与响应的完整协议语义
- **状态：PARTIAL**
- **工作项：** 覆盖 Property Read/Write、Operation Invoke、Event Receive；校验资源权限、数据类型、结果 Schema、错误域/码、状态版本、Request Token、Operation Instance ID；完善响应关联和结果展示。
- **验收：** 与 Python/C/Kotlin/Swift 参考资源实现共享向量一致；错误响应和空结果边界通过。

### UDAS-ST-010 — 完整 JSON Schema Draft 2020-12 验证
- **状态：TODO**
- **工作项：** 用标准 Draft 2020-12 validator 替换/补齐当前手工逻辑验证；支持本地受控引用解析、required/properties/items/enum/const/oneOf/anyOf/allOf/not/numeric/string/array 限制；禁止任意远程 $ref 网络加载；错误定位到 JSON Pointer。
- **验收：** 官方标准测试子集 + 项目扩展负向向量；依赖版本锁定；资源受限和恶意 Schema 防护；UI 显示精确 JSON Pointer。

### UDAS-ST-011 — 资源安全上下文可信接入
- **状态：PARTIAL**
- **工作项：** 当前 Studio 对无法证明的 link security/application authorization 采取 fail closed；后续通过原生 Windows BLE/平台安全适配器获取可信状态；接入应用身份、授权、凭据生命周期和状态撤销。
- **验收：** UI 不允许手工伪造可信状态；安全上下文绑定连接代际；缺失/过期/撤销均拒绝；审计记录不泄密。

### UDAS-ST-012 — Operation 生命周期追踪
- **状态：PARTIAL**
- **工作项：** 已有 ACCEPTED Invoke 与 Event Operation Instance ID 初步关联；补充实例状态、进度、完成、失败、超时、取消能力声明、设备重启后未知结果处理；只实现规范明确声明的行为。
- **验收：** 不臆造通用进度/取消语义；按资源声明展示实例状态；旧 Session 的 Event 不得匹配新 Session 请求。

### UDAS-ST-013 — Event Subscribe / Replay / Gap 管理
- **状态：TODO**
- **工作项：** 按 Event reliability 机制实现订阅状态、事件过滤、序号跟踪、重复/缺口提示、ACK/Replay（仅对声明支持的 Event）、断连恢复和退订。
- **验收：** BEST_EFFORT 不显示虚假的可靠投递；REPLAYABLE 的窗口/游标/缺口状态可诊断；退订与权限撤销边界有测试。

### UDAS-ST-014 — 多设备与多会话工作区
- **状态：TODO**
- **工作项：** 设备列表、每设备独立会话、连接状态、模型绑定、时间线、Inspector 上下文和并发 I/O；避免全局单设备 Ref/状态互相污染。
- **验收：** 至少两台设备并行连接/断开/收发；每台设备日志、TX ID、Transfer ID、Session Generation 和模型隔离。

### UDAS-ST-015 — SQLite 多会话持久化与迁移
- **状态：PARTIAL**
- **工作项：** 当前仅一个默认快照槽位；实现多会话、设备/连接元数据、索引、分页读取、事务、schema migration、损坏恢复、并发访问和备份/导出。
- **验收：** 多会话读写一致；旧版本数据库迁移测试；异常退出可恢复；未来 schema 安全拒绝或升级。

### UDAS-ST-016 — 数据安全、脱敏与保留策略
- **状态：TODO**
- **工作项：** 敏感字段分类、凭据/Token/个人数据脱敏、原始 HEX 默认关闭、导出二次确认、加密存储选项、保留期限、日志轮转、安全删除和文件权限。
- **验收：** 敏感测试样本不会出现在普通日志/报告；导出前预览脱敏；不把未加密 SQLite 当作凭据保险库。

### UDAS-ST-017 — Logs 诊断中心
- **状态：PARTIAL**
- **工作项：** 统一 Transport/Protocol/Interaction/Resource/Security/Error/System/Test 分类；筛选、搜索、关联详情、导出、时间校准、设备/会话过滤；支持错误链路一键定位。
- **验收：** 日志有稳定 event ID、timestamp、device/session generation、层级和诊断码；有界存储和脱敏策略生效。

### UDAS-ST-018 — Tests 测试工作区
- **状态：TODO**
- **工作项：** 将当前占位页面改为可执行测试管理器；测试包导入、向量选择、前置条件、设备选择、运行/取消、进度、断言、超时、清理、结果归档；支持离线与真机测试分级。
- **验收：** 测试结果 PASS/FAIL/BLOCKED/NOT_APPLICABLE/NOT_RUN；BLOCKED 不计为 PASS；每条结果有输入、期望、实际、日志和证据。

### UDAS-ST-019 — 测试套件与安全测试库
- **状态：PARTIAL**
- **工作项：** 将 docs/16 测试计划转成机器可读套件：帧编码、协议边界、事务、BLE Profile、分片、资源 Schema、安全、性能；覆盖授权撤销、重放、洪泛、畸形长度和无副作用断言。
- **验收：** 每个测试用例有 ID、适用条件、步骤、预期、严重级别、证据要求；版本化并进入 CI。

### UDAS-ST-020 — Reports 报告中心
- **状态：TODO**
- **工作项：** 生成测试摘要、设备/固件/系统信息、Profile/Protocol 版本、ATT payload limit/MTU、测试环境、日志、失败原因、证据附件和已知限制；支持 JSON/HTML/PDF 导出。
- **验收：** 报告可复现、可追溯、可脱敏；明确标识模拟/单测/真机/认证等级；不得把单测报告称为认证报告。

### UDAS-ST-021 — 设备模拟器
- **状态：TODO**
- **工作项：** 建立可配置虚拟设备：GATT 服务/特征、Protocol Info、Device Model、资源状态、响应延迟、错误注入、断连、MTU、通知流、分片丢失/乱序、权限策略。
- **验收：** 可自动运行端到端测试；模拟器输出明确标识 SIMULATED；模拟成功不能被计为真机互操作。

### UDAS-ST-022 — Replay / Capture 安全机制
- **状态：TODO**
- **工作项：** Capture 过滤与脱敏；离线 Replay 沙箱；真实设备 Replay 二次确认、目标设备确认、危险操作识别、幂等性提示、速率限制和操作审计。
- **验收：** 离线 Replay 不可能调用真实 BLE 写接口；真实 Replay 默认关闭；危险/非幂等消息必须显式确认。

### UDAS-ST-023 — 新手模式与专家模式
- **状态：TODO**
- **工作项：** 新手模式向导化展示扫描、连接、Profile、模型、资源和常见错误；专家模式展示完整 HEX、字段、GATT、原始日志和调试参数；共用同一协议引擎和数据模型。
- **验收：** 两种模式对同一输入结果一致；不复制/分叉协议实现；用户可随时切换。

### UDAS-ST-024 — 桌面安装包与自动更新
- **状态：TODO**
- **工作项：** Windows MSI/NSIS 安装、签名、版本升级/卸载、配置迁移、日志位置、崩溃报告；评估 macOS/Linux 打包及签名/公证。
- **验收：** 干净环境安装、升级、卸载和回滚测试；产物 hash、签名和 SBOM 可追溯。

### UDAS-ST-025 — UI 可用性与可访问性
- **状态：PARTIAL**
- **工作项：** 以低保真为基线完成信息架构和可操作性，不追求高保真视觉；补充空态/加载/错误/禁用状态、键盘操作、窗口缩放、长 HEX/日志性能和危险操作确认。
- **验收：** 核心流程无需阅读内部文档即可完成；错误和状态有清晰解释；长时间运行 UI 不冻结。

## 4. P1 — 跨平台参考实现和 SDK 完整性

### UDAS-PL-001 — C 固件参考实现完整性
- **状态：PARTIAL**
- **工作项：** 从当前 C Codec 扩展到可复用的资源模型校验、CONTROL 生命周期、错误构造、分片重组、资源安全边界；定义无动态内存/固定内存池配置。
- **验收：** C99/目标 MCU 编译；静态分析、ASan/UBSan 主机测试、边界与 fuzz 测试；给出 Flash/RAM/CPU 预算。

### UDAS-PL-002 — Python SDK 一致性与发布包
- **状态：PARTIAL**
- **工作项：** 完整覆盖 Codec/Schema/Resource/Session/Event/Security/Transport API；统一 sync/async 错误模型；版本、类型标注、文档、打包、依赖审计和兼容矩阵。
- **验收：** pytest 全量通过；wheel/sdist 安装测试；示例端到端运行；共享向量一致。

### UDAS-PL-003 — Kotlin 独立参考核心
- **状态：PARTIAL**
- **工作项：** 完成独立 Codec/Value/Resource/Session/Transaction/Event 行为；与 Python/C 共享向量；Gradle 发布与 API 稳定性。
- **验收：** 独立实现，不只是调用 Python/C；Android/JVM 构建和测试通过。

### UDAS-PL-004 — Android BLE 扫描、权限和连接生命周期
- **状态：PARTIAL**
- **工作项：** 已有连接级 GATT 适配器；补齐 Scanner、Android 版本权限差异、蓝牙关闭、权限拒绝、前后台、连接参数、重连、Service Changed 和错误映射。
- **验收：** 代表性 Android OS/OEM/芯片实机矩阵通过；无权限绕过或状态臆测。

### UDAS-PL-005 — Android 端到端 UDAS Session
- **状态：TODO**
- **工作项：** 将 GATT adapter、Protocol Info、分片、Codec、Transaction、Resource Client、Event 接收组合为可用 Session；明确 Operation 结果未知与重连处理。
- **验收：** Android app 可完成扫描→连接→bootstrap→模型读取→资源交互→断连；与真实固件双向互通。

### UDAS-PL-006 — iOS BLE 扫描、权限与连接生命周期
- **状态：PARTIAL**
- **工作项：** 已有 CoreBluetooth GATT 连接级适配器及分片原语；补齐 Scanner、权限/蓝牙状态、前后台、取消语义、Service Changed、自动重连策略和 UI。
- **验收：** 代表性 iOS/iPhone/iPad 实机矩阵通过；正确处理 CoreBluetooth 不暴露 Bonding 的边界。

### UDAS-PL-007 — iOS 端到端 UDAS Session
- **状态：TODO**
- **工作项：** 实现 IOSUdasGattSession，组合 Protocol Info、消息 Codec、分片、Transaction 关联、资源交互、Event 和 Operation Instance 生命周期。
- **验收：** iOS 可完成完整设备访问流程；不把 maximumWriteValueLength 冒充 ATT MTU；真实设备测试通过。

### UDAS-PL-008 — Windows Python Bleak 与 Native Host 对齐
- **状态：PARTIAL**
- **工作项：** 统一 Python Bleak 与 Studio Rust/btleplug 的 Profile/错误/超时/分片行为；补充 WinRT 设备身份、权限、驱动、重连和并发测试。
- **验收：** 同一套行为向量在 Bleak 与 Native Host 结果一致；Windows 10/11 硬件矩阵通过。

### UDAS-PL-009 — macOS/Linux BLE 与桌面适配
- **状态：TODO**
- **工作项：** 评估 Tauri 原生 BLE 后端策略；实现或明确由 Python Bleak/外部服务承担的 Scanner/GATT Adapter；定义平台能力降级。
- **验收：** 每个支持平台有可安装构建、功能矩阵、权限说明和硬件证据；未支持平台明确禁用而非假成功。

### UDAS-PL-010 — 原生 Transport Adapter 统一契约
- **状态：PARTIAL**
- **工作项：** 对齐 Android/iOS/Windows/Python 的 connect/discover/read/write/subscribe/unsubscribe/MTU/fragment/notify/disconnect/error/cancel 语义；补齐回调代际和并发模型。
- **验收：** 同一 fake backend contract suite 可验证各平台 Adapter；超时/取消/断连后无旧回调污染新会话。

### UDAS-PL-011 — SDK API 与设备 Runtime 生命周期
- **状态：PARTIAL**
- **工作项：** 完善 RuntimeManager 多设备并发、PackageResolver 确定性、DeviceRuntime 状态、资源调用、Event 订阅、重连恢复和 Trace；定义跨线程安全。
- **验收：** 多设备压力测试、连接失败清理、身份二次核验和兼容性 fail-closed 测试通过。

## 5. P1 — UIP / VES 厂商集成闭环

### UDAS-PKG-001 — VES Schema 与语义验证完整性
- **状态：PARTIAL**
- **工作项：** 完整覆盖厂商 namespace、Capability/Resource ownership、前置条件/效果引用、值 Schema、版本、错误、事件可靠性、安全策略和扩展字段；与 Studio Draft 2020-12 validator 复用规则。
- **验收：** VES 正反向样例和恶意包样例进入 CI；Python/Studio 验证结果一致。

### UDAS-PKG-002 — UIP Profile/GATT Mapping 独立 Schema
- **状态：TODO**
- **工作项：** 为 Profile、Service、Characteristic UUID、属性要求、Protocol Info、Control Point、Data、MTU 和平台限制定义独立 JSON Schema + 语义校验。
- **验收：** 不合法/冲突/缺失 GATT mapping 被拒绝；与冻结 Profile registry 对齐。

### UDAS-PKG-003 — Studio UIP 导入向导
- **状态：TODO**
- **工作项：** 导入 .uip、显示 Manifest/Device Model/VES/Profile/Defaults/Compatibility/Test Evidence；展示包验证过程、警告、失败路径、签名状态和包摘要。
- **验收：** 不可信/unsigned 包默认受限；导入后资源模型可绑定到设备；验证详情可导出。

### UDAS-PKG-004 — Studio UIP 导出向导
- **状态：TODO**
- **工作项：** 从 Device Model、Profile、Defaults、Compatibility、VES、测试证据生成 UIP；复用 Python Builder 规则或共享实现；导出前完整校验。
- **验收：** Studio 导出包能被 Python CLI/SDK 重新加载并得到相同内容摘要。

### UDAS-PKG-005 — 数字签名、信任根与发布者撤销
- **状态：TODO**
- **工作项：** 选定签名算法/格式、证书/公钥信任根、密钥轮换、撤销列表、有效期、离线验证和开发包策略；实现真实密码学验证。
- **验收：** 篡改包、错误签名、未知发布者、过期/撤销证书均拒绝；签名包不再仅显示“未验证警告”。

### UDAS-PKG-006 — Registry 生产生命周期
- **状态：PARTIAL**
- **工作项：** 当前 SQLite Registry 有版本并存/激活/回滚；补充多进程锁、并发安装、事务恢复、孤儿包清理、数据库迁移、文件权限和签名验证后安装。
- **验收：** 崩溃/并发/升级/回滚/损坏数据库测试通过；包文件与数据库状态一致。

### UDAS-PKG-007 — UIP 与 Runtime 真实绑定
- **状态：PARTIAL**
- **工作项：** 将 PackageResolver、DeviceRuntime、TransportAdapter、Device Model、资源安全上下文和 Studio 会话统一；bootstrap 后真实身份与包身份双向核验。
- **验收：** 正确包可自动绑定；歧义、未激活、不兼容、身份不符或事实不足全部 fail closed。

### UDAS-PKG-008 — 厂商接入试点
- **状态：BLOCKED**
- **工作项：** 选择至少两家独立厂商/两种设备品类，提供 UIP/VES、固件、测试设备和接口人；完成配置、调试、问题修复、测试证据和 SDK 集成。
- **验收：** 不改通用协议解析核心，仅通过标准 Profile/模型/扩展包完成接入；两家独立设备端与多个 Controller 实际互通。

## 6. P1 — 安全与平台安全适配器

### UDAS-SEC-001 — PSA 平台安全证据矩阵补齐
- **状态：PARTIAL**
- **工作项：** 当前 coverage manifest 覆盖 13 vectors × 5 targets，但覆盖索引不代表行为测试；逐项补齐 Python/Kotlin/Android/iOS/C 的真实行为测试和平台限制。
- **验收：** 所有适用向量均有自动化执行证据；host-contract-only/out-of-scope 明确保留，不误报通过。

### UDAS-SEC-002 — Android/iOS 安全状态可信来源
- **状态：PARTIAL**
- **工作项：** 验证 Android Bond/加密/认证状态可用性和生命周期；iOS CoreBluetooth Bonding 明确不可见；区分链路加密、认证、Bonding 和应用授权。
- **验收：** 无状态推断；可信来源失效或无法读取时 fail closed；OS 版本差异有测试记录。

### UDAS-SEC-003 — 凭据、Principal 与应用授权
- **状态：TODO**
- **工作项：** 定义 Principal 生命周期、Credential Store、授权授予/撤销、设备所有权变更、凭据过期、恢复出厂和重连重新授权；密钥不进入普通日志/会话快照。
- **验收：** 完整授权正反向测试；安全存储和权限边界通过审查。

### UDAS-SEC-004 — PSA-011 Event 投递撤销边界
- **状态：PARTIAL**
- **工作项：** Python 已有编码前撤销回归测试；各宿主必须在发送/提交边界串行化撤销，或在发送前校验连接代际，处理已排队 Notification。
- **验收：** 撤销后不得发送尚未提交的受保护 Event；已进入 OS/Controller 队列的不可撤回边界明确记录。

### UDAS-SEC-005 — PSA-012 In-flight Operation 撤销/取消
- **状态：TODO**
- **工作项：** 定义权限撤销与已接受 Operation 的线性化边界、取消能力、提交点、不可取消操作、结果未知和审计语义。
- **验收：** 权限撤销竞态测试证明撤销后未提交副作用不会发生；已提交副作用的状态准确返回，不伪装取消成功。

### UDAS-SEC-006 — 安全测试与威胁建模
- **状态：TODO**
- **工作项：** 威胁建模、攻击面、信任边界、重放/洪泛/畸形帧/未授权资源/恶意 UIP/路径穿越/压缩炸弹/日志泄漏测试；外部安全评审。
- **验收：** 阻断级问题关闭；风险接受有负责人和期限；测试报告归档。

## 7. P1 — 一致性、互操作和性能证据

### UDAS-QA-001 — 共享黄金向量统一
- **状态：PARTIAL**
- **工作项：** 建立消息帧、TLV、值编码、分片、Protocol Info、资源请求/响应、Event、错误和安全向量的单一集合。
- **验收：** C/Python/Kotlin/Android/Swift/iOS/Studio 消费同一版本向量；向量变更有版本和审查。

### UDAS-QA-002 — 跨语言差分测试
- **状态：TODO**
- **工作项：** 自动对同一输入运行多实现，比较接受/拒绝、解析树、输出 bytes、错误码和 offset；生成最小反例。
- **验收：** CI 有差分任务；任何差异阻止合并，除非有明确规范豁免。

### UDAS-QA-003 — Fuzz / Property-based / Mutation Testing
- **状态：TODO**
- **工作项：** 对 C Codec、TLV、Schema、ZIP Loader、Fragment Reassembler、Resource Decoder 和 Studio HEX Parser 做模糊/属性/变异测试。
- **验收：** 固定预算持续运行；崩溃/超时/内存超限可复现；语料库归档。

### UDAS-QA-004 — Fake Backend 端到端测试
- **状态：PARTIAL**
- **工作项：** 统一 fake BLE backend，模拟 GATT、Protocol Info、Notify、MTU、分片、延迟、错误、断连和安全状态；覆盖 Studio 与各 SDK。
- **验收：** 可无硬件自动执行主要用户流程；所有仿真结果标识 SIMULATED。

### UDAS-QA-005 — 真实硬件互操作矩阵
- **状态：TODO**
- **工作项：** 建立 MCU/固件、BLE Controller、Android、iOS、Windows 设备矩阵；记录芯片、协议栈、固件、OS、手机/电脑、ATT MTU/write limit、连接参数和环境。
- **验收：** 至少一个设备端 + 两个独立 Controller 双向互操作；异常断连/恢复/事件/非幂等请求通过。

### UDAS-QA-006 — 性能、功耗和资源预算
- **状态：TODO**
- **工作项：** 测量 MCU Flash/RAM、最大重组缓存、CPU、吞吐、时延、Event 延迟、功耗、连接恢复；Studio 长时间日志/高频通知性能。
- **验收：** 各设备类别声明预算；测试数据可重复；超预算有明确拒绝或降级策略。

### UDAS-QA-007 — 一致性报告与认证等级
- **状态：TODO**
- **工作项：** 定义实现声明、Profile 声明、测试套件版本、证据等级、偏差、已知限制、认证流程和证书/报告生命周期。
- **验收：** 区分 Self-Test、Vendor Test、Interoperability Test、Formal Certification；无证据不得标记认证通过。

## 8. P2 — 发布、开发者体验与生态

### UDAS-REL-001 — 版本发布与兼容矩阵
- **状态：TODO**
- **工作项：** 为规范、Profile、Schema、SDK、UIP、Studio 建立独立版本和兼容矩阵；明确 breaking/non-breaking、弃用窗口、迁移工具和 LTS。
- **验收：** 每个 release 有版本清单、变更记录、迁移说明、兼容测试和回滚策略。

### UDAS-REL-002 — SDK 与 Studio 安装分发
- **状态：TODO**
- **工作项：** Python 包、Kotlin artifacts、Android library、Swift package、Studio 安装包的版本、签名、校验和、SBOM、下载渠道和升级策略。
- **验收：** 干净环境可安装；产物可校验；依赖漏洞扫描可追溯。

### UDAS-REL-003 — 开发者文档与示例项目
- **状态：PARTIAL**
- **工作项：** 完成从零接入教程、设备端最小实现、Android/iOS/Windows 控制端示例、Device Model/VES/UIP 样例、常见故障排查和 API 文档。
- **验收：** 外部开发者不依赖内部对话即可独立完成示例设备接入。

### UDAS-REL-004 — 贡献、问题和安全披露流程
- **状态：PARTIAL**
- **工作项：** 明确 Issue/PR 模板、规范提案流程、代码审查、测试要求、漏洞私密披露和维护者响应机制。
- **验收：** 外部贡献可复现、可评审、可追踪；安全问题不通过公开 Issue 泄露利用细节。

### UDAS-REL-005 — 厂商接入工具链和支持流程
- **状态：TODO**
- **工作项：** 厂商开发者包、UIP 模板、Profile 检查器、设备模拟器、测试报告、问题诊断包和接入 checklist。
- **验收：** 新设备接入主要工作收敛为 Profile/协议解析适配、Device Model/VES 配置和一致性测试，不需要重写平台通用协议层。

## 9. 建议执行顺序与依赖

### Sprint 0：先建立可信基线
1. UDAS-ST-002：等待并修复当前 HEAD CI。
2. UDAS-ST-001：统一 README 与状态文档。
3. UDAS-QA-001：盘点并统一共享向量。
4. UDAS-P0-001/002/003：核心注册表、CONTROL、结构/语义校验闭环。

### Sprint 1：完成 Studio 可用的单设备调试闭环
1. UDAS-ST-003/004/006：Windows BLE 连接、Bootstrap、分片稳定性。
2. UDAS-ST-007/008：Inspector 与 Timeline 完整联动。
3. UDAS-ST-010：标准 Draft 2020-12 Schema 验证。
4. UDAS-ST-009/011/012：资源请求、可信安全预检和 Operation 生命周期。
5. UDAS-ST-015/016/017：多会话持久化、脱敏和诊断中心。

### Sprint 2：把 Studio 从调试工具推进到可测试工作台
1. UDAS-ST-013/014：Event 管理与多设备。
2. UDAS-ST-018/019：测试执行器与测试库。
3. UDAS-ST-020/021/022：报告、模拟器和安全 Replay。
4. UDAS-ST-023/025：新手/专家模式和可用性。
5. UDAS-ST-024：安装包、签名和升级。

### Sprint 3：平台和厂商接入闭环
1. UDAS-P0-009/010：冻结 BLE Profile UUID 与分片参数（需评审和设备验证）。
2. UDAS-PL-004/005/006/007/008/009/010：平台端到端 Session。
3. UDAS-PKG-001/002/003/004/005/006/007：VES/UIP 与 Studio 导入导出、信任体系。
4. UDAS-SEC-001…006：平台安全与授权生命周期。
5. UDAS-PKG-008：两家厂商试点。

### Sprint 4：认证与正式发布
1. UDAS-QA-002/003/004/005/006：差分、Fuzz、仿真、真机、性能。
2. UDAS-QA-007：一致性/认证等级。
3. UDAS-P0-012：规范公开评审与冻结。
4. UDAS-REL-001…005：版本、分发、文档和生态。

## 10. 本轮明确不应误判为完成的事项

- 最新 HEAD 的六个 CI Job 仍处于 queued，尚无通过证据。
- Windows BLE 实现已提交代码，但尚无本轮 CI 通过证据及真实设备互操作证据。
- Android/iOS 连接级实现与 Swift 分片原语，不等于 Android/iOS 完整 UDAS Session 或真机互操作。
- Studio 的 Device Model 校验是初版结构/逻辑预验证，不是完整 JSON Schema Draft 2020-12 验证。
- Studio 资源安全预检当前采取 fail closed，不等于已具备可信平台安全状态、应用认证和凭据管理。
- Operation Instance ID 关联不等于完整 Operation 进度、取消和提交语义。
- Event 模型展示不等于通用 Event Subscribe/ACK/Replay 已实现。
- UIP Python CLI/SDK 实现不等于 Studio 图形化导入/导出、数字签名验证和厂商试点已完成。
- SQLite 单槽位快照不等于多会话管理、加密存储、脱敏和保留策略完成。
- 任何模拟器、Fake Backend、单元测试和 CI 结果都不能替代真实 BLE 硬件互操作或正式认证。

## 11. 任务台账维护规则

- 新发现工作先归入既有任务；确实无法归类时增加新 ID，不随意重排旧 ID。
- 每次状态变更必须写明证据：commit SHA、测试命令/CI run、测试环境、结果链接或报告路径。
- 任务完成必须同时更新本文件和对应专题文档；必要时更新 README 导航。
- BLOCKED 项必须注明阻塞方、需要的决策/硬件/资料及解除条件。
- 每次发布前重新盘点本文件，不以对话中的“ok”代替代码、测试和验收。
