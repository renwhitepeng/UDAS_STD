import type { JsonSchema, ResourceDefinition } from "./resourceCodec";

export type DeviceModelResource = ResourceDefinition & {
  capability_refs: string[];
  security: {
    link_encryption: "not_required" | "required";
    link_authentication: "not_required" | "required";
    bonding: "not_required" | "optional" | "required";
    application_authorization: "public" | "authenticated_principal" | "owner" | "administrator" | "vendor_defined";
  };
  result_schema?: JsonSchema;
  payload_schema?: JsonSchema;
  reliability?: "best_effort" | "sequenced" | "replayable";
  sequence_scope?: "per_resource" | "per_device" | "per_stream";
  replay_supported?: boolean;
  retention_count?: number;
  retention_ms?: number;
};

export type DeviceModel = {
  model_version: string;
  identity: {
    vendor_id: string;
    model_id: string;
    device_type: string;
    instance_id?: string;
  };
  capabilities: Array<{ capability_id: string; version: string; required?: boolean }>;
  resources: DeviceModelResource[];
};

export type DeviceModelParseResult =
  | { ok: true; model: DeviceModel; warnings: string[] }
  | { ok: false; code: string; error: string };

const RESOURCE_ID_PATTERN = /^[a-z0-9]+(\.[a-z0-9_-]+)+$/;
const NUMERIC_WIRE_TYPES = new Set(["U8", "U16", "U32", "U64", "I8", "I16", "I32", "I64", "F32", "F64"]);

