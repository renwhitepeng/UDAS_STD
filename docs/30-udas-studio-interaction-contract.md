# UDAS Studio 页面交互契约

**文档标识：** UDAS-STUDIO-INTERACTION-CONTRACT  
**版本：** 0.1.0-draft.1  
**状态：** Product Design Proposal — Not Frozen  
**关联：** docs/28-udas-studio-specification.md、docs/29-udas-studio-wireframes.md

## 1. 目的与范围

本文将低保真线框转化为可实现、可测试的页面交互契约。定义用户动作、应用服务调用、状态变化、可观测事件、失败反馈和验收条件。

本文不规定 React 组件的具体代码，不替代 UDAS 协议规范，也不允许 UI 绕过应用服务直接编码/发送协议报文。

## 2. 交互架构边界

所有用户动作采用以下链路：

```text
User Action
   ↓
UI Command / Input Validation
   ↓
Application Use Case
   ↓
Domain Service (UDAS Core / Resource / Test)
   ↓
Port Interface
   ↓
Adapter (BLE / File / Simulator / Persistence)
   ↓
Result + Domain Events
   ↓
UI State Update + Structured Log
```

约束：
- UI 不直接调用 BLE API、协议 Encoder/Decoder 或数据库。
- UI 不维护独立的协议字段、Opcode、错误码、资源语义注册表。
- 所有异步操作必须有 operation/task ID；可取消的任务必须定义取消语义。
- 页面卸载不能自动取消仍需保存证据的后台采集或测试任务。
- 应用服务返回结构化结果，不以异常字符串作为唯一错误接口。
- 原始字节和原始平台错误作为证据保留；敏感凭据必须在进入日志前脱敏。
- 每个动作都要区分“命令已提交”“传输已完成”“UDAS 业务结果已确认”。

## 3. 统一交互结果模型

建议统一使用如下逻辑结构（具体语言类型由实现层定义）：

```json
{
  "operation_id": "op-...",
  "status": "SUCCEEDED",
  "started_at": "2026-12-14T10:00:00Z",
  "completed_at": "2026-12-14T10:00:01Z",
  "target": {
    "device_id": "device-local-id",
    "connection_generation": 4,
    "transaction_id": 18
  },
  "result": {},
  "diagnostics": [],
  "evidence_refs": []
}
```

状态枚举：
- `PENDING`：已创建，尚未开始。
- `RUNNING`：正在执行。
- `SUCCEEDED`：操作定义的成功条件已满足。
- `FAILED`：已确定失败。
- `CANCELLED`：取消已生效。
- `TIMED_OUT`：操作自身超时；若远端副作用无法确定，业务结果另标 `RESULT_UNKNOWN`。
- `BLOCKED`：前置条件不足，未执行。
- `PARTIAL`：部分步骤完成，整体未完成。

所有状态必须可由 UI 文本表达，不可只用颜色表达。

## 4. 全局动作契约

| 动作 | 前置条件 | 应用服务 | 成功反馈 | 失败/边界 |
|---|---|---|---|---|
| 扫描 | 平台 BLE 可用、权限满足 | ScanDevices | 设备列表与扫描会话 | 权限不足、蓝牙关闭、扫描超时分开显示 |
| 停止扫描 | 存在活动扫描 | StopScan | 扫描停止，结果保留 | 已结束时为无副作用操作 |
| 连接 | 选中可连接设备 | ConnectDevice | 连接阶段和会话 ID | 区分连接、服务发现、特征发现、订阅阶段失败 |
| 断开 | 存在连接 | DisconnectDevice | 连接关闭、会话归档 | 在途事务标记，不假设远端操作已回滚 |
| 刷新 GATT | 已连接 | DiscoverGatt | 服务/特征树更新 | 失败保留上一次结果并标记过期 |
| 导入文件 | 文件可读、格式可识别 | ImportArtifact | 导入摘要与来源 | 不可信文件不得自动执行 |
| 导出会话 | 会话存在 | ExportSession | 导出位置、脱敏摘要 | 磁盘空间不足、权限、脱敏失败 |
| 全局搜索 | 输入非空 | SearchWorkspace | 结果按类型分组 | 无结果提示，不视为错误 |

### 4.1 连接状态机

```text
DISCONNECTED
   ↓ Connect
CONNECTING
   ↓
DISCOVERING_SERVICES
   ↓
DISCOVERING_CHARACTERISTICS
   ↓
SUBSCRIBING
   ↓
READY
   ├─ Disconnect → DISCONNECTED
   ├─ Link Lost → DISCONNECTED (reason=LINK_LOST)
   └─ Profile Error → CONNECTED_LIMITED
```

