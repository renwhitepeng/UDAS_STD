import { describe, expect, it } from "vitest";
import { loadStudioSession, saveStudioSession, STUDIO_SESSION_STORAGE_KEY, type StudioSession, type SessionStorageLike } from "./session";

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
  it("returns null for absent or malformed session data", () => {
    const storage = new MemoryStorage();
    expect(loadStudioSession(storage)).toBeNull();
    storage.setItem(STUDIO_SESSION_STORAGE_KEY, "{broken");
    expect(loadStudioSession(storage)).toBeNull();
  });
  it("rejects malformed interaction and log records before restoring", () => {\n    const storage = new MemoryStorage();\n    storage.setItem(STUDIO_SESSION_STORAGE_KEY, JSON.stringify({ ...sample, interactions: [{ id: "bad", messageType: "REQUEST" }] }));\n    expect(loadStudioSession(storage)).toBeNull();\n    storage.setItem(STUDIO_SESSION_STORAGE_KEY, JSON.stringify({ ...sample, events: [{ id: 1, level: "TRACE", message: "invalid" }] }));\n    expect(loadStudioSession(storage)).toBeNull();\n  });\n  it("rejects unsupported schema versions and oversized snapshots", () => {
    const storage = new MemoryStorage();
    storage.setItem(STUDIO_SESSION_STORAGE_KEY, JSON.stringify({ ...sample, schemaVersion: 2 }));
    expect(loadStudioSession(storage)).toBeNull();
    storage.setItem(STUDIO_SESSION_STORAGE_KEY, JSON.stringify({ ...sample, events: Array.from({ length: 501 }, (_, id) => ({ id })) }));
    expect(loadStudioSession(storage)).toBeNull();
  });
});
