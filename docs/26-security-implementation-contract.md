# UDAS Security Implementation Contract

**Document:** UDAS-SIC  
**Version:** 0.1.0-draft.1  
**Status:** Security implementation contract — Public Review; normative intent is subject to Core Security Profile review  
**Audience:** Device firmware, BLE adapter, Controller SDK, security reviewers and conformance-test authors

## 1. Purpose and scope

This document turns the security dimensions already present in the Device Model into implementation and test obligations. It does not define a new pairing protocol, cryptographic algorithm or key format.

The central rule is:

**Security metadata is a declaration of required enforcement, not proof that enforcement has occurred.**

A Device Model that declares a protected resource does not make that resource protected by itself. The device firmware and its trusted transport/security adapter must enforce the declaration for every applicable access.

This document complements [UDAS Security Requirements](10-security.md), the Device Model Schema and [Error Registry](14-error-registry.md). If a conflict exists, the Core Security Profile governs.

## 2. Two enforcement planes

UDAS security has two distinct enforcement planes.

### 2.1 Link security plane

The BLE platform adapter and Bluetooth Security Manager (SMP) establish and report link properties:

- encryption state;
- authenticated peer state;
- bonding state.

The adapter MUST obtain these values from the local Bluetooth stack or trusted platform API. It MUST NOT accept them from a remote Controller's request payload, Device Model, UI, or caller-supplied untrusted metadata.

The adapter MUST NOT infer:
- authentication from encryption;
- bonding from authentication;
- application authorization from bonding.

A platform that cannot establish whether a required link property is satisfied MUST treat that property as unsatisfied.

### 2.2 UDAS application authorization plane

The device application/security layer decides whether the authenticated principal may access a specific Resource and action.

It MUST enforce `application_authorization` independently of link encryption, authentication and bonding. It MUST check each Property Read, Property Write, Operation Invoke and Event subscription/delivery path that exposes protected data or causes a side effect.

The application MUST NOT rely on hiding controls in a Controller UI as authorization.

## 3. Resource security declaration

Every ordinary Resource MUST contain the four required fields defined by the Device Model Schema:

| Field | Meaning | Enforcement |
|---|---|---|
| `link_encryption` | Whether encrypted link is required | Trusted BLE adapter checks current link state |
| `link_authentication` | Whether authenticated link peer is required | Trusted BLE adapter checks authenticated state |
| `bonding` | Whether bonding is required or allowed to be absent | Trusted BLE adapter checks bond state |
| `application_authorization` | Required application principal/role | Device authorization layer checks principal and policy |

The four dimensions are independent requirements, not a security-level ranking. Each must be evaluated against its own state.

The reserved bootstrap Property `org.udas.core.device_model` is protocol metadata rather than an ordinary vendor Resource. Its access is governed by the BLE Base Profile's transport-security policy. A device MUST NOT expose a weaker bootstrap path than the applicable Profile permits. The model document itself MUST NOT be treated as an authorization credential.

## 4. Per-request authorization decision

Before invoking a resource handler or returning protected resource data, the device MUST:

1. Resolve the Resource and requested action.
2. Obtain the current trusted link-security context for the active connection.
3. Verify each required link-security dimension declared by that Resource.
4. Resolve the current application principal from a trusted authentication/session mechanism.
5. Evaluate the declared application authorization policy for this Resource and action.
6. Invoke the application handler only after all required checks pass.

A denied request MUST NOT invoke the Property/Operation handler or cause the protected side effect.

The check MUST be performed on every access. A prior successful access to a different Resource, a previous connection, or a prior operation MUST NOT be treated as blanket authorization.

### 4.1 Deterministic failure mapping

When the device can safely return a UDAS error response, use the following registered codes:

| Failed condition | Error Domain | Error Code | Meaning |
|---|---:|---:|---|
| Required encryption absent | 0x04 | 0x0401 | ENCRYPTION_REQUIRED |
| Required authenticated link absent | 0x04 | 0x0402 | AUTHENTICATION_REQUIRED |
| Required application permission absent | 0x04 | 0x0403 | AUTHORIZATION_DENIED |
| Credential expired/revoked | 0x04 | 0x0404 | CREDENTIAL_EXPIRED |
| Required Bonding absent | 0x04 | 0x0406 | BONDING_REQUIRED |

Bonding failure MUST NOT be mapped to AUTHENTICATION_REQUIRED or ENCRYPTION_REQUIRED.

A local platform failure before a trustworthy UDAS message/session exists MUST remain a local transport error and MUST NOT be fabricated as a device-originated UDAS response.

The device SHOULD avoid disclosing whether a particular user, account or credential exists. Error detail MUST NOT include secrets, tokens, private identifiers or sensitive resource contents.

## 5. Session and revocation lifecycle

