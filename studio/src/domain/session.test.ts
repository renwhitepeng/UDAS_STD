import { describe, expect, it } from "vitest";
import { loadStudioSession, parseStudioSession, saveStudioSession, serializeStudioSession, STUDIO_SESSION_STORAGE_KEY, type StudioSession, type SessionStorageLike } from "./session";

class MemoryStorage implements SessionStorageLike {
  private values = new Map<string, string>();
  getItem(key: string) { return this.values.get(key) ?? null; }
  setItem(key: string, value: string) { this.values.set(key, value); }
}

const sample: StudioSession = {
  schemaVersion: 1,
  savedAt: "2026-12-14T10:00:00.000Z",
  hexInput: "01 02 03 04",
  interactions: [{ id: 3, time: "10:00:00", messageType: "REQUEST", transactionId: 9, fieldCount: 1, outcome: "REQUEST_PENDING" }],
  events: [{ id: 2, time: "10:00:00", level: "INFO", category: "PROTOCOL", message: "decoded", transactionId: 9 }]
};

describe("Studio session persistence", () => {
  it("saves and restores a versioned workspace snapshot", () => {
    const storage = new MemoryStorage();
    saveStudioSession(storage, sample);
    expect(storage.getItem(STUDIO_SESSION_STORAGE_KEY)).toContain('"schemaVersion":1');
    expect(loadStudioSession(storage)).toEqual(sample);
  });
  it("round-trips exported JSON through the import validator", () => {
    const json = serializeStudioSession(sample);
    expect(parseStudioSession(json)).toEqual(sample);
  });
  it("rejects an oversized HEX payload and invalid timestamp", () => {
    expect(parseStudioSession(JSON.stringify({ ...sample, hexInput: "x".repeat(1_000_001) }))).toBeNull();
    expect(parseStudioSession(JSON.stringify({ ...sample, savedAt: "not-a-date" }))).toBeNull();
  });
  it("returns null for absent or malformed session data", () => {
    const storage = new MemoryStorage();
    expect(loadStudioSession(storage)).toBeNull();
    storage.setItem(STUDIO_SESSION_STORAGE_KEY, "{broken");
    expect(loadStudioSession(storage)).toBeNull();
  });
  it("rejects unknown message types and malformed interaction and log records before restoring", () => {
    const storage = new MemoryStorage();
    storage.setItem(STUDIO_SESSION_STORAGE_KEY, JSON.stringify({ ...sample, interactions: [{ id: "bad", messageType: "REQUEST" }] }));
    expect(loadStudioSession(storage)).toBeNull();
    storage.setItem(STUDIO_SESSION_STORAGE_KEY, JSON.stringify({ ...sample, interactions: [{ ...sample.interactions[0], messageType: "UNKNOWN" }] }));
    expect(loadStudioSession(storage)).toBeNull();
    storage.setItem(STUDIO_SESSION_STORAGE_KEY, JSON.stringify({ ...sample, events: [{ id: 1, level: "TRACE", message: "invalid" }] }));
    expect(loadStudioSession(storage)).toBeNull();
  });
  it("rejects unsupported schema versions and oversized snapshots", () => {
    const storage = new MemoryStorage();
    storage.setItem(STUDIO_SESSION_STORAGE_KEY, JSON.stringify({ ...sample, schemaVersion: 2 }));
    expect(loadStudioSession(storage)).toBeNull();
    storage.setItem(STUDIO_SESSION_STORAGE_KEY, JSON.stringify({ ...sample, events: Array.from({ length: 501 }, (_, id) => ({ id })) }));
    expect(loadStudioSession(storage)).toBeNull();
  });
});
