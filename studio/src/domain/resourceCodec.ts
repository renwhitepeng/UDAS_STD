import type { MessageType } from "./protocol";

export type JsonSchema = {
  type?: string;
  properties?: Record<string, JsonSchema>;
  required?: string[];
  items?: JsonSchema;
  enum?: unknown[];
  minimum?: number;
  maximum?: number;
  exclusiveMinimum?: number;
  exclusiveMaximum?: number;
  multipleOf?: number;
  maxLength?: number;
  maxItems?: number;
  minItems?: number;
  additionalProperties?: boolean;
  [key: `x-udas-${string}`]: unknown;
};

export type ResourceKind = "property" | "operation" | "event";
export type ResourceDefinition = {
  resource_id: string;
  kind: ResourceKind;
  readable?: boolean;
  writable?: boolean;
  value_schema?: JsonSchema;
  input_schema?: JsonSchema;
  idempotency?: "idempotent" | "non_idempotent";
  execution?: "synchronous" | "asynchronous";
  timeout_ms?: number;
  request_token_required?: boolean;
  state_versioned?: boolean;
};

export type ResourceRequest = {
  transactionId: number;
  resource: ResourceDefinition;
  action: "READ" | "WRITE" | "INVOKE";
  value?: unknown;
  expectedStateVersion?: number;
  requestToken?: number[];
};

export type ResourceRequestResult =
  | { ok: true; bytes: number[]; messageType: MessageType; transactionId: number }
  | { ok: false; code: string; error: string };

const FIELD = { RESOURCE_KIND: 2, RESOURCE_ID: 3, ARGUMENTS: 4, REQUEST_TOKEN: 9, STATE_VERSION: 15 } as const;
const KIND: Record<ResourceKind, number> = { property: 1, operation: 2, event: 3 };
const HEADER_LENGTH = 12;
const MAX_DEPTH = 8;
const MAX_FIELDS = 256;
const MAX_VALUE_BYTES = 0xffff;

function fail(code: string, error: string): never {
  throw Object.assign(new Error(error), { code });
}

function u16(value: number): number[] {
  return [value & 0xff, (value >>> 8) & 0xff];
}

function u32(value: number): number[] {
  return [value & 0xff, (value >>> 8) & 0xff, (value >>> 16) & 0xff, (value >>> 24) & 0xff];
}

function tlv(fieldId: number, value: number[], critical = true): number[] {
  if (!Number.isInteger(fieldId) || fieldId < 1 || fieldId > 0x7ffe) fail("SCHEMA_FIELD_ID", "Schema-local Field ID 必须位于 1..0x7FFE。");
  if (value.length > MAX_VALUE_BYTES) fail("VALUE_TOO_LARGE", "TLV Value 超过 U16 长度上限。");
  const type = fieldId | (critical ? 0x8000 : 0);
  return [...u16(type), ...u16(value.length), ...value];
}

