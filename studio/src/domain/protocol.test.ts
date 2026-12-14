import { describe, expect, it } from "vitest";
import structuralVectors from "../../../tests/vectors/studio-structural-parity.json";
import { decodeMessage, fieldName } from "./protocol";

function fromHex(value: string): number[] {
  return value.match(/.{2}/g)?.map((byte) => Number.parseInt(byte, 16)) ?? [];
}

const vectors = structuralVectors.vectors as Array<{ name: string; valid: boolean; wire_hex: string; message_type?: string; transaction_id?: number; field_count?: number; status?: string }>;

describe("UDAS message decoder — shared C parity vectors", () => {
  it.each(vectors)("$name", (vector) => {
    const result = decodeMessage(fromHex(vector.wire_hex));
    expect(result.ok).toBe(vector.valid);
    if (vector.valid && result.ok) {
      expect(result.message.messageType).toBe(vector.message_type);
      expect(result.message.transactionId).toBe(vector.transaction_id);
      if (vector.field_count !== undefined) {
        expect(result.message.fields).toHaveLength(vector.field_count);
      }
    } else if (!vector.valid && !result.ok) {
      expect(result.code).toBe(vector.status);
    }
  });
});

describe("UDAS field registry labels", () => {
  it("maps registered identifiers and preserves unknown extension identifiers", () => {
    expect(fieldName(3)).toBe("RESOURCE_ID");
    expect(fieldName(25)).toBe("EVENT_PAYLOAD");
    expect(fieldName(300)).toBe("UNKNOWN_EXTENSION");
  });
});


describe("fieldByteRange", () => {
  it("includes the four-byte TLV header and the complete value", async () => {
    const { fieldByteRange } = await import("./protocol");
    expect(fieldByteRange({ offset: 12, length: 3 })).toEqual({ start: 12, endExclusive: 19 });
  });

  it("supports empty TLV values", async () => {
    const { fieldByteRange } = await import("./protocol");
    expect(fieldByteRange({ offset: 28, length: 0 })).toEqual({ start: 28, endExclusive: 32 });
  });
});
