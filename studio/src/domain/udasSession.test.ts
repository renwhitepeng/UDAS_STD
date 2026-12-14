import { describe, expect, it } from "vitest";
import {
  acceptProtocolInfo,
  beginUdasSession,
  decodeUdasProtocolInfo,
  isUdasBleBaseCompatible,
  markUdasDataChannelSubscribed,
  terminateUdasSession
} from "./udasSession";

const baseline = [0x01, 0x08, 0x01, 0x00, 0x01, 0x00, 0x00, 0x10];

describe("UDAS BLE Protocol Info", () => {
  it("decodes the baseline v1 vector and little-endian message limit", () => {
    const result = decodeUdasProtocolInfo(baseline);
    expect(result.ok).toBe(true);
    if (result.ok) {
      expect(result.value.maxLogicalMessage).toBe(4096);
      expect(result.value.protocolMajor).toBe(1);
      expect(result.value.profileMajor).toBe(1);
      expect(result.value.optionalTail).toEqual([]);
      expect(isUdasBleBaseCompatible(result.value)).toBe(true);
    }
  });

  it("preserves and ignores an optional future tail", () => {
    const result = decodeUdasProtocolInfo([0x01, 0x09, 0x01, 0x01, 0x01, 0x00, 0x00, 0x10, 0xaa]);
    expect(result.ok).toBe(true);
    if (result.ok) expect(result.value.optionalTail).toEqual([0xaa]);
  });

  it.each([
    [[0x01, 0x07, 0x01, 0x00, 0x01, 0x00, 0x00], "PROTOCOL_INFO_TRUNCATED"],
    [[0x02, 0x08, 0x01, 0x00, 0x01, 0x00, 0x00, 0x10], "PROTOCOL_INFO_FORMAT"],
    [[0x01, 0x09, 0x01, 0x00, 0x01, 0x00, 0x00, 0x10], "PROTOCOL_INFO_LENGTH"],
    [[0x01, 0x08, 0x00, 0x00, 0x01, 0x00, 0x00, 0x10], "PROTOCOL_INFO_VERSION"],
    [[0x01, 0x08, 0x01, 0x00, 0x00, 0x00, 0x00, 0x10], "PROTOCOL_INFO_VERSION"],
    [[0x01, 0x08, 0x01, 0x00, 0x01, 0x00, 0x00, 0x00], "PROTOCOL_INFO_LIMIT"],

  ])("rejects malformed Protocol Info", (bytes, code) => {
    const result = decodeUdasProtocolInfo(bytes as number[]);
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.code).toBe(code);
  });

  it("parses but marks a sub-4096-byte device incompatible with the baseline profile", () => {
    const bytes = [0x01, 0x08, 0x01, 0x00, 0x01, 0x00, 0xff, 0x0f];
    const result = decodeUdasProtocolInfo(bytes);
    expect(result.ok).toBe(true);
    if (result.ok) expect(isUdasBleBaseCompatible(result.value)).toBe(false);
    expect(acceptProtocolInfo(beginUdasSession(), bytes).state).toBe("INCOMPATIBLE");
  });

  it("keeps protocol/profile minor version differences compatible", () => {
    const result = decodeUdasProtocolInfo([0x01, 0x08, 0x01, 0x09, 0x01, 0x07, 0x00, 0x10]);
    expect(result.ok && isUdasBleBaseCompatible(result.value)).toBe(true);
  });

  it("rejects a different protocol or profile major version", () => {
    const protocol = decodeUdasProtocolInfo([0x01, 0x08, 0x02, 0x00, 0x01, 0x00, 0x00, 0x10]);
    const profile = decodeUdasProtocolInfo([0x01, 0x08, 0x01, 0x00, 0x02, 0x00, 0x00, 0x10]);
    expect(protocol.ok && isUdasBleBaseCompatible(protocol.value)).toBe(false);
    expect(profile.ok && isUdasBleBaseCompatible(profile.value)).toBe(false);
  });
});

describe("UDAS BLE baseline session lifecycle", () => {
  it("enters SESSION_READY only after compatible Protocol Info and Data subscription", () => {
    const connected = beginUdasSession();
    expect(connected.state).toBe("GATT_CONNECTED");
    const profileReady = acceptProtocolInfo(connected, baseline);
    expect(profileReady.state).toBe("PROFILE_READY");
    expect(markUdasDataChannelSubscribed(profileReady).state).toBe("SESSION_READY");
  });

  it("does not enter ready on an incompatible profile", () => {
    const incompatible = acceptProtocolInfo(beginUdasSession(), [0x01, 0x08, 0x01, 0x00, 0x02, 0x00, 0x00, 0x10]);
    expect(incompatible.state).toBe("INCOMPATIBLE");
    expect(markUdasDataChannelSubscribed(incompatible).state).toBe("ERROR");
  });

  it("invalidates session state on disconnect", () => {
    expect(terminateUdasSession()).toEqual({ state: "DISCONNECTED" });
  });
});
