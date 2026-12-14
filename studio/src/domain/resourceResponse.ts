import type { ProtocolDecodeResult } from "./protocol";

export type ResultStatus = "RECEIVED" | "ACCEPTED" | "COMPLETED" | "FAILED" | "UNKNOWN";
export type ResourceResponse = {
  transactionId: number;
  resourceId?: string;
  status: ResultStatus;
  errorDomain?: number;
  errorCode?: number;
  detail?: string;
  operationInstanceId?: number[];
  stateVersion?: number;
  resultHex?: string;
  semantics: string;
};

export type ResourceResponseResult =
  | { ok: true; response: ResourceResponse }
  | { ok: false; code: string; error: string };

const STATUS: Record<number, ResultStatus> = {
  1: "RECEIVED", 2: "ACCEPTED", 3: "COMPLETED", 4: "FAILED", 5: "UNKNOWN"
};

function bytes(hex: string): number[] {
  if (!hex) return [];
  return hex.split(/\s+/).map((item) => Number.parseInt(item, 16));
}

function uint(hex: string, length: number): number {
  const value = bytes(hex);
  if (value.length !== length) throw Object.assign(new Error(`字段长度必须为 ${length} 字节，实际为 ${value.length}。`), { code: "RESPONSE_FIELD_LENGTH" });
  return value.reduce((result, byte, index) => result + byte * (2 ** (8 * index)), 0) >>> 0;
}

function utf8(hex: string): string {
  try {
    return new TextDecoder("utf-8", { fatal: true }).decode(new Uint8Array(bytes(hex)));
  } catch {
    throw Object.assign(new Error("响应中的 UTF-8 字段编码无效。"), { code: "RESPONSE_UTF8" });
  }
}

export function decodeResourceResponse(decoded: ProtocolDecodeResult): ResourceResponseResult {
  try {
    if (!decoded.ok) throw Object.assign(new Error(decoded.error), { code: decoded.code });
    const message = decoded.message;
    if (message.messageType !== "RESPONSE") throw Object.assign(new Error("消息不是 RESPONSE。"), { code: "NOT_RESPONSE" });

    const fields = new Map(message.fields.map((field) => [field.fieldId, field]));
    const statusField = fields.get(6);
    if (!statusField) throw Object.assign(new Error("RESPONSE 缺少必需 RESULT_STATUS。"), { code: "RESULT_STATUS_MISSING" });
    const statusValue = uint(statusField.valueHex, 1);
    const status = STATUS[statusValue];
    if (!status) throw Object.assign(new Error(`未知 RESULT_STATUS：${statusValue}。`), { code: "RESULT_STATUS_UNKNOWN" });

    const errorDomain = fields.has(7) ? uint(fields.get(7)!.valueHex, 1) : undefined;
    const errorCode = fields.has(8) ? uint(fields.get(8)!.valueHex, 2) : undefined;
    if (status === "FAILED" && (errorDomain === undefined || errorCode === undefined)) {
      throw Object.assign(new Error("FAILED RESPONSE 必须同时携带 ERROR_DOMAIN 和 ERROR_CODE。"), { code: "ERROR_FIELDS_MISSING" });
    }
    if (status !== "FAILED" && (errorDomain !== undefined || errorCode !== undefined)) {
      throw Object.assign(new Error("非 FAILED RESPONSE 不得携带 ERROR_DOMAIN / ERROR_CODE。"), { code: "UNEXPECTED_ERROR_FIELDS" });
    }

    const operationField = fields.get(10);
    const operationInstanceId = operationField ? bytes(operationField.valueHex) : undefined;
    if (operationInstanceId && operationInstanceId.length !== 16) {
      throw Object.assign(new Error("OPERATION_INSTANCE_ID 必须为 16 字节。"), { code: "OPERATION_INSTANCE_ID_LENGTH" });
    }
    const stateVersion = fields.has(15) ? uint(fields.get(15)!.valueHex, 4) : undefined;
    const resourceId = fields.has(3) ? utf8(fields.get(3)!.valueHex) : undefined;
    const detail = fields.has(24) ? utf8(fields.get(24)!.valueHex) : undefined;

    const semantics: Record<ResultStatus, string> = {
      RECEIVED: "设备已完成基础帧与 TLV 结构校验；不代表业务操作已执行或完成。",
      ACCEPTED: "异步 Operation 已接受；本次 Request 事务终结，后续结果应通过资源定义的 Operation Instance / Event / Property 表达。",
      COMPLETED: "设备报告操作已按资源定义成功完成。",
      FAILED: "设备报告操作失败；需结合 ERROR_DOMAIN、ERROR_CODE 与 DETAIL 判断。",
      UNKNOWN: "设备无法确定最终结果；不得据此盲目重试非幂等操作。"
    };

    return {
      ok: true,
      response: {
        transactionId: message.transactionId,
        resourceId,
        status,
        errorDomain,
        errorCode,
        detail,
        operationInstanceId,
        stateVersion,
        resultHex: fields.get(5)?.valueHex,
        semantics: semantics[status]
      }
    };
  } catch (error) {
    const value = error as Error & { code?: string };
    return { ok: false, code: value.code ?? "RESPONSE_DECODE", error: value.message };
  }
}
