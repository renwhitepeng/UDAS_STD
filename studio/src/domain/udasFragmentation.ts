export const UDAS_FRAGMENT_HEADER_SIZE = 7;
export const UDAS_FRAGMENT_TIMEOUT_MS = 5000;
export const UDAS_FRAGMENT_START = 0x01;
export const UDAS_FRAGMENT_END = 0x02;

export type UdasFragmentResult =
  | { ok: true; complete: false }
  | { ok: true; complete: true; message: number[] }
  | { ok: false; code: "FRAGMENT_INVALID" | "FRAGMENT_STALE_TRANSFER"; error: string };

export function fragmentUdasMessage(message: number[], attMtu: number, transferId: number): number[][] {
  if (!Number.isInteger(attMtu) || attMtu < 11) throw new Error("ATT MTU 必须至少为 11，才能容纳 7 字节分片头和 1 字节数据。");
  if (!Number.isInteger(transferId) || transferId < 1 || transferId > 0xffff) throw new Error("Transfer ID 必须为 1..65535；禁止回绕或复用 0。");
  if (message.length < 1 || message.length > 0xffff) throw new Error("逻辑消息长度必须为 1..65535 字节。");
  if (!message.every((value) => Number.isInteger(value) && value >= 0 && value <= 0xff)) throw new Error("逻辑消息只能包含 0..255 的整数 Byte。");
  const valueLimit = attMtu - 3;
  const dataLimit = valueLimit - UDAS_FRAGMENT_HEADER_SIZE;
  if (dataLimit <= 0) throw new Error("当前 ATT MTU 无法承载 UDAS 分片数据。");
  const fragments: number[][] = [];
  for (let offset = 0; offset < message.length; offset += dataLimit) {
    const data = message.slice(offset, Math.min(offset + dataLimit, message.length));
    const end = offset + data.length;
    const flags = (offset === 0 ? UDAS_FRAGMENT_START : 0) |
      (end === message.length ? UDAS_FRAGMENT_END : 0);
    fragments.push([
      flags,
      transferId & 0xff, (transferId >>> 8) & 0xff,
      message.length & 0xff, (message.length >>> 8) & 0xff,
      offset & 0xff, (offset >>> 8) & 0xff,
      ...data
    ]);
  }
  return fragments;
}

/** Single-active-transfer reassembler matching the C reference codec rules. */
export class UdasBleReassembler {
  private buffer: number[] = [];
  private coverage: boolean[] = [];
  private activeTransferId = 0;
  private totalLength = 0;
  private receivedCount = 0;
  private lastActivityMs = 0;
  private sawStart = false;
  private sawEnd = false;
  private expectedTransferId = 0;
  private sequenceInitialized = false;

  constructor(private readonly capacity: number, private readonly timeoutMs = UDAS_FRAGMENT_TIMEOUT_MS) {
    if (!Number.isInteger(capacity) || capacity < 1 || capacity > 0xffff) throw new Error("Reassembly capacity 必须为 1..65535。");
  }

  reset(): void {
    this.clearActive();
    this.expectedTransferId = 0;
    this.sequenceInitialized = false;
  }

  expire(nowMs: number): boolean {
    if (!this.activeTransferId || this.timeoutMs <= 0 || nowMs - this.lastActivityMs < this.timeoutMs) return false;
    this.clearActive();
    return true;
  }

  feed(fragment: number[], nowMs: number): UdasFragmentResult {
    if (!fragment.every((value) => Number.isInteger(value) && value >= 0 && value <= 0xff)) return this.invalid("分片必须只包含 0..255 的整数 Byte。");
    if (fragment.length < UDAS_FRAGMENT_HEADER_SIZE + 1) return this.invalid("分片长度不足，必须包含 7 字节头和至少 1 字节数据。");
    const flags = fragment[0];
    const transferId = fragment[1] | (fragment[2] << 8);
    const totalLength = fragment[3] | (fragment[4] << 8);
    const offset = fragment[5] | (fragment[6] << 8);
    const data = fragment.slice(7);
    const end = offset + data.length;
    const hasStart = (flags & UDAS_FRAGMENT_START) !== 0;
    const hasEnd = (flags & UDAS_FRAGMENT_END) !== 0;
    if ((flags & 0xfc) !== 0 || transferId === 0 || totalLength === 0 ||
        totalLength > this.capacity || data.length === 0 || end > totalLength ||
        hasStart !== (offset === 0) || hasEnd !== (end === totalLength)) {
      if (this.activeTransferId === transferId) this.clearActive();
      return this.invalid("分片 Flags、Transfer ID、Total Length 或 Offset 不合法。");
    }

    if (this.activeTransferId === 0) {
      if (this.sequenceInitialized && (this.expectedTransferId === 0 || transferId < this.expectedTransferId)) {
        return { ok: false, code: "FRAGMENT_STALE_TRANSFER", error: "收到旧 Transfer ID 或序列回退。" };
      }
      this.startTransfer(transferId, totalLength);
    } else if (transferId !== this.activeTransferId) {
      if (!this.sequenceInitialized || this.expectedTransferId === 0 || transferId < this.expectedTransferId) {
        return { ok: false, code: "FRAGMENT_STALE_TRANSFER", error: "收到旧 Transfer ID 或序列回退。" };
      }
      this.clearActive();
      this.startTransfer(transferId, totalLength);
    } else if (totalLength !== this.totalLength) {
      this.clearActive();
      return this.invalid("同一 Transfer ID 的 Total Length 不一致。");
    }

    for (let i = 0; i < data.length; i += 1) {
      const position = offset + i;
      if (this.coverage[position]) {
        if (this.buffer[position] !== data[i]) {
          this.clearActive();
          return this.invalid("检测到内容冲突的重叠分片，已丢弃当前传输。");
        }
      } else {
        this.buffer[position] = data[i];
        this.coverage[position] = true;
        this.receivedCount += 1;
      }
    }
    this.sawStart ||= hasStart;
    this.sawEnd ||= hasEnd;
    this.lastActivityMs = nowMs;
    if (this.receivedCount === this.totalLength && this.sawStart && this.sawEnd) {
      const message = this.buffer.slice(0, this.totalLength);
      this.clearActive();
      return { ok: true, complete: true, message };
    }
    return { ok: true, complete: false };
  }

  private startTransfer(transferId: number, totalLength: number): void {
    this.activeTransferId = transferId;
    this.totalLength = totalLength;
    this.buffer = new Array(totalLength).fill(0);
    this.coverage = new Array(totalLength).fill(false);
    this.receivedCount = 0;
    this.sawStart = false;
    this.sawEnd = false;
    this.lastActivityMs = 0;
    this.sequenceInitialized = true;
    this.expectedTransferId = transferId === 0xffff ? 0 : transferId + 1;
  }

  private clearActive(): void {
    this.buffer = [];
    this.coverage = [];
    this.activeTransferId = 0;
    this.totalLength = 0;
    this.receivedCount = 0;
    this.lastActivityMs = 0;
    this.sawStart = false;
    this.sawEnd = false;
  }

  private invalid(error: string): UdasFragmentResult {
    return { ok: false, code: "FRAGMENT_INVALID", error };
  }
}