function numberBytes(value: unknown, wireType: string, scale: number): number[] {
  if (typeof value === "boolean" && wireType === "U8") value = value ? 1 : 0;
  if (typeof value !== "number" || !Number.isFinite(value)) fail("VALUE_TYPE", "数值字段必须是有限 number；Boolean 仅可编码为 U8。");
  const raw = value * Math.pow(10, scale);
  if (!Number.isSafeInteger(Math.round(raw)) || Math.abs(raw - Math.round(raw)) > 1e-8) {
    fail("VALUE_PRECISION", "数值无法按声明的 x-udas-scale 精确编码，或超出 JavaScript 安全整数范围。");
  }
  const n = Math.round(raw);
  const specs: Record<string, { bits: number; signed: boolean }> = {
    U8: { bits: 8, signed: false }, U16: { bits: 16, signed: false }, U32: { bits: 32, signed: false }, U64: { bits: 64, signed: false },
    I8: { bits: 8, signed: true }, I16: { bits: 16, signed: true }, I32: { bits: 32, signed: true }, I64: { bits: 64, signed: true }
  };
  const spec = specs[wireType];
  if (!spec) fail("WIRE_TYPE_UNSUPPORTED", `暂不支持数值 wire type：${wireType}。`);
  const min = spec.signed ? -(2 ** (spec.bits - 1)) : 0;
  const max = spec.signed ? 2 ** (spec.bits - 1) - 1 : 2 ** spec.bits - 1;
  if (n < min || n > max) fail("WIRE_RANGE", `编码值 ${n} 超出 ${wireType} 范围。`);
  let encoded = n;
  if (encoded < 0) encoded += 2 ** spec.bits;
  if (spec.bits === 64) {
    let wide = BigInt(n);
    if (wide < 0) wide = (1n << 64n) + wide;
    return Array.from({ length: 8 }, (_, i) => Number((wide >> BigInt(8 * i)) & 0xffn));
  }
  return Array.from({ length: spec.bits / 8 }, (_, i) => Math.floor(encoded / (2 ** (8 * i))) & 0xff);
}

function validateLogicalValue(value: unknown, schema: JsonSchema, path: string): void {
  if (schema.type === "boolean" && typeof value !== "boolean") fail("VALUE_TYPE", `${path} 必须是 boolean。`);
  if (schema.type === "string" && typeof value !== "string") fail("VALUE_TYPE", `${path} 必须是 string。`);
  if ((schema.type === "number" || schema.type === "integer") && (typeof value !== "number" || !Number.isFinite(value))) {
    fail("VALUE_TYPE", `${path} 必须是有限数值。`);
  }
  if (schema.type === "integer" && typeof value === "number" && !Number.isInteger(value)) fail("VALUE_TYPE", `${path} 必须是整数。`);
  if (schema.type === "array" && !Array.isArray(value)) fail("VALUE_TYPE", `${path} 必须是数组。`);
  if (schema.type === "object" && (!value || typeof value !== "object" || Array.isArray(value))) fail("VALUE_TYPE", `${path} 必须是 object。`);
  if (schema.enum && !schema.enum.some((item) => Object.is(item, value))) fail("VALUE_ENUM", `${path} 不在允许的 enum 集合中。`);
  if (typeof value === "number") {
    if (!Number.isFinite(value)) fail("VALUE_TYPE", `${path} 必须是有限数值。`);
    if (schema.minimum !== undefined && value < schema.minimum) fail("VALUE_RANGE", `${path} 小于 minimum。`);
    if (schema.maximum !== undefined && value > schema.maximum) fail("VALUE_RANGE", `${path} 大于 maximum。`);
    if (schema.exclusiveMinimum !== undefined && value <= schema.exclusiveMinimum) fail("VALUE_RANGE", `${path} 未超过 exclusiveMinimum。`);
    if (schema.exclusiveMaximum !== undefined && value >= schema.exclusiveMaximum) fail("VALUE_RANGE", `${path} 未低于 exclusiveMaximum。`);
    if (schema.multipleOf !== undefined) {
      const quotient = value / schema.multipleOf;
      if (Math.abs(quotient - Math.round(quotient)) > 1e-8) fail("VALUE_STEP", `${path} 不满足 multipleOf。`);
    }
  }
  if (typeof value === "string" && schema.maxLength !== undefined && [...value].length > schema.maxLength) {
    fail("VALUE_LENGTH", `${path} 超过 maxLength。`);
  }
  if (Array.isArray(value)) {
    if (schema.minItems !== undefined && value.length < schema.minItems) fail("VALUE_LENGTH", `${path} 少于 minItems。`);
    if (schema.maxItems !== undefined && value.length > schema.maxItems) fail("VALUE_LENGTH", `${path} 超过 maxItems。`);
  }
}

