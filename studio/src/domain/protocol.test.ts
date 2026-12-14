import { describe, expect, it } from "vitest";
import { decodeMessage } from "./protocol";

const invalidCases: Array<[string, number[], string]> = [
  ["short header", [1,3,0,12,0,0], "TRUNCATED"],
  ["wrong major", [2,3,0,12,0,0,0,0,0,0,0,0], "VERSION"],
  ["nonzero reserved", [1,3,0,12,0,0,0,0,0,0,1,0], "HEADER"],
  ["event with transaction", [1,3,0,12,0,0,1,0,0,0,0,0], "TRANSACTION"],
  ["unknown critical field", [1,1,0,12,4,0,1,0,0,0,0,0,26,128,0,0], "UNKNOWN_CRITICAL_FIELD"],
  ["duplicate known field", [1,1,0,12,9,0,1,0,0,0,0,0,2,128,1,0,1,2,128,0,0], "DUPLICATE_FIELD"],
  ["field in wrong message", [1,1,0,12,5,0,1,0,0,0,0,0,11,128,1,0,120], "FIELD_MESSAGE"],
  ["control without opcode", [1,4,0,12,0,0,0,0,0,0,0,0], "CONTROL_OPCODE"]
];

describe("UDAS message decoder", () => {
  it("decodes an empty EVENT message", () => {
    const result = decodeMessage([0x01,0x03,0x00,0x0c,0,0,0,0,0,0,0,0]);
    expect(result.ok).toBe(true);
    if (result.ok) {
      expect(result.message.messageType).toBe("EVENT");
      expect(result.message.transactionId).toBe(0);
      expect(result.message.fields).toHaveLength(0);
    }
  });

  it("decodes a REQUEST with RESOURCE_ID TLV", () => {
    const result = decodeMessage([0x01,0x01,0,0x0c,0x05,0,0x01,0,0,0,0,0,0x03,0x80,0x01,0,0x61]);
    expect(result.ok).toBe(true);
    if (result.ok) {
      expect(result.message.messageType).toBe("REQUEST");
      expect(result.message.transactionId).toBe(1);
      expect(result.message.fields[0]).toMatchObject({
        fieldId: 3, critical: true, length: 1, valueHex: "61", known: true
      });
    }
  });

  it.each(invalidCases)("rejects %s", (_name, bytes, code) => {
    const result = decodeMessage(bytes);
    expect(result).toMatchObject({ ok: false, code });
  });
});
