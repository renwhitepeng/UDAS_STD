# UDAS Studio 产品需求与技术架构规范

**文档标识：** UDAS-STUDIO  
**版本：** 0.1.0-draft.1  
**状态：** Product Architecture Proposal — Public Review, Not Frozen  
**适用仓库：** UDAS_STD  
**产品定位：** UDAS 官方开发、调试、诊断与一致性测试工作台

---

## 1. 产品目标与边界

UDAS Studio 面向设备厂商、固件/SDK 开发人员、测试人员和标准维护人员，提供统一的桌面工作台，覆盖设备连接、原始报文观察、协议解析、资源交互、异常诊断、自动化测试和证据报告。

核心目标：
1. 降低厂商理解和实现 UDAS 的成本；
2. 从实际传输字节追踪到协议字段、资源语义和可观测执行结果；
3. 将手工调试保存为可复现会话，并转为自动化回归用例；
4. 复用 UDAS 标准仓库的协议定义、SDK、机器可读注册表和测试向量；
5. 明确区分离线解析、模拟测试、参考实现测试、真实 BLE 互操作和正式认证。

Studio 是标准的配套开发工具，不是协议规范本身，也不授予认证。Studio 不得自行创造或覆盖核心协议字段、消息类型、CONTROL_OPCODE、Field ID、错误码、资源语义或厂商扩展定义。

## 2. 成熟产品参考与借鉴边界

采用组合式借鉴，不复制单一产品：

| 参考产品 | 借鉴范围 | 不照搬的部分 |
|---|---|---|
| Nordic nRF Connect for Desktop | BLE 扫描、连接、GATT 服务/特征浏览、读写和通知调试 | Nordic 专有设备工作流 |
| Wireshark | 报文列表、协议分层解析树、原始字节视图、过滤和离线分析 | 通用网络协议 dissector 的全部复杂度 |
| Bluetooth SIG PTS | 测试套件、测试用例执行、结果与一致性证据 | Bluetooth 规范测试本身；UDAS 测试不能冒充 PTS |
| Saleae Logic 2 | 时间轴、解码结果定位、采集与分析工作流 | 依赖专用逻辑分析硬件的功能 |

官方参考入口：
- Nordic nRF Connect: https://www.nordicsemi.com/Products/Development-tools/nRF-Connect-for-Desktop
- Wireshark: https://www.wireshark.org/
- Bluetooth PTS: https://www.bluetooth.com/develop-with-bluetooth/qualification-listing/
- Saleae Logic 2: https://www.saleae.com/pages/downloads

## 3. 用户角色与典型任务

| 角色 | 主要任务 |
|---|---|
| 设备厂商固件工程师 | 连接设备、检查 GATT、发送/接收 HEX、解析错误、验证厂商 VES |
| SDK/平台工程师 | 检查协议编解码、事务关联、分片、重连和平台诊断 |
| 测试工程师 | 执行 Golden Vector、负向、边界、安全和回归测试 |
| 标准维护人员 | 检查跨实现差异、更新注册表/测试向量、审阅测试证据 |

典型工作流：选择适配器 → 扫描/连接 → 发现 UDAS Profile → 读取 Protocol Info → 载入 Device Model/VES → 观察实时交互 → 定位异常 → 保存会话 → 生成测试用例 → 回归执行 → 导出报告。

## 4. 产品功能需求

### 4.1 设备连接与传输观察

- BLE 扫描、过滤、连接、断开、重连；
- GATT Service/Characteristic 浏览；
- MTU、连接状态、Notify/Indicate 订阅状态；
- Control Point Write 与 Data Notification 原始字节观察；
- 每次平台操作保留平台原始错误和时间戳；
- 连接生命周期与 UDAS Session 生命周期分开展示。

第一阶段先支持 Windows 桌面 BLE；其他平台通过 Transport Adapter 扩展。平台能力必须如实标记，不能把系统未公开的 SMP 加密/认证状态伪装成已知值。

### 4.2 协议报文分析器（Protocol Inspector）

每条接收/发送记录至少提供三种同步视图：

1. **HEX / Bytes：** 原始字节，按偏移显示；可复制、搜索和导出；
2. **Protocol Tree：** 根据当前协议定义解析 Header、Message Type、Transaction ID、TLV、分片头和嵌套资源 Schema；
3. **Semantic View：** 关联 Device Model/VES，展示 Property、Operation、Event 和业务参数。

