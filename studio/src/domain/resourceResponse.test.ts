import { describe, expect, it } from "vitest";
import { decodeMessage } from "./protocol";
import { decodeResourceResponse } from "./resourceResponse";

function u16(value: number): number[] { return [value & 255, (value >>> 8) & 255]; }
function tlv(id: number, value: number[]): number[] { return [...u16(0x8000 | id), ...u16(value.length), ...value]; }
function frame(fields: number[], transactionId = 9): number[] {
  return [1, 2, 0, 12, ...u16(fields.length), transactionId & 255, (transactionId >>> 8) & 255, (transactionId >>> 16) & 255, (transactionId >>> 24) & 255, 0, 0, ...fields];
}
function parse(fields: number[]) { return decodeResourceResponse(decodeMessage(frame(fields))); }

describe("UDAS resource RESPONSE semantic decoding", () => {
  it("decodes COMPLETED with resource identity and state version", () => {
    const result = parse([
      ...tlv(3, [111, 114, 103, 46, 101, 120, 97, 109, 112, 108, 101]),
      ...tlv(6, [3]),
      ...tlv(15, [7, 0, 0, 0]),
      ...tlv(5, [0x81, 0, 2, 0, 0xfd, 0])
    ]);
    expect(result.ok).toBe(true);
    if (result.ok) {
      expect(result.response.status).toBe("COMPLETED");
      expect(result.response.stateVersion).toBe(7);
      expect(result.response.resultHex).toBe("81 00 02 00 FD 00");
    }
  });

  it("decodes ACCEPTED with a 16-byte Operation Instance ID", () => {
    const result = parse([...tlv(6, [2]), ...tlv(10, Array(16).fill(0xA5))]);
    expect(result.ok).toBe(true);
    if (result.ok) {
      expect(result.response.status).toBe("ACCEPTED");
      expect(result.response.operationInstanceId).toHaveLength(16);
      expect(result.response.semantics).toContain("本次 Request 事务终结");
    }
  });

  it("requires error domain and code for FAILED", () => {
    expect(parse([...tlv(6, [4])])).toMatchObject({ ok: false, code: "ERROR_FIELDS_MISSING" });
    const result = parse([...tlv(6, [4]), ...tlv(7, [3]), ...tlv(8, [5, 3])]);
    expect(result).toMatchObject({ ok: true, response: { status: "FAILED", errorDomain: 3, errorCode: 773 } });
  });

  it("rejects invalid status length, unknown status and incomplete error fields", () => {
    expect(parse([...tlv(6, [3, 0])])).toMatchObject({ ok: false, code: "RESPONSE_FIELD_LENGTH" });
    expect(parse([...tlv(6, [99])])).toMatchObject({ ok: false, code: "RESULT_STATUS_UNKNOWN" });
    expect(parse([...tlv(6, [3]), ...tlv(7, [1])])).toMatchObject({ ok: false, code: "ERROR_FIELDS_INCOMPLETE" });
    expect(parse([...tlv(6, [5]), ...tlv(7, [1]), ...tlv(8, [1, 0])])).toMatchObject({ ok: true, response: { status: "UNKNOWN", errorDomain: 1, errorCode: 1 } });
  });

  it("rejects non-RESPONSE messages", () => {
    const request = decodeMessage([1, 1, 0, 12, 0, 0, 1, 0, 0, 0, 0, 0]);
    expect(decodeResourceResponse(request)).toMatchObject({ ok: false, code: "NOT_RESPONSE" });
  });
});
