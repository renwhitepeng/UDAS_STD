# UDAS Vendor Integration Guide

**Document:** UDAS-VIG  
**Version:** 0.1.0-draft.1  
**Status:** Implementation Guide — Public Review; informative, not a replacement for normative specifications  
**Audience:** Device manufacturers, firmware teams, SDK/platform integrators and test engineers

## 1. Purpose

This guide gives a manufacturer a repeatable path to expose a device through UDAS without designing a new transport protocol or requiring a product-specific parser in every controller.

The intended integration pattern is:

**Implement the UDAS Base Profile once; describe each product as a machine-readable Device Model / Vendor Extension Package.**

This guide is informative. Normative requirements remain in [UDAS Core Protocol Specification](00-udas-core-protocol-specification.md) and [UDAS Vendor Extension Specification](21-vendor-extension-specification.md). If this guide and either normative specification differ, the normative specification governs.

## 2. What the manufacturer implements

| Work item | Manufacturer responsibility | Reusable UDAS responsibility |
|---|---|---|
| BLE transport | Integrate the GATT profile with the device Bluetooth stack | Common GATT mapping and transport contract |
| Protocol framing | Integrate the reference codec or an equivalent implementation | Header, Message Type, TLV and transaction rules |
| Device Model | Publish the device's actual capabilities and resources | Model structure, schema and validation rules |
| Business behavior | Implement product-specific Property / Operation / Event behavior | Generic resource request/response semantics |
| Security | Enforce the declared link and application authorization policy | Security dimensions and protocol-level rules |
| Verification | Run package, vector, negative and hardware tests | Shared schemas, validators, vectors and conformance plan |

Do not add a new CONTROL opcode, Message Type, core Field ID or device-model-specific parser merely to expose a new product function. Use Property, Operation or Event as appropriate.

## 3. Integration sequence

### Step 1 — Select the applicable UDAS revisions

Record the exact Core/Profile and VES revisions supported by the product. Do not claim compatibility with an unspecified "UDAS 1.0". The current documents are Public Review Drafts and are not frozen.

### Step 2 — Implement the Base Profile transport path

For a BLE product, implement the UDAS GATT roles and required characteristics from the Core/BLE Profile specifications:

1. Expose the UDAS Primary Service.
2. Expose Control Point, Data and Protocol Info characteristics with the required properties and directions.
3. Return a valid Protocol Info record.
4. Support the required notification subscription and message delivery behavior.
5. Apply the negotiated ATT_MTU and the specified fragmentation/reassembly rules when a logical message cannot fit in one GATT transfer.
6. Clear incomplete transfer and session state on disconnect.

The official Service/Characteristic UUID allocation is not yet complete. Do not ship a private UUID as though it were an official UDAS UUID.

### Step 3 — Publish the bootstrap Device Model Property

A UDAS BLE Base Profile device exposes the read-only well-known Property:

`org.udas.core.device_model`

A Controller reads it through the ordinary Property Read REQUEST/RESPONSE path. Return one complete, bounded Device Model document using the currently proposed UTF8_JSON bootstrap representation. Do not invent a separate capability-discovery protocol or require pagination in the Base Profile.

The current 4000-octet document / 4096-octet logical-message bounds are provisional engineering limits and must be validated on target hardware before being treated as final.

### Step 4 — Describe product capabilities

Create one Capability for each coherent set of product functions. Use a namespace controlled by the manufacturer, for example:

- Vendor namespace: `com.acme`
- Capability: `com.acme.climate_control`
- Resource: `com.acme.climate_control.target_temperature`

These are illustrative identifiers only. Replace them with identifiers under the manufacturer's actual namespace.

For each resource, choose the correct generic kind:

| Kind | Use it for | Typical interaction |
|---|---|---|
| Property | A value that can be read, written or observed | Read / Write |
| Operation | An action with input, result and execution lifecycle | Invoke |
| Event | A fact or occurrence published by the device | Subscribe / Receive |

Do not model a long-running action as a writable Property merely because it starts from a button. Use an Operation when the interaction is an action with its own lifecycle.

### Step 5 — Define complete schemas and behavior

For every Property, Operation and Event:

- Define a stable Resource ID and one or more explicit `capability_refs`.
- Define the correct schema entry point: `value_schema`, `input_schema`, `result_schema`, `progress_schema` or `payload_schema`.
- Declare logical type and UDAS wire type for every encoded value.
- Define numeric range, scale, resolution, unit, string/binary length and array limits where applicable.
- Give every nested object member a unique `x-udas-member-id` within its parent object.
- Declare access, security and operation/event lifecycle semantics.
- Document enum meanings and forward-compatibility behavior.
- Do not add arbitrary fields to strict schemas or rely on UI labels to define protocol behavior.

A resource may reference multiple Capabilities only when its schema, security and behavior are identical for every association.

### Step 6 — Build the Vendor Extension Package

Create a package using [the package JSON Schema](../schemas/vendor-extension-package.schema.json). The package envelope contains:

- `package_format_version`
- `udas_spec_version`
- `vendor_namespace`
- `package_id`
- `package_version`
- `device_model`

Start from [the climate example](../examples/vendor-extension-climate.json), then replace the example identity, namespace, capabilities, resources and schemas with the actual product definition. The example is a structural reference, not a required set of climate functions.

### Step 7 — Validate before firmware integration

From the repository root, install the validator dependency and run:

```bash
python -m pip install jsonschema referencing
python tests/validate_vendor_extension.py path/to/vendor-package.json
python -m unittest discover -s tests -p 'test_vendor_extension.py' -v
```