function reject(code: string, message: string): never {
  throw Object.assign(new Error(message), { code });
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function validateValueSchema(schema: unknown, path: string, depth = 0): asserts schema is JsonSchema {
  if (!isRecord(schema)) reject("SCHEMA_TYPE", `${path} 必须是 JSON Schema 对象。`);
  if (depth > 8) reject("SCHEMA_DEPTH", `${path} 超过最大嵌套深度 8。`);
  const type = schema.type;
  const wire = schema["x-udas-wire-type"];
  if (typeof wire !== "string") reject("WIRE_TYPE_MISSING", `${path} 缺少 x-udas-wire-type。`);

  if (type === "object") {
    if (wire === "UTF8_JSON") {
      if (!isRecord(schema.properties)) reject("SCHEMA_PROPERTIES", `${path}.properties 必须是对象。`);
      const required = schema.required;
      if (required !== undefined && (!Array.isArray(required) || !required.every((item) => typeof item === "string"))) {
        reject("SCHEMA_REQUIRED", `${path}.required 必须是字符串数组。`);
      }
      return;
    }
    if (wire !== "NESTED_TLV") reject("WIRE_TYPE_MISMATCH", `${path} object 必须使用 NESTED_TLV 或 UTF8_JSON。`);
    if (!isRecord(schema.properties)) reject("SCHEMA_PROPERTIES", `${path}.properties 必须是对象。`);
    const required = schema.required;
    if (required !== undefined && (!Array.isArray(required) || !required.every((item) => typeof item === "string"))) {
      reject("SCHEMA_REQUIRED", `${path}.required 必须是字符串数组。`);
    }
    const ids = new Set<number>();
    for (const [key, child] of Object.entries(schema.properties)) {
      if (!isRecord(child)) reject("SCHEMA_TYPE", `${path}.properties.${key} 必须是对象。`);
      const id = child["x-udas-member-id"];
      if (!Number.isInteger(id) || Number(id) < 1 || Number(id) > 0x7ffe) {
        reject("SCHEMA_MEMBER_ID", `${path}.properties.${key} 缺少 1..0x7FFE 的 x-udas-member-id。`);
      }
      if (ids.has(Number(id))) reject("SCHEMA_MEMBER_ID", `${path} 存在重复 x-udas-member-id：${id}。`);
      ids.add(Number(id));
      validateValueSchema(child, `${path}.properties.${key}`, depth + 1);
    }
    for (const key of (required as string[] | undefined) ?? []) {
      if (!(key in schema.properties)) reject("SCHEMA_REQUIRED", `${path}.required 引用了不存在的成员 ${key}。`);
    }
    return;
  }

  if (type === "array") {
    if (wire !== "ARRAY" || !schema.items) reject("WIRE_TYPE_MISMATCH", `${path} array 必须声明 ARRAY 和 items Schema。`);
    validateValueSchema(schema.items, `${path}.items`, depth + 1);
    return;
  }

  if ((type === "boolean" && wire !== "U8") ||
      ((type === "integer" || type === "number") && !NUMERIC_WIRE_TYPES.has(wire)) ||
      (type === "string" && wire !== "UTF8") ||
      (type === "null") ||
      (type !== "boolean" && type !== "integer" && type !== "number" && type !== "string" && type !== "bytes")) {
    reject("WIRE_TYPE_MISMATCH", `${path} 的 type 与 x-udas-wire-type 不匹配或暂不支持。`);
  }
  if (type === "bytes" && wire !== "BYTES") reject("WIRE_TYPE_MISMATCH", `${path} bytes 必须使用 BYTES。`);
  if (schema["x-udas-scale"] !== undefined &&
      (!Number.isInteger(schema["x-udas-scale"]) || Number(schema["x-udas-scale"]) < 0 || Number(schema["x-udas-scale"]) > 9)) {
    reject("SCHEMA_SCALE", `${path}.x-udas-scale 必须是 0..9 的整数。`);
  }
  if (wire === "F32" && schema["x-udas-resolution"] !== undefined &&
      (typeof schema["x-udas-resolution"] !== "number" || Number(schema["x-udas-resolution"]) <= 0)) {
    reject("SCHEMA_RESOLUTION", `${path}.x-udas-resolution 必须是正数。`);
  }
}

export function parseDeviceModel(value: unknown): DeviceModelParseResult {
  try {
    if (!isRecord(value)) reject("MODEL_TYPE", "Device Model 根节点必须是 JSON 对象。");
    if (typeof value.model_version !== "string" || !/^\d+\.\d+$/.test(value.model_version)) {
      reject("MODEL_VERSION", "model_version 必须采用 major.minor 格式。");
    }
    if (!isRecord(value.identity)) reject("MODEL_IDENTITY", "缺少 identity 对象。");
    const identity = value.identity;
    for (const key of ["vendor_id", "model_id", "device_type"] as const) {
      if (typeof identity[key] !== "string" || !identity[key]) reject("MODEL_IDENTITY", `identity.${key} 必须是非空字符串。`);
    }
    if (!Array.isArray(value.capabilities) || !Array.isArray(value.resources)) {
      reject("MODEL_STRUCTURE", "capabilities 与 resources 必须是数组。");
    }

    const capabilityIds = new Set<string>();
    const capabilities = value.capabilities.map((item, index) => {
      if (!isRecord(item) || typeof item.capability_id !== "string" ||
          !RESOURCE_ID_PATTERN.test(item.capability_id) || typeof item.version !== "string" ||
          !/^\d+\.\d+$/.test(item.version)) {
        reject("CAPABILITY_INVALID", `capabilities[${index}] 缺少有效 capability_id/version。`);
      }
      if (capabilityIds.has(item.capability_id)) reject("CAPABILITY_DUPLICATE", `Capability 重复：${item.capability_id}。`);
      capabilityIds.add(item.capability_id);
      return { capability_id: item.capability_id, version: item.version, required: item.required === true };
    });

    const resourceIds = new Set<string>();
    const resources = value.resources.map((item, index) => {
      const path = `resources[${index}]`;
      if (!isRecord(item) || typeof item.resource_id !== "string" || !RESOURCE_ID_PATTERN.test(item.resource_id)) {
        reject("RESOURCE_INVALID", `${path}.resource_id 格式非法。`);
      }
      if (resourceIds.has(item.resource_id)) reject("RESOURCE_DUPLICATE", `Resource ID 重复：${item.resource_id}。`);
      resourceIds.add(item.resource_id);
      if (item.kind !== "property" && item.kind !== "operation" && item.kind !== "event") {
        reject("RESOURCE_KIND", `${path}.kind 必须是 property/operation/event。`);
      }
      if (!isRecord(item.security)) reject("RESOURCE_SECURITY", `${path}.security 缺失。`);
      const security = item.security;
      if (!["not_required", "required"].includes(String(security.link_encryption)) ||
          !["not_required", "required"].includes(String(security.link_authentication)) ||
          !["not_required", "optional", "required"].includes(String(security.bonding)) ||
          !["public", "authenticated_principal", "owner", "administrator", "vendor_defined"].includes(String(security.application_authorization))) {
        reject("RESOURCE_SECURITY", `${path}.security 策略值非法。`);
      }
      if (!Array.isArray(item.capability_refs) || item.capability_refs.length === 0 ||
          !item.capability_refs.every((ref) => typeof ref === "string" && capabilityIds.has(ref))) {
        reject("RESOURCE_CAPABILITY_REF", `${path}.capability_refs 必须引用已声明 Capability。`);
      }

      if (item.kind === "property") {
        validateValueSchema(item.value_schema, `${path}.value_schema`);
        for (const key of ["readable", "writable", "observable"] as const) {
          if (typeof item[key] !== "boolean") reject("PROPERTY_ACCESS", `${path}.${key} 必须是 boolean。`);
        }
      } else if (item.kind === "operation") {
        validateValueSchema(item.input_schema, `${path}.input_schema`);
        validateValueSchema(item.result_schema, `${path}.result_schema`);
        if (item.idempotency !== "idempotent" && item.idempotency !== "non_idempotent") reject("OPERATION_IDEMPOTENCY", `${path}.idempotency 非法。`);
        if (item.execution !== "synchronous" && item.execution !== "asynchronous") reject("OPERATION_EXECUTION", `${path}.execution 非法。`);
        if (!Number.isInteger(item.timeout_ms) || Number(item.timeout_ms) < 1) reject("OPERATION_TIMEOUT", `${path}.timeout_ms 必须是正整数。`);
      } else {
        validateValueSchema(item.payload_schema, `${path}.payload_schema`);
        if (!["best_effort", "sequenced", "replayable"].includes(String(item.reliability))) reject("EVENT_RELIABILITY", `${path}.reliability 非法。`);
        if (item.reliability !== "best_effort" && !["per_resource", "per_device", "per_stream"].includes(String(item.sequence_scope))) {
          reject("EVENT_SEQUENCE_SCOPE", `${path} 可靠事件必须声明 sequence_scope。`);
        }
        if (item.reliability === "best_effort") {
          if (item.sequence_scope !== undefined || item.replay_supported === true ||
              Number(item.retention_count ?? 0) > 0 || Number(item.retention_ms ?? 0) > 0) {
            reject("EVENT_BEST_EFFORT", `${path} BEST_EFFORT 不得声明序号作用域、Replay 或正数保留策略。`);
          }
        }
        if (item.reliability === "replayable") {
          const retained = Number(item.retention_count ?? 0) > 0 || Number(item.retention_ms ?? 0) > 0;
          if (item.replay_supported !== true || !retained) {
            reject("EVENT_REPLAY_POLICY", `${path} REPLAYABLE 必须声明 replay_supported=true 和有限正数保留策略。`);
          }
        }
        if (item.reliability === "sequenced" && item.replay_supported === true) {
          reject("EVENT_SEQUENCE_POLICY", `${path} SEQUENCED 不得声明 replay_supported=true；应使用 REPLAYABLE。`);
        }
      }
      return item as unknown as DeviceModelResource;
    });

    return {
      ok: true,
      model: {
        model_version: value.model_version,
        identity: identity as unknown as DeviceModel["identity"],
        capabilities,
        resources
      },
      warnings: ["已完成结构与 UDAS wire mapping 预检；尚未执行完整 JSON Schema Draft 2020-12 校验。"]
    };
  } catch (error) {
    const value = error as Error & { code?: string };
    return { ok: false, code: value.code ?? "MODEL_PARSE_ERROR", error: value.message };
  }
}

export function parseDeviceModelText(text: string): DeviceModelParseResult {
  try {
    return parseDeviceModel(JSON.parse(text) as unknown);
  } catch (error) {
    return { ok: false, code: "MODEL_JSON", error: error instanceof Error ? error.message : String(error) };
  }
}
