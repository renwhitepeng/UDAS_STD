# UDAS Studio MVP 实施记录与验收边界

**版本：** 0.1.0-dev  
**状态：** Desktop shell + offline protocol inspector + native C codec bridge in progress  
**代码目录：** studio/

## 1. 已实现

- Tauri 2 Native Host 与 React + TypeScript 前端工程。
- Devices、Inspector、Interactions、Resources、Tests、Logs、Reports 工作区导航。
- HEX 输入校验与字节偏移、HEX、ASCII 视图。
- UDAS v1 固定 12 字节消息头和顶层 TLV 的 TypeScript 离线解析器。
- Protocol Tree 展示消息类型、头字段、Transaction ID 和 TLV 字段。
- Tauri Rust Host 使用 cc crate 编译仓库内 reference/c/src/udas_codec.c。
- Native Host 暴露 decode_message_native 命令，调用 C udas_decode_message 与 udas_tlv_next。
- Inspector 提供 TypeScript 解析与 C 参考 Codec 的显式对照入口。
- Rust 原生桥接单元测试和 studio-native GitHub Actions job 已加入。
- 本地 Activity Log：结构化分类、Transaction ID、诊断码和检索。\n- HEX / Protocol Tree / Semantic View 字段级同步选择与字节范围高亮。\n- 离线 Interaction Timeline：按 Transaction ID 关联当前工作区 REQUEST / RESPONSE 观察记录，明确标记未匹配响应。\n- 本地 Session 保存/恢复：版本化 JSON 快照存入当前 WebView localStorage，校验 schema、记录数量和单条记录字段。

## 2. 当前功能边界

当前 Inspector 是离线逻辑消息检查工具，不是完整设备调试器。

尚未实现：
- 原生 BLE 扫描、连接、GATT 服务发现、Read/Write/Notify；
- BLE Fragment 视图和真实 Transport Adapter；
- Protocol Info 与会话生命周期完整调试；
- Device Model/VES/UIP 加载、语义 Schema 验证和资源交互；
- 真实设备/session/连接代际绑定的 Transaction/Interaction Trace；当前仅有离线观察关联。\n- SQLite 会话数据库、跨机器会话导入导出、加密备份、日志脱敏和保留策略；当前仅保存到当前 WebView localStorage。
- 自动化一致性测试执行器、报告导出；
- 模拟器和真实设备重放；
- Windows/macOS/Linux 桌面打包及真机互操作验收。

C Codec 负责基础逻辑消息结构校验，不替代资源 Schema 的语义验证。未知 non-critical 扩展字段保留原始字节；不能把结构解析成功等同于业务消息合法。

## 3. Native Codec Bridge

    HEX Input
      ├─ TypeScript decoder -> immediate Protocol Tree
      └─ Tauri invoke
           -> Rust Host
                -> C ABI
                     -> reference/c/src/udas_codec.c

C 参考实现是 Native 对照路径的结构校验权威实现。TypeScript 解析器服务于即时 UI 展示；两者必须通过显式对照与共享测试向量持续验证，不默认假定完全一致。

浏览器 Vite Preview 不包含 Tauri Native Host，调用原生命令会显示不可用；原生对照必须在 Tauri 桌面宿主中执行。

## 4. CI 与验收

前端：

    cd studio
    npm install
    npm test
    npm run build

原生 Host：

    npm install
    npm run build
    cargo test --manifest-path studio/src-tauri/Cargo.toml

GitHub Actions 的 studio-native job 安装 Linux Tauri 系统依赖，构建前端并运行 Rust/C Codec 桥接测试。

必须区分：
- TypeScript/Vite 单元测试和构建通过；
- Rust/C ABI 桥接测试通过；
- Tauri Windows/macOS/Linux 桌面打包通过；
- BLE fake backend 测试通过；
- 真实设备互操作通过；
- 正式一致性认证通过。

前一项不自动证明后一项。

## 5. 后续开发顺序

1. 完成 Native Host CI，增加 C/TypeScript 共享结构向量和差异报告。
2. 完成 Session 导入/导出和安全的日志脱敏/保留策略，再形成 Packet/Trace/Diagnostic 领域模型与 SQLite 会话存储。
3. 实现 Windows BLE Transport Adapter，并与已有 Python Bleak / Android / iOS 适配器的职责边界保持一致。
4. 实现 GATT / HEX / Protocol Tree / Semantic View 联动。
5. 导入 Device Model/VES/UIP，接入语义验证和资源浏览。
6. 实现 Property Read/Write、Operation Invoke、Event Subscribe/Receive 的交互时间线。
7. 测试套件执行、报告和安全操作确认。
8. 设备模拟器、受控回放与桌面安装包。
