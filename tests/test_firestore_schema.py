"""Stable physical paths and migration boundaries for organized Firestore data."""
import unittest
from bloomcart.backend.persistence.firestore_schema import collection_path, document_path
from bloomcart.backend.cli.firebase_layout import _validate_plan, LEGACY_COLLECTIONS
from bloomcart.domain.errors import Conflict


class FirestoreSchemaTests(unittest.TestCase):
    def test_organized_paths_group_account_and_system_records(self):
        self.assertEqual(document_path("profiles", "uid", "organized"), "users/uid")
        self.assertEqual(document_path("carts", "uid", "organized"), "users/uid/private/cart")
        self.assertEqual(document_path("usernames", "customer", "organized"), "system/auth/usernames/customer")
        self.assertEqual(collection_path("component_stock", "organized"), "system/inventory/components")
        self.assertEqual(document_path("checkout_requests", "key", "organized"), "system/checkout/requests/key")
        for collection in ("orders", "products", "gifts"):
            self.assertEqual(document_path(collection, "id", "organized"), f"{collection}/id")

    def test_legacy_compatibility_and_invalid_identifiers(self):
        self.assertEqual(document_path("profiles", "uid", "legacy"), "profiles/uid")
        self.assertEqual(document_path("carts", "uid", "legacy"), "carts/uid")
        for identifier in ("", "uid/subpath"):
            with self.assertRaises(Conflict):
                document_path("profiles", identifier, "organized")
        with self.assertRaises(Conflict):
            collection_path("profiles", "unknown")

    def test_migration_rejects_business_record_changes(self):
        plan = {"sources": {name: {} for name in LEGACY_COLLECTIONS},
            "actions": [{"path": "orders/id", "before": {}, "after": None}]}
        with self.assertRaises(Conflict):
            _validate_plan(plan)
