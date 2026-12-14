# UDAS Vendor Extension Specification

**Document ID:** UDAS-VES  
**Version:** 0.3.0-draft.4  
**Status:** Public Proposal  
**Audience:** Device manufacturers, firmware vendors, gateway vendors, SDK and platform implementers  
**Normative language:** The terms MUST, MUST NOT, REQUIRED, SHOULD, SHOULD NOT and MAY are to be interpreted as normative requirements.

## 1. Purpose

This specification defines how a manufacturer describes and exposes device-specific business capabilities through UDAS.

UDAS standardizes the device communication and interoperability mechanisms. It does not attempt to enumerate or standardize product business functions. Manufacturers define the business meaning, parameters, modes, algorithms and workflows of their products; UDAS defines the common structures and protocol behavior used to describe and exchange them.

Examples of manufacturer-defined functions include temperature setting, brightness adjustment, operating modes, self-cleaning, sleep curves, calibration routines and proprietary automation. These examples are illustrative and are not UDAS standard capabilities.

This document is independently consumable by manufacturers. It is intended to be used together with the applicable UDAS Core Protocol, Device Resource Model, Data Type and Value Semantics, Security, Error Handling, Version Compatibility and BLE Profile specifications. Where a referenced core specification is still a proposal, implementations MUST identify the exact revision they implement.

## 2. Scope and design boundary

### 2.1 UDAS defines

UDAS defines the interoperable technical contract, including:

- transport/profile mapping, session establishment and protocol negotiation;
- message framing, message types, transaction correlation and fragmentation;
- common resource kinds: Property, Operation and Event;
- capability and resource description containers;
- data types, wire encoding, length limits and value validation;
- common request/response, asynchronous operation and event-delivery behavior;
- common error representation, security metadata and authorization enforcement points;
- identifier syntax constraints, namespace isolation and compatibility rules.

### 2.2 Manufacturers define

The manufacturer defines, documents and maintains:

- business capability identifiers and their meanings;
- business resource identifiers and names;
- Property meanings, units where applicable, ranges and defaults;
- Operation names, input parameters, results, preconditions and business effects;
- Event names, payloads and triggering conditions;
- business enumerations, mode values, profiles, algorithms and workflows;
- dependencies between proprietary capabilities and product configuration;
- manufacturer-specific error details, provided they use the UDAS error envelope and do not redefine core errors.

A function does not become a UDAS-standard function merely because multiple products or manufacturers implement something with a similar name. Cross-manufacturer semantic standardization, if needed, is a separate industry specification or a separately governed future UDAS work item; it MUST NOT be assumed by this document.

### 2.3 Separation rule

A manufacturer MUST NOT alter, replace or reinterpret a UDAS core message, field, resource kind, status, error-domain rule, security rule or wire encoding to express a business feature. Business definitions MUST be carried by manufacturer-defined Capability/Resource schemas and accompanying vendor documentation using the core-defined mechanisms; this does not create a free-form metadata field in the on-device Device Model.

## 3. Conformance

A conforming Vendor Extension Package:

1. uses a valid manufacturer namespace;
2. declares package, capability and resource versions;
3. uses only the UDAS-defined resource kinds and schema conventions;
4. defines complete schemas and constraints for all exposed values and payloads;
5. declares access, security and authorization requirements;
6. defines Operation execution, idempotency, timeout and cancellation behavior where applicable;
7. defines Event sequencing and reliability behavior where applicable;
8. obeys core message-size, fragmentation, transaction and flow-control limits;
9. handles unknown optional extension content safely;
10. provides machine-readable definitions and conformance test vectors.

A device MUST NOT advertise a capability whose declared behavior it cannot implement in the current configuration and firmware state.

## 4. Namespaces and identifiers

### 4.1 Namespace ownership

Each manufacturer MUST use a namespace under a DNS domain it owns or is authorized to use, expressed in reverse-domain form. For example, a manufacturer owning `example.com` may use `com.example`.

The example namespace is illustrative only. A manufacturer MUST NOT use another organization's domain or a namespace that it cannot substantiate.

A manufacturer MAY define sub-namespaces for product lines or teams, for example `com.example.homeclimate` or `com.example.robotics`. Namespace ownership and delegation are the manufacturer's responsibility.

