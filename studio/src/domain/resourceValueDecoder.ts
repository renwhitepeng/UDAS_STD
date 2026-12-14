import type { DeviceModelResource } from "./deviceModel";
import type { ProtocolDecodeResult } from "./protocol";
import type { ResourceResponse } from "./resourceResponse";

export type DecodedDeviceEvent = {
  resourceId: string;
  eventId?: string;
  eventEpoch?: number;
  eventSequence?: number;
  timestampUtcMs?: number;
  operationInstanceId?: number[];
  payload: unknown;
};

export type DeviceEventDecodeResult =
  | { ok: true; event: DecodedDeviceEvent }
  | { ok: false; code: string; error: string };

type Tlv = { id: number; critical: boolean; value: number[] };

function fail(code: string, message: string): never {
  throw Object.assign(new Error(message), { code });
}

function parseTlvs(bytes: number[]): Tlv[] {
  const fields: Tlv[] = [];
  const seen = new Set<number>();
  let offset = 0;
  while (offset < bytes.length) {
    if (bytes.length - offset < 4) fail("NESTED_TLV_TRUNCATED", "Nested TLV Header 不完整。");
    const rawType = bytes[offset] | (bytes[offset + 1] << 8);
    const length = bytes[offset + 2] | (bytes[offset + 3] << 8);
    const id = rawType & 0x7fff;
    const critical = (rawType & 0x8000) !== 0;
    if (id === 0 || id === 0x7fff || length > bytes.length - offset - 4) fail("NESTED_TLV_LENGTH", "Nested TLV Field ID 或 Length 非法。");
    if (seen.has(id)) fail("NESTED_TLV_DUPLICATE", `Nested TLV Field ID ${id} 重复。`);
    seen.add(id);
    fields.push({ id, critical, value: bytes.slice(offset + 4, offset + 4 + length) });
    offset += 4 + length;
    if (fields.length > 256) fail("NESTED_TLV_LIMIT", "Nested TLV 字段数超过 256。");
  }
  return fields;
}

function readUnsigned(bytes: number[]): number {
  const value = bytes.reduce((sum, byte, index) => sum + byte * (2 ** (8 * index)), 0);
  if (!Number.isSafeInteger(value)) fail("VALUE_PRECISION", "U64 超出 JavaScript 安全整数范围，拒绝有损解码。");
  return value;
}

function decodeScalar(bytes: number[], schema: Record<string, unknown>, path: string): unknown {
  const wire = String(schema["x-udas-wire-type"] ?? "");
  const scale = Number(schema["x-udas-scale"] ?? 0);
  const sizes: Record<string, number> = { U8: 1, I8: 1, U16: 2, I16: 2, U32: 4, I32: 4, U64: 8, I64: 8, F32: 4, F64: 8 };
  if (sizes[wire] !== undefined) {
    if (bytes.length !== sizes[wire]) fail("VALUE_LENGTH", `${path} 的 ${wire} 长度错误。`);
    if (wire === "F32" || wire === "F64") {
      const buffer = new Uint8Array(bytes).buffer;
      const view = new DataView(buffer);
      const value = wire === "F32" ? view.getFloat32(0, true) : view.getFloat64(0, true);
      if (!Number.isFinite(value)) fail("VALUE_NON_FINITE", `${path} 不允许 NaN / Infinity。`);
      return value;
    }
    let value: number;
    if (wire === "U64" || wire === "I64") {
      let wide = bytes.reduce((sum, byte, index) => sum | (BigInt(byte) << BigInt(8 * index)), 0n);
      if (wire === "I64" && (wide & (1n << 63n)) !== 0n) wide -= 1n << 64n;
      if (wide > BigInt(Number.MAX_SAFE_INTEGER) || wide < BigInt(Number.MIN_SAFE_INTEGER)) {
        fail("VALUE_PRECISION", `${path} 超出 JavaScript 安全整数范围，无法无损展示。`);
      }
      value = Number(wide);
    } else {
      const unsigned = readUnsigned(bytes);
      value = unsigned;
      if (wire.startsWith("I")) {
        const bits = bytes.length * 8;
        const sign = 2 ** (bits - 1);
        if (unsigned >= sign) value = unsigned - 2 ** bits;
      }
    }
    if (schema.type === "boolean") {
      if (value !== 0 && value !== 1) fail("BOOLEAN_ENCODING", `${path} Boolean U8 只能是 0 或 1。`);
      return value === 1;
    }
    return value * Math.pow(10, -scale);
  }
  if (wire === "UTF8") {
    try { return new TextDecoder("utf-8", { fatal: true }).decode(new Uint8Array(bytes)); }
    catch { fail("VALUE_UTF8", `${path} 不是合法 UTF-8。`); }
  }
  if (wire === "BYTES") {
    if (schema["x-udas-max-bytes"] !== undefined && bytes.length > Number(schema["x-udas-max-bytes"])) fail("VALUE_LENGTH", path + " BYTES 超过 x-udas-max-bytes。");
    return bytes;
  }
  if (wire === "UTF8_JSON") {
    if (schema["x-udas-max-bytes"] !== undefined && bytes.length > Number(schema["x-udas-max-bytes"])) fail("VALUE_LENGTH", path + " UTF8_JSON 超过 x-udas-max-bytes。");
    try { return JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(new Uint8Array(bytes))) as unknown; }
    catch { fail("VALUE_JSON", `${path} UTF8_JSON 内容无效。`); }
  }
  fail("WIRE_TYPE_UNSUPPORTED", `${path} 不支持 wire type ${wire}。`);
}

