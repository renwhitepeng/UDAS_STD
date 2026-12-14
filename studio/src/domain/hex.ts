export type HexParseResult =
  | { ok: true; bytes: number[]; normalized: string }
  | { ok: false; error: string };

export function parseHex(input: string): HexParseResult {
  const compact = input.replace(/[\\s,:-]/g, "");
  if (!compact) return { ok: false, error: "请输入十六进制字节。" };
  if (!/^[0-9a-fA-F]+$/.test(compact)) {
    return { ok: false, error: "包含非法字符；仅允许 0-9、A-F 和空格、逗号、冒号、连字符。" };
  }
  if (compact.length % 2 !== 0) {
    return { ok: false, error: "十六进制字符数量必须为偶数，每两个字符表示一个字节。" };
  }
  const bytes = compact.match(/.{2}/g)!.map((pair) => Number.parseInt(pair, 16));
  if (bytes.length > 65535) return { ok: false, error: "输入超过本地分析器 65535 字节上限。" };
  return { ok: true, bytes, normalized: bytes.map((b) => b.toString(16).padStart(2, "0").toUpperCase()).join(" ") };
}

export function toHexByte(value: number): string {
  return value.toString(16).padStart(2, "0").toUpperCase();
}
