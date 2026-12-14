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
        security = resource.get("security")
        if not isinstance(security, dict):
            raise SecurityPolicyError(0x04, 0x0403, "resource security declaration is unavailable")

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