function validateLogical(value: unknown, schema: Record<string, unknown>, path: string): void {
  if (schema.type === "boolean" && typeof value !== "boolean") fail("VALUE_TYPE", `${path} 必须是 boolean。`);
  if (schema.type === "string" && typeof value !== "string") fail("VALUE_TYPE", `${path} 必须是 string。`);
  if ((schema.type === "number" || schema.type === "integer") && (typeof value !== "number" || !Number.isFinite(value))) fail("VALUE_TYPE", `${path} 必须是有限数值。`);
  if (schema.type === "integer" && typeof value === "number" && !Number.isInteger(value)) fail("VALUE_TYPE", `${path} 必须是整数。`);
  if (typeof value === "number") {
    if (schema.minimum !== undefined && value < Number(schema.minimum)) fail("VALUE_RANGE", `${path} 小于 minimum。`);
    if (schema.maximum !== undefined && value > Number(schema.maximum)) fail("VALUE_RANGE", `${path} 大于 maximum。`);
    if (schema.exclusiveMinimum !== undefined && value <= Number(schema.exclusiveMinimum)) fail("VALUE_RANGE", `${path} 未超过 exclusiveMinimum。`);
    if (schema.exclusiveMaximum !== undefined && value >= Number(schema.exclusiveMaximum)) fail("VALUE_RANGE", `${path} 未低于 exclusiveMaximum。`);
    if (schema.multipleOf !== undefined) {
      const q = value / Number(schema.multipleOf);
      if (Math.abs(q - Math.round(q)) > 1e-7) fail("VALUE_STEP", `${path} 不满足 multipleOf。`);
    }
  }
  if (typeof value === "string") {
    if (schema.maxLength !== undefined && [...value].length > Number(schema.maxLength)) fail("VALUE_LENGTH", `${path} 超过 maxLength。`);
    if (schema["x-udas-max-bytes"] !== undefined && new TextEncoder().encode(value).length > Number(schema["x-udas-max-bytes"])) fail("VALUE_LENGTH", `${path} 超过 x-udas-max-bytes。`);
  }
  if (schema.enum && Array.isArray(schema.enum) && !schema.enum.some((entry) => Object.is(entry, value))) fail("VALUE_ENUM", `${path} 不在 enum 集合中。`);
}

function validateJsonSchemaValue(value: unknown, schema: Record<string, unknown>, path: string, depth = 0): void {
  if (depth > 8) fail("NESTING_LIMIT", path + " JSON Schema 嵌套超过限制。");
  validateLogical(value, schema, path);
  if (schema.type === "object") {
    if (!value || typeof value !== "object" || Array.isArray(value)) fail("VALUE_TYPE", path + " 必须是 object。");
    const objectValue = value as Record<string, unknown>;
    const properties = (schema.properties ?? {}) as Record<string, Record<string, unknown>>;
    for (const key of (schema.required as string[] | undefined) ?? []) if (!(key in objectValue)) fail("REQUIRED_FIELD", path + " 缺少必需成员 " + key + "。");
    if (schema.additionalProperties === false) for (const key of Object.keys(objectValue)) if (!(key in properties)) fail("UNKNOWN_MEMBER", path + " 包含未声明成员 " + key + "。");
    for (const [key, childValue] of Object.entries(objectValue)) { const child = properties[key]; if (child) validateJsonSchemaValue(childValue, child, path + "." + key, depth + 1); }
  } else if (schema.type === "array") {
    if (!Array.isArray(value) || !schema.items || typeof schema.items !== "object") fail("VALUE_TYPE", path + " 必须是带 items Schema 的数组。");
    for (let index = 0; index < value.length; index += 1) validateJsonSchemaValue(value[index], schema.items as Record<string, unknown>, path + "[" + index + "]", depth + 1);
  }
}

