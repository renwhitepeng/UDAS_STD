export type InteractionOutcome = "REQUEST_PENDING" | "RESPONSE_MATCHED" | "RESPONSE_UNMATCHED" | "EVENT_OBSERVED" | "CONTROL_OBSERVED";
export type InteractionLike = { id: number; messageType: string; transactionId: number; outcome: InteractionOutcome };
export type CorrelationResult = { outcome: InteractionOutcome; matchedRequestId?: number };

/** Correlates a decoded observation against pending requests in the current workspace. */
export function correlateObservation(history: InteractionLike[], messageType: string, transactionId: number): CorrelationResult {
  if (messageType === "REQUEST") return { outcome: "REQUEST_PENDING" };
  if (messageType === "RESPONSE") {
    const request = [...history].reverse().find((item) => item.messageType === "REQUEST" && item.transactionId === transactionId && item.outcome === "REQUEST_PENDING");
    return request ? { outcome: "RESPONSE_MATCHED", matchedRequestId: request.id } : { outcome: "RESPONSE_UNMATCHED" };
  }
  if (messageType === "EVENT") return { outcome: "EVENT_OBSERVED" };
  return { outcome: "CONTROL_OBSERVED" };
}