要求：
- HEX 是原始证据；解析失败时仍必须保留原始字节；
- 点击字段可定位字节偏移、长度、字节序、原始值和解码值；
- 字段显示名称、Field ID、关键位、Schema 来源和规范版本；
- 明确区分 Message Type、CONTROL_OPCODE、Field ID、Resource ID，禁止混为“命令码”；
- 多字节字段按协议规定的小端序解释；
- 对未冻结条款标记 Proposal/Unverified，不得暗示已冻结；
- HEX 输入支持偶数位、合法字符、长度上限和 MTU/分片校验。

### 4.3 交互追踪（Interaction Trace）

按一次逻辑交互建立可关联时间线：
- API/资源请求创建；
- Schema 验证与安全策略检查；
- 消息编码；
- BLE 分片和 GATT 写入；
- 对端接收/解析（仅在对端提供 trace 时可见）；
- 资源 Handler 执行（仅在对端提供 trace 时可见）；
- Response/Event 接收；
- Transaction ID 关联；
- 解码和结果交付；
- 超时、取消、断连或结果未知。

每个 Trace Event 包含：timestamp、monotonic_timestamp、direction、layer、connection_id、session_generation、transaction_id（适用时）、transfer_id（适用时）、event_type、raw_bytes_ref、decoded_fields、duration、result、error、source（host/device/simulator/imported）。

必须区分“本机观测”与“设备端上报”。主机仅看到 GATT Write 成功，不能声称设备已执行；ATT Write Response 不等于 UDAS Response；缺少设备端 trace 时，不得虚构设备内部解析/Handler 阶段。

### 4.4 资源模型浏览与交互

- Device Identity、Capability、Property、Operation、Event 浏览；
- VES 加载、Schema 校验和语义校验；
- Property Read/Write、Operation Invoke、Event Subscribe；
- 根据资源 Schema 自动生成输入表单和协议请求；
- 显示请求/响应原始 HEX、结构化值、错误域/码和耗时；
- 厂商扩展以命名空间、来源和版本标识，不进入核心注册表。

### 4.5 异常诊断与容错观察

统一分类：TRANSPORT、PROFILE、PROTOCOL、FRAMING、FRAGMENTATION、SESSION、RESOURCE、SECURITY、DEVICE、LOCAL_RUNTIME。

每条诊断至少显示：
- 发生层、时间、关联 Trace/Transaction；
- 本地错误类别、线上 UDAS Error Domain/Code（如有）；
- 平台原始错误（如有）；
- 原始报文及解析位置；
- 已采取动作：无动作、重试、重新订阅、断开、重新连接、清理会话等；
- 动作结果和最终状态。

重试策略必须遵循 UDAS 幂等性和操作语义：
- 不得盲目重发非幂等 Operation；
- Transaction ID 不是跨会话幂等键；
- Request Token 只在资源明确声明时使用；
- 超时后可能是 RESULT_UNKNOWN，不能将“未收到响应”误报为“设备未执行”；
- 自动恢复动作必须可配置、可审计，破坏性动作需用户确认。

### 4.6 日志、会话保存与回放

日志类型：Transport、Protocol、Interaction、Resource、Security、Error、System、Test。

要求：
- 实时流、级别过滤、设备/会话/事务/命令筛选；
- 结构化事件与原始字节双存储；
- 可配置保留策略、滚动文件和容量上限；
- 凭据、令牌、密钥和敏感载荷默认脱敏；
- 导出包含 schema_version、tool_version、protocol_spec_version、platform、device/firmware metadata；
- 离线回放只重建观测，不向真实设备发送；
- 真实设备重放必须有单独入口、显示潜在副作用并要求确认；
- 回放数据标记为 Replay，不与 Live 设备记录混淆。

### 4.7 一致性与安全测试

测试类型：
- 编解码 Golden Vectors；
- 正向/负向/边界报文；
- TLV、嵌套 Schema 和分片重组；
- Transaction ID、并发、超时、断连和重连；
- 资源语义、错误码与版本兼容；
- 安全拒绝、撤销、过期和重放；
- 模糊测试和资源上限测试；
- 真机 BLE 互操作测试（单独标记环境与设备矩阵）。

测试结果状态：PASS、FAIL、BLOCKED、NOT_APPLICABLE、NOT_RUN。每项结果保存输入向量、期望结果、实际结果、原始字节、Trace、环境元数据和工具版本。

