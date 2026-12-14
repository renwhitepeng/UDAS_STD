# UDAS Studio MVP 实施记录与验收边界

**版本：** 0.1.0-dev  
**状态：** Desktop shell implementation started  
**代码目录：** `studio/`

## 1. 本阶段交付

第一阶段先交付可运行的桌面应用骨架和离线 Inspector：

- Tauri 2 Native Host；
- React + TypeScript 前端；
- Devices、Inspector、Interactions、Resources、Tests、Logs、Reports 工作区导航；
- HEX 输入合法性校验；
- 字节偏移、HEX、ASCII 三列视图；
- 本地 Activity Log 和筛选；
- 明确标注当前离线状态、Codec 未接入、Transport 未连接。

## 2. 当前功能边界

本阶段没有实现：
- 原生 BLE 扫描、连接、GATT 发现、Read/Write/Notify；
- UDAS 官方 Codec/Protocol Tree；
- Device Model/VES 加载与资源交互；
- Transaction/Interaction Trace；
- 自动化一致性测试执行器；
- 会话持久化、导出和报告；
- 模拟器和真实设备重放。

UI 中尚未实现的模块只作为导航占位，不得视为功能交付。当前 HEX 分析不解释或猜测任何 UDAS 协议字段。

## 3. 验收方式

```bash
cd studio
npm install
npm test
npm run build
```

桌面打包还需在具备 Tauri 2 系统依赖的 Windows 环境执行：
```bash
npm run tauri dev
```

必须区分：
- TypeScript/Vite 构建通过；
- Tauri Windows 桌面打包通过；
- 离线协议向量测试通过；
- 原生 BLE 连接测试通过；
- 真实设备互操作通过。

前一项不自动证明后一项。

## 4. 后续开发顺序

1. 接入现有 C Codec/注册表，形成唯一 Protocol Engine Bridge；
2. 建立 Packet/Trace/Diagnostic 领域模型与 SQLite 会话存储；
3. 实现 Windows BLE Transport Adapter；
4. 建立 GATT/HEX/Protocol Tree/Semantic 三视图联动；
5. 导入 Device Model/VES 与 Integration Package；
6. 测试套件执行、报告和安全操作确认；
7. 设备模拟器与受控回放。
