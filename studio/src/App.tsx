import { useEffect, useMemo, useRef, useState, type ChangeEvent } from "react";
import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { parseHex, toHexByte } from "./domain/hex";
import { decodeHexResult, decodeMessage, fieldName } from "./domain/protocol";
import { fragmentUdasMessage, UdasBleReassembler } from "./domain/udasFragmentation";
import { correlateObservation, correlateOperationEvent } from "./domain/interaction";
import { parseStudioSession, serializeStudioSession } from "./domain/session";
import { acceptProtocolInfo, beginUdasSession, decodeUdasProtocolInfo, markUdasDataChannelSubscribed, type UdasSessionSnapshot } from "./domain/udasSession";
import { ResourceWorkbench } from "./components/ResourceWorkbench";
import { decodeResourceResponse } from "./domain/resourceResponse";
import { decodeDeviceEvent, decodeResourceResult } from "./domain/resourceValueDecoder";
import type { DeviceModel, DeviceModelResource } from "./domain/deviceModel";

type NativeDecode = { ok: boolean; engine: string; status_code: number; status: string; error: string | null; message: null | { protocol_major: number; message_type: string; message_type_code: number; flags: number; header_length: number; payload_length: number; transaction_id: number; fields: Array<{ field_id: number; critical: boolean; length: number; value_hex: string; payload_offset: number }> } };

type Page = "Devices" | "Inspector" | "Interactions" | "Resources" | "Tests" | "Logs" | "Reports";
type ActivityLog = { id: number; time: string; level: "INFO" | "WARN" | "ERROR"; category: "SYSTEM" | "PROTOCOL" | "INTERACTION" | "SECURITY" | "TRANSPORT"; message: string; transactionId?: number; code?: string };
type InteractionRecord = { id: number; time: string; messageType: string; transactionId: number; fieldCount: number; outcome: "REQUEST_PENDING" | "RESPONSE_RECEIVED" | "RESULT_UNKNOWN" | "RESPONSE_MATCHED" | "RESPONSE_LATE" | "RESPONSE_UNMATCHED" | "EVENT_OBSERVED" | "CONTROL_OBSERVED"; matchedRequestId?: number; createdAtMs: number; liveRequest?: boolean; timeoutMs?: number; sessionGeneration: number; responseStatus?: string; responseDetail?: string; resourceId?: string; operationInstanceId?: string };
type BleDevice = { id: string; address: string; local_name: string | null; rssi: number | null; tx_power_level: number | null; service_uuids: string[] };
type GattService = { uuid: string; primary: boolean; characteristics: Array<{ uuid: string; properties: string; descriptors: string[] }> };
type BleNotificationEvent = { device_id: string; characteristic_uuid: string; value: number[]; received_at: string };
type BlePacket = { id: number; direction: "RX" | "TX"; characteristic: string; hex: string; time: string };

const pages: Page[] = ["Devices", "Inspector", "Interactions", "Resources", "Tests", "Logs", "Reports"];