function validateJsonSchemaValue(value: unknown, schema: JsonSchema, path: string, depth = 0): void {
  if (depth > MAX_DEPTH) fail("NESTING_LIMIT", path + " JSON Schema 嵌套超过限制。");
  validateLogicalValue(value, schema, path);
  if (schema.type === "object") {
    if (!value || typeof value !== "object" || Array.isArray(value)) fail("VALUE_TYPE", path + " 必须是 object。");
    const objectValue = value as Record<string, unknown>;
    const properties = schema.properties ?? {};
    for (const key of schema.required ?? []) if (!(key in objectValue)) fail("REQUIRED_FIELD", path + " 缺少必需成员 " + key + "。");
    if (schema.additionalProperties === false) for (const key of Object.keys(objectValue)) if (!(key in properties)) fail("UNKNOWN_MEMBER", path + " 包含未声明成员 " + key + "。");
    for (const [key, childValue] of Object.entries(objectValue)) { const childSchema = properties[key]; if (childSchema) validateJsonSchemaValue(childValue, childSchema, path + "." + key, depth + 1); }
  } else if (schema.type === "array") {
    if (!Array.isArray(value) || !schema.items) fail("VALUE_TYPE", path + " 必须是带 items Schema 的数组。");
    for (let index = 0; index < value.length; index += 1) validateJsonSchemaValue(value[index], schema.items, path + "[" + index + "]", depth + 1);
  }
}