### 4.2 Identifier form

Capability and resource identifiers MUST be globally distinguishable and MUST be case-sensitive. The recommended form is:

- Capability: `<namespace>.<capability-name>`
- Resource: `<namespace>.<capability-name>.<resource-name>`

Examples:

- `com.example.climate_control`
- `com.example.climate_control.target_temperature`
- `com.example.climate_control.set_temperature`
- `com.example.climate_control.operating_mode`

Identifiers MUST use stable ASCII characters. The recommended character set is lowercase letters, digits, underscore and period. Identifiers MUST NOT contain whitespace. A manufacturer MUST NOT change the meaning of an identifier after publication and MUST NOT reuse a retired identifier for a different meaning.

Human-readable labels MAY be localized and MUST NOT be used as protocol identifiers.

### 4.3 Identifier roles

The following identifiers are distinct and MUST NOT be conflated:

| Identifier | Meaning | Defined by |
|---|---|---|
| `capability_id` | A business capability contract | Manufacturer |
| `resource_id` | A Property, Operation or Event instance definition | Manufacturer |
| `field_id` | A field in the UDAS protocol encoding | UDAS core registry |
| `schema_member_id` | A member in a resource's nested value Schema; local to its parent object | The resource Schema; not globally allocated |
| `transaction_id` | Correlation identifier for a protocol transaction | UDAS core protocol |
| `operation_instance_id` | Identifier for one accepted asynchronous operation instance | UDAS core protocol behavior |

A manufacturer MUST NOT invent a private `field_id` by placing a business resource identifier into a core protocol field. Business resource identifiers are carried in the core-defined resource identifier field.

### 4.4 No collision or shadowing

A manufacturer extension MUST NOT use a UDAS-reserved namespace, redefine a UDAS core identifier, or shadow another manufacturer's namespace. A receiver MUST treat identifiers as opaque strings except for the syntax and namespace checks defined by the applicable core specification.

## 5. Capability package

### 5.1 Required information

Each Capability entry in the current machine-readable Device Model MUST include:

- `capability_id`;
- `version`.

The current schema also permits optional `required` and `constraints` fields. If `required` is omitted, it defaults to `false` (optional); a Controller blocks only operations that depend on an explicitly required Capability it does not understand. Resources belonging to a Capability are linked through each Resource's explicit `capability_refs`; a second resource list is not required. Human-readable names, descriptions, lifecycle explanations, dependencies and migration notes belong in manufacturer documentation unless a future schema revision defines corresponding machine-readable fields. They are not required fields in the current on-device Device Model and a generic parser MUST NOT depend on them.

A device model MUST advertise the exact capability identifier and supported version. It MUST NOT imply support based only on product model name, marketing name or firmware family.

### 5.2 Resource ownership

Every resource definition MUST declare one or more explicit `capability_refs` that reference capability identifiers in the same device model. A resource MAY be associated with multiple capabilities only when its resource kind, schema, security requirements and behavior are identical for every association. A capability MUST NOT be referenced more than once in the same resource. Resource ownership MUST be validated through these references; implementations MUST NOT infer ownership by matching identifier prefixes. Resource identifiers SHOULD use the capability namespace for readability, but the prefix is not the ownership mechanism.

A device MAY expose only a subset of a capability's optional resources if the capability definition explicitly marks them optional. Required resources MUST be present whenever the capability is advertised.

### 5.3 Static and dynamic availability

If capability availability depends on region, accessory, subscription, user configuration, hardware variant or runtime state, the manufacturer MUST document the condition and the product-specific way availability is observed. The baseline Core Profile does not define a mandatory model-change notification mechanism. A device MUST NOT silently remove a previously advertised required resource during an active session; any runtime model-change behavior must be separately specified by the applicable Profile or vendor contract.

## 6. Resource definitions

A manufacturer MUST use only the core-defined resource kinds.

### 6.1 Property

A Property represents a readable, observable or configurable value. Its definition MUST specify:

- `resource_id` and `resource_type: property`;
- `value_schema`;
- read, write and observe permissions;
- security and authorization requirements;
- value range, enumeration, unit, resolution and encoding constraints as applicable.

