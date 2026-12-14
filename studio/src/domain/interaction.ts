export type InteractionOutcome =
  | "REQUEST_PENDING"
  | "RESPONSE_RECEIVED"
  | "RESULT_UNKNOWN"
  | "RESPONSE_MATCHED"
  | "RESPONSE_LATE"
  | "RESPONSE_UNMATCHED"
  | "EVENT_OBSERVED"
  | "CONTROL_OBSERVED";

export type InteractionLike = {
  id: number;
  messageType: string;
  transactionId: number;
  outcome: InteractionOutcome;
  sessionGeneration?: number;
  responseStatus?: string;
  operationInstanceId?: string;
};

export type CorrelationResult = {
  outcome: InteractionOutcome;
  matchedRequestId?: number;
  late?: boolean;
};

/** Correlates a decoded observation against pending or timed-out requests in the current workspace. */
export function correlateObservation(history: InteractionLike[], messageType: string, transactionId: number, sessionGeneration?: number, responseStatus?: string): CorrelationResult {
  const scopedHistory = sessionGeneration === undefined ? history : history.filter((item) => item.sessionGeneration === sessionGeneration);
  if (messageType === "REQUEST") return { outcome: "REQUEST_PENDING" };
  if (messageType === "RESPONSE") {
    const request = [...scopedHistory].reverse().find((item) =>
      item.messageType === "REQUEST" &&
      item.transactionId === transactionId &&
      (item.outcome === "REQUEST_PENDING" || item.outcome === "RESPONSE_RECEIVED" || item.outcome === "RESULT_UNKNOWN")
    );
    if (!request) return { outcome: "RESPONSE_UNMATCHED" };
    return {
      outcome: responseStatus === "RECEIVED" ? "RESPONSE_RECEIVED" : "RESPONSE_MATCHED",
      matchedRequestId: request.id,
      late: request.outcome === "RESULT_UNKNOWN"
    };
  }
  if (messageType === "EVENT") return { outcome: "EVENT_OBSERVED" };
  return { outcome: "CONTROL_OBSERVED" };
}


/** Links a Device-originated Event to the accepted asynchronous Invoke that owns its Instance ID. */
export function correlateOperationEvent(history: InteractionLike[], operationInstanceId: string, sessionGeneration: number): number | undefined {
  return [...history].reverse().find((item) =>
    item.sessionGeneration === sessionGeneration &&
    item.messageType === "REQUEST" &&
    item.responseStatus === "ACCEPTED" &&
    item.operationInstanceId === operationInstanceId
  )?.id;
}
