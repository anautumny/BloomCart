"""Integration tests against isolated Firebase emulators, never a live project.

Run with the command in docs/FIREBASE.md. Ordinary test discovery skips these
unless both emulator hosts and a demo-* project are explicitly configured.
"""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import os
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode
import unittest
from unittest.mock import patch
from uuid import uuid4
from component_cases import ComponentInventoryCases
from gift_cases import GiftCases
from direct_cases import DirectCheckoutCases
from cart_selection_cases import SelectedCartCases
from quantity_cases import ArrangementQuantityCases

from firebase_admin import auth
from google.api_core.exceptions import Aborted
import httpx

from bloomcart.config import settings
from bloomcart.backend.persistence.firebase_store import FirebaseStore
from bloomcart.backend.live import ChangeFeed
from bloomcart.domain.errors import Conflict, Forbidden, StorageUnavailable, Unauthorized, ValidationError, LoginLimited


EMULATORS = bool(os.environ.get("FIREBASE_AUTH_EMULATOR_HOST") and os.environ.get("FIRESTORE_EMULATOR_HOST"))


class FirebaseFailureTests(unittest.TestCase):
    def test_signed_tokens_tolerate_tiny_clock_drift_but_keep_security_checks(self):
        from datetime import datetime, timezone
        import firebase_admin
        from firebase_admin import credentials
        from google.auth import crypt, jwt
        from google.auth.credentials import AnonymousCredentials
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import rsa

        class TestCredential(credentials.Base):
            def get_credential(self):
                return AnonymousCredentials()

        now, project = 1_800_000_000, "demo-clock-check"
        private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        pem = private.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                    serialization.NoEncryption())
        public = private.public_key().public_bytes(serialization.Encoding.PEM,
                                                   serialization.PublicFormat.SubjectPublicKeyInfo)
        signer = crypt.RSASigner.from_string(pem, key_id="test-key")
        app = firebase_admin.initialize_app(TestCredential(), {"projectId": project}, name=uuid4().hex)
        self.addCleanup(firebase_admin.delete_app, app)
        store = FirebaseStore(clock=lambda: now)
        store._app = app
        user = auth.UserRecord({"localId": "test-user", "email": "mia@example.com",
                                "emailVerified": True, "validSince": "0"})
        payload = {"sub": "test-user", "aud": project,
                   "iss": "https://securetoken.google.com/" + project,
                   "email": "mia@example.com", "email_verified": True,
                   "iat": now + 1, "exp": now + 3600, "auth_time": now + 1,
                   "firebase": {"sign_in_provider": "google.com"}}
        def token(**changes):
            return jwt.encode(signer, {**payload, **changes}).decode()

        with patch.dict(os.environ, {"FIREBASE_AUTH_EMULATOR_HOST": ""}), \
                patch("google.auth._helpers.utcnow", return_value=datetime.fromtimestamp(now, timezone.utc).replace(tzinfo=None)), \
                patch("google.oauth2.id_token._fetch_certs", return_value={"test-key": public.decode()}), \
                patch("firebase_admin._auth_client.Client.get_user", return_value=user):
            recent = token()
            # Reproduce the live one-second failure using a real signed JWT.
            with self.assertRaises(auth.InvalidIdTokenError):
                auth.verify_id_token(recent, app=app, check_revoked=True)
            self.assertEqual(store._token_account(recent, "user")[1].uid, user.uid)
            for invalid in (token(iat=now + 6), token(iat=now - 3600, exp=now - 6)):
                with self.assertRaises(Unauthorized):
                    store._token_account(invalid, "user")
            with self.assertRaises(Unauthorized):
                store._token_account(recent, "admin")
            parts = recent.split(".")
            parts[2] = ("A" if parts[2][0] != "A" else "B") + parts[2][1:]
            with self.assertRaises(Unauthorized):
                store._token_account(".".join(parts), "user")
            revoked = auth.UserRecord({"localId": user.uid, "email": user.email,
                                       "emailVerified": True, "validSince": str(now + 10)})
            with patch("firebase_admin._auth_client.Client.get_user", return_value=revoked):
                with self.assertRaises(Unauthorized):
                    store._token_account(recent, "user")

    def test_certificate_outage_is_retryable_instead_of_invalid_credentials(self):
        from unittest.mock import Mock
        store = FirebaseStore()
        store._app = Mock()
        error = auth.CertificateFetchError("Certificate request timed out", cause=TimeoutError())
        with patch("bloomcart.backend.persistence.firebase_store.auth.verify_id_token", side_effect=error):
            with self.assertRaises(StorageUnavailable):
                store._token_account("test-firebase-id-token", "user")

    def test_exhausted_transaction_retries_are_reported_as_retryable_storage_failure(self):
        store = FirebaseStore()
        from unittest.mock import Mock
        store._db = Mock()
        exhausted = ValueError("Failed to commit transaction in 5 attempts.")
        exhausted.__cause__ = Aborted("Transaction conflict")
        with patch("bloomcart.backend.persistence.firebase_store.firestore.transactional", return_value=Mock(side_effect=exhausted)):
            with self.assertRaises(StorageUnavailable):
                store._run(lambda tx: None)