不得将模拟器通过、单元测试通过或本机协议解析通过标记为跨厂商互操作通过或正式认证。

### 4.8 设备模拟器（后续阶段）

加载 Device Model/VES，模拟 Property/Operation/Event、延迟、错误码、断连和畸形响应。模拟器输出必须带 Simulator 来源标识，不得冒充真实设备。

### 4.9 报告

导出 JSON（机器可读证据）、HTML（可浏览报告）；PDF 作为后续能力。报告至少包含测试摘要、环境、设备/固件/SDK 版本、规范版本、测试套件版本、结果明细、失败证据、已知限制和结论边界。

## 5. 核心界面信息架构

主导航：
1. Devices
2. Inspector
3. Interactions
4. Resources
5. Tests
6. Simulator（后续）
7. Logs
8. Reports

建议 IDE 风格主窗口：
- 左侧：设备、连接、服务和资源树；
- 中间：当前工作区（设备连接/报文/资源/测试）；
- 右侧：选中字段、资源 Schema 或诊断详情；
- 底部：实时日志、错误、测试输出；
- Inspector：上方报文列表，中部协议树，下方 HEX 字节；支持字段与字节双向定位；
- Interaction Timeline：按时间显示主机可观测事件和设备上报事件，来源标识必须可区分。

所有主要区域支持复制、搜索、导出；窗口布局可保存。

## 6. 技术架构

### 6.1 推荐技术基线

- Desktop Shell：Tauri 2；
- UI：React + TypeScript；
- Native Host：Rust；
- Protocol/Test Core：优先复用并封装 UDAS 已有 C/Python/Kotlin/Swift 参考实现与机器可读定义；
- BLE Transport：Rust Host 中的平台适配接口，Windows 首发；
- Storage：SQLite（会话索引/元数据）+ 有界原始日志文件；
- Test Definition：版本化 JSON + JSON Schema；
- Report：JSON + 静态 HTML，PDF 后续评估。

以上是技术提案，不是已实现能力。不得在 UI 层重复实现第二套协议解析器。

### 6.2 分层

1. Presentation：页面、字段视图、时间线、报告；
2. Application Services：设备工作区、Trace、日志、测试编排；
3. UDAS Core Bridge：协议编解码、注册表、Schema、事务语义；
4. Test Engine：向量加载、执行、断言、证据收集；
5. Transport Adapter：BLE GATT、模拟传输、文件导入；
6. Persistence：SQLite 索引、日志文件、会话包；
7. Extension Provider：VES、设备模型、厂商自定义解析展示。

### 6.3 模块接口草案

以下是 Studio 内部接口草案，不是 UDAS 线缆规范：

- TransportAdapter：scan、connect、discover、read、write、subscribe、disconnect；
- ProtocolEngine：decodeFrame、encodeMessage、inspectBytes；
- TraceStore：append、query、exportSession；
- TestEngine：loadSuite、runCase、runSuite。

接口必须与现有 SDK 接口及平台异步/生命周期约束核对。所有原始输入输出均使用 byte buffer，不以 HEX 文本作为底层传输 API。

## 7. 测试用例格式草案

测试定义使用版本化 JSON。示例仅定义工具执行语义，不预设未冻结线缆字段：

    {
      "suite_id": "udas.core.codec.smoke",
      "suite_version": "0.1.0",
      "protocol_spec_version": "1.0.0-draft.1",
      "cases": [{
        "case_id": "decode.valid.request.example",
        "title": "Decode a valid request vector",
        "kind": "golden_vector",
        "target": "protocol_engine",
        "input": {"source": "tests/vectors/example-request.json"},
        "assertions": [
          {"type": "decode_success"},
          {"type": "field_equals", "path": "message_type", "value": "REQUEST"}
        ],
        "evidence": ["raw_bytes", "decoded_tree", "duration"]
      }]
    }

测试断言必须可机器执行；用例必须声明目标能力和前置条件。缺少硬件/权限/平台能力时返回 BLOCKED 或 NOT_APPLICABLE，不得伪造 PASS。

## 8. 日志与会话数据模型

TraceEvent 最小字段：
- event_id、session_id、timestamp_utc、monotonic_ns；
- source、layer、direction、event_type；
- connection_id、session_generation；
- transaction_id、transfer_id（可空）；
- raw_bytes_ref、decoded_json；
- duration_ns、status、error_domain、error_code；
- platform_error、diagnostic_message、action_taken。

