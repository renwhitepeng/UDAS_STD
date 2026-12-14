import type { HexParseResult } from "./hex";

export type MessageType = "REQUEST" | "RESPONSE" | "EVENT" | "CONTROL";

export type ProtocolField = {
  fieldId: number;
  critical: boolean;
  length: number;
  valueHex: string;
  offset: number;
  known: boolean;
};

export type ProtocolDecodeResult =
  | {
      ok: true;
      message: {
        protocolMajor: number;
        messageType: MessageType;
        flags: number;
        headerLength: number;
        payloadLength: number;
        transactionId: number;
        fields: ProtocolField[];
      };
    }
  | { ok: false; code: string; error: string };

const MESSAGE_TYPES: Record<number, MessageType> = {
  1: "REQUEST",
  2: "RESPONSE",
  3: "EVENT",
  4: "CONTROL"
};

// Kept in parity with reference/c/src/udas_codec.c field_message_mask().
const FIELD_MESSAGE_MASK: Record<number, number> = {
  1: 0x08, 2: 0x01, 3: 0x07, 4: 0x01,
  5: 0x02, 6: 0x02, 7: 0x02, 8: 0x02,
  9: 0x01, 10: 0x06, 11: 0x04, 12: 0x04, 13: 0x04,
  14: 0x06, 15: 0x07,
  16: 0x08, 17: 0x08, 18: 0x08, 19: 0x08,
  20: 0x08, 21: 0x08, 22: 0x08, 23: 0x08,
  24: 0x02, 25: 0x04
};

// Kept in exact numeric/name parity with schemas/field-registry.json (draft.4).
export const FIELD_NAMES: Record<number, string> = {
  1: "CONTROL_OPCODE", 2: "RESOURCE_KIND", 3: "RESOURCE_ID",
  4: "ARGUMENTS", 5: "RESULT", 6: "RESULT_STATUS",
  7: "ERROR_DOMAIN", 8: "ERROR_CODE", 9: "REQUEST_TOKEN",
  10: "OPERATION_INSTANCE_ID", 11: "EVENT_ID", 12: "EVENT_EPOCH",
  13: "EVENT_SEQUENCE", 14: "TIMESTAMP_UTC_MS", 15: "STATE_VERSION",
  16: "PROTOCOL_MINOR", 17: "PROFILE_VERSION", 18: "MAX_LOGICAL_MESSAGE",
  19: "MAX_INFLIGHT_REQUESTS", 20: "FEATURE_BITMAP", 21: "MODEL_VERSION",
  22: "CAPABILITY_REVISION", 23: "EVENT_ACK_SEQUENCE", 24: "DETAIL",
  25: "EVENT_PAYLOAD"
};

export function fieldName(fieldId: number): string {
  return FIELD_NAMES[fieldId] ?? "UNKNOWN_EXTENSION";
}

function fail(code: string, error: string): ProtocolDecodeResult {
  return { ok: false, code, error };
}

function readU16(bytes: number[], offset: number): number {
  return bytes[offset] | (bytes[offset + 1] << 8);
}

function readU32(bytes: number[], offset: number): number {
  return (bytes[offset] | (bytes[offset + 1] << 8) |
    (bytes[offset + 2] << 16) | (bytes[offset + 3] << 24)) >>> 0;
}

function toHex(bytes: number[]): string {
  return bytes.map((value) => value.toString(16).padStart(2, "0").toUpperCase()).join(" ");
}

