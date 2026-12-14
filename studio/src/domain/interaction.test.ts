import { describe, expect, it } from "vitest";
import { correlateObservation, correlateOperationEvent, type InteractionLike } from "./interaction";

describe("UDAS interaction correlation", () => {
  const pending: InteractionLike = {
    id: 1, messageType: "REQUEST", transactionId: 42, outcome: "REQUEST_PENDING"
  };

  it("matches a response to the latest pending request with the same Transaction ID", () => {
    expect(correlateObservation([pending], "RESPONSE", 42))
      .toEqual({ outcome: "RESPONSE_MATCHED", matchedRequestId: 1, late: false });
  });

  it("keeps RECEIVED as an interim state so a later terminal RESPONSE can still match", () => {
    const received = correlateObservation([pending], "RESPONSE", 42, undefined, "RECEIVED");
    expect(received).toEqual({ outcome: "RESPONSE_RECEIVED", matchedRequestId: 1, late: false });
    const afterReceived = { ...pending, outcome: "RESPONSE_RECEIVED" as const };
    expect(correlateObservation([afterReceived], "RESPONSE", 42))
      .toEqual({ outcome: "RESPONSE_MATCHED", matchedRequestId: 1, late: false });
  });

  it("marks a response after timeout as late instead of unmatched", () => {
    const unknown = { ...pending, outcome: "RESULT_UNKNOWN" as const };
    expect(correlateObservation([unknown], "RESPONSE", 42))
      .toEqual({ outcome: "RESPONSE_MATCHED", matchedRequestId: 1, late: true });
  });

  it("does not correlate a response with a different Transaction ID", () => {
    expect(correlateObservation([pending], "RESPONSE", 43))
      .toEqual({ outcome: "RESPONSE_UNMATCHED" });
  });

  it("never correlates a response across BLE session generations", () => {
    const oldSession = { ...pending, sessionGeneration: 1 };
    expect(correlateObservation([oldSession], "RESPONSE", 42, 2))
      .toEqual({ outcome: "RESPONSE_UNMATCHED" });
  });

  it("correlates an Operation Event to the accepted Invoke instance in the same session", () => {
    const accepted: InteractionLike = {
      id: 7,
      messageType: "REQUEST",
      transactionId: 88,
      outcome: "RESPONSE_MATCHED",
      sessionGeneration: 3,
      responseStatus: "ACCEPTED",
      operationInstanceId: "AABBCCDDEEFF00112233445566778899"
    };
    expect(correlateOperationEvent([accepted], "AABBCCDDEEFF00112233445566778899", 3)).toBe(7);
    expect(correlateOperationEvent([accepted], "AABBCCDDEEFF00112233445566778899", 4)).toBeUndefined();
    expect(correlateOperationEvent([accepted], "00000000000000000000000000000000", 3)).toBeUndefined();
  });

  it("does not match an already completed request twice", () => {
    const completed = { ...pending, outcome: "RESPONSE_MATCHED" as const };
    expect(correlateObservation([completed], "RESPONSE", 42))
      .toEqual({ outcome: "RESPONSE_UNMATCHED" });
  });
});