`CONNECTED_LIMITED` 表示底层连接存在，但 UDAS 所需 Profile/通道未全部可用。必须按能力禁用相关动作，不能显示为完全就绪。

连接代际（generation）每次新连接递增。所有请求、异步回调、订阅和安全上下文必须绑定 generation；旧代际的迟到回调不得更新新会话 UI。

## 5. 页面级动作契约

### 5.1 Devices

| 用户动作 | 输入 | 结果 | 必须记录 |
|---|---|---|---|
| 扫描 | 扫描时长、过滤条件 | ScanSession + DeviceFound 列表 | 权限、适配器状态、扫描开始/结束 |
| 连接 | Device ID | ConnectionSession | 阶段、平台错误、generation |
| 查看 GATT | Connection ID | 服务与特征树 | 发现时间、属性、UUID |
| 读取特征 | Characteristic ID | 原始字节 | 方向、长度、平台返回码 |
| 写入特征 | Characteristic ID、Bytes、Write Type | 写入结果 | 原始字节、写类型、ATT 结果 |
| 订阅通知 | Characteristic ID | Subscription State | CCCD/平台结果、订阅状态变化 |
| 断开 | Connection ID | Disconnected | 在途事务、断连原因、generation |

GATT 原始写入属于专家调试动作，默认不替代 UDAS 资源交互。真实设备写入前展示目标特征、字节长度和副作用提示。

### 5.2 Inspector

| 用户动作 | 输入 | 结果 | 必须记录 |
|---|---|---|---|
| 选择报文 | Packet ID | 更新三视图 | 选择事件可不进入默认持久化日志 |
| 选择协议字段 | Node ID | HEX 对应区间高亮 | 字段路径、offset、length |
| 选择 HEX 区间 | Byte Range | 尝试反向映射字段 | 原始区间、映射结果 |
| 过滤报文 | Filter Expression | 列表过滤 | 过滤条件可随工作区保存 |
| 导入捕获文件 | File | 离线 Packet Stream | 文件哈希、来源、导入时间 |
| 保存为向量 | Packet/Expected Data | Golden Vector 草稿 | 向量来源和人工确认状态 |
| 发送到草稿 | Packet ID | Request Draft | 明确不自动发送 |

解析结果模型必须包含 parser version、profile version、解析状态和 diagnostics。Parser 失败不得丢弃原始字节。

### 5.3 Interactions

| 用户动作 | 输入 | 结果 | 必须记录 |
|---|---|---|---|
| 选择资源 | Resource ID | Resource Definition | 模型/VES 来源和版本 |
| 选择操作 | Read/Write/Invoke/Subscribe | 参数 Schema | 资源访问条件 |
| 编辑参数 | Schema 约束值 | Draft | 值变更，不记录敏感字段明文 |
| 校验 | Draft | Validation Result | 规则、路径、错误 |
| 生成请求 | Valid Draft | Encoded Request Preview | 编码器版本、原始字节 |
| 发送请求 | 目标、预览、确认 | Transaction | generation、TxID、发送结果 |
| 取消请求 | Operation ID | Cancel Result | 取消发生阶段 |
| 查看结果 | Transaction ID | Timeline + Evidence | 各阶段时间戳和来源 |

发送必须经过以下检查：
1. 目标设备仍处于预期连接代际；
2. 资源和参数通过 Schema/语义校验；
3. 当前安全上下文满足资源策略；
4. 用户确认的目标与实际发送目标一致；
5. TxID/去重策略符合协议约束；
6. 非幂等动作的重试策略已明确。

取消不能被解释为远端回滚。若请求已经发送，取消结果可能是 `CANCEL_REQUESTED` 或 `RESULT_UNKNOWN`。

### 5.4 Resources

| 用户动作 | 输入 | 结果 | 必须记录 |
|---|---|---|---|
| 读取模型 | Device Session | Device Model Artifact | 设备、版本、读取时间 |
| 导入模型 | File | Imported Model | 哈希、来源 |
| 导入 VES | File/Package | VES Artifact | 包版本、厂商标识、哈希 |
| 校验 | Model + VES | Validation Report | Validator 版本、错误列表 |
| 查看资源 | Resource ID | Definition Detail | Schema 路径和来源 |
| 比较版本 | 两个 Artifact | Diff | 兼容性变化和删除项 |

导入不可信模型/VES 仅进行解析和校验，不加载可执行代码。扩展执行能力必须通过单独的受信任插件机制治理。

### 5.5 Tests

