import { describe, expect, it } from "vitest";
import sensorModel from "../../../examples/device-model-sensor.json";
import { parseDeviceModel, parseDeviceModelText } from "./deviceModel";

describe("Device Model structural and wire-schema prevalidation", () => {
  it("accepts the shared sensor model and exposes its typed resources", () => {
    const result = parseDeviceModel(sensorModel);
    expect(result.ok).toBe(true);
    if (result.ok) {
      expect(result.model.resources).toHaveLength(4);
      expect(result.model.resources.find((item) => item.resource_id === "org.udas.property.temperature")?.kind).toBe("property");
      expect(result.warnings[0]).toContain("尚未执行完整 JSON Schema");
    }
  });

  it("accepts the well-known UTF8_JSON object wire mapping", () => {
    const model = structuredClone(sensorModel) as unknown as { resources: Array<Record<string, any>> };
    model.resources[0].value_schema = {
      type: "object",
      properties: { model_version: { type: "string" } },
      required: ["model_version"],
      "x-udas-wire-type": "UTF8_JSON"
    };
    expect(parseDeviceModel(model).ok).toBe(true);
  });

  it("rejects duplicate resource identifiers", () => {
    const model = structuredClone(sensorModel) as unknown as { resources: Array<Record<string, any>> };
    model.resources.push({ ...model.resources[0] });
    expect(parseDeviceModel(model)).toMatchObject({ ok: false, code: "RESOURCE_DUPLICATE" });
  });

  it("rejects unknown Capability references", () => {
    const model = structuredClone(sensorModel) as unknown as { resources: Array<Record<string, any>> };
    model.resources[0].capability_refs = ["org.example.missing"];
    expect(parseDeviceModel(model)).toMatchObject({ ok: false, code: "RESOURCE_CAPABILITY_REF" });
  });

  it("rejects a wire type that does not match an object schema", () => {
    const model = structuredClone(sensorModel) as unknown as { resources: Array<Record<string, any>> };
    const event = model.resources.find((item) => item.kind === "event");
    if (!event) throw new Error("event fixture missing");
    event.payload_schema["x-udas-wire-type"] = "UTF8";
    expect(parseDeviceModel(model)).toMatchObject({ ok: false, code: "WIRE_TYPE_MISMATCH" });
  });

  it("rejects duplicate Schema-local member IDs", () => {
    const model = structuredClone(sensorModel) as unknown as { resources: Array<Record<string, any>> };
    const event = model.resources.find((item) => item.kind === "event");
    if (!event) throw new Error("event fixture missing");
    const properties = event.payload_schema.properties as Record<string, Record<string, unknown>>;
    properties.threshold["x-udas-member-id"] = properties.value["x-udas-member-id"];
    expect(parseDeviceModel(model)).toMatchObject({ ok: false, code: "SCHEMA_MEMBER_ID" });
  });

  it("reports malformed JSON distinctly", () => {
    expect(parseDeviceModelText("{broken")).toMatchObject({ ok: false, code: "MODEL_JSON" });
  });
});
