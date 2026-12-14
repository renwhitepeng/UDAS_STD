# UDAS AsyncDeviceRuntime Reference

Status: Python asynchronous runtime MVP; platform-native BLE integration remains separate.

## Scope

`AsyncDeviceRuntime` is the asynchronous counterpart of `DeviceRuntime`.
It reuses the same `ResourceClient`, Device Model parser, wire codec, resource
schemas and result semantics. It does not fork the UDAS protocol implementation.

## Supported lifecycle and resources

- One runtime instance owns one connection generation. Create a new instance
  for reconnect; stale callbacks from an old generation are ignored.
- `await connect()` connects the transport, bootstraps the Device Model and
  enters READY only after successful model validation.
- `await property_read()`, `await property_write()` and
  `await operation_invoke()` correlate Transaction IDs and decode terminal
  responses with the shared ResourceClient.
- RECEIVED remains an interim acknowledgement; it does not complete a request.
- Event messages are decoded using the shared Event model and delivered to
  registered listeners.
- `await disconnect()` invalidates security context, fails pending exchanges,
  clears model/package bindings and releases transport resources.

## Thread and cancellation behavior

Transport callbacks may arrive on a native OS callback thread. The runtime
uses `loop.call_soon_threadsafe` to marshal complete logical messages and
disconnect notifications onto its owning asyncio loop. Native callbacks must
never call asyncio queues directly from foreign threads.

Request timeout reports result unknown and never retries. Cancellation removes
the pending Transaction ID in a finally block; it does not assert that a remote
operation was rolled back. Disconnect fails all in-flight requests.

## Explicit boundaries

This MVP does not implement operation-instance polling/tracking after an
asynchronous Operation returns ACCEPTED, Event subscription/replay control
messages, reconnect orchestration, native Android/iOS/Windows GATT backends,
or hardware interoperability. It also does not make synchronous DeviceRuntime
safe for use from native event loops.

## Validation

Tests use a deterministic fake async loopback transport. They validate
bootstrap, Property Read, Operation Invoke, Event delivery, timeout/no-retry,
disconnect/security invalidation and callbacks originating on another thread.
These tests are not real BLE or device interoperability tests.