A package is accepted by the current reference validator only if both JSON Schema and semantic checks pass. A successful package validation does not prove that the firmware implements the declared behavior.

### Step 8 — Connect firmware handlers to the generic resource engine

The firmware maps incoming generic resource requests to application-supplied handlers:

- Property Read: return a value matching the declared `value_schema`.
- Property Write: validate and apply the value, then return the defined synchronous result.
- Operation Invoke: validate input, execute according to the declared synchronous/asynchronous lifecycle and return the correct status/result.
- Event: publish payloads matching the declared `payload_schema` and the claimed reliability behavior.

The protocol engine should dispatch by generic Resource ID and Resource Kind. Business interpretation belongs in the manufacturer's handler layer, not in a second protocol parser.

### Step 9 — Run conformance and hardware tests

At minimum, test:

1. Protocol Info compatibility and model bootstrap discovery.
2. Every declared Property, Operation and Event with valid and invalid values.
3. Numeric and length boundaries, unknown optional values and malformed TLVs.
4. Authorization failures and protected-resource access.
5. Fragmentation, timeout, disconnect and reconnect behavior where applicable.
6. Firmware behavior against the exact package revision.
7. Interoperability with independent Controller implementations.

Record chip, Bluetooth controller, firmware, ATT_MTU, phone/OS, SDK revision and test conditions. Passing JSON/CI checks is not evidence of real BLE interoperability.

## 4. Vendor delivery checklist

A product integration handoff should contain:

- [ ] Supported UDAS Core/Profile and VES revisions.
- [ ] Vendor Extension Package JSON and package version.
- [ ] Device identity and capability/resource definitions.
- [ ] Resource behavior notes, including side effects and operating constraints.
- [ ] Security and authorization matrix.
- [ ] Positive, negative and boundary test vectors.
- [ ] Firmware build identifier and supported hardware variants.
- [ ] Test report with platform, MTU, reconnect and resource-limit results.
- [ ] Known limitations and optional features not implemented.

The package describes what the device claims to support. The test report provides evidence that the firmware actually supports those claims.

## 5. What a controller/platform integrator should need

For a conforming device, the controller should reuse:

1. One transport adapter for the applicable Profile.
2. One UDAS message codec.
3. One Device Model parser and validator.
4. One generic Property / Operation / Event Resource Client.
5. One security and error mapping layer.

The controller reads the Device Model, indexes the resources and uses the generic APIs. It must not infer business semantics from the product name, model number or Resource ID prefix. Product-specific presentation may be added by an application, but it must not alter protocol parsing or wire behavior.

## 6. Release status and open dependencies

This guide does not imply that UDAS is frozen or certified. Before production claims are made, the project still needs:

- Formal Service/Characteristic UUID allocation.
- Independent schema-aware implementation parity.
- Android and iOS BLE adapter validation.
- MCU/mobile measurements for message size, fragmentation, memory and timeout limits.
- Real-device interoperability across independent vendors/controllers.
- Final security review.

See [Core Protocol Audit](22-core-protocol-audit.md) and [Conformance Test Plan](16-conformance-testing.md) for the release gates.

## 7. 参考实现验证与厂商互操作交付

厂商在提交 Device Model / VES Package 后，至少应运行以下仓库级检查（从仓库根目录执行）：

```bash
python -m pip install jsonschema
python -m pip install -r reference/python/requirements.txt
python tools/validate_device_model.py examples/device-model-sensor.json
python tools/validate_device_model.py examples/device-model-lighting.json
python tests/test_device_model_schema.py
python -m unittest discover -s tests -p 'test_vendor_extension.py' -v
python tests/validate_vendor_extension.py
python tests/test_vectors.py
python tests/test_field_registry.py
PYTHONPATH=reference/python python -m unittest discover -s reference/python/tests -v
mvn -f reference/kotlin/pom.xml test
```

当前参考模型覆盖传感器、气候控制和照明三类设备。Python 与 Kotlin 通用 Client/Server 使用相同资源交互模型验证 Property Read/Write、Operation Invoke、Event、错误响应和安全策略；Kotlin GATT Session 另行验证 Protocol Info、ATT MTU 分片、Notification 重组和连接生命周期。增加第四种设备品类时，应优先只新增 Device Model / VES Package 和测试数据，不应新增品类专用消息解析分支。

**厂商硬件互操作报告必须单独提供**，不能用 SDK 单元测试代替。可直接使用 [Vendor Interoperability Report Template](templates/vendor-interoperability-report.md)。报告至少包含：

1. 设备型号、固件版本、BLE 芯片/协议栈版本和 Controller 平台/版本；
2. GATT Service/Characteristic UUID、属性、CCCD 订阅和实际协商 MTU；
3. Protocol Info 原始记录及兼容性结果；
4. `org.udas.core.device_model` bootstrap 请求/响应原始帧与模型校验结果；
5. 至少一项 Property Read、一项 Property Write、一项 Operation 和一项 Event 的双向原始帧与解码结果；
6. 负向测试：未知资源、错误 Schema、越权请求、无加密链路访问、分片乱序/重复/超时；
7. C/Python/Kotlin 对同一组逻辑值和线缆数据的解码一致性结果；
8. 断连重连、身份撤销/所有权变更后旧 Security Context 不再授权的结果。

任何硬件测试若要求修改通用解析器，必须先判断是否是核心协议缺陷；若只是设备业务差异，应修正 Device Model / VES 描述或对应厂商 Handler。
