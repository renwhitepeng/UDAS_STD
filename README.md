# UDAS_STD

**Universal Device Access Standard**  
面向多厂商、多设备、多平台的统一设备接入与集成技术标准。

## 项目定位

UDAS_STD 是设备通信与数据互操作技术标准，定义设备与软件平台之间可互操作的通信承载映射、会话协议、通用资源模型、能力描述机制、数据类型与编码、交互生命周期、安全要求、版本兼容和一致性测试。

核心目标是降低不同设备厂商、固件、客户端和服务端之间的重复适配成本。UDAS **不定义或枚举设备业务功能**，例如温度设置、亮度调节、工作模式、自清洁或睡眠曲线；这些业务语义由厂商通过统一的 UDAS 扩展结构自行定义。UDAS 统一的是表达结构、传输方式和互操作规则，而不是产品业务目录。

## 核心设计原则

- 复用 Bluetooth LE 标准能力，不重复发明链路层、属性协议或配对机制。
- 将设备语义与 GATT Service/Characteristic 解耦。
- 以设备能力和机器可读模型驱动集成，而不是按型号硬编码。
- 一次实现通用传输、协议解析、模型解析和资源交互，多品类复用。
- 核心只定义跨品类通用语义；品类业务功能由厂商扩展描述。
- 区分属性、操作、事件和协议控制消息。
- 明确传输接收、操作接受和操作完成的不同语义。
- 将安全、兼容性、错误处理和互操作测试作为规范组成部分。

## 文档导航

- [UDAS 核心协议规范（独立对外总规范，Public Review Draft）](docs/00-udas-core-protocol-specification.md)
- [标准概述](docs/01-standard-overview.md)
- [总体架构与技术基线](docs/02-architecture.md)
- [通信协议与 BLE 承载映射](docs/03-communication-protocol.md)
- [命令与设备操作模型](docs/04-command-system.md)
- [数据类型与编码](docs/05-data-types.md)
- [设备能力系统](docs/06-capability-system.md)
- [设备发现与身份](docs/07-device-discovery.md)
- [错误处理](docs/08-error-handling.md)
- [版本与兼容性](docs/09-version-compatibility.md)
- [安全要求](docs/10-security.md)
- [UDAS BLE Profile 1.0 提案](docs/11-ble-profile.md)
- [UDAS 消息帧与编码提案](docs/12-message-framing.md)
- [设备资源模型提案](docs/13-device-resource-model.md)
- [错误注册表提案](docs/14-error-registry.md)
- [会话生命周期提案](docs/15-session-lifecycle.md)
- [一致性与互操作测试](docs/16-conformance-testing.md)
- [协议标识符与控制操作注册表](docs/17-field-and-control-registry.md)
- [机器可读字段注册表](schemas/field-registry.json)
- [Schema 值编码黄金向量](tests/vectors/value-encoding.json)
- [跨平台 SDK 接口契约](docs/18-sdk-interface-contract.md)
- [BLE 分片与重组提案](docs/19-ble-fragmentation.md)
- [值类型、范围、精度与单位语义](docs/20-value-semantics.md)
- [厂商扩展规范 UDAS-VES 0.3.0-draft.4](docs/21-vendor-extension-specification.md)
- [核心协议工程审计与未关闭问题](docs/22-core-protocol-audit.md)
- [通用接入与最小实现原则](docs/23-generic-integration-principles.md)
- [通用接入架构决策](docs/24-generic-access-architecture-decision.md)
- [厂商接入实施指南](docs/25-vendor-integration-guide.md)
- [安全实施契约](docs/26-security-implementation-contract.md)
- [平台安全适配器契约（Android/iOS/固件）](docs/27-platform-security-adapter-contract.md)
- [UDAS 全量待执行任务清单（工程主计划）](docs/49-udas-master-execution-backlog.md)
- [UDAS Studio 产品需求与技术架构规范（提案）](docs/28-udas-studio-specification.md)
- [UDAS Studio 低保真线框与交互规范（提案）](docs/29-udas-studio-wireframes.md)
- [UDAS Studio 页面交互契约（提案）](docs/30-udas-studio-interaction-contract.md)
- [UDAS Studio MVP 实施记录与验收边界](docs/40-udas-studio-mvp-implementation.md)
- [UDAS Studio Protocol Inspector 解码器里程碑](docs/41-udas-studio-protocol-inspector.md)
- [UDAS Studio 桌面应用工程](studio/README.md)
- [UDAS Integration Package 规范（提案）](docs/31-udas-integration-package-specification.md)
- [DeviceRuntime、TransportAdapter 与多设备接入管理](docs/32-udas-device-runtime-and-transport-adapter.md)
- [Python BLE Fragmentation Reference](docs/33-udas-ble-fragmentation-python-reference.md)
- [Python BLE GATT Transport Reference](docs/34-udas-ble-gatt-transport-python-reference.md)
- [异步原生传输接口契约（Android/iOS/Windows）](docs/35-udas-async-transport-contract.md)
- [Python AsyncDeviceRuntime 参考实现](docs/36-udas-async-device-runtime-reference.md)
- [原生 Android BLE GATT 适配器](docs/37-udas-native-android-ble-gatt-adapter.md)
- [原生 iOS CoreBluetooth GATT 适配器](docs/38-udas-native-ios-corebluetooth-gatt-adapter.md)
- [Bleak 异步 GATT 适配器（Windows/WinRT）](docs/39-udas-bleak-async-gatt-transport.md)
- [UIP Manifest JSON Schema](schemas/udas-integration-package.schema.json)
- [UIP Python 验证器](tools/validate_integration_package.py)
- [UIP Python 打包器](tools/build_integration_package.py)
- [UIP 验证测试](tests/test_integration_package.py)
- [平台安全适配器机器可读一致性向量](tests/vectors/platform-security-adapter.json)
- [厂商硬件互操作测试报告模板](docs/templates/vendor-interoperability-report.md)
- [机器可读核心资源约定](schemas/core-resource-conventions.json)
- [厂商扩展包 JSON Schema](schemas/vendor-extension-package.schema.json)
- [传感器 Device Model 示例](examples/device-model-sensor.json)
- [照明 Device Model 示例](examples/device-model-lighting.json)
- [厂商扩展包示例（气候控制设备）](examples/vendor-extension-climate.json)
- [厂商扩展包语义验证器](tests/validate_vendor_extension.py)
- [C 参考编解码器与 BLE 分片重组器](reference/c/README.md)
- [Python 通用参考 SDK](reference/python/README.md)
- Python SDK 已提供 UIP Loader/SQLite Registry、兼容性评估、DeviceDiscovery 结果归一化、PackageResolver、多设备 RuntimeManager、可选诊断 Trace、BLE 分片/重组、后端驱动的 GATT Transport 编排及异步传输接口、AsyncDeviceRuntime 参考实现；Android 原生 BLE GATT 连接级适配器已通过 CI；iOS CoreBluetooth 连接级适配器及 Swift 分片/重组原语已进入 CI 验证；Python Bleak/Windows WinRT 异步 GATT 适配器已实现并待 CI 验证；Android/iOS/Windows 真机互操作仍待完成。
- [Kotlin 独立参考实现](reference/kotlin/README.md)
- [Android BLE 安全适配器](reference/android/README.md)
- [iOS CoreBluetooth 安全适配器](reference/ios/README.md)
- [规范变更记录](CHANGELOG.md)
- [贡献与变更流程](CONTRIBUTING.md)

