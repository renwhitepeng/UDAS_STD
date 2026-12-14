# 20 值类型、范围、精度与单位语义

**状态：Value Semantics Proposal（值语义提案，尚未冻结）**

本章是所有 Property、Operation 参数/结果、Event 载荷和 Capability 约束共同遵循的值语义规范。任何线上数值都必须能被独立实现无歧义地解释；不得只声明“number”“integer”或“温度”等模糊信息。

## 20.1 每个字段的强制定义

每个 Schema 字段必须定义：

- 逻辑类型（logical type）；
- 线上编码类型（wire encoding）及字节序；
- 是否必需、是否允许重复、是否允许空值；
- 合法范围和边界是否包含；
- 枚举集合及未知枚举值处理；
- 单位与量纲（物理量适用时）；
- 精度/分辨率、步长和舍入/拒绝规则；
- 默认值及其适用语义；
- 最大字节数、元素数、嵌套深度和总长度；
- 首次引入版本、弃用及兼容策略。

Schema 未明确的约束不得由厂商自行推断。

## 20.2 逻辑类型与线上编码

| 逻辑类型 | 推荐线上编码 | 规则 |
|---|---|---|
| boolean | U8 | 仅 0=false、1=true，其余拒绝 |
| unsigned integer | U8/U16/U32/U64 | 必须声明具体宽度及范围 |
| signed integer | I8/I16/I32/I64 | 二进制补码；必须声明宽度 |
| decimal/fixed point | I16/I32/I64 + decimal_scale | 推荐用于 MCU 物理量；逻辑值=raw×10^(-scale) |
| float | IEEE 754 binary32/binary64 | 仅在确有需要时使用；NaN/Infinity 默认拒绝 |
| enum | U8/U16/U32 | 固定数值映射；已分配值不得改义 |
| string | UTF-8 | 最大长度按线上 octets 计；不得依赖 NUL 终止 |
| bytes | 原始 octets | 不得当作 UTF-8；必须声明最大长度 |
| array | ARRAY | U16 元素数量 + 每项 U16 长度和元素编码；必须声明元素 Schema 和最大数量 |
| object | NESTED_TLV | 每个成员声明 Schema-local Field ID、必需性、Critical 规则及最大嵌套深度 |

基础 Profile 不定义平台原生 int、long、float、double 或结构体内存布局。定点数 decimal_scale 必须是 Schema 固定元数据，不能由发送端临时选择；若 scale=1，raw=253 表示逻辑值 25.3。定点编码的 raw 范围、逻辑范围和单位必须同时声明。

## 20.3 数值范围与精度

数值字段必须明确 minimum、maximum，并分别声明边界包含性；也可使用 exclusiveMinimum/exclusiveMaximum。还应按需要声明 multipleOf/step、resolution 和有效精度。

- 范围比较基于解码后的逻辑值，不基于 UI 显示字符串。
- 对定点数，范围和步长必须可由 scale 精确表示；不得出现无法编码的十进制边界。
- 输入值不满足范围或步长时，接收端必须拒绝并返回 INVALID_ARGUMENT；不得静默截断、饱和、回绕或擅自四舍五入。
- 若设备确实会量化或校准输入，必须在资源定义中声明量化规则，并在结果中返回实际应用值。
- 对浮点值，必须规定 NaN、正负 Infinity、负零、次正规数和超范围值策略；基础 Profile 默认拒绝 NaN/Infinity。
- 计数器、累计量和测量值必须说明是否允许负数、是否允许回绕、溢出时行为。

## 20.4 单位与量纲

