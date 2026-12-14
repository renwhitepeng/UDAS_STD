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

const messageTypes = ["REQUEST", "RESPONSE", "EVENT", "CONTROL"];
const outcomes = ["REQUEST_PENDING", "RESPONSE_MATCHED", "RESPONSE_UNMATCHED", "EVENT_OBSERVED", "CONTROL_OBSERVED"];
const levels = ["INFO", "WARN", "ERROR"];
const categories = ["SYSTEM", "PROTOCOL", "INTERACTION", "SECURITY", "TRANSPORT"];

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function validInteraction(value: unknown): boolean {
  if (!isRecord(value)) return false;
  return typeof value.id === "number" && Number.isSafeInteger(value.id) && typeof value.time === "string" && messageTypes.includes(String(value.messageType)) && typeof value.transactionId === "number" && Number.isSafeInteger(value.transactionId) && typeof value.fieldCount === "number" && Number.isSafeInteger(value.fieldCount) && value.fieldCount >= 0 && outcomes.includes(String(value.outcome)) && (value.matchedRequestId === undefined || (typeof value.matchedRequestId === "number" && Number.isSafeInteger(value.matchedRequestId)));
}

function validEvent(value: unknown): boolean {
  if (!isRecord(value)) return false;
  return typeof value.id === "number" && Number.isSafeInteger(value.id) && typeof value.time === "string" && levels.includes(String(value.level)) && categories.includes(String(value.category)) && typeof value.message === "string" && (value.transactionId === undefined || (typeof value.transactionId === "number" && Number.isSafeInteger(value.transactionId))) && (value.code === undefined || typeof value.code === "string");
}

const messageTypes = ["REQUEST", "RESPONSE", "EVENT", "CONTROL"];
const outcomes = ["REQUEST_PENDING", "RESPONSE_MATCHED", "RESPONSE_UNMATCHED", "EVENT_OBSERVED", "CONTROL_OBSERVED"];
const levels = ["INFO", "WARN", "ERROR"];
const categories = ["SYSTEM", "PROTOCOL", "INTERACTION", "SECURITY", "TRANSPORT"];

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function validInteraction(value: unknown): boolean {
  if (!isRecord(value)) return false;
  return typeof value.id === "number" && Number.isSafeInteger(value.id) && typeof value.time === "string" && messageTypes.includes(String(value.messageType)) && typeof value.transactionId === "number" && Number.isSafeInteger(value.transactionId) && typeof value.fieldCount === "number" && Number.isSafeInteger(value.fieldCount) && value.fieldCount >= 0 && outcomes.includes(String(value.outcome)) && (value.matchedRequestId === undefined || (typeof value.matchedRequestId === "number" && Number.isSafeInteger(value.matchedRequestId)));
}

function validEvent(value: unknown): boolean {
  if (!isRecord(value)) return false;
  return typeof value.id === "number" && Number.isSafeInteger(value.id) && typeof value.time === "string" && levels.includes(String(value.level)) && categories.includes(String(value.category)) && typeof value.message === "string" && (value.transactionId === undefined || (typeof value.transactionId === "number" && Number.isSafeInteger(value.transactionId))) && (value.code === undefined || typeof value.code === "string");
}

export function parseStudioSession(raw: string): StudioSession | null {
  try {
    const value: unknown = JSON.parse(raw);
    if (!isRecord(value)) return null;
    const item = value as Partial<StudioSession>;
    if (item.schemaVersion !== 1 || typeof item.savedAt !== "string" || !Number.isFinite(Date.parse(item.savedAt)) || typeof item.hexInput !== "string" || item.hexInput.length > 1_000_000 || !Array.isArray(item.interactions) || !Array.isArray(item.events)) return null;
    if (item.interactions.length > 200 || item.events.length > 500 || !item.interactions.every(validInteraction) || !item.events.every(validEvent)) return null;
    return item as StudioSession;
  } catch {
    return null;
  }
}

export function loadStudioSession(storage: SessionStorageLike): StudioSession | null {
  const raw = storage.getItem(STUDIO_SESSION_STORAGE_KEY);
  return raw ? parseStudioSession(raw) : null;
}

export function serializeStudioSession(session: StudioSession): string {
  return JSON.stringify(session, null, 2);
}