function encodeValue(value: unknown, schema: JsonSchema, depth: number, path: string): number[] {
  if (depth > MAX_DEPTH) fail("NESTING_LIMIT", "Schema 嵌套超过 Studio 当前安全上限。");
  const wireType = String(schema["x-udas-wire-type"] ?? "");
  const scale = Number(schema["x-udas-scale"] ?? 0);
  validateLogicalValue(value, schema, path);

  if (wireType === "NESTED_TLV") {
    if (!value || typeof value !== "object" || Array.isArray(value)) fail("VALUE_TYPE", `${path} 必须是 object。`);
    const objectValue = value as Record<string, unknown>;
    const properties = schema.properties ?? {};
    const required = schema.required ?? [];
    for (const key of required) if (!(key in objectValue)) fail("REQUIRED_FIELD", `${path} 缺少必需成员 ${key}。`);
    for (const key of Object.keys(objectValue)) {
      if (!(key in properties)) fail("UNKNOWN_MEMBER", `${path} 包含 Schema 未声明成员 ${key}。`);
    }
    const members = Object.entries(properties)
      .filter(([key]) => Object.prototype.hasOwnProperty.call(objectValue, key))
      .map(([key, child]) => {
        const id = Number(child["x-udas-member-id"]);
        if (!Number.isInteger(id)) fail("SCHEMA_FIELD_ID", `${path}.${key} 缺少有效 x-udas-member-id。`);
        return { key, id, child };
      }).sort((a, b) => a.id - b.id);
    if (members.length > MAX_FIELDS) fail("FIELD_LIMIT", "嵌套对象成员数超过限制。");
    const ids = new Set<number>();
    const out: number[] = [];
    for (const member of members) {
      if (ids.has(member.id)) fail("SCHEMA_FIELD_ID", `${path} 存在重复 x-udas-member-id。`);
      ids.add(member.id);
      const childValue = encodeValue(objectValue[member.key], member.child, depth + 1, `${path}.${member.key}`);
      out.push(...tlv(member.id, childValue, member.child["x-udas-critical"] !== false));
    }
    return out;
  }

  if (schema.type === "array" || wireType === "ARRAY") {
    if (!Array.isArray(value) || !schema.items) fail("VALUE_TYPE", `${path} 必须是带 items Schema 的数组。`);
    if (value.length > 0xffff) fail("VALUE_LENGTH", `${path} 数组元素数超过 U16。`);
    const out = [...u16(value.length)];
    for (let i = 0; i < value.length; i++) {
      const encoded = encodeValue(value[i], schema.items, depth + 1, `${path}[${i}]`);
      if (encoded.length > 0xffff) fail("VALUE_TOO_LARGE", `${path}[${i}] 编码长度超过 U16。`);
      out.push(...u16(encoded.length), ...encoded);
    }
    return out;
  }

  switch (wireType) {
    case "U8": case "U16": case "U32": case "U64": case "I8": case "I16": case "I32": case "I64":
      if (schema.type === "boolean" && typeof value !== "boolean") fail("VALUE_TYPE", `${path} 必须是 boolean。`);
      return numberBytes(value, wireType, scale);
    case "F32": case "F64": {
      if (typeof value !== "number" || !Number.isFinite(value)) fail("VALUE_TYPE", `${path} 必须是有限数值。`);
      const buffer = new ArrayBuffer(wireType === "F32" ? 4 : 8);
      const view = new DataView(buffer);
      if (wireType === "F32") {
        view.setFloat32(0, value, true);
        const roundTrip = view.getFloat32(0, true);
        if (!Number.isFinite(roundTrip)) fail("VALUE_RANGE", `${path} 超出 F32 范围。`);
        const resolution = Number(schema["x-udas-resolution"] ?? 0);
        if (resolution > 0) {
          if (Math.abs(roundTrip - value) > resolution / 2) fail("VALUE_PRECISION", `${path} 的 F32 量化误差超过 resolution 的一半。`);
        } else if (roundTrip !== value) {
          fail("VALUE_PRECISION", `${path} 不能被 F32 精确表示，Schema 未声明 x-udas-resolution。`);
        }
      } else {
        view.setFloat64(0, value, true);
      }
      return Array.from(new Uint8Array(buffer));
    }
    case "UTF8": {
      if (typeof value !== "string") fail("VALUE_TYPE", `${path} 必须是 string。`);
      const encoded = Array.from(new TextEncoder().encode(value));
      const maxBytes = Number(schema["x-udas-max-bytes"] ?? MAX_VALUE_BYTES);
      if (encoded.length > maxBytes) fail("VALUE_LENGTH", `${path} UTF-8 字节数超过 x-udas-max-bytes。`);
      return encoded;
    }
    case "BYTES": {
      if (!Array.isArray(value) || !value.every((v) => Number.isInteger(v) && v >= 0 && v <= 255)) {
        fail("VALUE_TYPE", `${path} BYTES 值必须是 0..255 整数数组。`);
      }
      const maxBytes = Number(schema["x-udas-max-bytes"] ?? MAX_VALUE_BYTES);
      if (value.length > maxBytes) fail("VALUE_LENGTH", path + " BYTES 超过 x-udas-max-bytes。");
      return value as number[];
    }
    case "UTF8_JSON": {
      validateJsonSchemaValue(value, schema, path);
      const encoded = Array.from(new TextEncoder().encode(JSON.stringify(value)));
      if (encoded.length > Number(schema["x-udas-max-bytes"] ?? MAX_VALUE_BYTES)) fail("VALUE_LENGTH", `${path} UTF8_JSON 超过字节上限。`);
      return encoded;
    }
    default:
      fail("WIRE_TYPE_UNSUPPORTED", `${path} 使用未支持的 wire type：${wireType || "(missing)"}。`);
  }
}

function encodeNestedRoot(value: unknown, schema: JsonSchema): number[] {
  if (schema.type === "object" || schema["x-udas-wire-type"] === "NESTED_TLV") {
    return encodeValue(value, schema, 0, "$");
  }
  return tlv(1, encodeValue(value, schema, 0, "$"));
}

function encodeTopField(fieldId: number, value: number[]): number[] {
  return tlv(fieldId, value);
}