State/configuration/setpoint semantics, update behavior, state version, defaults and cache hints are declared only when relevant to the resource.

A write request being received or accepted MUST NOT be described as proof that the value has already taken effect. The implementation MUST use the core-defined response and state-update semantics to distinguish receipt, acceptance and application.

### 6.2 Operation

An Operation represents an action requested by a Controller. Its definition MUST specify:

- `resource_id` and `resource_type: operation`;
- `input_schema` and `result_schema` (and `progress_schema` when progress is exposed);
- synchronous or asynchronous execution;
- idempotency;
- `timeout_ms`;
- security and authorization requirements.

Preconditions, business effects, Request Token deduplication, concurrency/rate limits, cancellation, retained result status and partial-effect behavior are declared only when the Operation actually supports or requires them. A non-idempotent Operation MUST NOT be blindly retried by a Controller; a Request Token is required only when `request_token_required` is explicitly true.

A manufacturer MUST document the business effect precisely enough that a client can understand what it is requesting. The UDAS core controls the transport and operation lifecycle; it does not define the business meaning of the action.

### 6.3 Event

An Event represents a fact or occurrence published by the device. Its definition MUST specify:

- `resource_id` and `resource_type: event`;
- `payload_schema`;
- trigger conditions;
- reliability class;
- security and authorization requirements.

BEST_EFFORT is the baseline and MUST NOT carry EVENT_EPOCH/EVENT_SEQUENCE; it requires no event retention, acknowledgement or replay. Sequence scope, timestamp quality, retention/expiry and recovery behavior are required only when the Event declares the corresponding optional reliability feature.

A manufacturer MUST NOT claim replayable delivery unless the device implements the corresponding retention and replay contract.

## 7. Data schemas and value semantics

All manufacturer schemas MUST follow the UDAS Data Type and Value Semantics specification.

At minimum:

- every object Schema property MUST declare a unique schema-local x-udas-member-id (1–0x7FFF) within its parent object;
- x-udas-critical defaults to true and controls handling of unknown members;
- object and array values MUST follow the nested TLV and ARRAY encodings in UDAS Value Semantics;

- every field MUST have an explicit logical type;
- the wire representation MUST be unambiguous;
- numeric range, precision, resolution and unit MUST be declared where applicable;
- string and binary maximum lengths MUST be declared;
- optional, absent and null values MUST have distinct, documented meanings;
- enumerations MUST define stable values and unknown-value behavior;
- arrays and nested objects MUST define size and depth limits;
- invalid values MUST be rejected according to the core validation rules.

Manufacturers MUST NOT rely on language-specific native structure layout, implicit endianness, implicit floating-point behavior or undocumented rounding.

### 7.1 Enumeration evolution

Manufacturers MAY define any business enumeration required by their product. Enumeration values MUST be stable and MUST NOT be reassigned to a different meaning.

A receiver that encounters an unknown optional enumeration value MUST preserve or safely report the unknown value where possible; it MUST NOT silently reinterpret it as a different known value. A receiver MUST NOT execute a business action based on an unknown value. The capability definition MUST state whether unknown values are rejectable, display-only or safely ignorable.

Adding a new enumeration value is compatible only if older receivers can safely handle unknown values under the declared policy. Otherwise, the manufacturer MUST increment the relevant compatibility version or provide a negotiated capability variant.

### 7.2 Units

Where a value represents a physical quantity, the manufacturer MUST declare its quantity kind and unit using the unit conventions required by the applicable UDAS Value Semantics revision. A manufacturer MUST NOT silently change a resource's unit or scale without an incompatible version change.

## 8. Vendor-defined metadata

The current Device Model Schema and Vendor Extension Package 1.1 do not define a general-purpose free-form metadata field. A manufacturer MUST NOT insert arbitrary or unrecognized properties into the on-device Device Model. Descriptive labels, icons, help text and migration guidance may be supplied in accompanying manufacturer documentation or application resources outside the core wire model.

