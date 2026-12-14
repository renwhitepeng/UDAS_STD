import { describe, expect, it } from "vitest";
import { decodeMessage } from "./protocol";
import { buildResourceRequest, type ResourceDefinition } from "./resourceCodec";

const property: ResourceDefinition = {
  resource_id: "org.example.property.temperature",
  kind: "property",
  readable: true,
  writable: true,
  state_versioned: true,
  value_schema: {
    type: "number",
    minimum: -40,
    maximum: 125,
    multipleOf: 0.1,
    "x-udas-wire-type": "I16",
    "x-udas-scale": 1
  }
};

describe("schema-driven resource request encoder", () => {
  it("builds Property Read without ARGUMENTS and validates the logical frame", () => {
    const result = buildResourceRequest({ transactionId: 1, resource: property, action: "READ" });
    expect(result.ok).toBe(true);
    if (!result.ok) return;
    const decoded = decodeMessage(result.bytes);
    expect(decoded.ok).toBe(true);
    if (decoded.ok) {
      expect(decoded.message.messageType).toBe("REQUEST");
      expect(decoded.message.transactionId).toBe(1);
      expect(decoded.message.fields.map((field) => field.fieldId)).toEqual([2, 3]);
    }
  });

  it("encodes a scaled Property Write using the declared I16 wire type", () => {
    const result = buildResourceRequest({
      transactionId: 7,
      resource: property,
      action: "WRITE",
      value: 25.3,
      expectedStateVersion: 9
    });
    expect(result.ok).toBe(true);
    if (!result.ok) return;
    const decoded = decodeMessage(result.bytes);
    expect(decoded.ok).toBe(true);
    if (decoded.ok) {
      expect(decoded.message.fields.map((field) => field.fieldId)).toEqual([2, 3, 4, 15]);
      const args = decoded.message.fields.find((field) => field.fieldId === 4);
      expect(args?.valueHex).toBe("01 80 02 00 FD 00");
    }
  });

  it("encodes boolean values as canonical U8 0/1", () => {
    const booleanProperty: ResourceDefinition = {
      ...property,
      value_schema: { type: "boolean", "x-udas-wire-type": "U8" }
    };
    const result = buildResourceRequest({
      transactionId: 8,
      resource: booleanProperty,
      action: "WRITE",
      value: true
    });
    expect(result.ok).toBe(true);
    if (result.ok) {
      const decoded = decodeMessage(result.bytes);
      expect(decoded.ok).toBe(true);
      if (decoded.ok) expect(decoded.message.fields.find((field) => field.fieldId === 4)?.valueHex).toBe("01 80 01 00 01");
    }
  });

  it("encodes an object-valued UTF8_JSON root using the Field ID 1 wrapper", () => {
    const modelProperty: ResourceDefinition = {
      ...property,
      value_schema: {
        type: "object",
        properties: { model_version: { type: "string" } },
        required: ["model_version"],
        "x-udas-wire-type": "UTF8_JSON"
      }
    };
    const result = buildResourceRequest({
      transactionId: 11,
      resource: modelProperty,
      action: "WRITE",
      value: { model_version: "1.0" }
    });
    expect(result.ok).toBe(true);
    if (result.ok) {
      const decoded = decodeMessage(result.bytes);
      expect(decoded.ok).toBe(true);
      if (decoded.ok) {
        const args = decoded.message.fields.find((field) => field.fieldId === 4);
        expect(args?.valueHex.startsWith("01 80")).toBe(true);
      }
    }
    expect(buildResourceRequest({
      transactionId: 12,
      resource: modelProperty,
      action: "WRITE",
      value: {}
    })).toMatchObject({ ok: false, code: "REQUIRED_FIELD" });
  });

  it("rejects schema range and step violations instead of rounding", () => {
    const outOfRange = buildResourceRequest({ transactionId: 1, resource: property, action: "WRITE", value: 130 });
    const wrongStep = buildResourceRequest({ transactionId: 1, resource: property, action: "WRITE", value: 25.35 });
    expect(outOfRange).toMatchObject({ ok: false, code: "VALUE_RANGE" });
    expect(wrongStep).toMatchObject({ ok: false, code: "VALUE_STEP" });
  });

  it("requires a declared 16-byte Request Token", () => {
    const operation: ResourceDefinition = {
      resource_id: "org.example.operation.calibrate",
      kind: "operation",
      idempotency: "non_idempotent",
      request_token_required: true,
      execution: "synchronous",
      timeout_ms: 30000,
      input_schema: { type: "object", properties: {}, required: [], "x-udas-wire-type": "NESTED_TLV" }
    };
    expect(buildResourceRequest({ transactionId: 2, resource: operation, action: "INVOKE", value: {} }))
      .toMatchObject({ ok: false, code: "REQUEST_TOKEN_REQUIRED" });
    const valid = buildResourceRequest({
      transactionId: 2,
      resource: operation,
      action: "INVOKE",
      value: {},
      requestToken: Array(16).fill(0xA5)
    });
    expect(valid.ok).toBe(true);
    if (valid.ok) {
      const decoded = decodeMessage(valid.bytes);
      expect(decoded.ok).toBe(true);
      if (decoded.ok) expect(decoded.message.fields.map((field) => field.fieldId)).toEqual([2, 3, 4, 9]);
    }
  });

  it("rejects write access to read-only properties and invalid Transaction IDs", () => {
    expect(buildResourceRequest({
      transactionId: 1,
      resource: { ...property, writable: false },
      action: "WRITE",
      value: 20
    })).toMatchObject({ ok: false, code: "RESOURCE_ACCESS" });
    expect(buildResourceRequest({ transactionId: 0, resource: property, action: "READ" }))
      .toMatchObject({ ok: false, code: "TRANSACTION_ID" });
  });
});
