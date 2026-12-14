import { describe, expect, it } from "vitest";
import sensorModel from "../../../examples/device-model-sensor.json";
import { parseDeviceModel } from "./deviceModel";
import { decodeMessage } from "./protocol";
import { decodeDeviceEvent, decodeResourceResult } from "./resourceValueDecoder";

function u16(value: number): number[] { return [value & 255, (value >>> 8) & 255]; }
function u32(value: number): number[] { return [value & 255, (value >>> 8) & 255, (value >>> 16) & 255, (value >>> 24) & 255]; }
function tlv(id: number, value: number[], critical = true): number[] {
  return [...u16(id | (critical ? 0x8000 : 0)), ...u16(value.length), ...value];
}
function eventFrame(fields: number[]): number[] {
  return [1, 3, 0, 12, ...u16(fields.length), 0, 0, 0, 0, 0, 0, ...fields];
}
function eventResource() {
  const model = parseDeviceModel(sensorModel);
  if (!model.ok) throw new Error(model.error);
  const resource = model.model.resources.find((item) => item.kind === "event");
  if (!resource || resource.kind !== "event") throw new Error("event fixture missing");
  return resource;
}
function payload(extra: number[] = []): number[] {
  return [
    ...tlv(1, [...new TextEncoder().encode("sensor-1")]),
    ...tlv(2, [0xfd, 0x00]),
    ...tlv(3, [0x2c, 0x01]),
    ...extra
  ];
}
function message(payloadBytes: number[], includeSequence = true) {
  const fields = [
    ...tlv(3, [...new TextEncoder().encode("org.udas.event.threshold_alarm")]),
    ...tlv(11, [...new TextEncoder().encode("threshold_alarm")]),
    ...(includeSequence ? [...tlv(12, u32(4)), ...tlv(13, u32(10))] : []),
    ...tlv(25, payloadBytes)
  ];
  return decodeMessage(eventFrame(fields));
}

describe("Device Model driven Event decoder", () => {
  it("decodes Property RESPONSE RESULT with its value_schema", () => {
    const model = parseDeviceModel(sensorModel);
    if (!model.ok) throw new Error(model.error);
    const property = model.model.resources.find((item) => item.resource_id === "org.udas.property.temperature");
    if (!property || property.kind !== "property") throw new Error("temperature property missing");
    const result = decodeResourceResult({
      transactionId: 12,
      resourceId: property.resource_id,
      status: "COMPLETED",
      resultHex: "01 80 02 00 FD 00",
      semantics: "completed"
    }, property);
    expect(result).toEqual({ ok: true, hasResult: true, value: 25.3 });
  });

  it("preserves an explicitly present empty-object Operation RESULT", () => {
    const model = parseDeviceModel(sensorModel);
    if (!model.ok) throw new Error(model.error);
    const operation = model.model.resources.find((item) => item.kind === "operation");
    if (!operation || operation.kind !== "operation") throw new Error("operation fixture missing");
    const result = decodeResourceResult({
      transactionId: 13,
      resourceId: operation.resource_id,
      status: "COMPLETED",
      resultHex: "",
      semantics: "completed"
    }, operation);
    expect(result).toEqual({ ok: true, hasResult: true, value: {} });
  });

  it("decodes Event payload members by Schema-local Field ID", () => {
    const result = decodeDeviceEvent(message(payload()), eventResource());
    expect(result.ok).toBe(true);
    if (result.ok) {
      expect(result.event.resourceId).toBe("org.udas.event.threshold_alarm");
      expect(result.event.eventId).toBe("threshold_alarm");
      expect(result.event.eventEpoch).toBe(4);
      expect(result.event.eventSequence).toBe(10);
      expect(result.event.payload).toEqual({ sensor: "sensor-1", value: 25.3, threshold: 30 });
    }
  });

  it("skips unknown non-critical members and rejects unknown critical members", () => {
    const skipped = decodeDeviceEvent(message(payload(tlv(99, [1, 2], false))), eventResource());
    const rejected = decodeDeviceEvent(message(payload(tlv(99, [1, 2], true))), eventResource());
    expect(skipped.ok).toBe(true);
    expect(rejected).toMatchObject({ ok: false, code: "UNKNOWN_CRITICAL_MEMBER" });
  });

  it("decodes a UTF8_JSON object root using the Field ID 1 wrapper", () => {
    const resource = eventResource();
    resource.payload_schema = {
      type: "object",
      properties: { alarm: { type: "string" } },
      required: ["alarm"],
      additionalProperties: false,
      "x-udas-wire-type": "UTF8_JSON"
    };
    const json = [...new TextEncoder().encode(JSON.stringify({ alarm: "threshold" }))];
    const result = decodeDeviceEvent(message(tlv(1, json)), resource);
    expect(result).toMatchObject({ ok: true, event: { payload: { alarm: "threshold" } } });
    const missing = decodeDeviceEvent(message(tlv(1, Array.from(new TextEncoder().encode("{}")))), resource);
    expect(missing).toMatchObject({ ok: false, code: "REQUIRED_FIELD" });
  });

  it("decodes signed I64 negative values without unsigned overflow", () => {
    const resource = eventResource();
    resource.payload_schema = {
      type: "object",
      properties: { value: { type: "integer", "x-udas-member-id": 1, "x-udas-wire-type": "I64" } },
      required: ["value"],
      "x-udas-wire-type": "NESTED_TLV"
    };
    const result = decodeDeviceEvent(message(tlv(1, Array(8).fill(0xff))), resource);
    expect(result).toMatchObject({ ok: true, event: { payload: { value: -1 } } });
  });

  it("rejects missing sequence metadata for a sequenced Event", () => {
    expect(decodeDeviceEvent(message(payload(), false), eventResource()))
      .toMatchObject({ ok: false, code: "EVENT_SEQUENCE_MISSING" });
  });

  it("rejects an incorrect Resource ID and missing required nested members", () => {
    const wrongIdFields = [
      ...tlv(3, [...new TextEncoder().encode("org.example.other")]),
      ...tlv(12, u32(4)), ...tlv(13, u32(10)), ...tlv(25, payload())
    ];
    expect(decodeDeviceEvent(decodeMessage(eventFrame(wrongIdFields)), eventResource()))
      .toMatchObject({ ok: false, code: "EVENT_RESOURCE_MISMATCH" });
    expect(decodeDeviceEvent(message(tlv(1, [...new TextEncoder().encode("sensor-1")])), eventResource()))
      .toMatchObject({ ok: false, code: "REQUIRED_FIELD" });
  });
});
