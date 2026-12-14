import json
import pathlib
import unittest

from udas_sdk import (
    DeviceModel, ResourceSecurityPolicy, SecurityContext, SecurityContextStore,
    SecurityPolicyError,
)

ROOT = pathlib.Path(__file__).resolve().parents[3]
VECTORS = json.loads(
    (ROOT / "tests/vectors/platform-security-adapter.json").read_text(encoding="utf-8")
)["vectors"]


class PlatformSecurityAdapterContractTests(unittest.TestCase):
    def test_shared_vector_registry_is_complete_and_unique(self):
        ids = [item["id"] for item in VECTORS]
        self.assertEqual(len(ids), 12)
        self.assertEqual(len(set(ids)), len(ids))
        self.assertEqual(ids, [f"PSA-{index:03d}" for index in range(1, 13)])

    def test_new_connection_has_no_authority_until_bound(self):
        store = SecurityContextStore()
        self.assertIsNone(store())
        self.assertEqual(store.generation, 0)

    def test_security_change_invalidates_before_rebinding(self):
        store = SecurityContextStore(SecurityContext(link_encrypted=True))
        old_generation = store.generation
        next_generation = store.invalidate()
        self.assertIsNone(store())
        with self.assertRaises(RuntimeError):
            store.bind(SecurityContext(link_encrypted=True), expected_generation=old_generation)
        store.bind(
            SecurityContext(link_encrypted=True, link_authenticated=True),
            expected_generation=next_generation,
        )
        self.assertTrue(store().link_authenticated)

    def test_disconnect_reconnect_rejects_old_context_generation(self):
        store = SecurityContextStore(SecurityContext(
            link_encrypted=True, link_authenticated=True, bonded=True, principal_id="principal-A"
        ))
        old_generation = store.generation
        store.invalidate()
        reconnect_generation = store.generation
        self.assertGreater(reconnect_generation, old_generation)
        with self.assertRaises(RuntimeError):
            store.bind(
                SecurityContext(link_encrypted=True, principal_id="principal-A"),
                expected_generation=old_generation,
            )
        self.assertIsNone(store())

    def test_principal_revocation_invalidates_only_matching_active_context(self):
        store = SecurityContextStore(SecurityContext(principal_id="principal-A"))
        self.assertFalse(store.revoke_principal("principal-B"))
        self.assertIsNotNone(store())
        self.assertTrue(store.revoke_principal("principal-A"))
        self.assertIsNone(store())

    def test_ownership_transfer_invalidates_context_and_generation(self):
        store = SecurityContextStore(SecurityContext(principal_id="previous-owner"))
        old_generation = store.generation
        new_generation = store.invalidate_for_ownership_change()
        self.assertGreater(new_generation, old_generation)
        self.assertIsNone(store())
        with self.assertRaises(RuntimeError):
            store.bind(SecurityContext(principal_id="previous-owner"), expected_generation=old_generation)

    def test_required_unavailable_link_fact_fails_closed(self):
        resource = {
            "security": {
                "link_encryption": "not_required",
                "link_authentication": "required",
                "bonding": "not_required",
                "application_authorization": "public",
            }
        }
        with self.assertRaises(SecurityPolicyError) as raised:
            ResourceSecurityPolicy().authorize(
                resource, "read",
                SecurityContext(link_encrypted=True, link_authenticated=False),
            )
        self.assertEqual(raised.exception.code, 0x0402)

    def test_bonding_is_independent_from_encryption_and_authentication(self):
        resource = {
            "security": {
                "link_encryption": "required",
                "link_authentication": "required",
                "bonding": "required",
                "application_authorization": "public",
            }
        }
        with self.assertRaises(SecurityPolicyError) as raised:
            ResourceSecurityPolicy().authorize(
                resource, "read",
                SecurityContext(link_encrypted=True, link_authenticated=True, bonded=False),
            )
        self.assertEqual(raised.exception.code, 0x0406)


if __name__ == "__main__":
    unittest.main()
