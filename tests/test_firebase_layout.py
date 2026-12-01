"""Transactional schema migration tests restricted to demo Firebase emulators."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import httpx

from bloomcart.config import settings
from bloomcart.backend.live import ChangeFeed
from bloomcart.backend.persistence.firebase_store import FirebaseStore
from bloomcart.backend.persistence.firestore_schema import LAYOUT_MARKER
from bloomcart.backend.cli.firebase_layout import build_layout_plan, apply_layout_plan, commit_layout_plan, LEGACY_COLLECTIONS
from bloomcart.domain.errors import Conflict

EMULATORS = bool(os.environ.get("FIREBASE_AUTH_EMULATOR_HOST") and os.environ.get("FIRESTORE_EMULATOR_HOST"))


@unittest.skipUnless(EMULATORS, "Requires isolated Firebase Auth/Firestore emulators")
class FirebaseLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.project = os.environ.get("FIREBASE_PROJECT_ID", "demo-bloomcart")
        if not cls.project.startswith("demo-"):
            raise RuntimeError("Migration tests require an isolated demo-* project.")
        config = patch.multiple(settings, FIREBASE_PROJECT_ID=cls.project,
            FIREBASE_API_KEY="emulator-key", FIRESTORE_DATABASE="(default)")
        config.start()
        cls.addClassCleanup(config.stop)

    def setUp(self):
        for url in (
            f"http://{os.environ['FIRESTORE_EMULATOR_HOST']}/emulator/v1/projects/{self.project}/databases/(default)/documents",
            f"http://{os.environ['FIREBASE_AUTH_EMULATOR_HOST']}/emulator/v1/projects/{self.project}/accounts",
        ):
            httpx.delete(url, timeout=20).raise_for_status()
        self.store = FirebaseStore(ChangeFeed())
        self.store.seed_catalog()
        self.password = "Flower12!"
        self.token, self.identity = self.store.register({"name": "Migration Customer", "email": "migration@example.com",
            "username": "migration_customer", "password": self.password, "password_confirmation": self.password})
        self.store.change_cart(self.token, 1, 1)
        self.store._ref("verification_requests", "retired").set({"last_sent_at": 1})
        self.store._ref("sessions", "expired").set({"uid": self.identity.id, "expires_at": 0})
        self.store.db.document("orders/history").set({"total_cents": 54900, "user_id": self.identity.id})
        self.store.db.document("gifts/shared-link").set({"active": True, "message": "A saved letter"})

    def test_layout_migration_preserves_auth_hash_cart_stock_receipt_and_gift_without_legacy_collections(self):
        profile = self.store._ref("profiles", self.identity.id).get().to_dict()
        cart = self.store._cart_ref(self.identity.id).get().to_dict()
        stocks = {d.id: d.to_dict() for d in self.store.db.collection("products").stream()}
        plan = build_layout_plan(self.store)
        with TemporaryDirectory() as directory, patch("bloomcart.backend.cli.firebase_maintenance.settings.ROOT", Path(directory)):
            backup = apply_layout_plan(self.store, plan, legacy_app_stopped=True)
            self.assertTrue(backup.is_file())
            self.assertNotIn(self.password, backup.read_text())
        self.assertEqual(self.store.data_layout, "organized")
        self.assertEqual(self.store._ref("profiles", self.identity.id).get().to_dict(), profile)
        self.assertEqual(self.store._cart_ref(self.identity.id).get().to_dict(), cart)
        self.assertEqual(self.store.whoami(self.token).id, self.identity.id)
        self.assertEqual(self.store.login("migration_customer", self.password)[1].id, self.identity.id)
        self.assertEqual({d.id: d.to_dict() for d in self.store.db.collection("products").stream()}, stocks)
        self.assertEqual(self.store.db.document("orders/history").get().to_dict()["total_cents"], 54900)
        self.assertTrue(self.store.db.document("gifts/shared-link").get().to_dict()["active"])
        self.assertEqual(set(c.id for c in self.store.db.collections()), {"users", "products", "orders", "gifts", "system"})
        for collection in LEGACY_COLLECTIONS:
            self.assertEqual(list(self.store.db.collection(collection).stream()), [])
        self.assertFalse(self.store._ref("sessions", "expired").get().exists)
        self.assertEqual(build_layout_plan(self.store)["actions"], [])
        fresh = FirebaseStore(ChangeFeed())
        self.assertEqual(fresh.data_layout, "organized")
        self.assertEqual(fresh.whoami(self.token).id, self.identity.id)

    def test_layout_apply_requires_stopped_apps_and_creates_no_marker_on_refusal(self):
        with self.assertRaises(Conflict):
            apply_layout_plan(self.store, build_layout_plan(self.store))
        self.assertFalse(self.store.db.document(LAYOUT_MARKER).get().exists)
        self.assertEqual(self.store.data_layout, "legacy")

    def test_layout_can_retire_the_old_hosted_release_for_exclusive_local_use(self):
        with TemporaryDirectory() as directory, patch("bloomcart.backend.cli.firebase_maintenance.settings.ROOT", Path(directory)):
            apply_layout_plan(self.store, build_layout_plan(self.store), legacy_app_retired=True)
        self.assertEqual(self.store.data_layout, "organized")
        self.assertEqual(self.store.whoami(self.token).id, self.identity.id)

    def test_layout_aborts_if_a_legacy_record_changes_or_appears_after_review(self):
        plan = build_layout_plan(self.store)
        self.store.db.document("carts/new-user").set({"lines": []})
        with self.assertRaises(Conflict):
            commit_layout_plan(self.store, plan)
        self.assertFalse(self.store.db.document(LAYOUT_MARKER).get().exists)
        self.assertTrue(self.store._ref("profiles", self.identity.id).get().exists)

    def test_layout_aborts_if_a_destination_changes_after_review(self):
        plan = build_layout_plan(self.store)
        self.store.db.document(f"users/{self.identity.id}").set({"name": "Concurrent edit"})
        with self.assertRaises(Conflict):
            commit_layout_plan(self.store, plan)
        self.assertTrue(self.store._ref("profiles", self.identity.id).get().exists)
        self.assertFalse(self.store.db.document(LAYOUT_MARKER).get().exists)

    def test_layout_plan_rejects_existing_conflicts_and_unmatched_carts(self):
        self.store.db.document(f"users/{self.identity.id}").set({"name": "Do not overwrite"})
        with self.assertRaises(Conflict):
            build_layout_plan(self.store)
        self.store.db.document(f"users/{self.identity.id}").delete()
        self.store.db.document("carts/unknown-account").set({"lines": []})
        with self.assertRaises(Conflict):
            build_layout_plan(self.store)
