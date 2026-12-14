export const STUDIO_SESSION_STORAGE_KEY = "udas-studio.session.v1";
export type SessionStorageLike = Pick<Storage, "getItem" | "setItem">;
export type StudioSession = {
  schemaVersion: 1;
  savedAt: string;
  hexInput: string;
  interactions: Array<{ id: number; time: string; messageType: string; transactionId: number; fieldCount: number; outcome: "REQUEST_PENDING" | "RESPONSE_MATCHED" | "RESPONSE_UNMATCHED" | "EVENT_OBSERVED" | "CONTROL_OBSERVED"; matchedRequestId?: number }>;
  events: Array<{ id: number; time: string; level: "INFO" | "WARN" | "ERROR"; category: "SYSTEM" | "PROTOCOL" | "INTERACTION" | "SECURITY" | "TRANSPORT"; message: string; transactionId?: number; code?: string }>;
};

export function saveStudioSession(storage: SessionStorageLike, session: StudioSession): void {
  storage.setItem(STUDIO_SESSION_STORAGE_KEY, JSON.stringify(session));
}

export function loadStudioSession(storage: SessionStorageLike): StudioSession | null {
  const raw = storage.getItem(STUDIO_SESSION_STORAGE_KEY);
  if (!raw) return null;
  try {
    const value: unknown = JSON.parse(raw);
    if (!value || typeof value !== "object") return null;
    const item = value as Partial<StudioSession>;
    if (item.schemaVersion !== 1 || typeof item.savedAt !== "string" || typeof item.hexInput !== "string" || !Array.isArray(item.interactions) || !Array.isArray(item.events)) return null;
    if (item.interactions.length > 200 || item.events.length > 500) return null;
    return item as StudioSession;
  } catch {
    return null;
  }
}