function App() {
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [page, setPage] = useState<Page>("Inspector");
  const [activeDeviceModel, setActiveDeviceModel] = useState<DeviceModel | null>(null);
  const activeDeviceModelRef = useRef<DeviceModel | null>(null);
  const [hexInput, setHexInput] = useState("01 02 03 04");
  const [filter, setFilter] = useState("");
  const [nativeResult, setNativeResult] = useState<NativeDecode | null>(null);
  const [nativeError, setNativeError] = useState<string | null>(null);
  const [bleDevices, setBleDevices] = useState<BleDevice[]>([]);
  const [bleScanning, setBleScanning] = useState(false);
  const [bleError, setBleError] = useState<string | null>(null);
  const [bleConnectingId, setBleConnectingId] = useState<string | null>(null);
  const [bleConnectedDeviceId, setBleConnectedDeviceId] = useState<string | null>(null);
  const [gattServices, setGattServices] = useState<GattService[]>([]);
  const [subscribedGattUuids, setSubscribedGattUuids] = useState<string[]>([]);
  const [gattWriteHex, setGattWriteHex] = useState("");
  const [blePackets, setBlePackets] = useState<BlePacket[]>([]);
  const [attMtu, setAttMtu] = useState<number | null>(null);
  const reassemblerRef = useRef(new UdasBleReassembler(0xffff));
  const txTransferIdRef = useRef(1);
  const dataUuidRef = useRef("");
  const connectedDeviceRef = useRef<string | null>(null);
  const sessionRef = useRef<UdasSessionSnapshot>({ state: "DISCONNECTED" });
  const maxLogicalMessageRef = useRef(0);
  const attMtuRef = useRef<number | null>(null);
  const [udasControlUuid, setUdasControlUuid] = useState("");
  const [udasDataUuid, setUdasDataUuid] = useState("");
  const [udasProtocolInfoUuid, setUdasProtocolInfoUuid] = useState("");
  const [udasSession, setUdasSession] = useState<UdasSessionSnapshot>({ state: "DISCONNECTED" });
  const [selectedFieldOffset, setSelectedFieldOffset] = useState<number | null>(null);
  const [nextRecordId, setNextRecordId] = useState(3);
  const [interactions, setInteractions] = useState<InteractionRecord[]>([]);
  const interactionsRef = useRef<InteractionRecord[]>([]);
  const sessionGenerationRef = useRef(0);
  const resourceSendGuardRef = useRef(false);
  const [events, setEvents] = useState<ActivityLog[]>([
    { id: 1, time: "刚刚", level: "INFO" as const, category: "SYSTEM", message: "Studio 已启动：离线工作区就绪" },
    { id: 2, time: "刚刚", level: "WARN" as const, category: "TRANSPORT" as const, message: "尚未连接传输适配器；当前不执行真实设备 I/O" }
  ]);
  interactionsRef.current = interactions;
  activeDeviceModelRef.current = activeDeviceModel;
  dataUuidRef.current = udasDataUuid;
  connectedDeviceRef.current = bleConnectedDeviceId;
  sessionRef.current = udasSession;
  maxLogicalMessageRef.current = udasSession.protocolInfo?.maxLogicalMessage ?? 0;
  attMtuRef.current = attMtu;
  const parsed = useMemo(() => parseHex(hexInput), [hexInput]);
  const bytes = parsed.ok ? parsed.bytes : [];
  const decoded = useMemo(() => decodeHexResult(parsed), [parsed]);
  const selectField = (offset: number, fieldId: number) => {
    setSelectedFieldOffset(offset);
    addEvent(`已选择字段 ${fieldName(fieldId)}（偏移 0x${offset.toString(16).toUpperCase()}），三视图同步定位`);
  };
  const addEvent = (message: string, level: "INFO" | "WARN" | "ERROR" = "INFO", category: ActivityLog["category"] = "SYSTEM", details: { transactionId?: number; code?: string } = {}) => {
    const id = nextRecordId;
    setNextRecordId((value) => value + 1);
    setEvents((old) => [{ id, time: new Date().toLocaleTimeString(), level, category, message, ...details }, ...old].slice(0, 500));
  };

  const recordInteraction = (messageType: string, transactionId: number, fieldCount: number, liveRequest = false, timeoutMs = 10_000) => {
    const id = nextRecordId;
    setNextRecordId((value) => value + 1);
    const now = Date.now();
    const time = new Date(now).toLocaleTimeString();
    const correlation = correlateObservation(interactions, messageType, transactionId, sessionGenerationRef.current);
    if (correlation.matchedRequestId !== undefined) {
      setInteractions((old) => old.map((item) => item.id === correlation.matchedRequestId
        ? { ...item, outcome: correlation.late ? "RESPONSE_LATE" : "RESPONSE_MATCHED" }
        : item));
    }
    setInteractions((old) => [{ id, time, createdAtMs: now, liveRequest, timeoutMs, sessionGeneration: sessionGenerationRef.current, messageType, transactionId, fieldCount, outcome: correlation.outcome, matchedRequestId: correlation.matchedRequestId }, ...old].slice(0, 200));
    const message = correlation.late ? "收到迟到 RESPONSE，匹配已超时请求 #" + correlation.matchedRequestId
      : correlation.outcome === "RESPONSE_MATCHED" ? "RESPONSE 已匹配请求 #" + correlation.matchedRequestId
      : correlation.outcome === "RESPONSE_UNMATCHED" ? "RESPONSE 未找到当前工作区内的对应请求"
      : correlation.outcome === "REQUEST_PENDING" ? "REQUEST 等待同 Transaction ID 响应"
      : messageType + " 独立观察记录";
    addEvent(message, correlation.outcome === "RESPONSE_UNMATCHED" || correlation.late ? "WARN" : "INFO", "INTERACTION", { transactionId, code: correlation.late ? "RESPONSE_LATE" : correlation.outcome });
  };

  const scanBleDevices = async () => {
    setBleScanning(true);
    setBleError(null);
    setBleDevices([]);
    addEvent("开始调用原生 Windows BLE 扫描适配器", "INFO", "TRANSPORT", { code: "BLE_SCAN_STARTED" });
    try {
      const devices = await invoke<BleDevice[]>("ble_scan", { durationMs: 5_000 });
      setBleDevices(devices);
      addEvent(`BLE 扫描结束：发现 ${devices.length} 个设备`, "INFO", "TRANSPORT", { code: "BLE_SCAN_COMPLETED" });
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      setBleError(message);
      addEvent(`BLE 扫描失败：${message}`, "ERROR", "TRANSPORT", { code: "BLE_SCAN_FAILED" });
    } finally {
      setBleScanning(false);
    }
  };

  const connectBleDevice = async (device: BleDevice) => {
    setBleConnectingId(device.id);
    setBleError(null);
    addEvent(`正在连接 BLE 设备 ${device.local_name || device.address}`, "INFO", "TRANSPORT", { code: "BLE_CONNECT_STARTED" });
    try {
      const services = await invoke<GattService[]>("ble_connect", { deviceId: device.id });
      sessionGenerationRef.current += 1;
      setBleConnectedDeviceId(device.id);
      setGattServices(services);
      setUdasControlUuid("");
      setUdasDataUuid("");
      setUdasProtocolInfoUuid("");
      setUdasSession({ state: "GATT_CONNECTED" });
      sessionRef.current = { state: "GATT_CONNECTED" };
      setBlePackets([]);
      setAttMtu(null);
      attMtuRef.current = null;
      txTransferIdRef.current = 1;
      reassemblerRef.current.reset();
      addEvent(`GATT 连接成功并发现 ${services.length} 个服务；UDAS 握手尚未开始`, "INFO", "TRANSPORT", { code: "GATT_DISCOVERY_COMPLETED" });
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      setBleError(message);
      addEvent(`BLE 连接/GATT 发现失败：${message}`, "ERROR", "TRANSPORT", { code: "BLE_CONNECT_FAILED" });
    } finally {
      setBleConnectingId(null);
    }
  };

  const disconnectBleDevice = async (deviceId: string) => {
    try {
      await invoke("ble_disconnect", { deviceId });
      sessionGenerationRef.current += 1;
      setBleConnectedDeviceId(null);
      setGattServices([]);
      setSubscribedGattUuids([]);
      setUdasControlUuid("");
      setUdasDataUuid("");
      setUdasProtocolInfoUuid("");
      setUdasSession({ state: "DISCONNECTED" });
      sessionRef.current = { state: "DISCONNECTED" };
      setAttMtu(null);
      attMtuRef.current = null;
      txTransferIdRef.current = 1;
      reassemblerRef.current.reset();
      addEvent("BLE 设备已断开连接", "INFO", "TRANSPORT", { code: "BLE_DISCONNECTED" });
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      setBleError(message);
      addEvent(`BLE 断开连接失败：${message}`, "ERROR", "TRANSPORT", { code: "BLE_DISCONNECT_FAILED" });
    }
  };


  useEffect(() => {
    const transactionTimer = window.setInterval(() => {
      const now = Date.now();
      const expired = interactionsRef.current.filter((item) =>
        item.liveRequest === true &&
        item.messageType === "REQUEST" &&
        (item.outcome === "REQUEST_PENDING" || item.outcome === "RESPONSE_RECEIVED") &&
        now - item.createdAtMs >= (item.timeoutMs ?? 10_000)
      );
      if (expired.length === 0) return;
      const expiredIds = new Set(expired.map((item) => item.id));
      setInteractions((old) => old.map((item) => expiredIds.has(item.id) ? { ...item, outcome: "RESULT_UNKNOWN" } : item));
      setEvents((old): ActivityLog[] => [
        ...expired.map((item) => ({
          id: Date.now() + item.id,
          time: new Date().toLocaleTimeString(),
          level: "WARN" as const,
          category: "INTERACTION" as const,
          message: "REQUEST 超过默认 10 秒未收到 RESPONSE；设备端结果未知，禁止盲目重试非幂等操作",
          transactionId: item.transactionId,
          code: "RESULT_UNKNOWN"
        })),
        ...old
      ].slice(0, 500));
    }, 1000);
    return () => window.clearInterval(transactionTimer);
  }, []);

  useEffect(() => {
    const expiryTimer = window.setInterval(() => {
      if (reassemblerRef.current.expire(Date.now())) {
        const id = Date.now();
        setEvents((old): ActivityLog[] => [{ id, time: new Date().toLocaleTimeString(), level: "WARN" as const, category: "PROTOCOL" as const, message: "UDAS BLE 分片重组超时，已释放未完成消息缓存", code: "FRAGMENT_TIMEOUT" }, ...old].slice(0, 500));
      }
    }, 1000);
    return () => window.clearInterval(expiryTimer);
  }, []);

  useEffect(() => {
    let unlisten: (() => void) | undefined;
    let disposed = false;
    listen<BleNotificationEvent>("udas://ble-notification", (event) => {
      const packet = event.payload;
      const hex = packet.value.map((value) => toHexByte(value)).join(" ");
      setBlePackets((old): BlePacket[] => [{ id: Date.now(), direction: "RX" as const, characteristic: packet.characteristic_uuid, hex, time: new Date().toLocaleTimeString() }, ...old].slice(0, 200));
      const id = Date.now();
      setEvents((old): ActivityLog[] => [{ id, time: new Date().toLocaleTimeString(), level: "INFO" as const, category: "TRANSPORT" as const, message: "收到 GATT Notify/Indicate：" + packet.value.length + " bytes", code: "GATT_NOTIFICATION_RECEIVED" }, ...old].slice(0, 500));
      if (packet.device_id === connectedDeviceRef.current &&
          packet.characteristic_uuid.toLowerCase() === dataUuidRef.current.toLowerCase() &&
          (sessionRef.current.state === "PROFILE_READY" || sessionRef.current.state === "SESSION_READY")) {
        const negotiatedMtu = attMtuRef.current;
        if (negotiatedMtu !== null && packet.value.length > negotiatedMtu - 3) {
          const diagnosticId = Date.now();
          setEvents((old): ActivityLog[] => [{ id: diagnosticId, time: new Date().toLocaleTimeString(), level: "ERROR" as const, category: "PROTOCOL" as const, message: "收到的 GATT 特征值长度超过 ATT_MTU - 3", code: "FRAGMENT_ATT_MTU_EXCEEDED" }, ...old].slice(0, 500));
          return;
        }
        const result = reassemblerRef.current.feed(packet.value, Date.now());
        if (!result.ok) {
          const diagnosticId = Date.now();
          setEvents((old): ActivityLog[] => [{ id: diagnosticId, time: new Date().toLocaleTimeString(), level: "WARN" as const, category: "PROTOCOL" as const, message: result.error, code: result.code }, ...old].slice(0, 500));
        } else if (result.complete) {
          if (result.message.length > maxLogicalMessageRef.current) {
            const diagnosticId = Date.now();
            setEvents((old): ActivityLog[] => [{ id: diagnosticId, time: new Date().toLocaleTimeString(), level: "ERROR" as const, category: "PROTOCOL" as const, message: "重组消息长度 " + result.message.length + " 超过设备声明上限 " + maxLogicalMessageRef.current, code: "MESSAGE_LIMIT_EXCEEDED" }, ...old].slice(0, 500));
          } else {
            const decodedMessage = decodeMessage(result.message);
            if (!decodedMessage.ok) {
              const diagnosticId = Date.now();
              setEvents((old): ActivityLog[] => [{ id: diagnosticId, time: new Date().toLocaleTimeString(), level: "ERROR" as const, category: "PROTOCOL" as const, message: decodedMessage.error, code: decodedMessage.code }, ...old].slice(0, 500));
            } else {
              setHexInput(result.message.map((value) => toHexByte(value)).join(" "));
              const message = decodedMessage.message;
              const responseResult = message.messageType === "RESPONSE" ? decodeResourceResponse(decodedMessage) : null;
              const response = responseResult?.ok ? responseResult.response : null;
              const responseResource = response?.resourceId
                ? activeDeviceModelRef.current?.resources.find((item) => item.resource_id === response.resourceId)
                : undefined;
              const resultDecode = response && responseResource && response.resultHex !== undefined
                ? decodeResourceResult(response, responseResource)
                : null;
              const decodedResultValue = resultDecode?.ok && resultDecode.hasResult ? resultDecode.value : undefined;
              let eventResult: ReturnType<typeof decodeDeviceEvent> | null = null;
              if (message.messageType === "EVENT") {
                const resourceField = message.fields.find((field) => field.fieldId === 3);
                const eventResourceId = resourceField ? new TextDecoder("utf-8").decode(new Uint8Array(resourceField.valueHex.split(/\s+/).map((value) => Number.parseInt(value, 16)))) : null;
                const eventResource = activeDeviceModelRef.current?.resources.find((item) => item.kind === "event" && item.resource_id === eventResourceId);
                if (eventResource && eventResource.kind === "event") eventResult = decodeDeviceEvent(decodedMessage, eventResource);
                else eventResult = { ok: false, code: "EVENT_MODEL_RESOURCE_MISSING", error: eventResourceId ? "当前 Device Model 未声明 Event Resource：" + eventResourceId : "Event 缺少 RESOURCE_ID。" };
              }
              const deviceEvent = eventResult?.ok ? eventResult.event : null;
              const correlation = correlateObservation(interactionsRef.current, message.messageType, message.transactionId, sessionGenerationRef.current, response?.status);
              const operationInstanceHex = deviceEvent?.operationInstanceId?.map((value) => value.toString(16).padStart(2, "0")).join("").toUpperCase();
              const operationRequestId = operationInstanceHex
                ? correlateOperationEvent(interactionsRef.current, operationInstanceHex, sessionGenerationRef.current)
                : undefined;
              const matchedRequestId = correlation.matchedRequestId ?? operationRequestId;
              setInteractions((old) => {
                const record: InteractionRecord = {
                  id: Date.now(), time: new Date().toLocaleTimeString(), createdAtMs: Date.now(), sessionGeneration: sessionGenerationRef.current, messageType: message.messageType,
                  transactionId: message.transactionId, fieldCount: message.fields.length,
                  outcome: correlation.outcome, matchedRequestId,
                  responseStatus: response?.status,
                  resourceId: response?.resourceId ?? deviceEvent?.resourceId,
                  responseDetail: response ? response.semantics + (decodedResultValue !== undefined ? " · RESULT=" + JSON.stringify(decodedResultValue) : "") : deviceEvent ? JSON.stringify(deviceEvent.payload) : undefined,
                  operationInstanceId: response?.operationInstanceId?.map((value) => value.toString(16).padStart(2, "0")).join("").toUpperCase() ?? deviceEvent?.operationInstanceId?.map((value) => value.toString(16).padStart(2, "0")).join("").toUpperCase()
                };
                return [
                  ...old.map((item) => correlation.matchedRequestId === item.id && message.messageType === "RESPONSE"
                    ? { ...item, outcome: response?.status === "RECEIVED" ? "RESPONSE_RECEIVED" as const : correlation.late ? "RESPONSE_LATE" as const : "RESPONSE_MATCHED" as const, createdAtMs: response?.status === "RECEIVED" ? Date.now() : item.createdAtMs, responseStatus: response?.status, responseDetail: record.responseDetail, resourceId: response?.resourceId, operationInstanceId: record.operationInstanceId }
                    : item),
                  record
                ].slice(-200);
              });
              const diagnosticId = Date.now();
              const responseMessage = response
                ? "RESPONSE " + response.status + ": " + response.semantics + (response.resourceId ? " · " + response.resourceId : "") + (response.errorCode !== undefined ? " · Error " + response.errorDomain + ":" + response.errorCode : "")
                : responseResult && !responseResult.ok ? "RESPONSE 语义解析失败：" + responseResult.code + " · " + responseResult.error
                : resultDecode && !resultDecode.ok ? "RESPONSE RESULT Schema 解码失败：" + resultDecode.code + " · " + resultDecode.error
                : deviceEvent ? "EVENT " + deviceEvent.resourceId + " decoded: " + JSON.stringify(deviceEvent.payload) + (deviceEvent.eventSequence !== undefined ? " · seq " + deviceEvent.eventEpoch + ":" + deviceEvent.eventSequence : "")
                : eventResult && !eventResult.ok ? "EVENT 语义解析失败：" + eventResult.code + " · " + eventResult.error
                : "完整 UDAS " + message.messageType + " 已重组并通过帧/TLV 校验";
              setEvents((old): ActivityLog[] => [{
                id: diagnosticId, time: new Date().toLocaleTimeString(),
                level: correlation.late || (responseResult && !responseResult.ok) || (resultDecode && !resultDecode.ok) || (eventResult && !eventResult.ok) ? "WARN" as const : response?.status === "FAILED" || response?.status === "UNKNOWN" ? "WARN" as const : "INFO" as const,
                category: (responseResult && !responseResult.ok) || (resultDecode && !resultDecode.ok) || (eventResult && !eventResult.ok) ? "PROTOCOL" as const : "INTERACTION" as const,
                message: responseMessage + "；TX=" + message.transactionId,
                transactionId: message.transactionId,
                code: correlation.late ? "RESPONSE_LATE" : response ? (resultDecode && !resultDecode.ok ? resultDecode.code : "UDAS_RESPONSE_" + response.status) : responseResult && !responseResult.ok ? responseResult.code : deviceEvent ? "UDAS_EVENT_DECODED" : eventResult && !eventResult.ok ? eventResult.code : "UDAS_MESSAGE_DECODED"
              }, ...old].slice(0, 500));
            }
          }
        }
      }
    }).then((stop) => { if (disposed) stop(); else unlisten = stop; }).catch((error) => {
      const id = Date.now();
      setEvents((old): ActivityLog[] => [{ id, time: new Date().toLocaleTimeString(), level: "ERROR" as const, category: "TRANSPORT" as const, message: `BLE 通知监听初始化失败：${String(error)}`, code: "GATT_LISTENER_FAILED" }, ...old].slice(0, 500));
    });
    return () => { disposed = true; unlisten?.(); };
  }, []);

  const readGattCharacteristic = async (uuid: string) => {
    if (!bleConnectedDeviceId) return;
    try {
      const value = await invoke<number[]>("ble_gatt_read", { deviceId: bleConnectedDeviceId, characteristicUuid: uuid });
      const hex = value.map((byte) => toHexByte(byte)).join(" ");
      setBlePackets((old) => [{ id: Date.now(), direction: "RX" as const, characteristic: uuid, hex, time: new Date().toLocaleTimeString() }, ...old].slice(0, 200));
      addEvent(`GATT Read 成功：${value.length} bytes`, "INFO", "TRANSPORT", { code: "GATT_READ_COMPLETED" });
    } catch (error) {
      addEvent(`GATT Read 失败：${String(error)}`, "ERROR", "TRANSPORT", { code: "GATT_READ_FAILED" });
    }
  };

  const writeGattCharacteristic = async (uuid: string) => {
    if (!bleConnectedDeviceId) return;
    const parsedValue = parseHex(gattWriteHex);
    if (!parsedValue.ok) { addEvent(parsedValue.error, "WARN", "TRANSPORT", { code: "GATT_WRITE_INVALID_HEX" }); return; }
    try {
      await invoke("ble_gatt_write", { deviceId: bleConnectedDeviceId, characteristicUuid: uuid, value: parsedValue.bytes });
      setBlePackets((old) => [{ id: Date.now(), direction: "TX" as const, characteristic: uuid, hex: parsedValue.normalized, time: new Date().toLocaleTimeString() }, ...old].slice(0, 200));
      addEvent(`GATT Write Request 已完成：${parsedValue.bytes.length} bytes；不代表 UDAS 业务响应`, "INFO", "TRANSPORT", { code: "GATT_WRITE_COMPLETED" });
    } catch (error) {
      addEvent(`GATT Write Request 失败：${String(error)}`, "ERROR", "TRANSPORT", { code: "GATT_WRITE_FAILED" });
    }
  };

  const sendUdasMessage = async () => {
    if (!bleConnectedDeviceId || udasSession.state !== "SESSION_READY" || attMtu === null) {
      addEvent("UDAS Session 未就绪或尚未读取协商 ATT MTU", "WARN", "PROTOCOL", { code: "UDAS_SEND_NOT_READY" });
      return;
    }
    if (resourceSendGuardRef.current) {
      addEvent("另一条 UDAS 消息正在写入 GATT，当前发送已阻止。", "WARN", "INTERACTION", { code: "UDAS_SEND_BUSY" });
      return;
    }
    if (!udasControlUuid || txTransferIdRef.current === 0) {
      addEvent("Control Point 未映射，或本会话 Transfer ID 已耗尽；请重新连接设备", "ERROR", "PROTOCOL", { code: "UDAS_TRANSFER_ID_EXHAUSTED" });
      return;
    }
    const parsedMessage = parseHex(gattWriteHex);
    if (!parsedMessage.ok) { addEvent(parsedMessage.error, "WARN", "PROTOCOL", { code: "UDAS_SEND_INVALID_HEX" }); return; }
    const decodedMessage = decodeMessage(parsedMessage.bytes);
    if (!decodedMessage.ok) { addEvent("UDAS 帧校验失败：" + decodedMessage.error, "ERROR", "PROTOCOL", { code: decodedMessage.code }); return; }
    if (decodedMessage.message.messageType === "EVENT" || decodedMessage.message.messageType === "RESPONSE") {
      addEvent("Controller 发送方向不允许发送 EVENT / RESPONSE。", "ERROR", "PROTOCOL", { code: "UDAS_DIRECTION_INVALID" });
      return;
    }
    if (decodedMessage.message.messageType === "REQUEST") {
      const resourceIdField = decodedMessage.message.fields.find((field) => field.fieldId === 3);
      const resourceKindField = decodedMessage.message.fields.find((field) => field.fieldId === 2);
      let resourceId = "";
      try {
        resourceId = resourceIdField
          ? new TextDecoder("utf-8", { fatal: true }).decode(new Uint8Array(resourceIdField.valueHex.split(" ").filter(Boolean).map((value) => Number.parseInt(value, 16))))
          : "";
      } catch {
        addEvent("Raw REQUEST RESOURCE_ID 不是合法 UTF-8。", "ERROR", "PROTOCOL", { code: "RESOURCE_ID_UTF8" });
        return;
      }
      const resource = activeDeviceModelRef.current?.resources.find((item) => item.resource_id === resourceId);
      const expectedKind = resource?.kind === "property" ? 1 : resource?.kind === "operation" ? 2 : 0;
      const encodedKind = resourceKindField ? Number.parseInt(resourceKindField.valueHex, 16) : 0;
      if (!resource || expectedKind !== encodedKind) {
        addEvent("Raw REQUEST 无法与已加载 Device Model 中的 Resource ID / Kind 对应；为避免绕过资源安全策略，已阻止发送。", "ERROR", "SECURITY", { code: "RAW_RESOURCE_MODEL_REQUIRED" });
        return;
      }
      const argumentsField = decodedMessage.message.fields.find((field) => field.fieldId === 4);
      if (resource.kind === "property" && ((!argumentsField && resource.readable !== true) || (argumentsField && resource.writable !== true))) {
        addEvent("Raw REQUEST 的 Property Read/Write 权限与 Device Model 声明不匹配。", "ERROR", "SECURITY", { code: "RAW_RESOURCE_ACCESS_DENIED" });
        return;
      }
      if (resource.kind === "operation" && !argumentsField) {
        addEvent("Operation Invoke 必须携带 Schema-defined ARGUMENTS。", "ERROR", "PROTOCOL", { code: "RAW_OPERATION_ARGUMENTS_MISSING" });
        return;
      }
      if (resource.request_token_required) {
        const tokenField = decodedMessage.message.fields.find((field) => field.fieldId === 9);
        if (!tokenField || tokenField.valueHex.split(" ").filter(Boolean).length !== 16) {
          addEvent("该资源要求 16 字节 REQUEST_TOKEN；Raw REQUEST 已阻止发送。", "ERROR", "SECURITY", { code: "REQUEST_TOKEN_REQUIRED" });
          return;
        }
      }
      if (resource.security.link_encryption !== "not_required" ||
          resource.security.link_authentication !== "not_required" ||
          resource.security.bonding === "required" ||
          resource.security.application_authorization !== "public") {
        addEvent("Raw REQUEST 的资源安全策略未能在当前 BLE Host 上得到证明；已 fail closed。", "ERROR", "SECURITY", { code: "RESOURCE_SECURITY_UNVERIFIED" });
        return;
      }
    }
    if (decodedMessage.message.messageType === "REQUEST" && interactionsRef.current.some((item) =>
      item.sessionGeneration === sessionGenerationRef.current &&
      item.liveRequest === true &&
      item.messageType === "REQUEST" &&
      (item.outcome === "REQUEST_PENDING" || item.outcome === "RESPONSE_RECEIVED" || item.outcome === "RESULT_UNKNOWN")
    )) {
      addEvent("当前已有未决 REQUEST；基础发送路径限制为单个未决事务。", "WARN", "INTERACTION", { code: "UDAS_INFLIGHT_LIMIT" });
      return;
    }
    if (parsedMessage.bytes.length > (udasSession.protocolInfo?.maxLogicalMessage ?? 0)) {
      addEvent("待发送消息超过设备 Protocol Info 声明的最大逻辑消息长度", "ERROR", "PROTOCOL", { code: "MESSAGE_LIMIT_EXCEEDED" });
      return;
    }
    const transferId = txTransferIdRef.current;
    let fragments: number[][];
    try {
      fragments = fragmentUdasMessage(parsedMessage.bytes, attMtu, transferId);
    } catch (error) {
      addEvent("UDAS 分片失败：" + String(error), "ERROR", "PROTOCOL", { code: "FRAGMENT_ENCODE_FAILED" });
      return;
    }
    if (interactionsRef.current.some((item) => item.sessionGeneration === sessionGenerationRef.current && item.transactionId === decodedMessage.message.transactionId)) {
      addEvent("Transaction ID 已在当前 Session 使用；拒绝重复发送。", "ERROR", "INTERACTION", { transactionId: decodedMessage.message.transactionId, code: "TRANSACTION_ID_REUSED" });
      return;
    }
    txTransferIdRef.current = transferId === 0xffff ? 0 : transferId + 1;
    resourceSendGuardRef.current = true;
    recordInteraction(decodedMessage.message.messageType, decodedMessage.message.transactionId, decodedMessage.message.fields.length, true);
    addEvent("发送 UDAS " + decodedMessage.message.messageType + "：" + parsedMessage.bytes.length + " bytes，拆分为 " + fragments.length + " 个分片，Transfer ID=" + transferId, "INFO", "PROTOCOL", { transactionId: decodedMessage.message.transactionId, code: "UDAS_TX_STARTED" });
    try {
      for (let index = 0; index < fragments.length; index += 1) {
        await invoke("ble_gatt_write", { deviceId: bleConnectedDeviceId, characteristicUuid: udasControlUuid, value: fragments[index] });
        const fragmentHex = fragments[index].map((value) => toHexByte(value)).join(" ");
        setBlePackets((old): BlePacket[] => [{ id: Date.now(), direction: "TX" as const, characteristic: udasControlUuid, hex: fragmentHex, time: new Date().toLocaleTimeString() }, ...old].slice(0, 200));
      }
      addEvent("UDAS 分片发送完成：" + fragments.length + " 个 GATT Write Request 已获 ATT 响应；业务结果仍待 UDAS Response", "INFO", "INTERACTION", { transactionId: decodedMessage.message.transactionId, code: "UDAS_TX_ATT_CONFIRMED" });
    } catch (error) {
      addEvent("UDAS 分片发送中断（Transfer ID=" + transferId + "，不自动重试）：" + String(error) + "。设备业务执行状态不能据此确认。", "ERROR", "TRANSPORT", { transactionId: decodedMessage.message.transactionId, code: "UDAS_TX_PARTIAL_UNKNOWN" });
    } finally {
      resourceSendGuardRef.current = false;
    }
  };


  const sendResourceRequest = async (bytes: number[], resource: DeviceModelResource, timeoutMs: number) => {
    if (!bleConnectedDeviceId || udasSession.state !== "SESSION_READY" || attMtu === null || !udasControlUuid) {
      addEvent("资源请求发送被阻止：BLE / UDAS Session / Control Point 尚未就绪", "WARN", "INTERACTION", { code: "RESOURCE_SEND_NOT_READY" });
      return;
    }
    if (resourceSendGuardRef.current) {
      addEvent("另一条资源请求正在写入 GATT，当前请求已阻止。", "WARN", "INTERACTION", { code: "RESOURCE_SEND_BUSY" });
      return;
    }
    const security = resource.security;
    if (security.link_encryption !== "not_required" ||
        security.link_authentication !== "not_required" ||
        security.bonding === "required" ||
        security.application_authorization !== "public") {
      addEvent("资源请求发送被安全预检阻止：当前 Studio 尚不能证明该设备会话满足资源声明的加密、认证、Bonding 或应用授权要求；已 fail closed。", "ERROR", "SECURITY", { code: "RESOURCE_SECURITY_UNVERIFIED" });
      return;
    }
    if (!Number.isInteger(timeoutMs) || timeoutMs < 1 || timeoutMs > 600_000) {
      addEvent("资源 timeout_ms 必须在 1..600000 范围内", "ERROR", "INTERACTION", { code: "RESOURCE_TIMEOUT_INVALID" });
      return;
    }
    const sessionRequests = interactionsRef.current.filter((item) =>
      item.sessionGeneration === sessionGenerationRef.current &&
      item.liveRequest === true &&
      item.messageType === "REQUEST" &&
      (item.outcome === "REQUEST_PENDING" || item.outcome === "RESPONSE_RECEIVED" || item.outcome === "RESULT_UNKNOWN")
    );
    if (sessionRequests.length > 0) {
      addEvent("当前基础发送路径限制为单个未决 REQUEST；先等待响应或明确处理 RESULT_UNKNOWN。", "WARN", "INTERACTION", { code: "RESOURCE_INFLIGHT_LIMIT" });
      return;
    }
    const decoded = decodeMessage(bytes);
    if (!decoded.ok || decoded.message.messageType !== "REQUEST") {
      addEvent("资源请求字节不是有效 UDAS REQUEST：" + (decoded.ok ? "Message Type 必须为 REQUEST。" : decoded.error), "ERROR", "PROTOCOL", { code: "RESOURCE_REQUEST_INVALID" });
      return;
    }
    if (bytes.length > (udasSession.protocolInfo?.maxLogicalMessage ?? 0)) {
      addEvent("资源请求超过设备 Protocol Info 声明的最大逻辑消息长度", "ERROR", "PROTOCOL", { code: "MESSAGE_LIMIT_EXCEEDED" });
      return;
    }
    const resourceIdField = decoded.message.fields.find((field) => field.fieldId === 3);
    const resourceKindField = decoded.message.fields.find((field) => field.fieldId === 2);
    const encodedResourceId = resourceIdField
      ? new TextDecoder("utf-8", { fatal: true }).decode(new Uint8Array(resourceIdField.valueHex.split(" ").filter(Boolean).map((value) => Number.parseInt(value, 16))))
      : "";
    const encodedResourceKind = resourceKindField ? Number.parseInt(resourceKindField.valueHex, 16) : 0;
    const expectedResourceKind = resource.kind === "property" ? 1 : resource.kind === "operation" ? 2 : 3;
    if (encodedResourceId !== resource.resource_id || encodedResourceKind !== expectedResourceKind) {
      addEvent("请求帧中的 RESOURCE_ID / RESOURCE_KIND 与当前 Workbench 选择不一致，已阻止发送。", "ERROR", "PROTOCOL", { transactionId: decoded.message.transactionId, code: "RESOURCE_IDENTITY_MISMATCH" });
      return;
    }
    if (interactionsRef.current.some((item) => item.sessionGeneration === sessionGenerationRef.current && item.transactionId === decoded.message.transactionId)) {
      addEvent("Transaction ID 已在当前 Session 使用；为避免错误关联，拒绝重复发送。", "ERROR", "INTERACTION", { transactionId: decoded.message.transactionId, code: "TRANSACTION_ID_REUSED" });
      return;
    }
    const transferId = txTransferIdRef.current;
    let fragments: number[][];
    try {
      fragments = fragmentUdasMessage(bytes, attMtu, transferId);
    } catch (error) {
      addEvent("资源请求分片失败：" + String(error), "ERROR", "PROTOCOL", { code: "RESOURCE_FRAGMENT_FAILED" });
      return;
    }
    txTransferIdRef.current = transferId === 0xffff ? 0 : transferId + 1;
    resourceSendGuardRef.current = true;
    recordInteraction("REQUEST", decoded.message.transactionId, decoded.message.fields.length, true, timeoutMs);
    addEvent("资源 REQUEST 已登记待响应：Resource=" + resource.resource_id + " · TX=" + decoded.message.transactionId + " · timeout=" + timeoutMs + "ms；开始分片发送。", "INFO", "INTERACTION", { transactionId: decoded.message.transactionId, code: "RESOURCE_REQUEST_STARTED" });
    try {
      for (let index = 0; index < fragments.length; index += 1) {
        await invoke("ble_gatt_write", { deviceId: bleConnectedDeviceId, characteristicUuid: udasControlUuid, value: fragments[index] });
        const fragmentHex = fragments[index].map((value) => toHexByte(value)).join(" ");
        setBlePackets((old): BlePacket[] => [{ id: Date.now(), direction: "TX" as const, characteristic: udasControlUuid, hex: fragmentHex, time: new Date().toLocaleTimeString() }, ...old].slice(0, 200));
      }
      addEvent("资源 REQUEST 分片已获 ATT Write Response；这不代表设备已完成业务操作，仍等待 UDAS RESPONSE。", "INFO", "INTERACTION", { transactionId: decoded.message.transactionId, code: "RESOURCE_ATT_CONFIRMED" });
    } catch (error) {
      addEvent("资源 REQUEST 发送中断且不自动重试；设备端结果可能未知：" + String(error), "ERROR", "TRANSPORT", { transactionId: decoded.message.transactionId, code: "RESOURCE_TX_PARTIAL_UNKNOWN" });
    } finally {
      resourceSendGuardRef.current = false;
    }
  };

  const subscribeGattCharacteristic = async (uuid: string) => {
    if (!bleConnectedDeviceId) return;
    try {
      await invoke("ble_gatt_subscribe", { deviceId: bleConnectedDeviceId, characteristicUuid: uuid });
      setSubscribedGattUuids((old) => old.includes(uuid) ? old : [...old, uuid]);
      addEvent(`已订阅 GATT Notify/Indicate：${uuid}`, "INFO", "TRANSPORT", { code: "GATT_SUBSCRIBED" });
    } catch (error) {
      addEvent(`GATT 订阅失败：${String(error)}`, "ERROR", "TRANSPORT", { code: "GATT_SUBSCRIBE_FAILED" });
    }
  };

  const unsubscribeGattCharacteristic = async (uuid: string) => {
    if (!bleConnectedDeviceId) return;
    try {
      await invoke("ble_gatt_unsubscribe", { deviceId: bleConnectedDeviceId, characteristicUuid: uuid });
      setSubscribedGattUuids((old) => old.filter((item) => item !== uuid));
      addEvent(`已取消 GATT 订阅：${uuid}`, "INFO", "TRANSPORT", { code: "GATT_UNSUBSCRIBED" });
    } catch (error) {
      addEvent(`取消 GATT 订阅失败：${String(error)}`, "ERROR", "TRANSPORT", { code: "GATT_UNSUBSCRIBE_FAILED" });
    }
  };


  const startUdasSession = async () => {
    if (!bleConnectedDeviceId) return;
    const selected = [udasControlUuid, udasDataUuid, udasProtocolInfoUuid];
    if (selected.some((uuid) => !uuid) || new Set(selected).size !== 3) {
      addEvent("UDAS 特征角色映射不完整或重复；请分别选择 Control Point、Data、Protocol Info", "WARN", "PROTOCOL", { code: "UDAS_PROFILE_MAPPING_INVALID" });
      setUdasSession({ state: "ERROR", error: "必须选择三个不同的 GATT 特征值。" });
      sessionRef.current = { state: "ERROR", error: "必须选择三个不同的 GATT 特征值。" };
      return;
    }
    const characteristics = gattServices.flatMap((service) => service.characteristics);
    const control = characteristics.find((item) => item.uuid === udasControlUuid);
    const data = characteristics.find((item) => item.uuid === udasDataUuid);
    const info = characteristics.find((item) => item.uuid === udasProtocolInfoUuid);
    if (!control?.properties.includes("WRITE") || !(data?.properties.includes("NOTIFY") || data?.properties.includes("INDICATE")) || !info?.properties.includes("READ")) {
      addEvent("GATT 特征属性不符合 UDAS BLE 基础 Profile 角色要求", "ERROR", "PROTOCOL", { code: "UDAS_PROFILE_PROPERTIES_INVALID" });
      setUdasSession({ state: "INCOMPATIBLE", error: "Control Point 需要 Write，Data 需要 Notify/Indicate，Protocol Info 需要 Read。" });
      sessionRef.current = { state: "INCOMPATIBLE", error: "Control Point 需要 Write，Data 需要 Notify/Indicate，Protocol Info 需要 Read。" };
      return;
    }

    setUdasSession(beginUdasSession());
    sessionRef.current = beginUdasSession();
    addEvent("开始 UDAS BLE Session Bootstrap：读取 Protocol Info", "INFO", "PROTOCOL", { code: "UDAS_SESSION_BOOTSTRAP_STARTED" });
    try {
      const bytes = await invoke<number[]>("ble_gatt_read", { deviceId: bleConnectedDeviceId, characteristicUuid: udasProtocolInfoUuid });
      setBlePackets((old): BlePacket[] => [{ id: Date.now(), direction: "RX" as const, characteristic: udasProtocolInfoUuid, hex: bytes.map(toHexByte).join(" "), time: new Date().toLocaleTimeString() }, ...old].slice(0, 200));
      const decoded = decodeUdasProtocolInfo(bytes);
      if (!decoded.ok) {
        const failed = { state: "ERROR" as const, error: decoded.error };
        setUdasSession(failed);
        sessionRef.current = failed;
        addEvent(decoded.error, "ERROR", "PROTOCOL", { code: decoded.code });
        return;
      }
      const profileReady = acceptProtocolInfo(beginUdasSession(), bytes);
      setUdasSession(profileReady);
      sessionRef.current = profileReady;
      maxLogicalMessageRef.current = decoded.value.maxLogicalMessage;
      if (profileReady.state !== "PROFILE_READY") {
        addEvent(profileReady.error || "UDAS Protocol/Profile 不兼容", "ERROR", "PROTOCOL", { code: "UDAS_PROFILE_INCOMPATIBLE" });
        return;
      }
      const negotiatedMtu = await invoke<number>("ble_get_mtu", { deviceId: bleConnectedDeviceId });
      setAttMtu(negotiatedMtu);
      attMtuRef.current = negotiatedMtu;
      reassemblerRef.current.reset();
      txTransferIdRef.current = 1;
      addEvent(`Protocol Info 兼容：Protocol ${decoded.value.protocolMajor}.${decoded.value.protocolMinor} / BLE Profile ${decoded.value.profileMajor}.${decoded.value.profileMinor}，最大逻辑消息 ${decoded.value.maxLogicalMessage} bytes`, "INFO", "PROTOCOL", { code: "UDAS_PROTOCOL_INFO_VALID" });
      reassemblerRef.current = new UdasBleReassembler(decoded.value.maxLogicalMessage);
      await invoke("ble_gatt_subscribe", { deviceId: bleConnectedDeviceId, characteristicUuid: udasDataUuid });
      setSubscribedGattUuids((old) => old.includes(udasDataUuid) ? old : [...old, udasDataUuid]);
      const ready = markUdasDataChannelSubscribed(profileReady);
      setUdasSession(ready);
      sessionRef.current = ready;
      addEvent("UDAS BLE Session 已就绪：逻辑消息分片发送、接收重组与帧/TLV 解码已启用", "INFO", "PROTOCOL", { code: "UDAS_SESSION_READY" });
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      setUdasSession({ state: "ERROR", error: message });
      sessionRef.current = { state: "ERROR", error: message };
      addEvent(`UDAS Session Bootstrap 失败：${message}`, "ERROR", "PROTOCOL", { code: "UDAS_SESSION_BOOTSTRAP_FAILED" });
    }
  };

  const compareWithNative = async () => {
    if (!parsed.ok) { setNativeError("请先输入合法 HEX。"); return; }
    setNativeError(null);
    setNativeResult(null);
    try {
      const result = await invoke<NativeDecode>("decode_message_native", { bytes: parsed.bytes });
      setNativeResult(result);
      const local = decodeHexResult(parsed);
      const same = local?.ok === result.ok && (local?.ok ? result.message?.message_type === local.message.messageType && result.message?.transaction_id === local.message.transactionId && JSON.stringify(result.message?.fields.map(x => [x.field_id, x.critical, x.length, x.value_hex, x.payload_offset])) === JSON.stringify(local.message.fields.map(x => [x.fieldId, x.critical, x.length, x.valueHex, x.offset])) : local?.code === result.status);
      addEvent(same ? "C 参考 Codec 与 Studio 本地解析结果一致" : "C 参考 Codec 与 Studio 本地解析结果不一致", same ? "INFO" : "ERROR");
    } catch (error) {
      setNativeError(error instanceof Error ? error.message : String(error));
      addEvent("Native C Codec 调用失败：请确认正在运行 Tauri 桌面宿主", "WARN");
    }
  };

  const saveSession = async () => {
    try {
      const payload = serializeStudioSession({ schemaVersion: 1, savedAt: new Date().toISOString(), hexInput, interactions, events });
      await invoke("session_save", { payload });
      addEvent("当前工作区已保存到 UDAS Studio SQLite 数据库", "INFO", "SYSTEM", { code: "SESSION_SAVED" });
    } catch (error) {
      addEvent(`会话保存失败：${error instanceof Error ? error.message : String(error)}`, "ERROR", "SYSTEM", { code: "SESSION_SAVE_FAILED" });
    }
  };

  const exportSession = () => {
    try {
      const snapshot = { schemaVersion: 1 as const, savedAt: new Date().toISOString(), hexInput, interactions, events };
      const blob = new Blob([serializeStudioSession(snapshot)], { type: "application/json;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `udas-studio-session-${new Date().toISOString().replace(/[:.]/g, "-")}.json`;
      link.click();
      URL.revokeObjectURL(url);
      addEvent("会话 JSON 已导出", "INFO", "SYSTEM", { code: "SESSION_EXPORTED" });
    } catch (error) {
      addEvent(`会话导出失败：${error instanceof Error ? error.message : String(error)}`, "ERROR", "SYSTEM", { code: "SESSION_EXPORT_FAILED" });
    }
  };

  const importSession = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    if (file.size > 2_000_000) { addEvent("导入文件超过 2 MB 限制", "ERROR", "SYSTEM", { code: "SESSION_FILE_TOO_LARGE" }); return; }
    try {
      const session = parseStudioSession(await file.text());
      if (!session) { addEvent("会话文件格式无效或版本不兼容，未导入", "ERROR", "SYSTEM", { code: "SESSION_IMPORT_INVALID" }); return; }
      setHexInput(session.hexInput);
      setSelectedFieldOffset(null);
      setInteractions(session.interactions);
      setEvents(session.events);
      setNextRecordId(Math.max(2, ...session.events.map((item) => item.id), ...session.interactions.map((item) => item.id)) + 1);
      addEvent("会话 JSON 导入成功", "INFO", "SYSTEM", { code: "SESSION_IMPORTED" });
    } catch (error) {
      addEvent(`会话导入失败：${error instanceof Error ? error.message : String(error)}`, "ERROR", "SYSTEM", { code: "SESSION_IMPORT_FAILED" });
    }
  };

  const restoreSession = async () => {
    try {
      const raw = await invoke<string | null>("session_load");
      const session = raw ? parseStudioSession(raw) : null;
      if (!session) { addEvent("未找到有效的 SQLite 会话，或数据库内容未通过 Schema 校验", "WARN", "SYSTEM", { code: "SESSION_NOT_FOUND" }); return; }
      setHexInput(session.hexInput);
      setSelectedFieldOffset(null);
      setInteractions(session.interactions);
      setEvents(session.events);
      setNextRecordId(Math.max(2, ...session.events.map((item) => item.id), ...session.interactions.map((item) => item.id)) + 1);
      addEvent("已从 SQLite 数据库恢复本地会话快照", "INFO", "SYSTEM", { code: "SESSION_RESTORED" });
    } catch (error) {
      addEvent(`会话恢复失败：${error instanceof Error ? error.message : String(error)}`, "ERROR", "SYSTEM", { code: "SESSION_RESTORE_FAILED" });
    }
  };

  const inspect = () => {
    if (!parsed.ok) { addEvent(parsed.error, "ERROR"); return; }
    const result = decodeHexResult(parsed);
    addEvent(result?.ok ? `UDAS ${result.message.messageType} 解码成功；${result.message.fields.length} 个 TLV 字段` : `协议解析失败：${result && !result.ok ? result.error : "未知错误"}`, result?.ok ? "INFO" : "WARN", "PROTOCOL", result?.ok ? { transactionId: result.message.transactionId } : { code: result && !result.ok ? result.code : "UNKNOWN" });
    if (result?.ok) recordInteraction(result.message.messageType, result.message.transactionId, result.message.fields.length);
  };

  return <div className="app-shell">
    <header className="topbar">
      <div className="brand"><div className="brand-mark">U</div><div><strong>UDAS Studio</strong><small>Universal Device Access Standard</small></div></div>
      <div className="top-status"><span className="status-dot" /> OFFLINE WORKSPACE <span className="version">v0.1.0-dev</span></div>
      <div className="top-actions"><button className="button subtle" onClick={saveSession}>保存会话</button><button className="button subtle" onClick={restoreSession}>恢复会话</button><button className="button subtle" onClick={exportSession}>导出 JSON</button><button className="button subtle" onClick={() => fileInputRef.current?.click()}>导入 JSON</button><input ref={fileInputRef} type="file" accept="application/json,.json" onChange={importSession} style={{ display: "none" }} /><button className="button subtle" onClick={() => addEvent("帮助：会话文件包含 HEX、交互观察和诊断日志；请勿将敏感设备数据分享给他人")}>帮助</button></div>
    </header>

    <div className="workspace">
      <aside className="sidebar">
        <div className="side-heading">WORKSPACE</div>
        {pages.map((item, i) => <button key={item} className={`nav-item ${page === item ? "active" : ""}`} onClick={() => setPage(item)}>
          <span className="nav-icon">{["◈", "⌘", "⇄", "▦", "✓", "≡", "▤"][i]}</span>{item}
          {item === "Inspector" && <span className="nav-count">01</span>}
        </button>)}
        <div className="side-divider" />
        <div className="side-heading">CONNECTIONS</div>
        <div className="empty-device"><span className="device-icon">⌁</span><span>No device connected</span><small>BLE adapter unavailable</small></div>
        <div className="sidebar-foot"><span className="status-dot muted" /> Transport: not configured</div>
      </aside>

      <main className="main-area">
        <div className="breadcrumb"><span>UDAS Studio</span><b>/</b><strong>{page}</strong><span className="draft-pill">MVP PREVIEW</span></div>
        {page === "Inspector" ? <section className="page-content">
          <div className="page-title-row"><div><h1>Protocol Inspector</h1><p>离线检查 UDAS v1 消息头与 TLV。HEX、协议树和字段视图来自同一份解析结果。</p></div><div className="inspector-actions"><button className="button subtle" onClick={compareWithNative}>与 C 参考 Codec 对照</button><button className="button primary" onClick={inspect}>⌕ 分析输入</button></div></div>
          <div className="inspector-grid">
            <section className="panel input-panel">
              <div className="panel-head"><div><strong>Raw HEX Input</strong><small>手动输入 / 粘贴捕获字节</small></div><span className="tag">LOCAL</span></div>
              <textarea spellCheck={false} value={hexInput} onChange={(e) => { setHexInput(e.target.value); setSelectedFieldOffset(null); }} placeholder="例如：01 02 0A FF" />
              <div className="input-foot"><span>{parsed.ok ? `${bytes.length} bytes` : "输入无效"}</span><button className="text-button" onClick={() => { setHexInput(""); addEvent("已清空 HEX 输入"); }}>清空</button></div>
              {!parsed.ok && <div className="inline-error">{parsed.error}</div>}
            </section>
            <section className="panel summary-panel">
              <div className="panel-head"><div><strong>Decode Summary</strong><small>UDAS v1 wire-format validation</small></div><span className="tag">LOCAL DECODER</span></div>
              <div className="metric-row"><div><small>INPUT LENGTH</small><strong>{parsed.ok ? bytes.length : "—"}</strong><em>bytes</em></div><div><small>VALIDATION</small><strong className={parsed.ok ? "good" : "bad"}>{parsed.ok ? "VALID HEX" : "INVALID"}</strong><em>local check</em></div></div>
              <div className="notice"><span>ⓘ</span><p>前端解析器用于即时展示；点击对照时由 Tauri Rust Host 直接调用 C 参考 Codec，比较两套结果。</p></div>
            </section>
          </div>
          <section className="panel bytes-panel">
            <div className="panel-head"><div><strong>Bytes View</strong><small>偏移量 · 十六进制 · ASCII · 点击协议树/语义字段可同步高亮</small></div><span className="tag">{parsed.ok ? bytes.length + " BYTES" : "—"}</span></div>
            {parsed.ok && bytes.length > 0 ? <div className="byte-table">
              <div className="byte-header"><span>OFFSET</span><span>HEX</span><span>ASCII</span></div>
              {Array.from({ length: Math.ceil(bytes.length / 16) }, (_, row) => {
                const part = bytes.slice(row * 16, row * 16 + 16);
                return <div className="byte-row" key={row}><span className="offset">{(row * 16).toString(16).padStart(4, "0").toUpperCase()}</span><span className="hex-cells">{part.map((b, i) => { const absoluteOffset = row * 16 + i; const selected = decoded?.ok && decoded.message.fields.some((field) => field.offset <= absoluteOffset && absoluteOffset < field.offset + 4 + field.length && field.offset === selectedFieldOffset); return <i key={i} className={selected ? "byte-selected" : ""}>{toHexByte(b)}</i>; })}</span><span className="ascii">{part.map((b) => b >= 32 && b <= 126 ? String.fromCharCode(b) : "·").join("")}</span></div>;
              })}
            </div> : <div className="empty-state">输入有效 HEX 后将在此显示字节视图。</div>}
          </section>
          <section className="panel native-panel">
            <div className="panel-head"><div><strong>Native C Reference</strong><small>Rust Host → reference/c/src/udas_codec.c</small></div><span className={`tag ${nativeResult?.ok ? "good" : nativeError || nativeResult ? "warning" : ""}`}>{nativeResult ? nativeResult.status : nativeError ? "UNAVAILABLE" : "NOT RUN"}</span></div>
            {nativeError ? <div className="inline-error">{nativeError}</div> : nativeResult?.ok && nativeResult.message ? <div className="native-result"><span>{nativeResult.message.message_type} · Transaction ID {nativeResult.message.transaction_id}</span><span>{nativeResult.message.fields.length} TLV fields · C status {nativeResult.status}</span><small>引擎：{nativeResult.engine}</small></div> : nativeResult ? <div className="inline-error">{nativeResult.status} · {nativeResult.error}</div> : <div className="empty-state">点击“与 C 参考 Codec 对照”，由桌面 Rust Host 调用仓库内的 C 参考实现。</div>}
          </section>
          <section className="panel tree-panel">
            <div className="panel-head"><div><strong>Protocol Tree</strong><small>点击 TLV 字段，同步定位 Bytes 与 Semantic View</small></div><span className={`tag ${decoded?.ok ? "good" : "warning"}`}>{decoded?.ok ? "DECODED" : parsed.ok ? "INVALID FRAME" : "WAITING"}</span></div>
            {!parsed.ok ? <div className="empty-state tree-empty">输入有效 HEX 后开始解析 UDAS 消息。</div> : !decoded ? <div className="empty-state tree-empty">无法解析输入。</div> : !decoded.ok ? <div className="inline-error"><strong>{decoded.code}</strong> · {decoded.error}</div> : <div className="protocol-tree">
              <div className="protocol-node root-node"><strong>UDAS Message</strong><span>{decoded.message.messageType}</span></div>
              <div className="protocol-node"><strong>Header · {decoded.message.headerLength} bytes</strong><small>Protocol Major: {decoded.message.protocolMajor} · Flags: 0x{decoded.message.flags.toString(16).padStart(2, "0").toUpperCase()} · Payload Length: {decoded.message.payloadLength}</small><small>Transaction ID: {decoded.message.transactionId}</small></div>
              <div className="protocol-node"><strong>Payload · {decoded.message.fields.length} TLV fields</strong>{decoded.message.fields.length === 0 ? <small>Empty payload</small> : decoded.message.fields.map((field, index) => <button type="button" className={`field-row ${selectedFieldOffset === field.offset ? "selected" : ""}`} key={index} onClick={() => selectField(field.offset, field.fieldId)}><span>#{field.fieldId} {field.known ? "Known" : "Extension"}{field.critical ? " · Critical" : ""}</span><code>{field.valueHex || "(empty)"}</code><small>{field.length} bytes · offset 0x{field.offset.toString(16).toUpperCase()}</small></button>)}</div>
            </div>}
          </section>
          <section className="panel semantic-panel">
            <div className="panel-head"><div><strong>Semantic View</strong><small>点击字段，同步定位 Bytes 与 Protocol Tree · 保留原始值</small></div><span className={`tag ${decoded?.ok ? "good" : "warning"}`}>{decoded?.ok ? "STRUCTURE MAPPED" : "WAITING"}</span></div>
            {!decoded ? <div className="empty-state">等待有效的 UDAS 消息。</div> : !decoded.ok ? <div className="empty-state">结构解析失败，暂不生成语义映射。</div> : <div className="semantic-content">
              <div className="semantic-header">
                <div><small>MESSAGE TYPE</small><strong>{decoded.message.messageType}</strong></div>
                <div><small>PROTOCOL</small><strong>v{decoded.message.protocolMajor}</strong></div>
                <div><small>TRANSACTION ID</small><strong>{decoded.message.transactionId}</strong></div>
                <div><small>PAYLOAD</small><strong>{decoded.message.payloadLength} bytes</strong></div>
              </div>
              {decoded.message.fields.length === 0 ? <div className="empty-state">当前消息没有 TLV 字段。</div> : <div className="semantic-fields">
                {decoded.message.fields.map((field, index) => <button type="button" className={`semantic-field ${selectedFieldOffset === field.offset ? "selected" : ""}`} key={`${field.fieldId}-${index}`} onClick={() => selectField(field.offset, field.fieldId)}>
                  <div className="semantic-field-title"><strong>{fieldName(field.fieldId)}</strong><span>Field ID {field.fieldId}</span><span>{field.known ? "标准字段" : "扩展字段"}</span>{field.critical && <span className="critical-label">CRITICAL</span>}</div>
                  <code>{field.valueHex || "(empty value)"}</code>
                  <small>{field.length} bytes · frame offset 0x{field.offset.toString(16).toUpperCase()}</small>
                </button>)}
              </div>}
              <p className="semantic-footnote">当前只将 Field ID 映射到已登记的字段名称。字段值仍按原始 HEX 展示；待接入消息 Schema、Device Model 和 VES 后，再进行类型化语义解析。</p>
            </div>}
          </section>
        </section> : <section className="page-content">
          <div className="page-title-row"><div><h1>{page}</h1><p>{page === "Devices" ? "管理设备发现、连接状态与 GATT 资源。" : page === "Interactions" ? "追踪请求、响应、事务关联和资源操作生命周期。" : page === "Resources" ? "浏览 Device Model、Capability、Property、Operation 与 Event。" : page === "Tests" ? "执行离线向量、协议边界和一致性测试。" : page === "Logs" ? "查看传输、协议、交互、安全和系统诊断事件。" : "导出可复现的会话记录与测试证据。"}</p></div></div>
          {page === "Devices" ? <section className="panel devices-panel"><div className="panel-head"><div><strong>Bluetooth LE Discovery</strong><small>Windows 原生适配器 · 5 秒扫描 · 真实系统发现结果</small></div><button className="button primary" onClick={scanBleDevices} disabled={bleScanning || bleConnectingId !== null}>{bleScanning ? "正在扫描…" : "扫描附近 BLE 设备"}</button></div>{bleError && <div className="ble-error"><strong>扫描失败</strong><span>{bleError}</span></div>}<div className="device-scan-summary"><span>{bleDevices.length} DEVICES FOUND</span><span>扫描不会自动连接设备</span></div>{bleDevices.length === 0 ? <div className="empty-state">{bleScanning ? "正在请求系统 BLE 适配器并收集广播…" : "尚无扫描结果。点击“扫描附近 BLE 设备”开始真实扫描。请确认 Windows 蓝牙已开启，并允许系统访问蓝牙设备。"}</div> : <div className="device-list">{bleDevices.map((device) => <article className="device-card" key={device.id}><div className="device-main"><strong>{device.local_name || "未命名 BLE 设备"}</strong><code>{device.address}</code><small>RSSI {device.rssi ?? "未知"} dBm · TX {device.tx_power_level ?? "未知"} dBm</small></div><div className="device-services"><span>广播服务 UUID</span>{device.service_uuids.length ? device.service_uuids.map((uuid) => <code key={uuid}>{uuid}</code>) : <small>未提供服务 UUID</small>}</div><div className="device-actions">{bleConnectedDeviceId === device.id ? <><span className="tag connected">CONNECTED</span><button className="button subtle" onClick={() => disconnectBleDevice(device.id)}>断开</button></> : <><span className="tag">DISCOVERED</span><button className="button primary" disabled={bleConnectingId !== null || bleConnectedDeviceId !== null} onClick={() => connectBleDevice(device)}>{bleConnectingId === device.id ? "连接中…" : "连接并发现 GATT"}</button></>}</div>{bleConnectedDeviceId === device.id && <div className="gatt-discovery"><div className="udas-bootstrap"><div className="udas-bootstrap-head"><strong>UDAS BLE Session Bootstrap</strong><span className={`tag ${udasSession.state === "SESSION_READY" ? "connected" : udasSession.state === "INCOMPATIBLE" || udasSession.state === "ERROR" ? "warning" : ""}`}>{udasSession.state}</span></div><p>官方 128-bit UUID 尚未冻结，当前需手动将发现的 GATT 特征映射到标准角色。</p><label>Control Point · Write<select value={udasControlUuid} onChange={(e) => setUdasControlUuid(e.target.value)}><option value="">选择 Write 特征</option>{gattServices.flatMap((service) => service.characteristics).filter((item) => item.properties.includes("WRITE")).map((item) => <option key={item.uuid} value={item.uuid}>{item.uuid}</option>)}</select></label><label>Data · Notify / Indicate<select value={udasDataUuid} onChange={(e) => setUdasDataUuid(e.target.value)}><option value="">选择 Notify / Indicate 特征</option>{gattServices.flatMap((service) => service.characteristics).filter((item) => item.properties.includes("NOTIFY") || item.properties.includes("INDICATE")).map((item) => <option key={item.uuid} value={item.uuid}>{item.uuid}</option>)}</select></label><label>Protocol Info · Read<select value={udasProtocolInfoUuid} onChange={(e) => setUdasProtocolInfoUuid(e.target.value)}><option value="">选择 Protocol Info 特征</option>{gattServices.flatMap((service) => service.characteristics).filter((item) => item.properties.includes("READ")).map((item) => <option key={item.uuid} value={item.uuid}>{item.uuid}</option>)}</select></label><button className="button primary" onClick={startUdasSession} disabled={udasSession.state === "SESSION_READY"}>执行 UDAS Session Bootstrap</button><label>UDAS Logical Message · HEX<input aria-label="UDAS logical message HEX" value={gattWriteHex} onChange={(e) => setGattWriteHex(e.target.value)} placeholder="输入完整 UDAS Header + TLV HEX" /></label><p>此操作会向当前真实连接设备发送数据，可能触发设备行为。请先确认报文内容、目标设备和操作副作用。</p><button className="button primary" onClick={sendUdasMessage} disabled={udasSession.state !== "SESSION_READY" || attMtu === null}>发送 UDAS 消息（真实设备）</button><small>Negotiated ATT MTU：{attMtu ?? "尚未读取"} · 单片数据上限：{attMtu === null ? "—" : Math.max(0, attMtu - 10)} bytes</small>{udasSession.protocolInfo && <small>Protocol {udasSession.protocolInfo.protocolMajor}.{udasSession.protocolInfo.protocolMinor} · BLE Profile {udasSession.protocolInfo.profileMajor}.{udasSession.protocolInfo.profileMinor} · Max Message {udasSession.protocolInfo.maxLogicalMessage} bytes</small>}{udasSession.error && <small className="udas-session-error">{udasSession.error}</small>}</div><strong>GATT 服务与特征值</strong>{gattServices.length === 0 ? <small>已连接，但设备未返回 GATT 服务。</small> : gattServices.map((service) => <div className="gatt-service" key={service.uuid}><div><code>{service.uuid}</code><small>{service.primary ? "PRIMARY SERVICE" : "SECONDARY SERVICE"}</small></div>{service.characteristics.map((characteristic) => <div className="gatt-characteristic" key={characteristic.uuid}><code>{characteristic.uuid}</code><span>{characteristic.properties || "未声明属性"}</span>{characteristic.descriptors.map((descriptor) => <small key={descriptor}>Descriptor {descriptor}</small>)}<div className="gatt-io-actions">{characteristic.properties.includes("READ") && <button className="button subtle" onClick={() => readGattCharacteristic(characteristic.uuid)}>Read</button>}{characteristic.properties.includes("WRITE") && <><input aria-label="GATT HEX payload" value={gattWriteHex} onChange={(e) => setGattWriteHex(e.target.value)} placeholder="HEX，例如 01 02 FF" /><button className="button subtle" onClick={() => writeGattCharacteristic(characteristic.uuid)}>Write Request</button></>}{(characteristic.properties.includes("NOTIFY") || characteristic.properties.includes("INDICATE")) && (subscribedGattUuids.includes(characteristic.uuid) ? <button className="button subtle" onClick={() => unsubscribeGattCharacteristic(characteristic.uuid)}>取消订阅</button> : <button className="button subtle" onClick={() => subscribeGattCharacteristic(characteristic.uuid)}>订阅 Notify</button>)}</div></div>)}</div>)}</div>}<div className="gatt-live-hex"><strong>GATT Live HEX · 最近 {blePackets.length} 条</strong>{blePackets.length === 0 ? <small>尚无读写或通知数据。</small> : blePackets.map((packet) => <div className="gatt-packet" key={packet.id}><time>{packet.time}</time><b>{packet.direction}</b><code>{packet.characteristic}</code><span>{packet.hex || "(empty)"}</span></div>)}</div></article>)}</div>}<p className="semantic-footnote">DISCOVERED 仅表示系统扫描发现广播设备。CONNECTED 表示 BLE GATT 链路已建立并完成服务发现；仍不代表 UDAS Protocol Info 握手成功。设备地址和广播信息由操作系统 BLE API 返回。</p></section> : page === "Resources" ? <ResourceWorkbench onModelLoaded={setActiveDeviceModel} canSend={bleConnectedDeviceId !== null && udasSession.state === "SESSION_READY"} onSendRequest={sendResourceRequest} onUseInInspector={(hex) => { setHexInput(hex); setPage("Inspector"); addEvent("资源请求预览已载入 Inspector；未发送到设备", "INFO", "PROTOCOL", { code: "RESOURCE_REQUEST_PREVIEW" }); }} /> : page === "Interactions" ? <section className="panel interaction-panel"><div className="panel-head"><div><strong>Interaction Timeline</strong><small>本地解析观察记录 · 按 Transaction ID 关联 REQUEST / RESPONSE</small></div><span className="tag">{interactions.length} RECORDS</span></div>{interactions.length === 0 ? <div className="empty-state">尚无交互记录。请在 Inspector 输入并分析有效 UDAS 报文；离线观察不代表设备真实收发。</div> : <div className="interaction-table"><div className="interaction-row interaction-head"><span>时间</span><span>消息</span><span>Transaction ID</span><span>字段</span><span>关联状态</span></div>{interactions.map((item) => <div className="interaction-row" key={item.id}><time>{item.time}</time><strong>{item.messageType}</strong><code>{item.transactionId}</code><span>{item.fieldCount}</span><span className={`interaction-state ${item.outcome.toLowerCase()}`}>{item.outcome === "REQUEST_PENDING" ? "等待响应" : item.outcome === "RESPONSE_RECEIVED" ? "已收到，等待结果" : item.outcome === "RESULT_UNKNOWN" ? "结果未知" : item.outcome === "RESPONSE_LATE" ? "迟到响应" : item.outcome === "RESPONSE_MATCHED" ? `已匹配 #${item.matchedRequestId}` : item.outcome === "RESPONSE_UNMATCHED" ? "未匹配请求" : item.outcome === "EVENT_OBSERVED" ? (item.matchedRequestId ? "Operation 事件 · 请求 #" + item.matchedRequestId : "事件观察") : "控制消息"}{item.responseStatus && <small>{item.responseStatus}{item.resourceId ? " · " + item.resourceId : ""}</small>}{item.operationInstanceId && <small>Instance {item.operationInstanceId}</small>}{item.responseDetail && <small>{item.responseDetail}</small>}</span></div>)}</div>}<p className="semantic-footnote">关联仅针对当前 Studio 工作区内手动分析的报文；未连接设备时，不代表真实传输时序、请求已发送或设备已执行操作。</p></section> : page === "Logs" ? <section className="panel logs-page"><div className="panel-head"><div><strong>Diagnostic Log Explorer</strong><small>按级别、分类、Transaction ID 和诊断码筛选当前工作区日志</small></div><span className="tag">{events.length} / 500</span></div><div className="logs-toolbar"><input value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="搜索消息 / 类别 / TX / Code..." /><button className="button subtle" onClick={() => setEvents([])}>清空当前日志</button></div><div className="logs-table"><div className="logs-row logs-head"><span>时间</span><span>级别</span><span>分类</span><span>事务</span><span>诊断码</span><span>内容</span></div>{events.filter((e) => !filter || [e.message, e.level, e.category, String(e.transactionId ?? ""), e.code ?? ""].some((value) => value.toLowerCase().includes(filter.toLowerCase()))).map((e) => <div className="logs-row" key={e.id}><time>{e.time}</time><b className={`level ${e.level.toLowerCase()}`}>{e.level}</b><span>{e.category}</span><code>{e.transactionId ?? "—"}</code><code>{e.code ?? "—"}</code><span>{e.message}</span></div>)}</div><p className="semantic-footnote">日志当前保存在内存中，最多保留 500 条；尚未实现持久化、导出、敏感字段脱敏和会话级归档。</p></section> : <section className="panel placeholder-panel"><div className="placeholder-icon">{page === "Tests" ? "✓" : "▦"}</div><h2>{page} workspace</h2><p>此模块已纳入 Studio MVP 导航和产品边界，功能实现尚未开始。当前不会模拟真实设备或伪造测试结果。</p><span className="tag warning">PLANNED</span></section>}
        </section>}
      </main>
    </div>

    <footer className="log-dock">
      <div className="dock-head"><div><strong>Structured Activity Log</strong><span className="log-count">{events.length}</span></div><div className="dock-tools"><input value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="筛选日志..." /><button className="text-button" onClick={() => setEvents([])}>清空</button></div></div>
      <div className="log-list">{events.filter((e) => !filter || [e.message, e.level, e.category, String(e.transactionId ?? ""), e.code ?? ""].some((value) => value.toLowerCase().includes(filter.toLowerCase()))).slice(0, 5).map((e) => <div className="log-entry" key={e.id}><time>{e.time}</time><b className={`level ${e.level.toLowerCase()}`}>{e.level}</b><b className="log-category">{e.category}</b>{e.transactionId !== undefined && <code className="log-transaction">TX {e.transactionId}</code>}<span>{e.message}</span>{e.code && <code className="log-code">{e.code}</code>}</div>)}</div>
    </footer>
  </div>;
}

export default App;
