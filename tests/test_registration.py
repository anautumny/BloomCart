"""Registration persistence, validation, and role-safety checks."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from bloomcart.backend.live import ChangeFeed
from bloomcart.backend.persistence.sqlite_store import Store
from bloomcart.domain.errors import ValidationError, Unauthorized, Forbidden

class RegistrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = Store(Path(self.temp.name) / "signup.sqlite3", ChangeFeed())
        self.store.initialize()
        self.payload = {"name": "Mia Bloom", "email": "mia@example.com", "username": "mia_bloom",
                        "password": "Flower12", "password_confirmation": "Flower12"}

    def test_signup_persists_hashed_account_session_and_always_assigns_user(self):
        token, identity = self.store.register({**self.payload, "role": "admin", "user_id": 1})
        self.assertEqual(identity.role, "user")
        self.assertEqual(self.store.whoami(token), identity)
        with self.store.connection() as db:
            row = db.execute("SELECT * FROM users WHERE id=?", (identity.id,)).fetchone()
            self.assertNotEqual(row["password_hash"], self.payload["password"])
            self.assertEqual(row["role"], "user")
        self.store.initialize()
        _, restored = self.store.login(" MIA@EXAMPLE.COM ", "Flower12", "user")
        self.assertEqual(restored.id, identity.id)
        with self.assertRaises(Unauthorized):
            self.store.login("mia@example.com", "Flower12", "admin")
        with self.assertRaises(Forbidden):
            self.store.snapshot(token, "admin")

    def test_invalid_signup_has_field_errors_and_creates_no_account(self):
        cases = [
            ({"username": "ab"}, "username"), ({"username": "has space"}, "username"),
            ({"username": "has@email.com"}, "username"), ({"username": "x" * 25}, "username"),
            ({"name": ""}, "name"), ({"name": "x" * 81}, "name"),
            ({"email": "not-an-email"}, "email"), ({"email": "x @example.com"}, "email"),
            ({"password": "short", "password_confirmation": "short"}, "password"),
            ({"password": " " * 8, "password_confirmation": " " * 8}, "password"),
            ({"password_confirmation": "different"}, "password_confirmation"),
        ]
        for changes, field in cases:
            with self.subTest(field=field, changes=changes):
                with self.assertRaises(ValidationError) as raised:
                    self.store.register({**self.payload, **changes})
                self.assertIn(field, raised.exception.errors)
        with self.store.connection() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM users").fetchone()[0], 2)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0], 0)

    def test_duplicate_email_is_case_insensitive_and_never_overwrites_account(self):
        _, identity = self.store.register(self.payload)
        with self.assertRaises(ValidationError) as raised:
            self.store.register({**self.payload, "name": "Other person", "email": " MIA@EXAMPLE.COM "})
        self.assertIn("email", raised.exception.errors)
        with self.store.connection() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM users").fetchone()[0], 3)
            self.assertEqual(db.execute("SELECT name FROM users WHERE id=?", (identity.id,)).fetchone()[0], "Mia Bloom")
            self.assertEqual(db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0], 1)

    def test_admin_email_cannot_be_re_registered_or_overwritten(self):
        with self.assertRaises(ValidationError):
            self.store.register({**self.payload, "email": "ADMIN@BLOOMCART.LOCAL", "role": "admin"})
        _, identity = self.store.login("admin@bloomcart.local", "AdminBloom!2026", "admin")
        self.assertEqual(identity.role, "admin")

    def test_username_login_is_case_insensitive_and_unique(self):
        _, identity = self.store.register(self.payload)
        token, signed_in = self.store.login(" MIA_BLOOM ", self.payload["password"], "user")
        self.assertEqual(self.store.whoami(token), signed_in)
        self.assertEqual(signed_in.id, identity.id)
        with self.assertRaises(ValidationError) as error:
            self.store.register({**self.payload, "email": "other@example.com", "username": "MIA_BLOOM"})
        self.assertIn("username", error.exception.errors)
        with self.assertRaises(Unauthorized):
            self.store.login("mia_bloom", "wrong-password", "user")

    def test_existing_accounts_get_persistent_usernames_without_resetting_passwords(self):
        self.store.initialize()
        _, admin = self.store.login("ADMIN", "AdminBloom!2026", "admin")
        _, customer = self.store.login("USER", "UserBloom!2026", "user")
        self.assertEqual(admin.username, "admin")
        self.assertEqual(customer.username, "user")

    def test_simultaneous_signup_with_same_email_creates_only_one_account(self):
        def register():
            try:
                self.store.register(self.payload)
                return "created"
            except ValidationError:
                return "duplicate"
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: register(), range(2)))
        self.assertCountEqual(results, ["created", "duplicate"])
        with self.store.connection() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM users WHERE email=?", (self.payload["email"],)).fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0], 1)

if __name__ == "__main__":
    unittest.main()
