import { describe, expect, it } from "vitest";
import fragmentationVectors from "../../../tests/vectors/fragmentation.json";
import {
  fragmentUdasMessage,
  UdasBleReassembler
} from "./udasFragmentation";

function bytes(hex: string): number[] {
  const compact = hex.replace(/\s+/g, "");
  if (compact.length % 2 !== 0 || !/^[0-9a-f]*$/i.test(compact)) throw new Error("Invalid HEX vector");
  return (compact.match(/.{2}/g) ?? []).map((value) => Number.parseInt(value, 16));
}

function compactBytes(hex: string): number[] {
  return (hex.match(/.{2}/g) ?? []).map((value) => Number.parseInt(value, 16));
}

const bestEffortVector = fragmentationVectors.vectors[0];
const logical = compactBytes("logical_hex" in bestEffortVector ? bestEffortVector.logical_hex ?? "" : "");
const vectorFragments = bestEffortVector.fragments.map(bytes);

describe("UDAS BLE fragmentation", () => {
  it("fragments a logical message using ATT_MTU - 10 payload bytes", () => {
    const fragments = fragmentUdasMessage(logical, bestEffortVector.att_mtu, 1);
    expect(fragments).toEqual(vectorFragments);
    expect(fragments.every((fragment) => fragment.length <= bestEffortVector.att_mtu - 3)).toBe(true);
  });

  it("uses the negotiated ATT MTU instead of a fixed fragment size", () => {
    const fragments = fragmentUdasMessage(logical, 64, 7);
    expect(fragments.every((fragment) => fragment.length <= 61)).toBe(true);
    expect(fragments[0][1] | (fragments[0][2] << 8)).toBe(7);
  });

  it("rejects impossible MTU, invalid Transfer ID and oversized message", () => {
    expect(() => fragmentUdasMessage(logical, 10, 1)).toThrow();
    expect(() => fragmentUdasMessage(logical, 23, 0)).toThrow();
    expect(() => fragmentUdasMessage(logical, 23, 0x10000)).toThrow();
    expect(() => fragmentUdasMessage(new Array(65536).fill(0), 23, 1)).toThrow();
    expect(() => fragmentUdasMessage([256], 23, 1)).toThrow();
  });
});

describe("UDAS BLE reassembly", () => {
  it("reassembles the shared vector in order", () => {
    const receiver = new UdasBleReassembler(4096);
    expect(receiver.feed(vectorFragments[0], 10)).toEqual({ ok: true, complete: false });
    expect(receiver.feed(vectorFragments[1], 20)).toEqual({ ok: true, complete: false });
    expect(receiver.feed(vectorFragments[2], 30)).toEqual({ ok: true, complete: true, message: logical });
  });

  it("reassembles the shared vector out of order", () => {
    const receiver = new UdasBleReassembler(4096);
    expect(receiver.feed(vectorFragments[2], 10)).toMatchObject({ ok: true, complete: false });
    expect(receiver.feed(vectorFragments[0], 20)).toMatchObject({ ok: true, complete: false });
    const result = receiver.feed(vectorFragments[1], 30);
    expect(result).toEqual({ ok: true, complete: true, message: logical });
  });

  it("ignores identical duplicate fragments without double-counting bytes", () => {
    const receiver = new UdasBleReassembler(4096);
    expect(receiver.feed(vectorFragments[0], 10)).toMatchObject({ ok: true, complete: false });
    expect(receiver.feed(vectorFragments[0], 15)).toMatchObject({ ok: true, complete: false });
    expect(receiver.feed(vectorFragments[1], 20)).toMatchObject({ ok: true, complete: false });
    expect(receiver.feed(vectorFragments[2], 30)).toEqual({ ok: true, complete: true, message: logical });
  });

  it("rejects malformed flags and out-of-bounds fragments", () => {
    const receiver = new UdasBleReassembler(4096);
    const reserved = fragmentationVectors.vectors.find((vector) => vector.name === "reserved_flag");
    const outOfBounds = fragmentationVectors.vectors.find((vector) => vector.name === "fragment_out_of_bounds");
    expect(reserved && receiver.feed(bytes(reserved.fragments[0]), 10).ok).toBe(false);
    expect(outOfBounds && receiver.feed(bytes(outOfBounds.fragments[0]), 20).ok).toBe(false);
    expect(receiver.feed([0, 0, 0, 0, 0, 0, 0, 256], 21).ok).toBe(false);
  });

  it("rejects stale IDs and allows a newer transfer to supersede an incomplete one", () => {
    const receiver = new UdasBleReassembler(4096);
    expect(receiver.feed(vectorFragments[0], 10).ok).toBe(true); // ID 1; next expected 2.
    const stale = vectorFragments[0].slice();
    stale[1] = 1; stale[2] = 0;
    expect(receiver.feed(stale, 11).ok).toBe(true); // Same active ID is a duplicate.
    const next = fragmentUdasMessage([9, 8, 7, 6], 23, 2);
    expect(receiver.feed(next[0], 12)).toEqual({ ok: true, complete: true, message: [9, 8, 7, 6] });
    expect(receiver.feed(vectorFragments[0], 13)).toMatchObject({ ok: false, code: "FRAGMENT_STALE_TRANSFER" });
  });

  it("uses 0xFFFF as the final Transfer ID and requires reconnect before a new sequence", () => {
    const receiver = new UdasBleReassembler(4096);
    const finalTransfer = fragmentUdasMessage([0xaa], 23, 0xffff);
    expect(receiver.feed(finalTransfer[0], 10)).toEqual({ ok: true, complete: true, message: [0xaa] });
    const wrapped = fragmentUdasMessage([0xbb], 23, 1);
    expect(receiver.feed(wrapped[0], 11)).toMatchObject({ ok: false, code: "FRAGMENT_STALE_TRANSFER" });
    receiver.reset();
    expect(receiver.feed(wrapped[0], 12)).toEqual({ ok: true, complete: true, message: [0xbb] });
  });

  it("clears an incomplete transfer on timeout and supports reset on disconnect", () => {
    const receiver = new UdasBleReassembler(4096, 50);
    receiver.feed(vectorFragments[0], 100);
    expect(receiver.expire(149)).toBe(false);
    expect(receiver.expire(150)).toBe(true);
    expect(receiver.feed(vectorFragments[0], 151).ok).toBe(false); // Expiry retains the transfer sequence.
    receiver.reset();
    expect(receiver.feed(vectorFragments[0], 152).ok).toBe(true);
  });

  it("rejects conflicting overlapping bytes and inconsistent total length", () => {
    const receiver = new UdasBleReassembler(4096);
    const first = vectorFragments[0].slice();
    expect(receiver.feed(first, 10).ok).toBe(true);
    const conflict = first.slice();
    conflict[7] ^= 0xff;
    expect(receiver.feed(conflict, 11)).toMatchObject({ ok: false, code: "FRAGMENT_INVALID" });

    const receiver2 = new UdasBleReassembler(4096);
    receiver2.feed(vectorFragments[0], 10);
    const mismatch = vectorFragments[1].slice();
    mismatch[3] = 0x26;
    expect(receiver2.feed(mismatch, 11).ok).toBe(false);
  });
});