凡是具有物理量含义的数值字段，必须定义 quantity_kind、规范 unit 和该单位下的有效范围。单位代码建议采用 UCUM 大小写敏感语法；显示名称（例如“摄氏度”）只能作为展示元数据，不能替代机器单位代码。UCUM 的目标正是让电子通信中的数值与单位得到无歧义解释，并支持基于量纲的语义判断。参考：[UCUM 规范](https://ucum.org/ucum)。

规范要求：

1. 同一个标准资源在同一模型主版本内必须使用固定规范单位；不得因厂商或地区改变线上单位。
2. 设备可以在 UI 层显示其他单位，但 SDK/协议层必须按规范单位交换；如支持转换，必须保留原始值和转换规则。
3. 无量纲值应明确声明 dimensionless/单位 `1`，百分比应明确区分比例值与百分数值，不得将 0.5 和 50 混为一谈。
4. 温度等具有偏移转换的单位不得仅用乘法比例换算；转换必须遵循单位定义。
5. 枚举、标识符、位图、计数器等非物理量不得伪造物理单位。
6. 厂商自定义单位必须使用明确命名空间/定义，不能借用相似标准单位代码。
7. 对资源支持的单位转换范围，设备能力或 SDK 能力声明必须明确；不支持转换时必须拒绝不兼容单位，不得猜测。

## 20.5 字符串、字节、数组和对象

- 字符串长度一律按 UTF-8 编码后的 octets 限制；Schema 同时可声明 Unicode 字符数限制。
- 资源 ID、能力 ID、字段名和注册标识建议限制为 ASCII 小写标识字符，避免大小写、规范化和区域设置差异。
- 空字符串、空字节串、空数组与字段缺失是不同状态，必须分别定义。
- 基础 Profile 不允许隐式 Null。可选字段缺失表示未提供；若业务需要显式清空，必须定义专门的 Clear 操作或明确的 Null 编码扩展。
- 数组必须定义顺序是否有意义、元素最大数量、重复元素规则及总长度上限。
- 对象必须定义必需字段、可选字段、未知字段处理、重复字段处理和最大嵌套深度。
- 嵌套 TLV 不得依赖 JSON 对象属性顺序；线上顺序默认无语义。

## 20.6 默认值、缺省与只读字段

- 字段缺失不等于数值 0、false、空字符串或默认值。
- Schema 中的 default 是资源定义的默认/初始值元数据，不意味着 Controller 可省略写入参数，也不意味着设备在每次请求缺字段时自动填入。
- Operation 输入中 required=true 的字段缺失必须拒绝；optional 字段缺失按 Operation 定义处理。
- 只读 Property 不得通过通用 Write 修改；只写/只读/可观察属性能力必须显式声明。
- 设备必须区分 factory default、power-on default、current value 和 configured value；不得把它们都称为 default。

## 20.7 Property、Operation、Event 的 Schema 形态

不同资源类别不得共用一个含义模糊的 `schema` 字段：

| 资源类型 | Schema 定义 | 必须说明 |
|---|---|---|
| Property | value_schema | 当前值类型、读写/观察能力及适用的单位、范围和分辨率 |
| Operation | input_schema + result_schema | 参数、返回值、执行模式、幂等性和超时；其他生命周期元数据按需声明 |
| Event | payload_schema | 事件载荷、触发条件和基础 BEST_EFFORT 语义；序号/保留/补取仅用于可选可靠性扩展 |

Operation 的进度载荷如有需要，应独立定义 progress_schema；不得把进度事件与最终结果混为一体。无参数/无结果也必须使用明确的空对象 Schema，不得依赖空字节串的隐式解释。

## 20.8 状态版本、时间与计数器

- 仅当 Property 声明 state_versioned=true 时，STATE_VERSION 才有定义；设备必须说明其作用域、递增条件、回绕行为及重启处理。它是 U32 状态版本，不是时间戳。
- 对 state_versioned Property，成功 Read RESPONSE 返回的值与 STATE_VERSION 必须来自同一原子快照；成功 Write RESPONSE 返回的应用后值与新 STATE_VERSION 必须对应同一次已提交写入。相关状态变化 Event 可携带同一作用域的 STATE_VERSION。
- Controller 可在 Property Write REQUEST 中携带 STATE_VERSION 作为 expected-version 前置条件。Device 必须原子比较版本并执行写入；版本不匹配时不得应用写入，并返回 RESOURCE.STATE_CONFLICT（0x0305）。若设备无法提供原子值/版本快照或原子比较写入，不得声明该 Property 为 state_versioned。
- 不携带 expected STATE_VERSION 表示不请求乐观并发检查；设备仍按资源定义的并发策略处理。非 state_versioned Property 不得使用该字段。
- UTC 时间戳必须定义 epoch 和单位；设备不具备可信实时时钟时，应声明 timestamp unavailable/unsynchronized，不得伪造准确时间。
- 单调时钟/持续时间应与 UTC 时间分开编码，持续时间必须指定单位。
- 仅对声明 SEQUENCED/REPLAYABLE 的 Event，U32 序号回绕比较才必须采用明确模数规则，并限制未确认窗口；跨重启应使用 epoch 或 stream identifier 区分。

## 20.9 参数间约束与执行语义

当参数之间存在关系时，必须在机器可读 Schema 和文档中同时表达，例如 min_value <= max_value、start_time < end_time、模式字段决定其他参数是否必需。无法由单字段范围表达的约束必须定义稳定的错误映射。

每个 Operation 必须定义执行模式、幂等性和 timeout_ms；输入/结果 Schema 及安全要求也必须明确。前置状态、副作用、Request Token 去重、取消、异步状态查询、速率限制、最大并发和结果保留期仅在该资源确实提供相应行为时定义。成功响应中的 operation_instance_id 仅用于声明了异步实例跟踪的 Operation。

## 20.10 兼容性规则

- 新增可选字段可作为兼容扩展，但未知字段必须按 Critical 规则处理。
- 修改字段逻辑类型、线上编码、单位、量纲、范围、精度、默认值语义或副作用，均视为不兼容变更，必须升模型主版本或发布新资源标识。
- 扩大范围也必须评估兼容性：旧设备可能无法接受新范围，不能仅因“范围更大”就视为兼容。
- 枚举新增值必须定义未知值策略；若接收端必须理解新值才能安全运行，该字段必须按 Critical 语义处理。
- 标准资源必须提供机器可读 Schema、说明、正向/反向测试向量和至少一个跨语言示例。

## 20.11 示例：温度测量值

以下示例采用逻辑单位摄氏度、I16 定点数、scale=1。raw=253 表示 25.3 Cel；有效逻辑范围为 -40.0 至 125.0 Cel；步长 0.1 Cel。设备不得把 253 当成 253 摄氏度，也不得自行改用华氏度。

```json
{
  "type": "number",
  "minimum": -40,
  "maximum": 125,
  "multipleOf": 0.1,
  "x-udas-wire-type": "I16",
  "x-udas-scale": 1,
  "x-udas-quantity-kind": "temperature",
  "x-udas-unit": "Cel",
  "x-udas-resolution": 0.1
}
```

Schema 的 minimum/maximum/multipleOf 使用解码后的逻辑值；编码器根据 x-udas-scale 转换为线上 raw 整数。

## 20.12 冻结前检查

每个标准资源都必须通过：类型/编码边界、最小最大值、开闭边界、步长、精度、单位/量纲、缺省/空值、枚举未知值、数组/字符串上限、跨字段约束、溢出/回绕、错误码和跨语言 golden vector 测试。

## 20.13 UDAS Schema 扩展关键字

UDAS 机器可读资源模型使用 JSON Schema Draft 2020-12 描述逻辑值约束，并使用 `x-udas-*` 注解描述二进制协议编码和物理量语义。标准扩展关键字包括：

| 关键字 | 含义 |
|---|---|
| `x-udas-wire-type` | 固定线上编码类型，如 U16、I16、U32、F32、UTF8、BYTES、NESTED_TLV、ARRAY、UTF8_JSON |
| `x-udas-scale` | 定点数十进制 scale；解码逻辑值 = raw × 10^(-scale) |
| `x-udas-quantity-kind` | UDAS 注册的物理量语义，如 temperature、relative_humidity、pressure |
| `x-udas-unit` | UCUM 大小写敏感单位代码，如 Cel、%、Pa、m/s |
| `x-udas-resolution` | 逻辑单位下的最小可表达变化量 |
| `x-udas-rounding` | 量化策略；缺省为 reject，不得隐式舍入 |
| `x-udas-max-bytes` | UTF-8 字符串或字节串线上最大长度 |
| `x-udas-member-id` | 对象成员在当前父 Schema 内的本地 TLV Field ID，取值 1–0x7FFE，同一对象内唯一 |
| `x-udas-critical` | 对象成员的 Critical 标志；缺省为 true，未知关键成员拒绝、未知非关键成员跳过 |

这些关键字不是 JSON Schema 核心关键字；实现必须按 UDAS 规范解释，不能因为通用 JSON Schema Validator 忽略未知注解就认为协议约束已被验证。CI 应同时验证 JSON Schema 结构和 UDAS 扩展关键字的合法性。

逻辑 `minimum`、`maximum`、`exclusiveMinimum`、`exclusiveMaximum`、`multipleOf` 作用于解码后的逻辑值。编码器必须验证逻辑值可按 wire type 和 scale 精确表示，再转换成线上值。若 wire type 为 I16 且 scale=1，则逻辑值 25.3 编码为 raw I16=253；若编码结果超出 I16 范围，必须拒绝。

Operation 的 `security` 是正交维度对象，分别描述链路加密、链路认证、Bonding 和应用授权；不得将它们混为一个线性安全等级。`execution`、`idempotency` 和 `timeout_ms` 是 Operation 的基础行为契约；`request_token_required`、`preconditions`、`effects`、`max_concurrent`、`rate_limit`、`cancellable` 和 `result_retention_ms` 是仅在启用相应行为时声明的可选契约。


## 20.14 Schema-to-wire Mapping（嵌套值编码）

本节规定 JSON Schema 逻辑值如何映射到 ARGUMENTS、RESULT 和 EVENT_PAYLOAD 的嵌套 TLV。该映射是通用资源解析器的一部分，不为每个设备品类增加专用编码器。

### 20.14.1 通用容器

- ARGUMENTS、RESULT、EVENT_PAYLOAD 的 TLV Value 均为一段连续的嵌套 TLV 序列。
- 嵌套 TLV 沿用 2-octet Type + 2-octet Length + Value 的格式，整数均为 little-endian。
- 嵌套 Field ID 属于当前资源 Schema 的局部命名空间，取值为 1–0x7FFE；同一个 ID 可以在不同资源或不同父对象 Schema 中重复使用，不需要进入顶层全局 Field ID 注册表。
- 嵌套 Type 的 bit 15 仍为 Critical；低 15 bit 为当前父 Schema 内的成员 ID。
- 空对象编码为空的嵌套 TLV 序列（Value 长度为 0）；不得通过缺失字段或隐式 Null 表达空对象。

### 20.14.2 根值与对象成员

1. 根 Schema 为标量或数组时，使用局部 Field ID=1 的单个嵌套 TLV 包装根值；该字段的 Value 按根 Schema 的 wire type 编码。
2. 根 Schema 为 object 时，每个 properties 成员的 Schema 必须声明 x-udas-member-id。该 ID 在当前 object 内必须唯一且位于 1–0x7FFE。成员 Value 按成员自己的 Schema 编码。
3. object 成员的 x-udas-critical 缺省为 true。接收端遇到未知 Critical 成员必须拒绝该值；未知 non-critical 成员可跳过。
4. 同一 object 中重复出现的成员 ID 必须拒绝。数组通过 ARRAY 编码表达，不通过重复 TLV 成员表达。
5. 嵌套 object 重新建立自己的局部 Field ID 作用域；不同层级可以复用相同数值。
6. JSON Schema 的 required 决定必需成员；缺少必需成员必须拒绝。additionalProperties 不改变未知 Critical/non-critical 的线缆处理规则。

### 20.14.3 数组

x-udas-wire-type: ARRAY 的 Value 编码如下：

| 顺序 | 字段 | 长度 | 说明 |
|---|---|---:|---|
| 1 | Element Count | U16 LE | 数组元素数量 |
| 2 | Element Length | U16 LE | 当前元素编码后的字节长度 |
| 3 | Element Value | Element Length | 按 items Schema 编码的元素 |

Element Length + Element Value 对每个元素重复一次。空数组编码为 Element Count=0。接收端必须验证元素数量、单元素长度、累计长度和 Schema 限制；不得超出声明的最大元素数或消息长度。

### 20.14.4 基础 wire type 映射

| JSON Schema 逻辑类型 | x-udas-wire-type | Value 编码 |
|---|---|---|
| boolean | U8 | 0=false，1=true |
| integer / 定点 number | 对应 U8/U16/U32/U64 或 I8/I16/I32/I64 | 固定宽度、小端序；定点值按 x-udas-scale 转换 |
| floating number | F32/F64 | IEEE 754 binary32/binary64，小端序 |
| string | UTF8 | 严格 UTF-8 字节；长度由外层 TLV Length 给出 |
| bytes | BYTES | 原始 octets；长度由外层 TLV Length 给出 |
| object | NESTED_TLV | 按本节的对象成员映射递归编码 |
| array | ARRAY | 按 20.14.3 编码 |

浮点编码器不得对窄化转换进行未声明的静默舍入。若目标 wire type 不能精确表示输入值，Schema 必须声明正数有限的 `x-udas-resolution`；编码误差不得超过该 resolution 的一半。未声明 resolution 时，只接受可精确表示的值。 若同时声明 `multipleOf`，解码器可在原始浮点值与最近合法倍数的差小于半个 resolution 时归一化为该倍数；否则必须拒绝，避免 IEEE 754 表示误差导致逻辑步长校验不一致。

### 20.14.5 设备模型引导文档

保留的 well-known bootstrap Property org.udas.core.device_model 使用 UTF8_JSON wire type。其逻辑值为完整 UDAS Device Model 对象，线上 Value 为 UTF-8 JSON 文档字节：

- 文档必须符合 schemas/device-model.schema.json；
- 必须使用严格 UTF-8，不得包含 BOM；重复 JSON 对象键必须拒绝；
- JSON 空白和对象键顺序不具有语义，发送端 SHOULD 使用紧凑 JSON 以减少 BLE 传输开销；
- 该 Property 通过通用 PROPERTY Read 访问，成功响应的 RESULT 使用根值包装规则（局部 Field ID=1，其 Value 为 UTF8_JSON 字节）；
- 该 bootstrap Property 是基础 Profile 保留资源，不需要在它所返回的 Device Model 内再次声明自身，也不需要伪造 Capability 归属；
- 基础 Profile 的完整模型必须能放入一条有界逻辑 RESPONSE。当前工程候选为模型 JSON 文档不超过 4000 octets、逻辑消息不超过 4096 octets；两项上限在 MCU/Android/iOS 实测前均为 Proposal。基础 Profile 不要求分页；超过上限时返回 MESSAGE_TOO_LARGE，不得静默截断。只有真实设备证明单消息上限不足时，才另行定义可选分页扩展。

### 20.14.6 一致性要求

资源模型解析器必须先按资源 ID 加载对应 Schema，再解析其嵌套 TLV。不得把 Schema-local Field ID 当作顶层 Field ID，也不得依赖 JSON Schema properties 的文本顺序。Schema、嵌套编码和 golden vectors 必须随同一模型版本发布。