export function decodeMessage(bytes: number[]): ProtocolDecodeResult {
  if (bytes.length < 12) return fail("TRUNCATED", "报文不足 12 字节，无法读取固定消息头。");

  const protocolMajor = bytes[0];
  const type = bytes[1];
  const flags = bytes[2];
  const headerLength = bytes[3];
  const payloadLength = readU16(bytes, 4);
  const transactionId = readU32(bytes, 6);

  if (protocolMajor !== 1) return fail("VERSION", `不支持协议主版本：${protocolMajor}。`);
  if (headerLength !== 12 || flags !== 0 || bytes[10] !== 0 || bytes[11] !== 0) {
    return fail("HEADER", "消息头长度、Flags 或保留字段不符合基础协议要求。");
  }
  const messageType = MESSAGE_TYPES[type];
  if (!messageType) return fail("TYPE", `未知消息类型：0x${type.toString(16).padStart(2, "0").toUpperCase()}。`);
  if (payloadLength !== bytes.length - 12) {
    return fail("LENGTH", `Payload Length 声明 ${payloadLength} 字节，实际为 ${bytes.length - 12} 字节。`);
  }
  if ((type === 1 || type === 2) && transactionId === 0) {
    return fail("TRANSACTION", "REQUEST / RESPONSE 的 Transaction ID 不得为 0。");
  }
  if (type === 3 && transactionId !== 0) {
    return fail("TRANSACTION", "EVENT 的 Transaction ID 必须为 0。");
  }

  const fields: ProtocolField[] = [];
  const seen = new Set<number>();
  let offset = 12;
  let controlOpcodeCount = 0;
  let controlOpcode = 0;

  while (offset < bytes.length) {
    if (bytes.length - offset < 4) return fail("TLV", `TLV Header 在偏移 ${offset} 处不完整。`);
    const rawType = readU16(bytes, offset);
    const length = readU16(bytes, offset + 2);
    const fieldId = rawType & 0x7fff;
    const critical = (rawType & 0x8000) !== 0;
    const valueOffset = offset + 4;
    if (fieldId === 0 || fieldId === 0x7fff || length > bytes.length - valueOffset) {
      return fail("TLV", `TLV Field ID 或 Length 非法（偏移 ${offset}）。`);
    }
    const known = Object.prototype.hasOwnProperty.call(FIELD_MESSAGE_MASK, fieldId);
    if (known) {
      if (seen.has(fieldId)) return fail("DUPLICATE_FIELD", `字段 ${FIELD_NAMES[fieldId]} 重复出现。`);
      seen.add(fieldId);
      const typeMask = 1 << (type - 1);
      if ((FIELD_MESSAGE_MASK[fieldId] & typeMask) === 0) {
        return fail("FIELD_MESSAGE", `字段 ${FIELD_NAMES[fieldId]} 不允许出现在 ${messageType} 中。`);
      }
    } else if (critical) {
      return fail("UNKNOWN_CRITICAL_FIELD", `遇到未知关键字段：${fieldId}。`);
    }

    const value = bytes.slice(valueOffset, valueOffset + length);
    fields.push({
      fieldId, critical, length, valueHex: toHex(value),
      offset, known
    });
    if (fieldId === 1) {
      if (length !== 2) return fail("CONTROL_OPCODE", "CONTROL_OPCODE 长度必须为 2 字节。");
      controlOpcode = readU16(value, 0);
      controlOpcodeCount += 1;
    }
    offset = valueOffset + length;
  }

  if (type === 4 && controlOpcodeCount !== 1) {
    return fail("CONTROL_OPCODE", "CONTROL 消息必须且只能包含一个 CONTROL_OPCODE。");
  }
  if (type === 4 && controlOpcode >= 1 && controlOpcode <= 3 && transactionId !== 0) {
    return fail("TRANSACTION", "基础握手 CONTROL 消息的 Transaction ID 必须为 0。");
  }
  if (type !== 4 && controlOpcodeCount !== 0) {
    return fail("FIELD_MESSAGE", "CONTROL_OPCODE 只能出现在 CONTROL 消息中。");
  }

  return {
    ok: true,
    message: {
      protocolMajor, messageType, flags, headerLength, payloadLength,
      transactionId, fields
    }
  };
}

export function decodeHexResult(parsed: HexParseResult): ProtocolDecodeResult | null {
  return parsed.ok ? decodeMessage(parsed.bytes) : null;
}


/** Absolute byte range occupied by a TLV field, including its 4-byte TLV header. */
export function fieldByteRange(field: Pick<ProtocolField, "offset" | "length">): { start: number; endExclusive: number } {
  return { start: field.offset, endExclusive: field.offset + 4 + field.length };
}