| 用户动作 | 输入 | 结果 | 必须记录 |
|---|---|---|---|
| 选择套件 | Suite ID/Version | Suite Detail | 套件来源、版本 |
| 配置目标 | Offline/Simulator/Real Device | Run Config | 目标类别和设备标识 |
| 预检 | Run Config | Preflight Result | 缺失条件 |
| 运行 | Preflight Passed | Test Run | 每个 Case 的状态与证据 |
| 停止 | Test Run ID | Stop Result | 停止时未完成用例 |
| 重跑失败用例 | Case IDs | New Test Run | 与原运行的关联 |
| 导出报告 | Run ID | Report Artifact | 报告版本、证据等级、脱敏结果 |

运行状态和测试用例状态分离。测试用例状态只允许：
`PASS`、`FAIL`、`BLOCKED`、`NOT_APPLICABLE`、`NOT_RUN`。

### 5.6 Logs 与 Reports

- 日志过滤是视图状态；暂停视图不得停止底层采集。
- 停止采集必须显式确认，并记录停止时间、原因和丢弃计数。
- 导出前先生成脱敏预览；脱敏失败时阻止导出。
- 报告必须绑定 Test Run、Suite Version、UDAS Profile/Protocol Version、Parser/SDK Version、目标类型、设备/固件（可获得时）和证据引用。
- 报告不可编辑测试结果；人工备注必须作为独立字段并保留作者和时间。

## 6. 统一诊断模型

每条诊断至少包含：

```json
{
  "diagnostic_id": "diag-...",
  "domain": "PROTOCOL",
  "code": "FRAME_MALFORMED",
  "severity": "ERROR",
  "stage": "DECODE",
  "message": "Frame length is inconsistent",
  "target_ref": "packet-...",
  "retryable": false,
  "evidence_refs": ["packet-..."],
  "suggested_actions": ["Inspect frame length and TLV boundaries"]
}
```

诊断域：
`TRANSPORT`、`PROFILE`、`PROTOCOL`、`FRAMING`、`FRAGMENTATION`、`SESSION`、`RESOURCE`、`SECURITY`、`DEVICE`、`LOCAL_RUNTIME`、`STORAGE`、`TEST`。

severity：
`INFO`、`WARNING`、`ERROR`、`FATAL`。

retryable 仅表达技术上是否允许重试，不代表重试一定安全。非幂等资源动作必须结合资源定义和当前事务状态决定。

## 7. 事件、日志与追踪关联

统一事件至少包含：
- event_id、timestamp_monotonic、timestamp_wall；
- event_type、source（HOST/DEVICE/SIMULATOR/IMPORTED）；
- device_id、connection_id、connection_generation、session_id；
- operation_id、transaction_id、packet_id（可空）；
- correlation_id、causation_id（可空）；
- severity、payload_ref、diagnostic_refs。

Host 观测和 Device Trace 必须使用不同 source。时间戳无法校准时，不得把不同设备时钟的事件伪装成精确全序；应显示时钟来源和不确定性。

## 8. 安全与隐私交互要求

- Token、密钥、密码、凭据原文不得进入普通日志、错误消息、报告或导出包。
- 安全拒绝显示缺失的安全条件和规范错误码，不显示秘密材料。
- 不提供绕过认证、加密、授权或 Bonding 的“一键忽略”。
- 真实设备发送、异常注入、破坏性测试、设备重置需明确标记并二次确认。
- 离线导入、回放和模拟器操作默认不访问真实设备。
- 真实设备重放是独立危险操作，必须重新校验目标、连接代际、资源副作用和幂等性。

## 9. 自动化验收

每个页面动作必须至少有：
1. 成功路径测试；
2. 前置条件不足测试；
3. 适配器失败测试；
4. 取消/断连/过期回调测试（适用时）；
5. 日志和证据关联测试；
6. 敏感信息脱敏测试（涉及数据导出时）。

关键并发测试：
- 旧连接 generation 的迟到通知不能更新新会话；
- 断连与请求发送竞争时，不得把未知结果伪装成成功；
- 凭据撤销与在途安全快照竞争时，旧上下文不能重新绑定；
- 停止采集后不能继续静默写入；
- UI 暂停日志视图不能影响后台采集；
- 取消测试任务后，未完成用例状态必须准确。

## 10. 实施顺序

1. 先定义领域状态和统一诊断/事件模型；
2. 实现 Devices、Inspector、Logs 的应用服务契约；
3. 接入 BLE Adapter 和现有 UDAS Core；
4. 建立 Interaction Transaction 模型；
5. 实现 Resources、Tests、Reports；
6. 再加入 Simulator 和 Integration Package 导出入口。

本文件为开发契约提案。字段和状态枚举在进入 SDK/API 稳定版本前仍需结合核心协议注册表进行一致性审查。