function decodeValue(bytes: number[], schema: Record<string, unknown>, path: string, depth: number): unknown {
  if (depth > 8) fail("NESTING_LIMIT", "Schema 嵌套超过最大深度 8。");
  const wire = String(schema["x-udas-wire-type"] ?? "");
  let value: unknown;
  if (wire === "NESTED_TLV") {
    const properties = (schema.properties ?? {}) as Record<string, Record<string, unknown>>;
    const members = new Map<number, { key: string; schema: Record<string, unknown> }>();
    for (const [key, child] of Object.entries(properties)) {
      const id = Number(child["x-udas-member-id"]);
      if (!Number.isInteger(id) || id < 1 || id > 0x7ffe || members.has(id)) fail("SCHEMA_MEMBER_ID", `${path} Schema-local member ID 非法或重复。`);
      members.set(id, { key, schema: child });
    }
    const result: Record<string, unknown> = {};
    const seen = new Set<string>();
    for (const field of parseTlvs(bytes)) {
      const member = members.get(field.id);
      if (!member) {
        if (field.critical) fail("UNKNOWN_CRITICAL_MEMBER", `${path} 遇到未知关键成员 ${field.id}。`);
        continue;
      }
      seen.add(member.key);
      result[member.key] = decodeValue(field.value, member.schema, `${path}.${member.key}`, depth + 1);
    }
    for (const key of (schema.required as string[] | undefined) ?? []) {
      if (!seen.has(key)) fail("REQUIRED_FIELD", `${path} 缺少必需成员 ${key}。`);
    }
    value = result;
  } else if (schema.type === "array" || wire === "ARRAY") {
    if (bytes.length < 2 || !schema.items || typeof schema.items !== "object") fail("ARRAY_HEADER", `${path} ARRAY Header / items Schema 无效。`);
    const count = bytes[0] | (bytes[1] << 8);
    if (schema.minItems !== undefined && count < Number(schema.minItems)) fail("ARRAY_COUNT", `${path} 少于 minItems。`);
    if (schema.maxItems !== undefined && count > Number(schema.maxItems)) fail("ARRAY_COUNT", `${path} 超过 maxItems。`);
    const values: unknown[] = [];
    let offset = 2;
    for (let index = 0; index < count; index += 1) {
      if (bytes.length - offset < 2) fail("ARRAY_LENGTH", `${path} 缺少元素长度。`);
      const length = bytes[offset] | (bytes[offset + 1] << 8);
      offset += 2;
      if (length > bytes.length - offset) fail("ARRAY_LENGTH", `${path} 元素长度越界。`);
      values.push(decodeValue(bytes.slice(offset, offset + length), schema.items as Record<string, unknown>, `${path}[${index}]`, depth + 1));
      offset += length;
    }
    if (offset !== bytes.length) fail("ARRAY_TRAILING_BYTES", `${path} ARRAY 存在尾随字节。`);
    value = values;
  } else {
    value = decodeScalar(bytes, schema, path);
  }
  if (wire === "UTF8_JSON") validateJsonSchemaValue(value, schema, path);
  else validateLogical(value, schema, path);
  return value;
}

export function decodeSchemaRootValue(bytes: number[], schema: Record<string, unknown>): unknown {
  if (schema["x-udas-wire-type"] === "NESTED_TLV") return decodeValue(bytes, schema, "$", 0);
  const fields = parseTlvs(bytes);
  if (fields.length !== 1 || fields[0].id !== 1) fail("ROOT_VALUE_WRAPPER", "根标量/数组必须且只能由局部 Field ID=1 包装。");
  return decodeValue(fields[0].value, schema, "$", 0);
}

export type ResourceResultDecodeResult =
  | { ok: true; hasResult: false }
  | { ok: true; hasResult: true; value: unknown }
  | { ok: false; code: string; error: string };