@unittest.skipUnless(EMULATORS, "Requires Auth and Firestore emulators; see docs/FIREBASE.md")
class FirebaseIntegrationTests(ArrangementQuantityCases, SelectedCartCases, DirectCheckoutCases, ComponentInventoryCases, GiftCases, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        project = os.environ.get("FIREBASE_PROJECT_ID", "demo-bloomcart")
        if not project.startswith("demo-"):
            raise RuntimeError("Firebase tests require an isolated demo-* project.")
        cls.project = project
        cls.config = patch.multiple(settings, FIREBASE_PROJECT_ID=project,
                                    FIREBASE_API_KEY="emulator-key", FIRESTORE_DATABASE="(default)", FIREBASE_HISTORY_INDEXED=True)
        cls.config.start()
        cls.addClassCleanup(cls.config.stop)

    def setUp(self):
        fs_host = os.environ["FIRESTORE_EMULATOR_HOST"]
        auth_host = os.environ["FIREBASE_AUTH_EMULATOR_HOST"]
        # Destructive resets are restricted to the explicitly selected demo project.
        for url in (
            f"http://{fs_host}/emulator/v1/projects/{self.project}/databases/(default)/documents",
            f"http://{auth_host}/emulator/v1/projects/{self.project}/accounts",
        ):
            httpx.delete(url, timeout=20).raise_for_status()
        self.store = FirebaseStore(ChangeFeed())
        self.store.db.document("system/app/metadata/layout").set({"version": 2})
        self.assertTrue(self.store.seed_catalog())
        self.payload = {"name": "Mia Bloom", "email": "mia@example.com", "username": "mia_bloom", "password": "Flower12!",
                        "password_confirmation": "Flower12!", "role": "admin"}
        self.token, self.user = self.register_user(self.payload)


    def register_user(self, payload):
        return self.store.register(payload)

    def other_user(self):
        return self.register_user({**self.payload, "email": f"{uuid4().hex}@example.com", "username": uuid4().hex[:24]})

    def test_signup_and_shared_login_do_not_require_email_confirmation_and_keep_roles(self):
        self.assertFalse(auth.get_user(self.user.id, app=self.store.app).email_verified)
        self.assertEqual(self.store.whoami(self.token).role, "user")
        self.assertEqual(self.store.login(self.payload["username"], self.payload["password"])[1].role, "user")
        admin_token = self.inventory_admin()
        admin_identity = self.store.whoami(admin_token)
        self.assertEqual(self.store.login(admin_identity.email, self.payload["password"])[1].role, "admin")
        with self.assertRaises(Forbidden):
            self.store.snapshot(self.token, "admin")
        with self.assertRaises(Unauthorized):
            self.store.login(self.payload["email"], self.payload["password"], "admin")
        codes = httpx.get(f"http://{os.environ['FIREBASE_AUTH_EMULATOR_HOST']}/emulator/v1/projects/{self.project}/oobCodes").json()
        self.assertEqual(codes.get("oobCodes", []), [])

    def inventory_admin(self):
        if not hasattr(self, "_inventory_admin"):
            _, identity = self.other_user()
            auth.set_custom_user_claims(identity.id, {"admin": True}, app=self.store.app)
            self._inventory_admin = self.store.login(identity.email, self.payload["password"], "admin")[0]
        return self._inventory_admin





    def admin(self):
        auth.set_custom_user_claims(self.user.id, {"admin": True}, app=self.store.app)
        return self.store.login(self.payload["email"], self.payload["password"], "admin")[0]


    def test_username_login_uniqueness_and_duplicate_signup_cleanup(self):
        token, identity = self.store.login(" MIA_BLOOM ", self.payload["password"], "user")
        self.assertEqual(identity.id, self.user.id)
        self.assertEqual(self.store.whoami(token).username, "mia_bloom")
        with self.assertRaises(ValidationError) as error:
            self.store.register({**self.payload, "username": "MIA_BLOOM", "email": "collision@example.com"})
        self.assertIn("username", error.exception.errors)
        with self.assertRaises(auth.UserNotFoundError):
            auth.get_user_by_email("collision@example.com", app=self.store.app)
        with self.assertRaises(Unauthorized):
            self.store.login("unknown_username", self.payload["password"], "user")





    def test_signup_login_claims_and_wrong_role_routes(self):
        self.assertEqual(self.user.role, "user")
        self.assertEqual(self.store.whoami(self.token).name, "Mia Bloom")
        with self.assertRaises(Forbidden):
            self.store.snapshot(self.token, "admin")
        with self.assertRaises(Unauthorized):
            self.store.login(self.payload["email"], "wrong-password", "user")
        with self.assertRaises(Unauthorized):
            self.store.login(self.payload["email"], self.payload["password"], "admin")
        token, identity = self.store.login(" MIA@EXAMPLE.COM ", self.payload["password"], "user")
        self.assertEqual(identity.id, self.user.id)
        self.assertEqual(self.store.whoami(token).id, self.user.id)
        with self.assertRaises(ValidationError):
            self.store.register(self.payload)

    def test_logout_expiry_disable_and_revocation(self):
        digest = sha256(self.token.encode()).hexdigest()
        record = self.store._ref("sessions", digest).get().to_dict()
        self.assertNotIn(self.token, str(record))
        self.assertNotIn(self.payload["password"], str(record))
        self.store._ref("sessions", digest).update({"expires_at": 0})
        with self.assertRaises(Unauthorized):
            self.store.whoami(self.token)
        token, _ = self.store.login(self.payload["email"], self.payload["password"], "user")
        self.store.logout(token)
        with self.assertRaises(Unauthorized):
            self.store.whoami(token)
        token, _ = self.store.login(self.payload["email"], self.payload["password"], "user")
        auth.update_user(self.user.id, disabled=True, app=self.store.app)
        with self.assertRaises(Unauthorized):
            self.store.whoami(token)
        auth.update_user(self.user.id, disabled=False, app=self.store.app)
        # Backdate issue time to avoid timestamp rounding at the same second.
        self.store._ref("sessions", sha256(token.encode()).hexdigest()).update({"issued_at": 1})
        auth.revoke_refresh_tokens(self.user.id, app=self.store.app)
        with self.assertRaises(Unauthorized):
            self.store.whoami(token)


    def test_admin_crud_version_checks_and_seed_preserves_changes(self):
        with self.assertRaises(Forbidden):
            self.store.create_product(self.token, {})
        admin = self.admin()
        payload = {"name": "Test Rose", "category": "Bouquets", "description": "A bouquet",
                   "price": "12.50", "stock": "5", "art": "rose"}
        product_id = self.store.create_product(admin, payload)
        self.store.update_product(admin, product_id, 1, {**payload, "stock": "3"})
        with self.assertRaises(Conflict):
            self.store.update_product(admin, product_id, 1, payload)
        self.store.archive_product(admin, product_id, 2, True)
        self.assertEqual(self.store.snapshot(admin, "admin", archived=True)["products"][0]["id"], product_id)
        self.assertFalse(self.store.seed_catalog())
        self.assertEqual(self.store._ref("products", product_id).get().to_dict()["stock"], 3)
        auth.set_custom_user_claims(self.user.id, {}, app=self.store.app)
        with self.assertRaises(Forbidden):
            self.store.create_product(admin, payload)

    def test_cart_arrangements_ownership_and_shared_stock(self):
        self.store.change_cart(self.token, 6, 1, "rose")
        self.store.change_cart(self.token, 6, 1, "ivory")
        self.store.change_cart(self.token, 6, 1, "ivory")
        with self.assertRaises(Conflict):
            self.store.change_cart(self.token, 6, 1, "rose")
        snapshot = self.store.snapshot(self.token, "user")
        self.assertEqual(snapshot["cart_count"], 3)
        self.assertEqual(len(snapshot["cart"]), 2)
        other, _ = self.other_user()
        line = next(x["line_id"] for x in snapshot["cart"] if x["quantity"] == 1)
        with self.assertRaises(Conflict):
            self.store.change_cart_line(other, line, 1)
        self.store.remove_cart_line(other, line)
        self.assertEqual(self.store.snapshot(self.token, "user")["cart_count"], 3)
        double_line = next(x["line_id"] for x in snapshot["cart"] if x["quantity"] == 2)
        self.store.change_cart_line(self.token, double_line, -1)
        self.assertEqual(self.store.snapshot(self.token, "user")["cart_count"], 2)
        self.store.remove_cart_line(self.token, line)
        self.assertEqual(self.store.snapshot(self.token, "user")["cart_count"], 1)

    def test_checkout_is_atomic_idempotent_and_preserves_receipt_history(self):
        self.store.change_cart(self.token, 1, 1)
        before = self.store.snapshot(self.token, "user")
        request = uuid4().hex
        first = self.store.checkout(self.token, request, before["cart_quote"])
        second = self.store.checkout(self.token, request, before["cart_quote"])
        self.assertEqual(first, second)
        after = self.store.snapshot(self.token, "user")
        self.assertEqual(after["cart_count"], 0)
        self.assertEqual(after["last_order_id"], first["id"])
        self.assertEqual(self.store.product_detail(self.token, 1)["stock"], 7)
        other, _ = self.other_user()
        with self.assertRaises(Conflict):
            self.store.receipt(other, first["id"])
        self.store._ref("products", 1).update({"name": "Renamed", "price_cents": 1})
        self.assertEqual(self.store.receipt(self.token, first["id"]), first)
        admin = self.admin()
        dashboard = self.store.snapshot(admin, "admin")
        self.assertEqual(dashboard["order_count"], 1)
        self.assertEqual(dashboard["orders"][0], first)

    def test_stale_quote_preserves_cart_and_stock(self):
        self.store.change_cart(self.token, 1, 1)
        before = self.store.snapshot(self.token, "user")
        self.store._ref("products", 1).update({"price_cents": 100})
        with self.assertRaises(Conflict):
            self.store.checkout(self.token, uuid4().hex, before["cart_quote"])
        after = self.store.snapshot(self.token, "user")
        self.assertEqual(after["cart_count"], 1)
        self.assertEqual(self.store.product_detail(self.token, 1)["stock"], 8)
        self.assertEqual(list(self.store.db.collection("orders").stream()), [])

    def test_concurrent_checkouts_cannot_oversell(self):
        self.store._ref("products", 1).update({"stock": 1})
        other, _ = self.other_user()
        tokens = [self.token, other]
        quotes = []
        for token in tokens:
            self.store.change_cart(token, 1, 1)
            quotes.append(self.store.snapshot(token, "user")["cart_quote"])
        def checkout(args):
            token, quote = args
            try:
                return self.store.checkout(token, uuid4().hex, quote)
            except Conflict:
                return None
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(checkout, zip(tokens, quotes)))
        self.assertEqual(sum(result is not None for result in results), 1)
        self.assertEqual(self.store.product_detail(self.token, 1)["stock"], 0)
        self.assertEqual(sum(self.store.snapshot(token, "user")["cart_count"] for token in tokens), 1)

    def test_concurrent_retries_create_one_order(self):
        self.store.change_cart(self.token, 1, 1)
        quote = self.store.snapshot(self.token, "user")["cart_quote"]
        request = uuid4().hex
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.store.checkout(self.token, request, quote), range(2)))
        self.assertEqual(results[0], results[1])
        self.assertEqual(self.store.product_detail(self.token, 1)["stock"], 7)
        self.assertEqual(len(list(self.store.db.collection("orders").stream())), 1)

    def test_order_history_scopes_by_uid_sorts_and_pages_existing_orders(self):
        self.assertEqual(self.store.order_history(self.token)["orders"], [])
        self.store.change_cart(self.token, 1, 1)
        quote = self.store.snapshot(self.token, "user")["cart_quote"]
        receipt = self.store.checkout(self.token, uuid4().hex, quote)
        original = self.store._ref("orders", receipt["id"]).get().to_dict()
        other, other_user = self.other_user()
        batch = self.store.db.batch()
        for index in range(1, 13):
            batch.create(self.store._ref("orders", 1000 + index),
                         {**original, "id": 1000 + index, "created_at": original["created_at"] + index})
        batch.create(self.store._ref("orders", 999),
                     {**original, "id": 999, "user_id": other_user.id, "customer": "Other customer",
                      "created_at": original["created_at"] + 500})
        batch.commit()
        self.store.change_cart(self.token, 2, 1)
        with patch.object(self.store, "_fetch_history_page", wraps=self.store._fetch_history_page) as fetch:
            first = self.store.order_history(self.token)
            second = self.store.order_history(self.token, 2)
            self.store.order_history(self.token)
            self.store.order_history(self.token, 2)
            self.assertEqual(fetch.call_count, 2, "Cached pages must not re-read historical orders.")
            self.assertIsNotNone(fetch.call_args_list[1].args[1], "Page two must use a cursor.")
        self.assertEqual((first["total"], first["pages"], first["cart_count"]), (13, 2, 1))
        self.assertEqual([row["id"] for row in first["orders"]], list(range(1012, 1000, -1)))
        self.assertEqual(second["orders"], [receipt])
        self.assertEqual(self.store.order_history(self.token, 999)["page"], 2)
        self.assertEqual([row["id"] for row in self.store.order_history(other)["orders"]], [999])
        with patch.object(settings, "FIREBASE_HISTORY_INDEXED", False):
            with patch.object(self.store.db, "collection", wraps=self.store.db.collection) as collection:
                fallback_first = self.store.order_history(self.token)
                fallback_second = self.store.order_history(self.token, 2)
                self.store.order_history(self.token)
            self.assertEqual(fallback_first["orders"], first["orders"])
            self.assertEqual(fallback_second["orders"], second["orders"])
            order_queries = [call for call in collection.call_args_list if call.args == ("orders",)]
            self.assertEqual(len(order_queries), 1, "Fallback should reuse one owner-scoped order query.")
        self.assertEqual(self.store.receipt(self.token, 1012)["summary"], receipt["summary"])
        with self.assertRaises(Conflict):
            self.store.receipt(other, 1012)
        with self.assertRaises(Unauthorized):
            self.store.order_history("forged-session-token")
        with self.assertRaises(Forbidden):
            self.store.order_history(self.admin())

    def test_catalog_query_is_shared_and_checkout_invalidates_cached_stock(self):
        other, _ = self.other_user()
        with patch.object(self.store, "_fetch_catalog", wraps=self.store._fetch_catalog) as query:
            self.store.snapshot(self.token, "user")
            self.store.snapshot(other, "user")
            self.store.change_cart(self.token, 1, 1)
            before = self.store.snapshot(self.token, "user")
            self.assertEqual(query.call_count, 1, "Three views should share one catalog query.")
            self.assertEqual(self.store.snapshot(other, "user")["cart_count"], 0)
            self.store.checkout(self.token, uuid4().hex, before["cart_quote"])
            after = self.store.snapshot(other, "user")
            self.assertEqual(query.call_count, 2, "A committed checkout must invalidate shared stock.")
            self.assertEqual(next(row for row in after["products"] if row["id"] == 1)["stock"], 7)
            auth.update_user(self.user.id, disabled=True, app=self.store.app)
            with self.assertRaises(Unauthorized):
                self.store.snapshot(self.token, "user")

    def test_noop_cart_profile_and_inventory_updates_do_not_write(self):
        self.store.remove_cart_line(self.token, 123456)
        self.assertFalse(self.store._cart_ref(self.user.id).get().exists)
        self.store.change_cart(self.token, 1, 1)
        cart = self.store._cart_ref(self.user.id).get()
        revision = self.store.feed.revision
        self.store.remove_cart_line(self.token, 123456)
        self.assertEqual(self.store._cart_ref(self.user.id).get().update_time, cart.update_time)
        self.assertEqual(self.store.feed.revision, revision)
        profile_ref = self.store._ref("profiles", self.user.id)
        profile = profile_ref.get()
        self.store._claim_username(self.user.id, "mia_bloom", complete=True)
        self.assertEqual(profile_ref.get().update_time, profile.update_time)
        admin = self.admin()
        ref = self.store._ref("products", 1)
        original = ref.get()
        row = original.to_dict()
        self.store.update_product(admin, 1, row["version"], {**row, "price": str(row["price_cents"] / 100)})
        self.store.archive_product(admin, 1, row["version"], False)
        self.assertEqual(ref.get().update_time, original.update_time)

    def test_firestore_profile_shows_email_and_hash_but_snapshot_never_exposes_credentials(self):
        from bloomcart.backend.security import verify_password
        profile = self.store._ref("profiles", self.user.id).get().to_dict()
        self.assertEqual(profile["email"], self.payload["email"])
        self.assertEqual(profile["username"], self.payload["username"])
        self.assertEqual(profile["role"], "user")
        self.assertEqual(profile["password_hash_algorithm"], "pbkdf2_sha256")
        self.assertTrue(verify_password(self.payload["password"], profile["password_hash"]))
        self.assertNotIn(profile["password_hash"], str(self.store.snapshot(self.token, "user")))
        self.assertNotIn("password_hash", str(self.store.snapshot(self.token, "user")))
        index = self.store._ref("usernames", self.payload["username"]).get().to_dict()
        self.assertEqual(index, {"uid": self.user.id})

    def test_password_login_syncs_hash_only_when_credentials_change(self):
        from bloomcart.backend.security import verify_password
        ref = self.store._ref("profiles", self.user.id)
        original = ref.get()
        self.store.login(self.payload["email"], self.payload["password"])
        self.assertEqual(ref.get().update_time, original.update_time)
        with self.assertRaises(Unauthorized):
            self.store.login(self.payload["email"], "wrong-password")
        self.assertEqual(ref.get().update_time, original.update_time)
        auth.update_user(self.user.id, password="ChangedPassword12!", app=self.store.app)
        self.store.login(self.payload["email"], "ChangedPassword12!")
        updated = ref.get().to_dict()
        self.assertTrue(verify_password("ChangedPassword12!", updated["password_hash"]))
        self.assertFalse(verify_password(self.payload["password"], updated["password_hash"]))

    def test_maintenance_has_backup_preserves_active_data_and_supports_checked_restore(self):
        from bloomcart.backend.cli.firebase_maintenance import build_plan, apply_plan, restore_backup
        ref = self.store._ref("profiles", self.user.id)
        profile = ref.get().to_dict()
        legacy = {key: profile[key] for key in ("name", "email", "username", "role", "password_hash", "setup_complete")}
        ref.set(legacy)
        expired = self.store._ref("sessions", "expired-test-session")
        expired.set({"uid": self.user.id, "expires_at": self.store.clock() - 10})
        verification = self.store._ref("verification_requests", self.user.id)
        verification.set({"last_sent_at": self.store.clock()})
        actions = build_plan(self.store, prune_expired=True)
        with TemporaryDirectory() as directory, patch("bloomcart.backend.cli.firebase_maintenance.settings.ROOT", Path(directory)):
            backup = apply_plan(self.store, actions)
            self.assertTrue(backup.is_file())
            self.assertNotIn(self.payload["password"], backup.read_text())
            self.assertFalse(expired.get().exists)
            self.assertTrue(verification.get().exists)
            self.assertEqual(self.store.whoami(self.token).id, self.user.id)
            self.assertEqual(ref.get().to_dict()["password_hash"], legacy["password_hash"])
            self.assertEqual(build_plan(self.store, prune_expired=True), [])
            restore_backup(self.store, backup)
        self.assertEqual(ref.get().to_dict(), legacy)
        self.assertTrue(expired.get().exists)

    def test_maintenance_aborts_if_a_reviewed_profile_changes(self):
        from bloomcart.backend.cli.firebase_maintenance import build_plan, commit_plan
        ref = self.store._ref("profiles", self.user.id)
        profile = ref.get().to_dict()
        profile.pop("schema_version")
        ref.set(profile)
        expired = self.store._ref("sessions", "expired-test-session")
        expired.set({"uid": self.user.id, "expires_at": self.store.clock() - 10})
        actions = build_plan(self.store, prune_expired=True)
        ref.update({"name": "Changed in another window"})
        with self.assertRaises(Conflict):
            commit_plan(self.store, actions)
        self.assertTrue(expired.get().exists)
        self.assertEqual(ref.get().to_dict()["name"], "Changed in another window")

    def test_catalog_cache_expires_for_external_edits_and_history_invalidates_on_checkout(self):
        now = [0]
        self.store._reads.clock = lambda: now[0]
        original = self.store.snapshot(self.token, "user")["products"][0]["name"]
        self.store._ref("products", 1).update({"name": "External edit"})
        self.assertEqual(self.store.snapshot(self.token, "user")["products"][0]["name"], original)
        now[0] = 61
        self.assertEqual(self.store.snapshot(self.token, "user")["products"][0]["name"], "External edit")
        self.assertEqual(self.store.order_history(self.token)["total"], 0)
        with patch.object(settings, "FIREBASE_HISTORY_INDEXED", False):
            self.assertEqual(self.store.order_history(self.token)["total"], 0)
        self.store.change_cart(self.token, 1, 1)
        quote = self.store.snapshot(self.token, "user")["cart_quote"]
        self.store.checkout(self.token, uuid4().hex, quote)
        self.assertEqual(self.store.order_history(self.token)["total"], 1)
        with patch.object(settings, "FIREBASE_HISTORY_INDEXED", False):
            self.assertEqual(self.store.order_history(self.token)["total"], 1)

    def test_browser_cannot_read_or_write_firestore(self):
        host = os.environ["FIRESTORE_EMULATOR_HOST"]
        base = f"http://{host}/v1/projects/{self.project}/databases/(default)/documents"
        for collection in ("products", "orders", "users", "gifts", "system/auth/sessions", "system/auth/usernames",
                           "system/inventory/components", "system/checkout/requests", f"users/{self.user.id}/private"):
            response = httpx.get(f"{base}/{collection}", timeout=5)
            self.assertEqual(response.status_code, 403, response.text)
        response = httpx.patch(f"{base}/products/1", json={"fields": {"stock": {"integerValue": "1000"}}}, timeout=5)
        self.assertEqual(response.status_code, 403)
