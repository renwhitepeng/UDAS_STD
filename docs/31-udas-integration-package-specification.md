# UDAS Integration Package 规范（提案）

**文档标识：** UDAS-INTEGRATION-PACKAGE  
**版本：** 0.1.0-draft.1  
**状态：** Product / Ecosystem Proposal — Not Frozen  
**关联：** UDAS Studio、UDAS-VES、Device Model、UDAS SDK

## 1. 目标

UDAS Integration Package（简称 UIP）是厂商设备完成 UDAS 描述、调试和验证后，交付给集成端的标准化、可校验、可版本管理的集成包。

核心目标：
- 厂商在 UDAS Studio 中完成设备模型、VES、GATT 映射和测试；
- Studio 导出一个可校验的 Integration Package；
- 集成端通过 UDAS Integration SDK 加载该包；
- SDK 复用统一协议解析、模型解析、资源访问和事件订阅能力；
- 集成端只在必要时实现特定平台 Transport Adapter 或厂商专属扩展，不为每个设备重复编写协议解析器。

**重要边界：** UIP 不是可执行固件，不是设备驱动二进制，也不保证任何设备在所有平台上天然可互操作。包的有效性、测试证据和运行环境兼容性必须分别判断。

## 2. 设计原则

1. **描述优先，代码可选且受控。** Device Model、VES、Profile、映射和配置以机器可读数据为主。
2. **协议核心统一。** UIP 不得重新定义核心帧格式、字段编号、控制操作和错误码。
3. **厂商扩展隔离。** 厂商业务语义放在 VES namespace 下，不污染 UDAS Core。
4. **可验证。** 所有文件有路径、媒体类型、大小和 SHA-256；包结构可离线验证。
5. **可追溯。** 明确厂商、产品型号、固件范围、UDAS Profile、SDK 兼容范围和测试环境。
6. **证据分级。** 静态校验、离线向量、模拟器、真机互操作、第三方认证不得混为一谈。
7. **安全默认。** 未签名包可在明确提示下用于离线审查；生产加载策略可要求签名信任。
8. **可增量升级。** 包版本与 Device Model、VES、Profile、SDK 版本分别管理。
9. **可重现。** 相同输入、工具版本和配置应可追溯到相同的构建记录。
10. **最小权限。** 描述包不得携带任意可执行脚本或要求宿主开放不必要权限。

## 3. 包内容布局

建议以 ZIP 容器作为首期封装格式，文件扩展名 `.uip`。容器内部采用 UTF-8 路径和 JSON 文档：

```text
vendor-product.uip
├── manifest.json
├── device-model/
│   └── device-model.json
├── vendor-extensions/
│   └── vendor-extension-package.json
├── protocol/
│   ├── profile.json
│   └── gatt-mapping.json
├── integration/
│   ├── defaults.json
│   └── compatibility.json
├── tests/
│   ├── test-suite.json
│   └── results/
│       └── test-run-summary.json
├── evidence/
│   ├── evidence-index.json
│   └── diagnostics/
│       └── sanitized-session.json
├── schemas/
│   └── package-local-schema.json (可选)
└── signatures/
    └── manifest.sig (可选，按信任策略要求)
```

### 3.1 文件角色