- Link-security state is connection-scoped and MUST be refreshed after reconnect or link rekey/security-state change.
- A new BLE connection MUST NOT inherit an old connection's authenticated or bonded-session authorization cache without revalidation.
- Application authorization is principal- and policy-scoped. Bonding alone MUST NOT create permanent application authorization.
- Logout, ownership transfer, credential expiry/revocation, factory reset or administrator policy change MUST invalidate affected authorization state.
- A device MUST re-check authorization after a security-relevant state change and before the next protected operation.
- Disconnect MUST clear transient principal/session bindings and pending authorization decisions associated with that connection.
- A reference integration SHOULD use the Python `SecurityContextStore` per connection. `invalidate()` advances a generation and clears the context; `bind(..., expected_generation=...)` rejects stale asynchronous callbacks; `revoke_principal()` and `invalidate_for_ownership_change()` invalidate matching/current authority. Reconnect MUST bind a newly obtained context only after the platform has revalidated link and application state.
- A store is connection-scoped and MUST NOT be shared across unrelated Controller connections. Invalidation prevents subsequent authorization checks; in-flight application operations still require application-level cancellation/consistency handling.
- A Controller timeout or local cancellation MUST NOT be interpreted as proof that a device-side operation was cancelled.

## 6. Event access

For an Event carrying protected information:

- The device MUST authorize a subscriber before enabling delivery.
- The device MUST stop delivery when authorization is revoked or the relevant connection/security context is lost.
- Event payloads MUST be checked against the declared payload Schema before publication.
- A Controller MUST NOT assume that a successful subscription grants access to unrelated Resources.
- Event sequence numbers, epochs and Request Tokens are not cryptographic authentication or replay protection.

If a transport maps multiple Event Resources to a shared notification channel, the device MUST preserve per-Resource authorization before placing each Event payload on that channel.

## 7. Request Token and replay boundary

REQUEST_TOKEN is an optional deduplication mechanism, not an authenticator.

When `request_token_required=true`:
- the token MUST be exactly 16 octets as defined by the Core schema;
- the application MUST scope the deduplication record to the declared principal/device/operation boundary;
- the device MUST reject reuse of the same token with different canonical request parameters during the declared retention window;
- the deduplication record MUST survive for the declared persistence scope;
- token values MUST NOT be logged in plaintext.

The token does not replace link security, application authorization, or a cryptographic message authentication mechanism. An attacker able to submit requests must not gain authority merely by possessing or guessing a token.

## 8. Implementation and conformance matrix

| Test | Setup | Required result |
|---|---|---|
| Encryption required, link clear | Resource requires encryption | Reject before handler invocation; 0x0401 where response is safe |
| Authentication required, unauthenticated peer | Encrypted but unauthenticated link | Reject; 0x0402 |
| Bonding required, not bonded | Other link conditions satisfied | Reject with 0x0406; no handler call |
| Owner resource, ordinary principal | Link requirements satisfied | Reject; 0x0403 |
| Public resource, no application principal | Link requirements satisfied | Allow only if declared public and Profile permits |
| Protected Property Read | Principal lacks read permission | No value disclosure; reject |
| Protected Property Write | Principal lacks write permission | No mutation; reject |
| Protected Operation | Principal lacks invoke permission | Handler not invoked; no side effect |
| Protected Event | Principal unauthorized or revoked | No event payload delivered |
| Reconnect | Old connection had authorization | Revalidate; old transient session is not reused |
| Credential revocation | Active principal revoked | Subsequent protected access denied |
| Forged context | Remote request claims encryption/authentication | Ignore remote claim; use trusted adapter state |
| Token replay | Same token, different request parameters | Reject within declared deduplication window |

Every negative test MUST assert both the returned error and the absence of protected data disclosure or handler side effects.

## 9. Reference SDK boundary and current gap

The Python `ResourceServer` now exposes a testable, fail-closed security interface:

- `security_context_provider` supplies a `SecurityContext` from the local BLE adapter and trusted application-session layer. If the provider is absent, raises, or returns an invalid context, required link checks fail closed.
- `ResourceSecurityPolicy` independently enforces `link_encryption`, `link_authentication`, `bonding` and `application_authorization` before Property/Operation handler dispatch.
- `vendor_defined` authorization is denied unless a host-supplied `vendor_authorizer` explicitly allows the resource/action.
- `bootstrap_authorizer` is required for the reserved model bootstrap Property; no bootstrap access is granted when the Profile policy or trusted context is absent.
- Event emission calls the same resource policy for the connection represented by the server instance before producing a protected Event frame.

The Kotlin reference Resource Server has the same fail-closed resource policy boundary and requires a host-supplied `SecurityContext` provider plus an explicit bootstrap authorizer. Both reference implementations test denial before handler invocation and per-connection Event authorization. The Python `SecurityContextStore` additionally provides generation-guarded context invalidation/rebind and principal revocation; platform adapters remain responsible for driving it from real connection and identity lifecycle events.

The Python reference SDK still does not implement BLE SMP, derive trusted link state, authenticate application principals, manage credentials or perform platform revocation. The host integration MUST supply those trusted inputs and keep one server/security context scoped to the relevant connection. This interface makes the enforcement path testable; it does not by itself prove production security or replace the platform security adapter.

## 10. Release gate

Security review is not complete until:

- every Resource security declaration is enforced at the device;
- all four security dimensions have positive and negative tests;
- reconnect, revocation and Event access behavior are tested;
- authorization denial causes no handler side effects or protected data disclosure;
- the threat model and key lifecycle are reviewed for each supported Profile;
- BLE platform behavior is validated on representative Android/iOS/controller/device combinations;
- the conformance report identifies the exact firmware, stack, platform and policy revision.

A passing schema validator or unit test does not prove production security. Hardware and application-level security review remain mandatory.
