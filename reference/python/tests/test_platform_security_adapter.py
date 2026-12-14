import json
import pathlib
import unittest
import threading

from udas_sdk import (
    DeviceModel, ResourceSecurityPolicy, SecurityContext, SecurityContextStore,
    SecurityPolicyError, PlatformSecurityAdapterManager,
)

ROOT = pathlib.Path(__file__).resolve().parents[3]
VECTORS = json.loads(
    (ROOT / "tests/vectors/platform-security-adapter.json").read_text(encoding="utf-8")
)["vectors"]


class PlatformSecurityAdapterContractTests(unittest.TestCase):
    def test_shared_vector_registry_is_complete_and_unique(self):
        ids = [item["id"] for item in VECTORS]
        self.assertEqual(len(ids), 13)
        self.assertEqual(len(set(ids)), len(ids))
        self.assertEqual(ids, [f"PSA-{index:03d}" for index in range(1, 14)])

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



class PlatformSecurityAdapterManagerTests(unittest.TestCase):
    def test_new_connection_and_trusted_refresh(self):
        manager = PlatformSecurityAdapterManager(
            lambda connection_id: SecurityContext(
                link_encrypted=True, principal_id=f"principal-{connection_id}"
            )
        )
        store = manager.on_connection_established("conn-1")
        provider = manager.provider_for("conn-1")
        self.assertIsNotNone(provider)
        self.assertFalse(provider().link_encrypted)
        self.assertTrue(manager.on_link_security_changed("conn-1"))
        self.assertTrue(provider().link_encrypted)
        self.assertEqual(provider().principal_id, "principal-conn-1")

    def test_missing_or_throwing_source_fails_closed(self):
        available = {"value": True}

        def source(_):
            if not available["value"]:
                return None
            return SecurityContext(link_encrypted=True)

        manager = PlatformSecurityAdapterManager(source)
        store = manager.on_connection_established("conn-1")
        self.assertTrue(manager.refresh("conn-1"))
        available["value"] = False
        self.assertFalse(manager.on_principal_authenticated("conn-1"))
        self.assertIsNone(store())
        throwing = PlatformSecurityAdapterManager(
            lambda _: (_ for _ in ()).throw(RuntimeError("platform unavailable"))
        )
        failed = throwing.on_connection_established("conn-2")
        self.assertFalse(throwing.refresh("conn-2"))
        self.assertIsNone(failed())

    def test_disconnect_invalidates_old_provider_and_reconnect_isolated(self):
        manager = PlatformSecurityAdapterManager(
            lambda _: SecurityContext(link_encrypted=True)
        )
        old_store = manager.on_connection_established("conn-1")
        self.assertTrue(manager.refresh("conn-1"))
        old_provider = manager.provider_for("conn-1")
        self.assertTrue(manager.on_disconnected("conn-1"))
        self.assertFalse(old_provider().link_encrypted)
        self.assertIsNone(manager.store_for("conn-1"))

        new_store = manager.on_connection_established("conn-1")
        self.assertIsNot(old_store, new_store)
        self.assertIsNone(new_store())
        self.assertEqual(manager.active_connection_count(), 1)

    def test_principal_revocation_invalidates_matching_connections(self):
        def source(connection_id):
            principal = "principal-A" if connection_id in ("a", "b") else "principal-B"
            return SecurityContext(link_encrypted=True, principal_id=principal)

        manager = PlatformSecurityAdapterManager(source)
        stores = {
            key: manager.on_connection_established(key)
            for key in ("a", "b", "c")
        }
        for key in stores:
            self.assertTrue(manager.refresh(key))
        self.assertEqual(manager.on_credential_revoked("principal-A"), 2)
        self.assertIsNone(stores["a"]())
        self.assertIsNone(stores["b"]())
        self.assertIsNotNone(stores["c"]())

    def test_ownership_change_and_factory_reset_invalidate_all(self):
        manager = PlatformSecurityAdapterManager(
            lambda _: SecurityContext(link_encrypted=True)
        )
        stores = [manager.on_connection_established(key) for key in ("a", "b")]
        for key in ("a", "b"):
            self.assertTrue(manager.refresh(key))
        self.assertEqual(manager.on_ownership_changed(), 2)
        self.assertTrue(all(store() is None for store in stores))
        for key in ("a", "b"):
            self.assertTrue(manager.refresh(key))
        self.assertEqual(manager.on_factory_reset(), 2)
        self.assertTrue(all(store() is None for store in stores))

    def test_disconnect_wins_against_late_source_snapshot(self):
        entered = threading.Event()
        release = threading.Event()

        def source(_):
            entered.set()
            self.assertTrue(release.wait(2))
            return SecurityContext(link_encrypted=True, principal_id="stale")

        manager = PlatformSecurityAdapterManager(source)
        store = manager.on_connection_established("race")
        result = []
        worker = threading.Thread(target=lambda: result.append(manager.refresh("race")))
        worker.start()
        self.assertTrue(entered.wait(2))
        self.assertTrue(manager.on_disconnected("race"))
        release.set()
        worker.join(2)
        self.assertEqual(result, [False])
        self.assertIsNone(store())

    def test_revocation_wins_before_principal_snapshot_is_bound(self):
        entered = threading.Event()
        release = threading.Event()

        def source(_):
            entered.set()
            self.assertTrue(release.wait(2))
            return SecurityContext(link_encrypted=True, principal_id="revoked")

        manager = PlatformSecurityAdapterManager(source)
        store = manager.on_connection_established("revocation-race")
        result = []
        worker = threading.Thread(target=lambda: result.append(manager.refresh("revocation-race")))
        worker.start()
        self.assertTrue(entered.wait(2))
        # The principal is not bound yet; the manager epoch must still cancel this bind.
        self.assertEqual(manager.on_credential_revoked("revoked"), 0)
        release.set()
        worker.join(2)
        self.assertEqual(result, [False])
        self.assertIsNone(store())


    def test_ownership_change_and_factory_reset_reject_in_flight_snapshots(self):
        for transition in ("ownership", "factory-reset"):
            entered = threading.Event()
            release = threading.Event()

            def source(_):
                entered.set()
                self.assertTrue(release.wait(2))
                return SecurityContext(link_encrypted=True, principal_id="old-owner")

            manager = PlatformSecurityAdapterManager(source)
            store = manager.on_connection_established("global-transition-race")
            result = []
            worker = threading.Thread(target=lambda: result.append(manager.refresh("global-transition-race")))
            worker.start()
            self.assertTrue(entered.wait(2))

            if transition == "ownership":
                self.assertEqual(manager.on_ownership_changed(), 1)
            else:
                self.assertEqual(manager.on_factory_reset(), 1)
            release.set()
            worker.join(2)

            self.assertEqual(result, [False])
            self.assertIsNone(store())



if __name__ == "__main__":
    unittest.main()