Metadata that changes execution behavior MUST be represented by a typed resource/schema field already supported by the applicable model, or by a separately versioned capability contract. It MUST NOT be conveyed as an undocumented hint. Implementations MUST distinguish descriptive documentation from normative behavior such as a safety precondition or operation effect; normative behavior must be machine-readable where the current schema supports it, or explicitly documented as a manufacturer-specific requirement.

## 9. Security and privacy

A manufacturer MUST declare the applicable link encryption, link authentication, bonding and application authorization requirements using the orthogonal security model defined by UDAS.

The device MUST enforce authorization locally. A client-side UI restriction is not an authorization control.

Manufacturers SHOULD apply least privilege at resource level. Read access, write access, Operation invocation and Event subscription MAY have different authorization requirements.

A manufacturer MUST NOT place passwords, long-lived secrets, access tokens, private keys or unnecessary personal data in capability descriptions, resource identifiers, diagnostic strings or ordinary Event payloads.

Sensitive values MUST use the core-defined protected transport and access-control mechanisms. Error and diagnostic details MUST NOT disclose secrets or bypass authorization.

## 10. Versioning and compatibility

### 10.1 Version fields

A capability MUST carry an explicit version. This specification recommends semantic versioning:

- MAJOR: incompatible change to meaning, required resources, schema constraints, units, security requirements or behavior;
- MINOR: backward-compatible addition of optional resources, optional fields or supported values under a safe unknown-value policy;
- PATCH: correction that does not change the machine-observable contract.

If a manufacturer chooses another versioning scheme, it MUST publish an explicit compatibility mapping.

### 10.2 Compatibility rules

A manufacturer MUST NOT:

- change the meaning of a published identifier;
- change a unit, scale, enum meaning or side effect without an incompatible version;
- remove a required resource in a compatible release;
- weaken security requirements without an incompatible version and explicit migration plan;
- make an optional field required without an incompatible version.

A device MUST advertise the versions it actually supports. A Controller MUST NOT assume that two versions are compatible merely because their identifiers match.

### 10.3 Deprecation

A deprecated capability or resource MUST remain identifiable. The manufacturer MUST publish a replacement, migration guidance and a reasonable support window where practical. Retired identifiers MUST NOT be recycled.

## 11. Errors and diagnostics

Business-specific failures MUST use the UDAS core error envelope and error-domain rules. A manufacturer MAY define vendor-specific error codes only in the vendor error namespace or range explicitly permitted by the applicable UDAS Error Registry.

Each vendor error SHOULD state:

- stable code and symbolic name;
- whether retry is safe;
- optional retry delay;
- affected resource or input field;
- whether the operation may have partially taken effect;
- a safe diagnostic message.

A vendor-specific error MUST NOT redefine a core error code or core status.

## 12. Resource limits and transport behavior

A manufacturer MUST declare or obey the applicable limits for:

- maximum logical message and payload size;
- maximum resource-definition size;
- maximum schema nesting depth and collection length;
- maximum concurrent requests and operations;
- maximum subscriptions and event retention;
- fragmentation and reassembly;
- timeout and flow-control behavior.

A manufacturer MUST NOT assume a fixed BLE ATT MTU or a fixed application payload size. It MUST use the negotiated limits and the applicable UDAS fragmentation rules. Baseline device-model discovery returns one complete bounded model document; the device MUST NOT silently truncate it and MUST reject a model that exceeds the declared baseline limit. Model pagination is not a baseline requirement and may be used only through a separately specified optional extension. BLE fragmentation transports one logical message across GATT transfers; it does not itself define model pagination.

## 13. Device model example

The following is an illustrative device model using the current repository Device Model Schema shape. The capability and resource identifiers are manufacturer-defined. Each resource's explicit `capability_refs` establishes its association with one or more declared capabilities; identifier prefixes are not used to infer ownership.