export function decodeResourceResult(response: ResourceResponse, resource: DeviceModelResource): ResourceResultDecodeResult {
  try {
    if (resource.resource_id !== response.resourceId) fail("RESOURCE_RESULT_MISMATCH", "RESPONSE Resource ID 与 Device Model 资源不匹配。");
    if (resource.kind === "event") fail("RESOURCE_RESULT_KIND", "Event 不是 RESPONSE RESULT 的资源目标。");
    if (response.resultHex === undefined) return { ok: true, hasResult: false };
    const schema = resource.kind === "property" ? resource.value_schema : resource.result_schema;
    if (!schema) fail("RESOURCE_RESULT_SCHEMA_MISSING", "资源缺少 value_schema / result_schema。");
    const bytes = response.resultHex.trim() ? response.resultHex.split(/\s+/).map((item) => Number.parseInt(item, 16)) : [];
    return { ok: true, hasResult: true, value: decodeSchemaRootValue(bytes, schema as Record<string, unknown>) };
  } catch (error) {
    const value = error as Error & { code?: string };
    return { ok: false, code: value.code ?? "RESOURCE_RESULT_DECODE", error: value.message };
  }
}

function uintField(fields: Map<number, { valueHex: string }>, id: number, length: number): number | undefined {
  const field = fields.get(id);
  if (!field) return undefined;
  const bytes = field.valueHex ? field.valueHex.split(/\s+/).map((item) => Number.parseInt(item, 16)) : [];
  if (bytes.length !== length) fail("EVENT_FIELD_LENGTH", `Event 字段 ${id} 长度必须为 ${length} 字节。`);
  return readUnsigned(bytes);
}

export function decodeDeviceEvent(decoded: ProtocolDecodeResult, resource: DeviceModelResource): DeviceEventDecodeResult {
  try {
    if (!decoded.ok) fail(decoded.code, decoded.error);
    if (decoded.message.messageType !== "EVENT") fail("NOT_EVENT", "消息不是 EVENT。");
    if (resource.kind !== "event") fail("RESOURCE_KIND", "目标 Device Model 资源不是 Event。");
    const fields = new Map(decoded.message.fields.map((field) => [field.fieldId, field]));
    const idField = fields.get(3);
    if (!idField) fail("EVENT_RESOURCE_ID", "Event 缺少 RESOURCE_ID。");
    const resourceId = new TextDecoder("utf-8", { fatal: true }).decode(new Uint8Array(idField.valueHex.split(/\s+/).map((item) => Number.parseInt(item, 16))));
    if (resourceId !== resource.resource_id) fail("EVENT_RESOURCE_MISMATCH", "Event RESOURCE_ID 与所选 Device Model 资源不匹配。");
    const payloadField = fields.get(25);
    if (!payloadField) fail("EVENT_PAYLOAD_MISSING", "Event 缺少 EVENT_PAYLOAD。");
    const payloadBytes = payloadField.valueHex ? payloadField.valueHex.split(/\s+/).map((item) => Number.parseInt(item, 16)) : [];
    const epoch = uintField(fields, 12, 4);
    const sequence = uintField(fields, 13, 4);
    if (resource.reliability === "best_effort" && (epoch !== undefined || sequence !== undefined)) fail("EVENT_SEQUENCE_UNDECLARED", "BEST_EFFORT Event 不得携带 EVENT_EPOCH / EVENT_SEQUENCE。");
    if (resource.reliability !== "best_effort" && (epoch === undefined || sequence === undefined)) fail("EVENT_SEQUENCE_MISSING", "SEQUENCED / REPLAYABLE Event 必须携带 EVENT_EPOCH 与 EVENT_SEQUENCE。");
    const instanceField = fields.get(10);
    const operationInstanceId = instanceField ? instanceField.valueHex.split(/\s+/).map((item) => Number.parseInt(item, 16)) : undefined;
    if (operationInstanceId && operationInstanceId.length !== 16) fail("OPERATION_INSTANCE_ID_LENGTH", "OPERATION_INSTANCE_ID 必须为 16 字节。");
    const eventIdField = fields.get(11);
    const timestampUtcMs = uintField(fields, 14, 8);
    return {
      ok: true,
      event: {
        resourceId,
        eventId: eventIdField ? new TextDecoder("utf-8", { fatal: true }).decode(new Uint8Array(eventIdField.valueHex.split(/\s+/).map((item) => Number.parseInt(item, 16)))) : undefined,
        eventEpoch: epoch,
        eventSequence: sequence,
        timestampUtcMs,
        operationInstanceId,
        payload: decodeSchemaRootValue(payloadBytes, resource.payload_schema as Record<string, unknown>)
      }
    };
  } catch (error) {
    const value = error as Error & { code?: string };
    return { ok: false, code: value.code ?? "EVENT_DECODE", error: value.message };
  }
}
