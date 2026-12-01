"""Private profile schema and safe, bounded maintenance planning."""
from datetime import datetime, timezone
import unittest
from bloomcart.backend.account_profiles import is_password_hash, profile_document
from bloomcart.backend.cli.firebase_maintenance import plan_documents, summary, _validate_actions, _json_value, _from_json
from bloomcart.domain.errors import Conflict
from bloomcart.domain.models import Identity
from bloomcart.backend.security import hash_password, verify_password


class AccountProfileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.encoded = hash_password("PrivatePassword12!")

    def setUp(self):
        self.identity = Identity("user-id", "Customer", "User@Example.com", "user", "customer")

    def test_private_profile_has_email_username_real_hash_and_truthful_algorithm(self):
        profile = profile_document(self.identity, {}, 1000, password="PrivatePassword12!")
        self.assertEqual(profile["email"], "user@example.com")
        self.assertEqual(profile["username"], "customer")
        self.assertEqual(profile["role"], "user")
        self.assertTrue(is_password_hash(profile["password_hash"]))
        self.assertTrue(verify_password("PrivatePassword12!", profile["password_hash"]))
        self.assertEqual(profile["password_hash_algorithm"], "pbkdf2_sha256")
        self.assertNotIn("PrivatePassword12!", str(profile))

    def test_migration_keeps_existing_hash_and_repeat_sync_does_not_change_timestamp(self):
        previous = {"name": "Customer", "email": "user@example.com", "username": "customer", "role": "user",
            "setup_complete": True, "password_hash": self.encoded}
        first = profile_document(self.identity, previous, 1000, created_at=500)
        second = profile_document(self.identity, first, 2000, password="PrivatePassword12!")
        self.assertEqual(first, second)
        self.assertEqual(first["password_hash"], self.encoded)
        self.assertEqual(first["created_at"], datetime.fromtimestamp(500, timezone.utc))

    def test_missing_password_cannot_be_replaced_by_a_fake_hash(self):
        profile = profile_document(self.identity, {"password_hash": "REDACTED"}, 1000)
        self.assertNotIn("password_hash", profile)
        self.assertNotIn("password_hash_algorithm", profile)
        self.assertFalse(is_password_hash("password"))

    def test_plan_preserves_active_sessions_and_business_records_and_keeps_username_index(self):
        profile = {"username": "customer", "setup_complete": True, "password_hash": self.encoded}
        account = {"name": "Customer", "email": "user@example.com", "role": "user", "created_at": 500}
        sessions = {"expired": {"expires_at": 900}, "active": {"expires_at": 1100}, "unknown": {"uid": "user-id"}}
        actions = plan_documents({"user-id": account}, {"user-id": profile}, {"customer": {"uid": "user-id"}}, sessions, {}, 1000)
        self.assertEqual(summary(actions), {"profiles_to_standardize": 1, "username_indexes_to_create": 0,
            "expired_sessions_to_remove": 1, "retired_verification_records_to_remove": 0})
        self.assertEqual({action["path"] for action in actions}, {"profiles/user-id", "sessions/expired"})
        self.assertEqual(actions[0]["after"]["password_hash"], self.encoded)

    def test_username_conflict_missing_hash_and_business_record_changes_are_rejected(self):
        account = {"name": "Customer", "email": "user@example.com", "role": "user"}
        profile = {"username": "customer", "password_hash": self.encoded}
        with self.assertRaises(Conflict):
            plan_documents({"user-id": account}, {"user-id": profile}, {"customer": {"uid": "another-id"}}, {}, {}, 1000)
        with self.assertRaises(Conflict):
            plan_documents({"user-id": account}, {"user-id": {"username": "customer"}}, {}, {}, {}, 1000)
        with self.assertRaises(Conflict):
            _validate_actions([{"path": "orders/order-id", "before": {}, "after": None}])

    def test_backup_preserves_timestamp_types(self):
        data = {"when": datetime.now(timezone.utc), "nested": [{"field": 1}]}
        self.assertEqual(_from_json(_json_value(data)), data)