原始字节按不可变记录保存；解析结果可随新版本解析器重新生成，并记录 parser_version。不得用重新解析后的字段覆盖原始字节证据。

## 9. 安全与隐私

- 不记录密钥、认证凭据和完整访问令牌；
- 敏感资源载荷支持字段级脱敏；
- 导出前显示脱敏预览；
- 会话文件加密存储作为待评估能力；
- 真实设备重放、写操作和破坏性操作需显式确认；
- 不可信 VES、测试套件和导入会话必须进行 Schema/大小/路径校验；
- 日志和测试运行均设置时间、内存、文件大小和并发上限。

## 10. 版本与标准来源治理

Studio 必须记录并显示：
- UDAS Core Specification 版本；
- BLE Profile / Message Framing / Registry 版本及成熟度；
- VES Schema 版本；
- 测试向量/测试套件版本；
- Protocol Engine 版本；
- Studio 版本。

标准定义应通过受版本控制的机器可读文件或生成产物进入 Studio。禁止 UI 内硬编码另一份命令码、Field ID 或错误码注册表。若标准与本地缓存不一致，明确提示版本差异，不静默混用。

## 11. 分期实施计划

### Phase 0 — 规范与接口基线
- 确认产品范围、平台支持矩阵和术语；
- 梳理现有 C/Python/Kotlin/Swift codec、SDK、vectors；
- 定义 Protocol Engine Bridge、Transport Adapter、TraceEvent 和 Session 格式；
- 建立架构决策记录与风险清单。

### Phase 1 — Windows 调试 MVP
- Tauri 2 + React/TypeScript + Rust 桌面骨架；
- Windows BLE scan/connect/GATT discovery；
- 原始 HEX 收发和原始字节保存；
- 接入 UDAS 协议解析器，展示 Header/TLV/错误；
- 设备连接状态、Request/Response/Transaction ID 关联；
- 实时日志、筛选、会话导出；
- 使用现有 Golden Vectors 做离线解析验证。

**Phase 1 验收：** 能连接一个真实 UDAS 测试设备；能显示 GATT 信息；能观察 Write/Notification 原始字节；能对可识别报文展示协议树；畸形/未知报文不导致 Studio 崩溃；可导出包含原始字节和时间戳的会话记录。若无真实设备，标记为模拟/离线验收，不宣称完成真实 BLE MVP。

### Phase 2 — 交互、诊断与自动化
- Interaction Timeline；
- VES/Device Model 浏览和资源交互；
- 错误分类、超时和安全诊断；
- Golden Vector、负向、边界和安全测试执行；
- 自动化报告与回归。

### Phase 3 — 厂商完整工作台
- 设备模拟器；
- 离线回放和受控真实设备重放；
- 模糊测试、长稳测试；
- 插件/厂商扩展解析；
- HTML/PDF 报告、厂商接入包和证据归档。

## 12. 非目标与禁止误导

- 不替代 Bluetooth SIG PTS；
- 不代替厂商硬件、RF、功耗或 EMC 测试；
- 不把 GATT Write 成功解释为 UDAS 操作成功；
- 不把单元测试/模拟器测试解释为真实互操作；
- 不把未冻结提案字段显示为最终规范；
- 不为方便 UI 而改变标准线缆语义；
- 不将厂商业务功能提升为 UDAS 核心命令。

## 13. 主要风险与待决策项

1. Windows BLE API/权限和 Tauri Rust 插件成熟度需原型验证；
2. C codec 是否作为统一可移植核心，或通过稳定 FFI/JSON bridge 暴露，需基准测试；
3. Python 测试引擎与桌面分发、隔离运行的打包方式需验证；
4. 对端设备内部 trace 需要定义可选诊断接口，缺失时只能呈现主机观测；
5. 会话文件加密、脱敏策略和导出格式需安全评审；
6. macOS/Linux 支持矩阵在 Windows MVP 后确定；
7. 真实 BLE 设备、适配器和固件测试资源尚需落实。

## 14. 产品成熟度声明

本文件是 UDAS Studio 产品与技术架构提案，不表示 Studio 已有可运行客户端。Phase 1 的实现、打包、真实 BLE 测试和验收均未完成前，不得宣称 Studio 已交付。UDAS 核心协议及其多个子规范当前仍包含 Proposal/Not Frozen 条款，Studio 必须显式呈现对应成熟度。