```json
{
  "model_version": "1.0",
  "identity": {
    "vendor_id": "com.example",
    "model_id": "climate_unit_x1",
    "device_type": "climate_controller"
  },
  "capabilities": [
    {
      "capability_id": "com.example.climate_control",
      "version": "1.2",
      "required": true,
      "constraints": {}
    }
  ],
  "resources": [
    {
      "resource_id": "com.example.climate_control.target_temperature",
      "kind": "property",
      "security": {
        "link_encryption": "required",
        "link_authentication": "not_required",
        "bonding": "optional",
        "application_authorization": "authenticated_principal"
      },
      "value_schema": {
        "type": "number",
        "minimum": 16,
        "maximum": 30,
        "x-udas-quantity-kind": "temperature",
        "x-udas-unit": "Cel"
      },
      "readable": true,
      "writable": true,
      "observable": true,
      "write_semantics": "setpoint"
    },
    {
      "resource_id": "com.example.climate_control.set_operating_mode",
      "kind": "operation",
      "security": {
        "link_encryption": "required",
        "link_authentication": "not_required",
        "bonding": "optional",
        "application_authorization": "authenticated_principal"
      },
      "input_schema": {
        "type": "object",
        "properties": {
          "mode": {
            "type": "string",
            "enum": ["auto", "cool", "heat", "dry", "fan"]
          }
        },
        "required": ["mode"],
        "additionalProperties": false
      },
      "result_schema": {
        "type": "object",
        "properties": {
          "applied": { "type": "boolean" }
        },
        "required": ["applied"],
        "additionalProperties": false
      },
      "idempotency": "idempotent",
      "execution": "synchronous",
      "timeout_ms": 5000,
      "cancellable": false,
      "request_token_required": false
    },
    {
      "resource_id": "com.example.climate_control.filter_maintenance_required",
      "kind": "event",
      "security": {
        "link_encryption": "required",
        "link_authentication": "not_required",
        "bonding": "optional",
        "application_authorization": "authenticated_principal"
      },
      "payload_schema": {
        "type": "object",
        "properties": {
          "remaining_hours": {
            "type": "integer",
            "minimum": 0,
            "maximum": 100000
          }
        },
        "required": ["remaining_hours"],
        "additionalProperties": false
      },
      "reliability": "sequenced",
      "sequence_scope": "per_resource",
      "replay_supported": false
    }
  ]
}
```

The values and schemas above are illustrative manufacturer business definitions, not UDAS-standard business functions. A production package MUST validate against the exact adopted machine-readable schema revision and satisfy all semantic requirements in this specification. The example is illustrative and does not replace full resource lifecycle, encoding and security declarations required by a production implementation.

## 14. Manufacturer implementation checklist

Before shipping a UDAS-enabled product, the manufacturer SHOULD verify:

- [ ] Every capability and resource uses a namespace the manufacturer controls.
- [ ] Every advertised capability version is implemented by the device.
- [ ] Every resource has a unique stable identifier and correct resource kind.
- [ ] Every Property has complete value and access semantics.
- [ ] Every Operation has complete input, result, lifecycle, idempotency and security semantics.
- [ ] Every Event declares its payload schema and documented trigger semantics; sequence, retention and replay rules are required only for explicitly declared SEQUENCED/REPLAYABLE extensions.
- [ ] Every schema has explicit types, bounds, units, lengths and unknown-value behavior.
- [ ] Vendor metadata cannot override core protocol semantics.
- [ ] Unknown optional extensions are handled safely.
- [ ] Authorization is enforced by the device.
- [ ] Base Profile model-Property discovery and declared resource limits are tested; fragmentation is tested when the model/message requires it, and pagination is tested only if a separate optional extension is claimed.
- [ ] Positive, negative, boundary, malformed-input, compatibility and reconnect test vectors are provided.
- [ ] The package is validated against the exact UDAS schema and specification revisions claimed by the product.

## 15. Relationship to other UDAS documents

This specification does not replace the UDAS Core Protocol. Implementers MUST also follow the applicable revisions of:

- UDAS Standard Overview and Architecture;
- Communication Protocol and BLE Profile;
- Message Framing and Fragmentation;
- Device Resource Model;
- Data Types and Value Semantics;
- Capability System;
- Error Handling and Error Registry;
- Security;
- Version Compatibility;
- Conformance and Interoperability Testing.

If this document conflicts with a core protocol rule, the core protocol rule governs protocol behavior. This document governs the manufacturer-specific business extension contract within that protocol.

## 16. Machine-readable package and validation