## UDAS Studio 开发状态

UDAS Studio 已启动独立桌面应用工程（Tauri 2 + React + TypeScript）。当前离线 Inspector 已支持 HEX 输入、字节/ASCII 视图、UDAS v1 固定消息头/TLV 结构检查、Protocol Tree 和本地活动日志。Tauri Rust Host 已通过 C ABI 编译并调用仓库内的 C 参考 Codec，Inspector 可执行原生 C Codec 与 TypeScript 解析结果对照；原生 Host 的专用 CI 正在验证。BLE 真实设备 I/O、语义 Schema 验证、设备资源交互、测试执行与报告尚未接入。请以 [Studio 实施记录](docs/40-udas-studio-mvp-implementation.md) 和 [Protocol Inspector 解码器里程碑](docs/41-udas-studio-protocol-inspector.md) 为准，不将离线解析器视为完整调试客户端。

## 规范成熟度

当前为 **Architecture / Profile Proposal**。分层架构、BLE Profile 基线和逻辑消息帧候选设计已形成提案；UUID、最终字段值、分片参数、能力注册表、错误码、完整安全策略和互操作实现尚未冻结。提案不应被当作已发布的强制规范。

## 版本治理

任何规范冻结都必须具备：
1. 明确的规范条款和适用范围；
2. 机器可读定义；
3. 至少一套设备端和两种独立控制端实现的互操作验证；
4. 正常、异常、边界和兼容性测试向量；
5. 版本变更和迁移说明。

## 参与方式

请参阅 [CONTRIBUTING.md](CONTRIBUTING.md)。


### UIP 本地打包示例

```bash
python tools/build_integration_package.py \
  --device-model examples/device-model-sensor.json \
  --protocol-profile examples/uip/protocol-profile-ble.json \
  --defaults examples/uip/integration-defaults.json \
  --compatibility examples/uip/compatibility-sensor.json \
  --vendor-name "Example Vendor" \
  --product-name "Environment Sensor" \
  --model-number "ENV-01" \
  --output dist/environment-sensor.uip

python tools/validate_integration_package.py dist/environment-sensor.uip
```

当前输出为 unsigned development package；验证通过不代表发布者身份可信或已完成真机互操作。
