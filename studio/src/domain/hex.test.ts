import { describe, expect, it } from "vitest";
import { parseHex, toHexByte } from "./hex";

describe("parseHex", () => {
  it("parses separated and compact bytes", () => {
    expect(parseHex("01 0a:FF-20,7b")).toEqual({
      ok: true, bytes: [1, 10, 255, 32, 123], normalized: "01 0A FF 20 7B"
    });
    expect(parseHex("010AFF")).toMatchObject({ ok: true, bytes: [1, 10, 255] });
  });
  it("rejects invalid characters and odd nibble count", () => {
    expect(parseHex("0G")).toMatchObject({ ok: false });
    expect(parseHex("ABC")).toMatchObject({ ok: false });
  });
  it("formats byte values", () => expect(toHexByte(15)).toBe("0F"));
});
