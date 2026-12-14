import { useMemo, useRef, useState, type ChangeEvent } from "react";
import { buildResourceRequest } from "../domain/resourceCodec";
import { parseDeviceModelText, type DeviceModel } from "../domain/deviceModel";

type Props = {
  onUseInInspector: (hex: string) => void;
  onModelLoaded: (model: DeviceModel | null) => void;
  onSendRequest: (bytes: number[], resource: DeviceModel["resources"][number], timeoutMs: number) => void;
  canSend: boolean;
};

function toHex(bytes: number[]): string {
  return bytes.map((value) => value.toString(16).padStart(2, "0").toUpperCase()).join(" ");
}

export function ResourceWorkbench({ onUseInInspector, onModelLoaded, onSendRequest, canSend }: Props) {
  const fileRef = useRef<HTMLInputElement>(null);
  const nextTransactionId = useRef(1);
  const [modelText, setModelText] = useState("");
  const [model, setModel] = useState<DeviceModel | null>(null);
  const [modelError, setModelError] = useState<string | null>(null);
  const [selectedResourceId, setSelectedResourceId] = useState("");
  const [action, setAction] = useState<"READ" | "WRITE" | "INVOKE">("READ");
  const [valueText, setValueText] = useState("{}");
  const [expectedVersion, setExpectedVersion] = useState("");
  const [previewHex, setPreviewHex] = useState("");
  const [previewBytes, setPreviewBytes] = useState<number[]>([]);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [previewInfo, setPreviewInfo] = useState<string | null>(null);

  const selectedResource = useMemo(
    () => model?.resources.find((item) => item.resource_id === selectedResourceId) ?? null,
    [model, selectedResourceId]
  );

  const actions = useMemo(() => {
    if (!selectedResource) return [];
    if (selectedResource.kind === "property") {
      return [
        ...(selectedResource.readable ? ["READ" as const] : []),
        ...(selectedResource.writable ? ["WRITE" as const] : [])
      ];
    }
    if (selectedResource.kind === "operation") return ["INVOKE" as const];
    return [];
  }, [selectedResource]);

  const loadModel = () => {
    const result = parseDeviceModelText(modelText);
    if (!result.ok) {
      setModel(null);
      onModelLoaded(null);
      setModelError(`${result.code}: ${result.error}`);
      setSelectedResourceId("");
      return;
    }
    setModel(result.model);
    onModelLoaded(result.model);
    setModelError(null);
    setSelectedResourceId(result.model.resources[0]?.resource_id ?? "");
    setPreviewHex("");
    setPreviewBytes([]);
    setPreviewError(null);
    setPreviewInfo(`已导入 ${result.model.resources.length} 个资源；${result.warnings[0]}`);
  };

  const importFile = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;
    try {
      if (file.size > 2_000_000) throw new Error("Device Model 文件不能超过 2 MB。");
      const text = await file.text();
      setModelText(text);
      setModelError(null);
      setPreviewInfo(`已读取文件：${file.name}。请点击“校验并加载模型”。`);
    } catch (error) {
      setModelError(error instanceof Error ? error.message : String(error));
    } finally {
      event.target.value = "";
    }
  };

  const buildPreview = () => {
    if (!selectedResource) {
      setPreviewError("请先加载 Device Model 并选择资源。");
      return;
    }
    let value: unknown;
    if (action !== "READ") {
      try {
        value = JSON.parse(valueText) as unknown;
      } catch (error) {
        setPreviewError(`参数 JSON 无效：${error instanceof Error ? error.message : String(error)}`);
        return;
      }
    }
    let expectedStateVersion: number | undefined;
    if (expectedVersion.trim()) {
      expectedStateVersion = Number(expectedVersion);
      if (!Number.isInteger(expectedStateVersion) || expectedStateVersion < 0 || expectedStateVersion > 0xffffffff) {
        setPreviewError("Expected State Version 必须是 U32 整数。");
        return;
      }
    }
    let requestToken: number[] | undefined;
    if (selectedResource.request_token_required) {
      try {
        const token = new Uint8Array(16);
        window.crypto.getRandomValues(token);
        requestToken = Array.from(token);
      } catch {
        setPreviewError("当前运行环境无法安全生成 Request Token，已阻止构建。");
        return;
      }
    }
    const transactionId = nextTransactionId.current;
    nextTransactionId.current = transactionId >= 0xffffffff ? 1 : transactionId + 1;
    const result = buildResourceRequest({
      transactionId,
      resource: selectedResource,
      action,
      value,
      expectedStateVersion,
      requestToken
    });
    if (!result.ok) {
      setPreviewHex("");
      setPreviewError(`${result.code}: ${result.error}`);
      return;
    }
    const hex = toHex(result.bytes);
    setPreviewHex(hex);
    setPreviewBytes(result.bytes);
    setPreviewError(null);
    setPreviewInfo(`已生成离线 REQUEST 预览 · TX ${transactionId} · ${result.bytes.length} bytes。尚未发送到设备。`);
  };

  return (
    <section className="panel resource-workbench">
      <div className="panel-head">
        <div>
          <strong>Device Model · Resource Workbench</strong>
          <small>导入模型 → 选择 Property / Operation → 按 Schema 生成标准 REQUEST</small>
        </div>
        <div className="resource-import-actions">
          <button className="button subtle" onClick={() => fileRef.current?.click()}>导入 Device Model JSON</button>
          <button className="button primary" onClick={loadModel}>校验并加载模型</button>
          <input ref={fileRef} type="file" accept=".json,application/json" onChange={(event) => void importFile(event)} hidden />
        </div>
      </div>
      <div className="resource-model-input">
        <label>Device Model JSON
          <textarea value={modelText} onChange={(event) => setModelText(event.target.value)} placeholder="粘贴 Device Model JSON，或从文件导入。" rows={7} />
        </label>
        {modelError && <div className="ble-error"><strong>模型校验失败</strong><span>{modelError}</span></div>}
        {model && <div className="resource-model-summary">
          <strong>{model.identity.vendor_id} / {model.identity.model_id}</strong>
          <span>Model {model.model_version} · {model.capabilities.length} Capabilities · {model.resources.length} Resources</span>
        </div>}
        {previewInfo && <p className="semantic-footnote">{previewInfo}</p>}
      </div>
      {model && <div className="resource-interaction-grid">
        <div className="resource-list-panel">
          <strong>Resources</strong>
          {model.resources.map((resource) => (
            <button key={resource.resource_id} className={resource.resource_id === selectedResourceId ? "resource-item selected" : "resource-item"} onClick={() => {
              setSelectedResourceId(resource.resource_id);
              setPreviewHex("");
              setPreviewError(null);
              setExpectedVersion("");
              setAction(resource.kind === "operation" ? "INVOKE" : resource.kind === "property" && !resource.readable && resource.writable ? "WRITE" : "READ");
            }}>
              <span>{resource.kind.toUpperCase()}</span>
              <code>{resource.resource_id}</code>
            </button>
          ))}
        </div>
        <div className="resource-detail-panel">
          {selectedResource ? <>
            <div className="resource-detail-heading">
              <div><strong>{selectedResource.resource_id}</strong><small>{selectedResource.kind.toUpperCase()} · {selectedResource.capability_refs.join(", ")}</small></div>
            </div>
            {selectedResource.kind === "event" ? <div className="empty-state">Event 是设备主动发布的消息。基础 UDAS Profile 不定义通用 Subscribe 控制命令；此处仅展示模型定义，不生成虚构的订阅请求。</div> : <>
              <label>Interaction
                <select value={action} onChange={(event) => setAction(event.target.value as "READ" | "WRITE" | "INVOKE")}>
                  {actions.map((item) => <option key={item} value={item}>{item}</option>)}
                </select>
              </label>
              {action !== "READ" && <label>Input / Value JSON
                <textarea value={valueText} onChange={(event) => setValueText(event.target.value)} rows={5} placeholder="按资源 Schema 输入 JSON 值" />
              </label>}
              {action === "WRITE" && selectedResource.kind === "property" && selectedResource.state_versioned && <label>Expected State Version（可选）
                <input value={expectedVersion} onChange={(event) => setExpectedVersion(event.target.value)} inputMode="numeric" placeholder="U32" />
              </label>}
              {selectedResource.kind === "operation" && selectedResource.idempotency === "non_idempotent" && <p className="semantic-footnote">非幂等 Operation：超时后禁止盲目重试。若资源要求 Request Token，Studio 会为本次预览生成 16 字节去重 Token。</p>}
              <div className="resource-security">
                <strong>Security Policy</strong>
                <span>Encryption: {selectedResource.security.link_encryption} · Link Auth: {selectedResource.security.link_authentication} · Bonding: {selectedResource.security.bonding} · App Auth: {selectedResource.security.application_authorization}</span>
                <small>此页面展示资源策略；尚未完成设备安全上下文自动判定，真实发送前仍需单独完成安全预检。</small>
              </div>
              <button className="button primary" onClick={buildPreview}>生成 REQUEST HEX 预览</button>
            </>}
            {previewError && <div className="ble-error"><strong>请求构建失败</strong><span>{previewError}</span></div>}
            {previewHex && <div className="resource-preview">
              <strong>Encoded Request · Offline Preview</strong>
              <textarea readOnly value={previewHex} rows={5} />
              <div className="resource-preview-actions">
                <button className="button subtle" onClick={() => onUseInInspector(previewHex)}>载入 Inspector 三视图</button>
                <button className="button primary" disabled={!canSend} onClick={() => onSendRequest(previewBytes, selectedResource, selectedResource.timeout_ms ?? 10_000)}>发送到已就绪设备</button>
                <span>{canSend ? "发送前仍会执行资源安全策略与会话预检" : "需先连接设备并完成 UDAS Session Bootstrap"}</span>
              </div>
            </div>}
          </> : <div className="empty-state">选择一个资源开始构建请求。</div>}
        </div>
      </div>}
      {!model && <div className="empty-state">尚未加载 Device Model。可导入示例设备模型 JSON，资源清单将按模型声明展示；厂商 VES 包导入与完整 JSON Schema 验证仍在后续实现。</div>}
    </section>
  );
}
