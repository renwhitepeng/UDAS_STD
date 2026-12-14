export type UdasProtocolInfo = {
  formatVersion: number;
  recordLength: number;
  protocolMajor: number;
  protocolMinor: number;
  profileMajor: number;
  profileMinor: number;
  maxLogicalMessage: number;
  optionalTail: number[];
};

export type UdasSessionState =
  | "DISCONNECTED"
  | "GATT_CONNECTED"
  | "PROFILE_READY"
  | "SESSION_READY"
  | "INCOMPATIBLE"
  | "ERROR";

export type UdasSessionSnapshot = {
  state: UdasSessionState;
  protocolInfo?: UdasProtocolInfo;
  error?: string;
};

export type ProtocolInfoResult =
  | { ok: true; value: UdasProtocolInfo }
  | { ok: false; code: string; error: string };

function readU16LE(bytes: number[], offset: number): number {
  return bytes[offset] | (bytes[offset + 1] << 8);
}

/**
 * Parse the BLE Profile Protocol Info characteristic (format v1).
 * The fixed prefix is 8 octets; optional trailing bytes are preserved but
 * intentionally not interpreted by this baseline implementation.
 */
export function decodeUdasProtocolInfo(bytes: number[]): ProtocolInfoResult {
  if (bytes.length < 8) {
    return { ok: false, code: "PROTOCOL_INFO_TRUNCATED", error: "Protocol Info 必须至少包含 8 字节。" };
  }
  const [formatVersion, recordLength, protocolMajor, protocolMinor, profileMajor, profileMinor] = bytes;
  if (formatVersion !== 1) {
    return { ok: false, code: "PROTOCOL_INFO_FORMAT", error: `不支持 Protocol Info 格式版本：${formatVersion}。` };
  }
  if (recordLength !== bytes.length || recordLength < 8) {
    return { ok: false, code: "PROTOCOL_INFO_LENGTH", error: `Protocol Info 声明长度 ${recordLength}，实际读取 ${bytes.length} 字节。` };
  }
  if (protocolMajor === 0 || profileMajor === 0) {
    return { ok: false, code: "PROTOCOL_INFO_VERSION", error: "Protocol Major 和 Profile Major 不得为 0。" };
  }
  const maxLogicalMessage = readU16LE(bytes, 6);
  if (maxLogicalMessage < 4096) {
    return { ok: false, code: "PROTOCOL_INFO_LIMIT", error: "基础 BLE Profile 的最大逻辑消息能力不得低于 4096 字节。" };
  }
  return {
    ok: true,
    value: {
      formatVersion,
      recordLength,
      protocolMajor,
      protocolMinor,
      profileMajor,
      profileMinor,
      maxLogicalMessage,
      optionalTail: bytes.slice(8)
    }
  };
}

/** Validate baseline UDAS BLE compatibility; minor versions remain additive. */
export function isUdasBleBaseCompatible(info: UdasProtocolInfo): boolean {
  return info.protocolMajor === 1 && info.profileMajor === 1 && info.maxLogicalMessage >= 4096;
}

export function beginUdasSession(): UdasSessionSnapshot {
  return { state: "GATT_CONNECTED" };
}

export function acceptProtocolInfo(snapshot: UdasSessionSnapshot, bytes: number[]): UdasSessionSnapshot {
  if (snapshot.state !== "GATT_CONNECTED") {
    return { ...snapshot, state: "ERROR", error: "Protocol Info 只能在 GATT_CONNECTED 状态读取。" };
  }
  const decoded = decodeUdasProtocolInfo(bytes);
  if (!decoded.ok) return { state: "ERROR", error: decoded.error };
  if (!isUdasBleBaseCompatible(decoded.value)) {
    return {
      state: "INCOMPATIBLE",
      protocolInfo: decoded.value,
      error: `基础兼容性不满足：需要 Protocol 1.x / BLE Profile 1.x，设备为 Protocol ${decoded.value.protocolMajor}.${decoded.value.protocolMinor} / Profile ${decoded.value.profileMajor}.${decoded.value.profileMinor}。`
    };
  }
  return { state: "PROFILE_READY", protocolInfo: decoded.value };
}

export function markUdasDataChannelSubscribed(snapshot: UdasSessionSnapshot): UdasSessionSnapshot {
  if (snapshot.state !== "PROFILE_READY") {
    return { ...snapshot, state: "ERROR", error: "只有 Protocol Info 兼容且 Profile Ready 后才能确认 Data 通道订阅。" };
  }
  return { ...snapshot, state: "SESSION_READY", error: undefined };
}

export function terminateUdasSession(): UdasSessionSnapshot {
  return { state: "DISCONNECTED" };
}
