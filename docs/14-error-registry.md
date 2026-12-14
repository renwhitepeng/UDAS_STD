# 14 UDAS 错误注册表提案

**状态：Error Registry Proposal（提案，尚未冻结）**

错误必须区分承载/平台、帧编码、会话事务、资源模型、安全和设备执行。平台 SDK 原始错误码不得直接作为 UDAS 线上标准错误码。

## 14.1 错误结构

RESULT_STATUS 为 FAILED 或 UNKNOWN 的线上 RESPONSE 必须包含 error_domain 和 error_code；detail 为可选诊断信息。当前基础注册表未定义 retryable、related_field 或 retry_after_ms 的通用线缆字段；重试建议由错误码默认属性、资源幂等性和本地 SDK 策略共同决定。诊断文本不得包含密钥、认证材料、个人数据或内部内存地址。错误码发布后不得改变含义。

## 14.2 错误域

| 域 | 值 | 范围 |
|---|---:|---|
| GENERAL | 0x00 | 通用 |
| FRAME | 0x01 | 帧和编码 |
| SESSION | 0x02 | 会话和事务 |
| RESOURCE | 0x03 | 设备资源 |
| SECURITY | 0x04 | 身份、认证、授权 |
| DEVICE | 0x05 | 设备执行和资源限制 |

## 14.3 候选错误码

| 域 | Code | 名称 | 含义 | 默认可重试 |
|---|---:|---|---|---|
| GENERAL | 0x0001 | UNSPECIFIED | 未分类错误 | 否 |
| GENERAL | 0x0002 | UNSUPPORTED_VERSION | 不支持协议版本 | 否 |
| GENERAL | 0x0003 | UNSUPPORTED_FEATURE | 不支持请求特性 | 否 |
| FRAME | 0x0101 | MALFORMED_HEADER | 消息头格式错误 | 否 |
| FRAME | 0x0102 | LENGTH_MISMATCH | 声明长度与实际长度不符 | 否 |
| FRAME | 0x0103 | MALFORMED_TLV | TLV 格式错误或越界 | 否 |
| FRAME | 0x0104 | UNKNOWN_REQUIRED_FIELD | 未知必需字段 | 否 |
| FRAME | 0x0105 | DUPLICATE_FIELD | 不允许的重复字段 | 否 |
| FRAME | 0x0106 | MESSAGE_TOO_LARGE | 消息超过上限 | 否 |
| SESSION | 0x0201 | SESSION_NOT_READY | 会话未就绪 | 是 |
| SESSION | 0x0202 | TRANSACTION_NOT_FOUND | 事务不存在或过期 | 否 |
| SESSION | 0x0203 | TRANSACTION_ID_IN_USE | 事务标识冲突 | 是 |
| SESSION | 0x0204 | BUSY | 并发窗口或队列已满 | 是 |
| SESSION | 0x0205 | TIMEOUT | 设备处理超时 | 依资源策略 |
| SESSION | 0x0206 | RESULT_UNKNOWN | 无法确认操作最终结果 | 不可盲目重试 |
| RESOURCE | 0x0301 | RESOURCE_NOT_FOUND | 资源不存在 | 否 |
| RESOURCE | 0x0302 | RESOURCE_NOT_SUPPORTED | 设备未声明该资源 | 否 |
| RESOURCE | 0x0303 | INVALID_ARGUMENT | 参数不符合 Schema | 否 |
| RESOURCE | 0x0304 | PRECONDITION_FAILED | 前置条件不满足 | 条件变化后 |
| RESOURCE | 0x0305 | STATE_CONFLICT | 状态版本冲突 | 重新读取后 |
| RESOURCE | 0x0306 | OPERATION_NOT_CANCELLABLE | 操作不支持取消 | 否 |
| RESOURCE | 0x0307 | DUPLICATE_REQUEST_TOKEN | Token 冲突或参数不一致 | 否 |
| SECURITY | 0x0401 | ENCRYPTION_REQUIRED | 要求加密链路 | 建立安全链路后 |
| SECURITY | 0x0402 | AUTHENTICATION_REQUIRED | 要求认证 | 完成认证后 |
| SECURITY | 0x0403 | AUTHORIZATION_DENIED | 未获操作授权 | 否 |
| SECURITY | 0x0404 | CREDENTIAL_EXPIRED | 凭据失效 | 更新凭据后 |
| SECURITY | 0x0405 | REPLAY_DETECTED | 检测到重放 | 否 |
| SECURITY | 0x0406 | BONDING_REQUIRED | 要求已建立 BLE Bonding | 建立 Bonding 后 |
| DEVICE | 0x0501 | DEVICE_FAULT | 设备内部执行失败 | 依设备策略 |
| DEVICE | 0x0502 | RESOURCE_EXHAUSTED | 内存、队列或硬件资源不足 | 退避后 |
| DEVICE | 0x0503 | HARDWARE_UNAVAILABLE | 所需硬件不可用 | 状态恢复后 |
| DEVICE | 0x0504 | OPERATION_ABORTED | 操作被设备中止 | 依资源策略 |

## 14.4 重试规则

错误码表中的默认 retryable 属性是注册表元数据，不是基础 RESPONSE 线缆字段。即使默认可重试，客户端也必须遵守资源幂等性、退避、可选请求去重 Token 和安全策略。RESULT_UNKNOWN 只有在资源声明状态查询/恢复机制时才可查询；否则必须保留未知结果，不得按“肯定未执行”处理。

## 14.5 承载错误映射

BLE 连接失败、GATT 超时、权限拒绝和订阅失败属于承载/平台错误。SDK 可映射为统一本地错误类型，但不得伪造为设备返回的 UDAS Error Response。应保留平台诊断信息，但不将平台私有数值写入线上标准。

## 14.6 注册与兼容

标准错误码由 UDAS 注册表分配。厂商私有错误使用独立厂商域或扩展标识。未知错误码必须保留原始域和值，并以通用失败方式呈现，不得映射为成功。