export function buildResourceRequest(request: ResourceRequest): ResourceRequestResult {
  try {
    const { resource, action, transactionId } = request;
    if (!Number.isInteger(transactionId) || transactionId < 1 || transactionId > 0xffffffff) {
      fail("TRANSACTION_ID", "REQUEST Transaction ID 必须是非零 U32。");
    }
    if (!resource.resource_id || !/^[a-z0-9]+(\.[a-z0-9_-]+)+$/.test(resource.resource_id)) {
      fail("RESOURCE_ID", "Resource ID 必须符合小写反向域名标识格式。");
    }
    let schema: JsonSchema | undefined;
    if (action === "READ") {
      if (resource.kind !== "property" || resource.readable !== true) fail("RESOURCE_ACCESS", "仅可读取声明 readable=true 的 Property。");
      if (request.value !== undefined) fail("UNEXPECTED_VALUE", "Property Read 不携带 ARGUMENTS。");
    } else if (action === "WRITE") {
      if (resource.kind !== "property" || resource.writable !== true) fail("RESOURCE_ACCESS", "仅可写入声明 writable=true 的 Property。");
      schema = resource.value_schema;
      if (request.value === undefined) fail("MISSING_VALUE", "Property Write 必须提供值。");
    } else {
      if (resource.kind !== "operation") fail("RESOURCE_ACCESS", "Invoke 目标必须是 Operation。");
      schema = resource.input_schema;
      if (request.value === undefined) fail("MISSING_VALUE", "Operation Invoke 必须提供 input 对象。");
    }

    if ((action === "WRITE" || action === "INVOKE") && !schema) {
      fail("SCHEMA_MISSING", "该资源缺少对应的 value_schema 或 input_schema。");
    }

    if (resource.request_token_required === true) {
      if (!request.requestToken || request.requestToken.length !== 16 || !request.requestToken.every((v) => Number.isInteger(v) && v >= 0 && v <= 255)) {
        fail("REQUEST_TOKEN_REQUIRED", "该资源要求 16 字节 Request Token。");
      }
    } else if (request.requestToken !== undefined) {
      fail("REQUEST_TOKEN_UNDECLARED", "资源未声明 request_token_required，不得携带 Request Token。");
    }

    const fields: number[] = [];
    fields.push(...encodeTopField(FIELD.RESOURCE_KIND, [KIND[resource.kind]]));
    fields.push(...encodeTopField(FIELD.RESOURCE_ID, Array.from(new TextEncoder().encode(resource.resource_id))));
    if (schema) fields.push(...encodeTopField(FIELD.ARGUMENTS, encodeNestedRoot(request.value, schema)));
    if (request.requestToken) {
      if (request.requestToken.length !== 16) fail("REQUEST_TOKEN", "Request Token 必须为 16 字节。");
      fields.push(...encodeTopField(FIELD.REQUEST_TOKEN, request.requestToken));
    }
    if (request.expectedStateVersion !== undefined) {
      if (resource.kind !== "property" || action !== "WRITE" || resource.state_versioned !== true) fail("STATE_VERSION", "仅 state_versioned Property Write 可携带 expected STATE_VERSION。");
      if (!Number.isInteger(request.expectedStateVersion) || request.expectedStateVersion < 0 || request.expectedStateVersion > 0xffffffff) fail("STATE_VERSION", "expected STATE_VERSION 必须是 U32。");
      fields.push(...encodeTopField(FIELD.STATE_VERSION, u32(request.expectedStateVersion)));
    }

    const payloadLength = fields.length;
    if (payloadLength > 0xffff) fail("MESSAGE_TOO_LARGE", "REQUEST Payload 超过 U16 长度。");
    const tx = transactionId;
    const header = [1, 1, 0, HEADER_LENGTH, ...u16(payloadLength), ...u32(tx), 0, 0];
    return { ok: true, bytes: [...header, ...fields], messageType: "REQUEST", transactionId };
  } catch (error) {
    const value = error as Error & { code?: string };
    return { ok: false, code: value.code ?? "ENCODE_ERROR", error: value.message };
  }
}
