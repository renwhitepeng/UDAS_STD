
### Kotlin 平台安全适配管理层

- 新增平台无关的 `PlatformSecuritySource`，作为 Kotlin 运行时获取可信 BLE 链路状态和应用身份状态的唯一输入边界；来源不可用或抛出异常时保持 fail closed。
- 新增 `PlatformSecurityAdapterManager`，按活动连接独立管理 `SecurityContextStore`，统一处理连接建立、链路安全变化、主体认证、断连、凭据撤销、所有权变更和恢复出厂。
- 安全状态刷新严格先 invalidate、再读取可信快照、最后使用 generation guard 绑定；断连/重连时旧 Provider 保持失效，新连接获得全新的 Store。
- 新增 Kotlin 自动化测试，覆盖初始未授权、可信快照绑定、来源不可用/异常、断连重连隔离、跨连接主体撤销、所有权/恢复出厂失效，以及断连与迟到异步快照的竞态。
- 明确该管理层不依赖 Android/iOS API，也不自动取消已经进入 handler 的在途 Operation；具体平台 BLE/SMP 状态采集、应用身份提供器和真机验证仍待完成。

