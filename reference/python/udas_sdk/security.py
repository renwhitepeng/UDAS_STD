"""Fail-closed resource security policy primitives.

SecurityContext must be built from trusted local BLE-stack and application-session
state. It is never decoded from a UDAS request payload.
"""
from dataclasses import dataclass, field
from typing import Callable, FrozenSet, Mapping


@dataclass(frozen=True)
class SecurityContext:
    link_encrypted: bool = False
    link_authenticated: bool = False
    bonded: bool = False
    principal_id: str = None
    roles: FrozenSet[str] = field(default_factory=frozenset)
    attributes: Mapping[str, object] = field(default_factory=dict)


class SecurityContextStore:
    """Thread-safe, connection-scoped holder for trusted security context.

    Create one store per authenticated transport connection. Invalidate it on
    disconnect, reconnect, logout, credential revocation or ownership change.
    """
    def __init__(self, context=None):
        from threading import RLock
        self._lock = RLock()
        self._context = None
        self._generation = 0
        if context is not None:
            self.bind(context)

    @property
    def generation(self):
        with self._lock:
            return self._generation

    def bind(self, context, *, expected_generation=None):
        if not isinstance(context, SecurityContext):
            raise TypeError("context must be a trusted SecurityContext")
        with self._lock:
            if expected_generation is not None and expected_generation != self._generation:
                raise RuntimeError("stale connection generation")
            self._context = context
            self._generation += 1
            return self._generation

    def invalidate(self):
        """Invalidate the active connection/session and advance its generation."""
        with self._lock:
            self._context = None
            self._generation += 1
            return self._generation

    def revoke_principal(self, principal_id):
        """Invalidate the active session only when it belongs to this principal."""
        with self._lock:
            if self._context is None or self._context.principal_id != principal_id:
                return False
            self._context = None
            self._generation += 1
            return True

    def invalidate_for_ownership_change(self):
        """Invalidate all connection-scoped authority after an owner transfer."""
        return self.invalidate()

    def __call__(self):
        with self._lock:
            return self._context

    def as_provider(self):
        """Return a ResourceServer provider that maps an empty store to an all-false context."""
        return lambda: self() or SecurityContext()


class SecurityPolicyError(Exception):
    def __init__(self, domain, code, detail):
        super().__init__(detail)
        self.domain = domain
        self.code = code
        self.detail = detail


class ResourceSecurityPolicy:
    """Enforce the four independent security dimensions in a Resource model."""

    def __init__(self, vendor_authorizer: Callable = None):
        self.vendor_authorizer = vendor_authorizer

    def authorize(self, resource, action, context):
        if not isinstance(context, SecurityContext):
            raise SecurityPolicyError(0x04, 0x0403, "trusted security context is unavailable")
        if any(type(value) is not bool for value in (context.link_encrypted, context.link_authenticated, context.bonded)):
            raise SecurityPolicyError(0x04, 0x0403, "trusted link-security context is invalid")
        if context.principal_id is not None and (not isinstance(context.principal_id, str) or not context.principal_id):
            raise SecurityPolicyError(0x04, 0x0403, "trusted application principal is invalid")
        if not isinstance(context.roles, (set, frozenset)) or any(not isinstance(role, str) for role in context.roles):
            raise SecurityPolicyError(0x04, 0x0403, "trusted application roles are invalid")
        security = resource.get("security")
        if not isinstance(security, dict):
            raise SecurityPolicyError(0x04, 0x0403, "resource security declaration is unavailable")

        if security.get("link_encryption") not in ("not_required", "required"):
            raise SecurityPolicyError(0x04, 0x0403, "invalid link_encryption policy")
        if security.get("link_authentication") not in ("not_required", "required"):
            raise SecurityPolicyError(0x04, 0x0403, "invalid link_authentication policy")
        if security.get("bonding") not in ("not_required", "optional", "required"):
            raise SecurityPolicyError(0x04, 0x0403, "invalid bonding policy")
        if security.get("link_encryption") == "required" and not context.link_encrypted:
            raise SecurityPolicyError(0x04, 0x0401, "ENCRYPTION_REQUIRED")
        if security.get("link_authentication") == "required" and not context.link_authenticated:
            raise SecurityPolicyError(0x04, 0x0402, "AUTHENTICATION_REQUIRED")
        if security.get("bonding") == "required" and not context.bonded:
            raise SecurityPolicyError(0x04, 0x0406, "BONDING_REQUIRED")

        authorization = security.get("application_authorization")
        if authorization == "public":
            return
        if authorization == "authenticated_principal":
            if context.principal_id:
                return
            raise SecurityPolicyError(0x04, 0x0403, "AUTHORIZATION_DENIED")
        if authorization == "owner":
            if context.principal_id and "owner" in context.roles:
                return
            raise SecurityPolicyError(0x04, 0x0403, "AUTHORIZATION_DENIED")
        if authorization == "administrator":
            if context.principal_id and "administrator" in context.roles:
                return
            raise SecurityPolicyError(0x04, 0x0403, "AUTHORIZATION_DENIED")
        if authorization == "vendor_defined":
            try:
                allowed = (
                    self.vendor_authorizer is not None
                    and self.vendor_authorizer(resource, action, context) is True
                )
            except Exception:
                allowed = False
            if allowed:
                return
            raise SecurityPolicyError(0x04, 0x0403, "AUTHORIZATION_DENIED")
        raise SecurityPolicyError(0x04, 0x0403, "unsupported application authorization policy")