Manufacturers SHOULD deliver a Vendor Extension Package rather than an unstructured collection of model fragments. The package envelope contains `package_format_version`, `udas_spec_version`, `vendor_namespace`, `package_id`, `package_version` and `device_model`.

The normative package structure is described by [`schemas/vendor-extension-package.schema.json`](../schemas/vendor-extension-package.schema.json). The schema reuses the UDAS Device Model Schema for the embedded device model. A complete example is available at [`examples/vendor-extension-climate.json`](../examples/vendor-extension-climate.json).

The reference semantic validator is [`tests/validate_vendor_extension.py`](../tests/validate_vendor_extension.py). From the repository root, run:

```bash
python -m pip install jsonschema
python tests/validate_vendor_extension.py examples/vendor-extension-climate.json
python -m unittest discover -s tests -p 'test_vendor_extension.py' -v
```

A package is conformant only when both JSON Schema validation and semantic validation pass. Semantic checks include vendor namespace ownership, identity/namespace equality, unique identifiers, capability/resource association, embedded JSON Schema validity, resource-reference integrity, asynchronous Operation idempotency-token requirements and replayable Event retention declarations.

Vendor Extension Package 1.1 requires an explicit `capability_refs` array on every resource. The array MUST contain at least one existing `capability_id`, MUST NOT contain duplicates, and MAY contain multiple capability references when the same resource definition is intentionally shared. A missing or dangling reference makes the package invalid. Resource ID prefix matching is not used to establish ownership.


## 17. Standard core conventions and generic integration

UDAS Core MAY define a small number of cross-category resource conventions where the meaning is stable across vendors. Such a convention is not a product-function catalogue and does not make the resource mandatory on every device.

The current optional Power convention is:
- Capability ID: `org.udas.core.power`
- Resource ID: `org.udas.core.power.state`
- Property value: Boolean, encoded as U8 (0=false, 1=true).

A vendor device model MAY reference this UDAS-owned capability when the device implements the convention. The vendor MUST NOT redefine its meaning, schema or identifier. A device without the capability need not advertise it. Vendor-specific features remain under the vendor's own namespace and MUST use the normal Property/Operation/Event model.

Every device conforming to the UDAS BLE Base Profile MUST expose the well-known model bootstrap Property `org.udas.core.device_model`. It is a protocol bootstrap convention, not a vendor business capability. Its current wire proposal is `UTF8_JSON`, with a 4000-octet document bound inside a 4096-octet logical message. The Python reference SDK and value golden vectors cover the encoding; final resource limits remain provisional pending MCU, Android and iOS validation.

The implementation goal is to reuse one transport adapter, codec, model parser and resource client across device categories. A vendor package describes product differences as data; it MUST NOT require a product-specific protocol parser when the existing model can express the behavior.

See [UDAS Generic Access Architecture Decision](24-generic-access-architecture-decision.md).


### 17.1 Optional lifecycle metadata defaults

To keep ordinary device models small, advanced lifecycle metadata is conditional:

- If `request_token_required` is absent or false, the Operation does not use REQUEST_TOKEN and a Controller MUST NOT send one. A vendor sets it to true only when the operation's retry semantics require cross-retry deduplication; the Device then requires a 16-octet token and defines its scope, retention and duplicate behavior.
- If `cancellable` is absent, the Operation is not cancellable.
- A BEST_EFFORT Event does not require `sequence_scope`; SEQUENCED and REPLAYABLE Events MUST declare it.
- A synchronous Operation does not need an Operation Instance ID. Asynchronous lifecycle tracking is described only when the resource actually exposes it.

The JSON Schema enforces the conditional sequence-scope rule. This keeps advanced reliability and recovery behavior out of the minimum implementation.

## 18. Change history

- 0.3.0-draft.2: Requires explicit capability_refs for resource ownership; permits registered core capability references; clarifies shared resources and optional lifecycle metadata; aligns bootstrap model discovery with the generic Base Profile.
- 0.2.0: Added a machine-readable Vendor Extension Package format, a semantic validation tool and automated conformance checks. Replaced identifier-prefix ownership with explicit `capability_refs` and schema/semantic validation.
- 0.1.0: Initial public proposal establishing the separation between UDAS technical interoperability mechanisms and manufacturer-defined business capabilities.