| 文件 | 必需 | 说明 |
|---|---:|---|
| manifest.json | 是 | 包身份、版本、文件清单、兼容性入口 |
| device-model/device-model.json | 是 | 设备及资源模型 |
| vendor-extensions/vendor-extension-package.json | 条件必需 | 存在厂商业务扩展时必需 |
| protocol/profile.json | 是 | UDAS Profile 和协议版本约束 |
| protocol/gatt-mapping.json | BLE 包必需 | UDAS 服务/特征与承载映射 |
| integration/defaults.json | 是 | 集成默认值和可选配置 |
| integration/compatibility.json | 是 | SDK、平台和固件兼容范围 |
| tests/test-suite.json | 推荐 | 可执行测试套件引用或声明 |
| tests/results/test-run-summary.json | 推荐 | Studio 生成的测试摘要 |
| evidence/evidence-index.json | 推荐 | 证据目录及完整性信息 |
| evidence/diagnostics/* | 可选 | 已脱敏的会话和诊断材料 |
| signatures/manifest.sig | 策略决定 | 包签名或签名封装元数据 |

UIP 不允许包含私钥、设备用户凭据、完整访问 Token、生产环境秘密或未经许可的用户数据。

## 4. Manifest 结构

以下为提案示例，最终 Schema 需独立版本化：

```json
{
  "format": "UDAS-UIP",
  "format_version": "0.1.0",
  "package_id": "com.example.vendor.product-x",
  "package_version": "1.0.0",
  "created_at": "2026-12-14T10:00:00Z",
  "publisher": {
    "vendor_id": "com.example.vendor",
    "vendor_name": "Example Vendor",
    "contact": "support@example.invalid"
  },
  "product": {
    "product_id": "product-x",
    "product_name": "Product X",
    "category": "lighting",
    "model_numbers": ["X100", "X110"],
    "firmware_compatibility": ">=1.2.0 <2.0.0"
  },
  "udas": {
    "profile_id": "org.udas.ble",
    "profile_version": "1.0",
    "protocol_version": "1.0",
    "resource_model_version": "1.0",
    "ves_spec_version": "0.3.0-draft.4"
  },
  "sdk_compatibility": {
    "minimum_sdk_version": "0.1.0",
    "maximum_sdk_exclusive": null
  },
  "entrypoints": {
    "device_model": "device-model/device-model.json",
    "vendor_extension": "vendor-extensions/vendor-extension-package.json",
    "protocol_profile": "protocol/profile.json",
    "gatt_mapping": "protocol/gatt-mapping.json",
    "integration_defaults": "integration/defaults.json",
    "compatibility": "integration/compatibility.json"
  },
  "artifacts": [
    {
      "path": "device-model/device-model.json",
      "media_type": "application/json",
      "size": 2048,
      "sha256": "REPLACE_WITH_64_HEX_SHA256"
    }
  ],
  "build": {
    "tool": "UDAS Studio",
    "tool_version": "0.1.0",
    "validator_version": "0.1.0",
    "source_revision": "optional-source-revision"
  },
  "trust": {
    "signature_required": false,
    "signing_key_id": null
  }
}
```

示例中的哈希、版本和标识为说明性占位数据，不构成真实发布包。

### 4.1 Manifest 规则

- `format` 固定为 `UDAS-UIP`。
- `format_version` 表示 UIP 容器/manifest 结构版本，与 `package_version` 分离。
- `package_id` 全局稳定；同一厂商产品系列可有不同 package ID。
- `package_version` 遵循 SemVer；破坏性集成配置变化提升主版本。
- `artifacts` 必须列出除签名封装本身外的全部受管文件，路径唯一。
- 每个 artifact 必须校验文件大小和 SHA-256。
- Entry point 必须指向 artifacts 中存在的文件。
- 禁止绝对路径、路径穿越（`..`）、重复规范化路径、符号链接和 ZIP 解压炸弹。
- 未知的非关键扩展字段可按 JSON Schema 扩展规则保留；未知关键格式版本必须拒绝加载。
- manifest 不得声明自身未包含的测试证据或兼容能力。

## 5. 协议与 GATT 描述

`protocol/profile.json` 声明：
- UDAS Profile ID、Profile Version；
- 协议 Major/Minor 兼容范围；
- 支持的 Message Type 和必要控制能力；
- 最大逻辑消息长度、承载约束和分片能力；
- 依赖的核心字段注册表/错误注册表版本或 digest；
- 必需与可选的协议特性。

`protocol/gatt-mapping.json` 描述：
- Service UUID；
- Control Point Characteristic；
- Data Characteristic；
- Characteristic 属性和 Notify/Indicate/Write 要求；
- CCCD/订阅要求；
- MTU/分片能力声明；
- 平台特定限制或厂商说明。

GATT 映射只能描述标准 BLE API 可表达的属性。不得把 Android/iOS 平台无法公开读取的链路加密、认证或 Bonding 状态写成“由 GATT 可直接探测”。安全状态仍由平台可信适配器提供。

## 6. Device Model 与 VES 关系

- Device Model 描述设备身份、Capabilities 和资源实例。
- VES 描述厂商命名空间下的扩展资源语义和 Schema。
- Property、Operation、Event 使用 UDAS 通用资源结构。
- 资源定义应包含适用时的类型、范围、单位、访问权限、安全要求、幂等性、副作用和版本约束。
- 核心资源标识不得被厂商重定义。
- 不同型号若资源语义不同，应通过独立模型或明确的条件能力描述，不得依赖隐式型号判断。
- UIP 加载时必须解析并验证 Device Model 与 VES 的引用关系。

## 7. Integration Defaults 与 Compatibility

`integration/defaults.json` 只存储非秘密默认配置，例如：
- 资源发现策略；
- 合理的超时默认值（不得覆盖协议强制约束）；
- 可选轮询建议；
- 日志级别建议；
- UI 展示分组和资源别名（不改变规范语义）。

`integration/compatibility.json` 声明：
- 支持的 OS/平台范围；
- 所需 SDK capability；
- BLE Transport 要求；
- 固件型号/版本范围；
- 已知限制和不支持特性；
- 已验证的组合及其证据引用。

配置不得包含硬编码凭据或跳过安全策略的开关。集成端运行配置可覆盖非安全类默认项，但必须遵循 Profile、资源 Schema 和安全策略。

## 8. 测试证据与成熟度等级

测试结果必须包含：
- 测试套件 ID/版本；
- Studio、SDK、Parser、Validator 版本；
- UDAS Profile/Protocol 版本；
- 测试目标类别；
- 设备型号、固件版本和平台（若适用）；
- 用例结果、时间、诊断和证据引用；
- 未执行、阻塞和不适用的用例及原因。

证据等级：

| 等级 | 名称 | 证明范围 | 不代表 |
|---|---|---|---|
| E0 | Package Integrity | 文件结构、哈希、入口完整 | 设备可运行 |
| E1 | Static Validation | Schema、引用、语义校验 | 真实通信成功 |
| E2 | Offline Conformance | 离线向量/解析器测试 | BLE 真机互操作 |
| E3 | Simulator Validation | 模拟器交互测试 | 真实厂商固件行为 |
| E4 | Hardware Interoperability | 指定硬件、固件、平台组合真机验证 | 所有平台/型号均兼容 |
| E5 | Independent Certification | 独立测试机构/正式认证证据 | 超出证书范围的能力 |

包整体不得简单声明“已认证”。应记录每个测试目标、环境和证据等级。E4/E5 证据必须可追溯到具体设备、固件、平台和测试报告。

## 9. 签名、信任与安全加载

建议分离完整性和发布者身份：
- SHA-256 用于文件完整性检查，不证明发布者身份。
- 签名覆盖规范化 manifest 或明确定义的包摘要；包摘要包含所有 artifact 路径、大小和 SHA-256。
- 签名算法、密钥格式、证书链、撤销机制和信任根由后续安全配置文件定义，不在本提案中臆定。
- 未签名包可允许离线审阅/开发导入，但 UI 必须显示 Untrusted/Unsigned。
- 生产环境可由宿主策略强制可信签名；策略不能被 UIP 自身关闭。
- 签名校验失败、密钥未知、签名者撤销或包内容变更时，生产加载必须拒绝。
- 不得把 ZIP CRC 或单纯文件哈希当作身份认证。

UIP 首期只允许声明性数据。禁止自动执行脚本、动态库、shell 命令、任意 URL 回调或后台代码。未来若引入插件，必须另设插件包格式、权限模型、签名策略和沙箱。

## 10. 导入与加载生命周期

```text
Select Package
   ↓
Safe Container Inspection
   ↓
Path / Size / Entry Validation
   ↓
Manifest Parse + Format Version Check
   ↓
Artifact Hash Verification
   ↓
Signature / Trust Policy
   ↓
JSON Schema Validation
   ↓
Device Model + VES Semantic Validation
   ↓
UDAS Profile + SDK Compatibility Check
   ↓
Evidence Summary Review
   ↓
Install into Package Registry
   ↓
Create Runtime Device Definition
```

每个阶段输出独立诊断。任何失败均不得留下半安装状态；安装采用临时目录/事务提交，失败回滚。

### 10.1 加载结果状态

- `VALID`：包完整且兼容，可加载。
- `VALID_WITH_WARNINGS`：可加载，但存在明确警告。
- `INCOMPATIBLE`：SDK/Profile/平台约束不满足。
- `UNTRUSTED`：签名或发布者信任未满足当前策略。
- `INVALID`：结构、哈希、Schema 或语义校验失败。
- `REVOKED`：包或签名者被本地策略撤销。

状态不能只通过颜色显示。用户必须能查看阻止加载的具体文件、路径、规则和原因。

## 11. UDAS Integration SDK 契约

SDK 建议向集成端暴露统一 API，具体语言绑定另行定义：

```text
PackageRegistry
  ├─ inspect(packageBytes | packagePath) -> PackageInspection
  ├─ validate(package) -> ValidationReport
  ├─ install(package, trustPolicy) -> InstalledPackage
  ├─ listInstalled() -> InstalledPackage[]
  ├─ get(packageId, version) -> InstalledPackage
  └─ uninstall(packageId, version) -> Result

DeviceRuntime
  ├─ bindTransport(transportAdapter)
  ├─ connect(deviceDescriptor) -> DeviceSession
  ├─ getDeviceModel(session) -> DeviceModel
  ├─ readProperty(session, resourceId)
  ├─ writeProperty(session, resourceId, value)
  ├─ invokeOperation(session, resourceId, arguments)
  ├─ subscribeEvent(session, resourceId, listener)
  └─ disconnect(session)
```

契约约束：
- SDK 根据 Package 中的模型/VES 动态发现资源；集成端不需要为每个厂商重写协议 Parser。
- Transport Adapter 只负责承载收发和平台生命周期，不自行解释业务资源语义。
- SDK 负责 UDAS framing、编解码、事务关联、资源 Schema 校验和通用安全策略接入。
- 平台安全事实必须来自可信平台适配器；未知安全事实按 fail-closed 策略处理。
- SDK API 必须保留异步状态、超时、取消和 RESULT_UNKNOWN 语义。
- Event listener 必须能感知断连、重新订阅和连接代际变化。
- SDK 不承诺所有 Operation 可安全重试；幂等性由资源定义和运行状态共同决定。
- 厂商专属代码若确有必要，应通过显式扩展接口注册，不能修改核心解析器。

## 12. 集成端使用流程

1. 获取厂商提供的 `.uip` 文件及发布者信息。
2. 使用 PackageRegistry inspect/validate。
3. 检查兼容性、签名信任和测试证据。
4. 安装到本地 Package Registry。
5. 创建 UDAS DeviceRuntime，并绑定目标平台 Transport Adapter。
6. 发现设备并匹配 Package 的产品标识、Profile 和固件范围。
7. 加载 Device Model/VES，向上层应用暴露统一资源 API。
8. 运行时保留包版本、SDK 版本、固件版本和诊断关联。
9. 升级包时先进行差异和兼容性检查；运行中的会话不静默热切换模型。

## 13. Studio 导出向导线框

```text
┌──────────────────────────────────────────────────────────────────────────┐
│ Export Integration Package                                  Step 1 of 5 │
├──────────────────────────────────────────────────────────────────────────┤
│ 1. Package Identity                                                      │
│ Vendor / Product / Model Numbers / Package ID / Version                 │
│                                                                          │
│ [Next]                                                                    │
├──────────────────────────────────────────────────────────────────────────┤
│ Step 2. Artifacts                                                        │
│ [x] Device Model    [x] VES    [x] Protocol Profile    [x] GATT Mapping  │
│ [x] Defaults        [x] Compatibility  [ ] Diagnostic Evidence          │
│ Missing / invalid artifacts are listed with direct links to fix.        │
├──────────────────────────────────────────────────────────────────────────┤
│ Step 3. Validation                                                       │
│ [Run Validation]                                                         │
│ Integrity  PASS | Schema PASS | Semantics PASS | Compatibility WARNING  │
│                                                                          │
├──────────────────────────────────────────────────────────────────────────┤
│ Step 4. Test Evidence                                                    │
│ Offline PASS | Simulator NOT_RUN | Hardware BLOCKED                     │
│ Evidence grade: E2                                                       │
│                                                                          │
├──────────────────────────────────────────────────────────────────────────┤
│ Step 5. Trust & Export                                                   │
│ [ ] Sign package (signing provider required)                             │
│ Trust status / export summary / output path                              │
│ [Back] [Export Package]                                                  │
└──────────────────────────────────────────────────────────────────────────┘
```

导出向导不得将未执行测试显示为通过。签名功能在签名服务未实现时必须禁用并说明原因。

## 14. 版本兼容与升级规则

分别治理：
- UIP Format Version；
- Package Version；
- UDAS Profile/Protocol Version；
- Device Model Version；
- VES Specification Version；
- Vendor Extension Package Version；
- SDK Version；
- Firmware Version。

兼容性不得仅比较字符串。应按各自规范使用 SemVer、范围约束或注册表兼容规则。

建议升级策略：
- Patch：修复描述错误，不改变资源语义；
- Minor：增加可选资源/能力，旧集成端可忽略未知可选项；
- Major：删除/重命名资源、改变既有语义或引入不兼容约束。
- 包升级前展示模型和 VES diff、受影响资源、测试证据变化。
- 不得覆盖正在使用的已安装版本；采用并存版本与显式迁移。

## 15. 隐私与诊断证据

- 诊断证据默认不导出完整生产数据。
- 导出前展示设备标识、地址、时间戳、Payload 和自定义字段的脱敏预览。
- 用户可选择是否包含原始报文；敏感字段仍需规则化遮蔽。
- 证据索引声明文件来源、采集时间、脱敏策略版本和哈希。
- 导入端按不可信输入处理所有诊断文件，不执行其内容。

## 16. JSON Schema 与验证器交付要求

后续正式实现至少需要：
1. `schemas/udas-integration-package.schema.json`；
2. manifest 示例及完整 fixture；
3. 包路径/大小/压缩比/哈希验证器；
4. Device Model + VES 跨文件语义校验；
5. Profile/GATT mapping 校验；
6. SDK compatibility evaluator；
7. 签名与 trust policy 独立规范；
8. 正常包、缺文件、篡改哈希、路径穿越、未知格式版本、签名失败、版本不兼容等测试向量；
9. Python 参考验证器和至少一种 SDK 加载实现；
10. CI 自动校验。

本文定义的是格式和生命周期提案；在 Schema、验证器、签名策略和 SDK 加载器实现并通过测试之前，不应宣称 UIP 已可用于生产集成。


## 16.1 当前参考实现状态（2026-12-14）

已进入仓库并接入 CI：
- Manifest JSON Schema：`schemas/udas-integration-package.schema.json`；
- ZIP 安全检查、文件清单/大小/SHA-256、入口引用校验；
- Device Model Schema 校验；
- 可选 VES Schema 与现有 VES 语义校验；
- 基础正向/负向自动化测试；
- Python CLI Builder：从 Device Model、Profile、Defaults、Compatibility 和可选 VES/GATT/测试证据构建 `.uip`，写入前自动运行验证器；
- Python SDK Loader：`IntegrationPackage.from_file()` 和进程内 `PackageRegistry`，并通过显式开发策略控制 unsigned 包；
- SQLite PersistentPackageRegistry：持久化归档、版本并存、显式激活/回滚和启动完整性复核；
- evaluate_package_compatibility：SDK、UDAS Profile/Protocol、平台/传输、能力及固件 SemVer 约束评估。

CLI 打包示例：

```bash
python tools/build_integration_package.py --device-model examples/device-model-sensor.json --protocol-profile examples/uip/protocol-profile-ble.json --defaults examples/uip/integration-defaults.json --compatibility examples/uip/compatibility-sensor.json --vendor-name "Example Vendor" --product-name "Environment Sensor" --model-number ENV-01 --output dist/environment-sensor.uip
python tools/validate_integration_package.py dist/environment-sensor.uip
```

Python SDK Loader 当前状态：
- `IntegrationPackage.from_file()` 可从 `.uip` 读取并校验包，返回 DeviceModel 和声明文件；
- Loader 对 VES 执行本地 Schema 引用解析、厂商 namespace/Capability 约束、资源前置/效果引用和 REPLAYABLE Event 保留规则检查；
- `PackageRegistry` 提供进程内 install/get/list/uninstall，默认拒绝 unsigned；
- `PersistentPackageRegistry` 使用 SQLite 保存已安装版本与活动版本，安装不自动激活，支持显式 activate/rollback；
- `evaluate_package_compatibility()` 对已声明的 SDK、Profile、Protocol、平台、传输、能力和固件约束进行检查，缺失事实返回 `INDETERMINATE`。
- unsigned 开发包必须在 Loader 和 Registry 两处显式启用；
- 任何签名包当前均拒绝加载，因为签名密码学验证尚未实现。

当前限制：
- 参考验证器不执行数字签名密码学验证；出现签名文件只会给出未验证警告；
- Profile/GATT mapping 目前仅执行 JSON 对象级基础检查，尚无独立 Schema 和语义校验；
- 未实现 Studio 图形化 `.uip` 导出向导、SDK Runtime 与 BLE Transport/Resource Client 绑定、签名信任根、撤销和生产安装策略；
- 当前兼容性评估是基于 Manifest/Compatibility 文件中已声明约束的 MVP，不等同于完整协议/Profile 语义协商或设备真机兼容认证；
- Registry 目前是单机本地存储，尚无多进程并发安装协调、孤儿归档清理和数据库迁移机制；
- 当前 validator 的 `VALID_WITH_WARNINGS` 只表示结构/哈希/已实现的模型检查通过，不代表设备真机互操作。

## 17. 交付路线

- **Phase A — Package Format：** 已有 0.1.0-draft Manifest Schema、ZIP 校验器和基础测试；仍需经过互操作试点后再冻结格式。
- **Phase B — Export：** Python CLI Builder 已实现；下一步将相同构建服务接入 Studio 图形化导出向导。
- **Phase C — Python SDK Loader：** `from_file`、模型资源装载、进程内/SQLite Registry、版本并存、显式激活/回滚和兼容性评估 MVP 已实现；完整数字签名信任和生产撤销仍未实现。
- **Phase D — Runtime Integration：** 平台无关 DeviceRuntime、TransportAdapter 契约、UIP 模型绑定、Discovery 结果归一化、PackageResolver、多设备 RuntimeManager 和基础 Trace 已实现并由 Loopback/自动化测试验证；原生 BLE Scanner/GATT Adapter、MTU/分片、Notify 与真机互操作仍未完成。
- **Phase E — Trust & Lifecycle：** 数字签名验证、可信根、发布者撤销、生产升级/迁移策略仍待实现；Registry 的版本激活/回滚基础能力已实现。
- **Phase F — Vendor Pilot：** 至少两个独立厂商/设备品类的 Studio→UIP→SDK 端到端试点。

每一阶段都需要机器可读测试、负向测试和明确的成熟度声明。


## 16.2 Runtime 集成与加载对象完整性（2026-12-14）

新增 Python SDK 平台无关编排层：
- `DeviceDiscovery` 规范化平台适配器的发现结果；原生扫描仍由平台提供。
- `PackageResolver` 依据真实设备 vendor_id/model_id 匹配已安装 UIP，要求显式激活版本，并对 SDK、Profile、Protocol、平台、传输、能力和固件约束执行兼容性门禁。
- `RuntimeManager` 管理多设备连接；连接 bootstrap 后再次校验设备实际身份，身份不符时 fail closed。
- `DeviceRuntime` 可绑定 UIP 模型并提供通用 Property/Operation/Event 资源交互。
- `DiagnosticTrace` / `TracingTransportAdapter` 提供有界诊断事件，默认不记录原始 HEX。

Loader 返回的 IntegrationPackage 带有进程内验证标记和内容摘要。Registry 安装、自动匹配和 Runtime 绑定前会重新检查标记与摘要，拒绝直接构造或加载后被修改的对象。该机制用于防止应用层误用/意外变更，不替代数字签名、发布者信任根或防恶意进程篡改；签名密码学验证仍未实现。

当前未实现原生 Android/iOS/Windows BLE 扫描与 GATT Transport、连接前 Protocol Info 主动探测、MTU/分片、Notify 订阅、Studio GUI 导出和真机厂商互操作。平台无关编排层通过自动化测试也不能据此宣称平台 BLE 互操作完成。
