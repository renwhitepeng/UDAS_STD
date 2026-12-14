# 10 安全要求

**状态：Security Profile Proposal（提案，尚未冻结）**

## 10.1 威胁模型

UDAS 应考虑被动窃听、主动篡改、重放、未授权控制、设备冒充、恶意或故障 Controller、畸形输入导致的资源耗尽，以及设备遗失后的凭据滥用。

## 10.2 BLE 链路安全

BLE Profile 应复用 Bluetooth Security Manager（SMP）完成配对、认证、密钥分发和链路加密，不自行设计替代配对协议。产品必须根据风险选择适当的 LE Security Mode/Level，并在一致性声明中记录要求。

UDAS 必须区分：
- 链路已加密；
- 对端经过认证；
- 已建立 bonding；
- UDAS 应用层授权通过。

上述状态不得互相推断。Bonding 不能自动等价于永久业务授权。

## 10.3 操作授权矩阵

每项 Property/Operation/Event 必须在机器可读 `security` 对象中分别声明以下维度，不得压缩为一个貌似有先后等级的枚举：

- `link_encryption`：`not_required` / `required`；
- `link_authentication`：`not_required` / `required`；
- `bonding`：`not_required` / `optional` / `required`；
- `application_authorization`：`public` / `authenticated_principal` / `owner` / `administrator` / `vendor_defined`。

这些维度彼此独立。例如已加密不代表对端已认证；已绑定不代表当前应用主体已获得资源授权。GATT 特征权限应落实链路层要求，UDAS 资源层仍须逐项执行应用授权。设备必须在每次操作和敏感 Property 读取时检查权限，不得只依赖客户端 UI 隐藏功能。

## 10.4 重放与请求去重

所有请求使用 Transaction ID 做会话内响应关联。Request Token 是可选的跨重试去重机制，仅当 Operation 声明 `request_token_required` 时启用；启用后 Token 必须不可预测且具备足够熵，设备应在声明窗口内拒绝同 Token 不同参数，并说明去重记录的持久化范围。未启用 Token 时，客户端不得盲目重试非幂等操作。

可选 Event Sequence 用于检测已声明可靠性扩展中的事件缺口，不是认证机制。不得把递增序号当作密码学防重放保护。

## 10.5 密钥与隐私

UDAS 不规定厂商私有密钥材料的存储实现，但设备必须保护密钥不被普通协议读取。密钥更新、撤销、恢复出厂和设备转让必须定义生命周期。日志与错误 detail 应最小化个人数据，不得记录密钥、口令、认证令牌或完整敏感载荷。

## 10.6 畸形输入和资源保护

解析器必须对消息长度、TLV 数量、嵌套深度、并发重组数和缓存总量设置上限。必须先验证长度再分配内存。畸形输入不得导致越界、崩溃、死循环或无界资源消耗。

## 10.7 待冻结事项

具体 LE Security Level、不同设备类别的默认安全基线、应用授权主体模型、密钥轮换与撤销流程，以及非 BLE 承载的安全映射，需经威胁评审和互操作测试后冻结。


## 10.8 资源安全执行契约

Device Model 中的 `security` 字段是设备必须执行的访问要求，不是对安全状态的自我声明。设备端必须将安全执行分为两个独立层次：

- BLE 适配层从本地 Bluetooth Stack / SMP 获取当前链路加密、认证和 Bonding 状态；不得接受 Controller 在线上消息中自报的安全状态。
- UDAS 应用授权层根据当前可信主体和资源/动作策略执行授权；不得由加密或 Bonding 状态推导业务权限。

每次 Property Read、Property Write、Operation Invoke，以及受保护 Event 的订阅和发送，都必须执行对应资源的安全检查。检查失败时不得调用应用处理器、返回受保护数据或产生副作用。连接重建、凭据撤销、所有权转移和恢复出厂必须使相关旧授权上下文失效。

标准错误映射、可信上下文、事件访问、Request Token 安全边界和一致性测试见 [UDAS Security Implementation Contract](26-security-implementation-contract.md)。

**当前实现状态：** Python ResourceServer 已接入可测试的 ResourceSecurityPolicy：Property Read/Write、Operation Invoke 和 Event delivery 在处理器执行/事件发送前检查资源 security 声明；安全上下文由宿主通过 security_context_provider 注入，缺失或无效时按未满足处理，vendor_defined 授权异常按拒绝处理。SDK 另提供线程安全的 SecurityContextStore，支持按连接保存上下文、断连/所有权变更失效、主体撤销和连接代际校验，防止过期异步回调重新绑定旧上下文。该参考实现不负责 BLE 配对、链路状态采集、密钥保护或主体认证；厂商必须将每个 Store 限定于单一连接并绑定可信 BLE Stack 与应用会话状态，且完成平台及真机安全验证。
