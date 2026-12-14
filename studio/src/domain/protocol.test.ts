import { describe, expect, it } from "vitest";
import structuralVectors from "../../../tests/vectors/studio-structural-parity.json";
import { decodeMessage } from "./protocol";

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
