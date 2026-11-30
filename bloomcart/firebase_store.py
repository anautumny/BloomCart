"""Firebase Auth identities and transactional Firestore persistence for Reflex.

Only the Python server holds Firebase credentials. Opaque application sessions
use HttpOnly cookies; browser-provided roles, prices, totals and user IDs are
never used as authorization.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from functools import wraps
from hashlib import sha256
import hmac
import json
import logging
import os
import re
import secrets
import random
from threading import Lock
from time import time, sleep

import firebase_admin
from firebase_admin import auth, credentials, firestore
from google.api_core.exceptions import Aborted, FailedPrecondition, GoogleAPICallError, RetryError
from google.auth.exceptions import GoogleAuthError
from google.auth.credentials import AnonymousCredentials
from google.cloud.firestore_v1.base_query import FieldFilter
import httpx

from bloomcart import settings
from bloomcart.art_catalog import (
    ARRANGEMENTS, COLORS, DEFAULT_COLORS, RIBBON_COLORS, WRAPS,
    arrangement_kind, arrangement_label, bouquet_image, wrap_image,
)
from bloomcart.live import LIVE
from bloomcart.read_cache import ReadCache
from bloomcart.inventory import apply_availability, demand, validate_quantities
from bloomcart.gifts import PAYMENTS, payment_label, purchased_flower, validate_gift, public_gift
from bloomcart.store import (
    select_cart_lines, selected_cart_summary,
    Conflict, Forbidden, Identity, LoginLimited, StorageUnavailable, Store,
    Unauthorized, ValidationError, money, validate_product, validate_registration,
    SEED_PRODUCTS, validate_username, EmailVerificationRequired, direct_item,
)

# Allow tiny differences between Google's clock and the backend's clock.
TOKEN_CLOCK_SKEW_SECONDS = 5


def available(method):
    """Translate infrastructure failures without leaking provider responses."""
    @wraps(method)
    def wrapped(*args, **kwargs):
        try:
            return method(*args, **kwargs)
        except (GoogleAPICallError, RetryError, GoogleAuthError,
                firebase_admin.exceptions.FirebaseError, httpx.HTTPError, OSError):
            raise StorageUnavailable("Firebase is temporarily unavailable. Please try again.") from None
    return wrapped


class FirebaseStore:
    def __init__(self, feed=LIVE, clock=time):
        self.feed, self.clock = feed, clock
        self._app = self._db = None
        self._lock = Lock()
        self._reads = ReadCache(ttl=settings.FIREBASE_READ_CACHE_SECONDS)
        self.refresh_interval = settings.FIREBASE_REFRESH_SECONDS

    def initialize(self):
        # Compilation and public pages need no network or service account. The
        # first protected request initializes the SDK. Seeding is always explicit.
        pass

    @property
    def app(self):
        with self._lock:
            if self._app is None:
                project = settings.FIREBASE_PROJECT_ID
                if not project or project == "your-project-id":
                    raise StorageUnavailable("Set FIREBASE_PROJECT_ID in .env.")
                try:
                    self._app = firebase_admin.get_app("bloomcart")
                except ValueError:
                    key_path = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "")
                    try:
                        credential = (credentials.Certificate(str(settings.ROOT / key_path))
                                      if key_path else credentials.ApplicationDefault())
                        self._app = firebase_admin.initialize_app(
                            credential, {"projectId": project, "httpTimeout": 15}, name="bloomcart")
                    except (ValueError, OSError, GoogleAuthError):
                        raise StorageUnavailable("Configure Firebase server credentials in .env.") from None
        return self._app

    @property
    def db(self):
        if self._db is None:
            if os.environ.get("FIRESTORE_EMULATOR_HOST"):
                self._db = firestore.Client(project=self.app.project_id,
                    credentials=AnonymousCredentials(), database=settings.FIRESTORE_DATABASE)
            else:
                self._db = firestore.client(app=self.app, database_id=settings.FIRESTORE_DATABASE)
        return self._db

    def _ref(self, collection, document):
        return self.db.collection(collection).document(str(document))

    def _read(self, ref, transaction=None):
        return ref.get(transaction=transaction, timeout=5).to_dict()

    def _run(self, callback):
        # The SDK retries commits immediately. A short jittered pause after an
        # exhausted batch lets a competing pessimistic transaction release locks.
        # Callbacks contain only reads and transactional writes, so replay is safe.
        for attempt in range(3):
            try:
                return firestore.transactional(callback)(self.db.transaction(max_attempts=5))
            except ValueError as error:
                if not isinstance(error.__cause__, Aborted):
                    raise
            except Aborted:
                pass
            if attempt < 2:
                sleep(random.uniform(0.05, 0.15) * (attempt + 1))
        raise StorageUnavailable("The store is busy. Please retry.") from None

    def _cart_ref(self, uid):
        return self._ref("carts", uid)

    def _fetch_catalog(self):
        return [doc.to_dict() for doc in self.db.collection("products").stream(timeout=5)]

    def _catalog_rows(self):
        return self._reads.remember(("catalog",), self._fetch_catalog)

    def _catalog_changed(self):
        self._reads.invalidate(("catalog",))
        self.feed.publish("catalog", "admin")

    def _invalidate_history(self, uid):
        for scope in ("history", "history_count", "history_cursor", "history_fallback"):
            self._reads.invalidate((scope, uid))

    def _admin_order_summary(self):
        def load():
            rows = [doc.to_dict() for doc in self.db.collection("orders").order_by(
                "created_at", direction=firestore.Query.DESCENDING).limit(20).stream(timeout=5)]
            count = self.db.collection("orders").count().get(timeout=5)[0][0].value
            return {"orders": [self._order(row) for row in rows], "order_count": int(count)}
        return self._reads.remember(("admin_orders",), load)

    def _component_config(self, tx=None):
        return self._read(self._ref("app_meta", "component_stock"), tx) or {"enabled": False, "version": 0}

    def _load_components(self, tx=None, keys=None, config=None):
        config = config if config is not None else self._component_config(tx)
        if keys is None:
            rows = {doc.id: doc.to_dict() for doc in self.db.collection("component_stock").stream(timeout=5)}
        elif config["enabled"]:
            rows = {key: self._read(self._ref("component_stock", key), tx) or {} for key in sorted(keys)}
        else:
            rows = {}
        return {"enabled": config["enabled"], "config_version": config["version"],
                "quantities": {key: row.get("stock", 0) for key, row in rows.items()},
                "versions": {key: row.get("version", 0) for key, row in rows.items()}}

    def _components(self):
        return self._reads.remember(("components",), self._load_components)

    @staticmethod
    def _component_demand(cart, products):
        if any(not products.get(line["product_id"]) for line in cart["lines"]):
            raise Conflict("A cart product is missing. Ask the administrator to restore it.")
        return demand([{**line, "flower_design": products[line["product_id"]]["art"],
                        "category": products[line["product_id"]]["category"]} for line in cart["lines"]])

    @available
    def set_component_stock(self, token, quantities, versions, enabled, config_version):
        def commit(tx):
            self._require(token, "admin", tx)
            try:
                values = validate_quantities(quantities)
            except ValueError as error:
                raise ValidationError({"components": str(error)}) from None
            config = self._component_config(tx)
            rows = {key: self._read(self._ref("component_stock", key), tx) or {} for key in sorted(values)}
            if (type(enabled) is not bool or type(config_version) is not int or not isinstance(versions, dict)
                    or config_version != config["version"] or any(
                        versions.get(key, 0) != rows[key].get("version", 0) for key in values)):
                raise Conflict("Customization stock changed. Reload quantities before saving.")
            changed = False
            for key, quantity in values.items():
                if quantity != rows[key].get("stock", 0):
                    tx.set(self._ref("component_stock", key), {"stock": quantity, "version": rows[key].get("version", 0) + 1})
                    changed = True
            if enabled != config["enabled"]:
                tx.set(self._ref("app_meta", "component_stock"), {"enabled": enabled, "version": config["version"] + 1})
                changed = True
            return changed
        if self._run(commit):
            self._reads.invalidate(("components",))
            self.feed.publish("catalog", "admin")

    @staticmethod
    def _id():
        # Existing Reflex components expect numeric IDs. Stay inside JS's exact range.
        return secrets.randbelow(2**52 - 1) + 1

    def _require(self, token, role=None, transaction=None):
        if not isinstance(token, str) or not 32 <= len(token) <= 128:
            raise Unauthorized
        session = self._read(self._ref("sessions", sha256(token.encode()).hexdigest()), transaction)
        if not session or session["expires_at"] <= self.clock():
            raise Unauthorized
        try:
            user = auth.get_user(session["uid"], app=self.app)
        except auth.UserNotFoundError:
            raise Unauthorized from None
        if not user.email_verified or user.disabled or user.tokens_valid_after_timestamp > session["issued_at"] * 1000:
            raise Unauthorized
        profile = self._read(self._ref("profiles", user.uid), transaction) or {}
        if profile.get("setup_complete") is False:
            raise Unauthorized
        actual_role = "admin" if (user.custom_claims or {}).get("admin") is True else "user"
        if role is not None and actual_role != role:
            raise Forbidden
        return Identity(user.uid, user.display_name or user.email or "Customer", user.email or "", actual_role, profile.get("username", ""))

    def _auth_request(self, operation, payload):
        api_key = settings.FIREBASE_API_KEY
        if not api_key or api_key == "your-web-api-key":
            raise StorageUnavailable("Set FIREBASE_API_KEY in .env.")
        # Fixed Google host; no user-controlled URL receives passwords.
        emulator = os.environ.get("FIREBASE_AUTH_EMULATOR_HOST")
        origin = f"http://{emulator}/identitytoolkit.googleapis.com" if emulator else "https://identitytoolkit.googleapis.com"
        response = httpx.post(f"{origin}/v1/accounts:{operation}", params={"key": api_key},
                              json=payload, timeout=6)
        try:
            data = response.json()
        except ValueError:
            raise StorageUnavailable from None
        if response.is_success:
            return data
        code = data.get("error", {}).get("message", "").split(" : ", 1)[0]
        if code in {"TOO_MANY_ATTEMPTS_TRY_LATER", "TOO_MANY_ATTEMPTS"} or response.status_code == 429:
            raise LoginLimited
        if code == "EMAIL_EXISTS" and operation == "signUp":
            raise ValidationError({"email": "An account with this email already exists. Log in instead."})
        if code in {"INVALID_EMAIL", "MISSING_PASSWORD"} and operation == "signUp":
            raise ValidationError({"email": "Enter a valid email address."})
        if code.startswith("WEAK_PASSWORD") or code == "PASSWORD_DOES_NOT_MEET_REQUIREMENTS":
            raise ValidationError({"password": "Your password must meet the Firebase project's password policy."})
        if code in {"INVALID_LOGIN_CREDENTIALS", "EMAIL_NOT_FOUND", "INVALID_PASSWORD", "USER_DISABLED", "INVALID_EMAIL"}:
            raise Unauthorized
        if code in {"INVALID_ID_TOKEN", "TOKEN_EXPIRED", "CREDENTIAL_TOO_OLD_LOGIN_AGAIN"}:
            raise Unauthorized
        raise StorageUnavailable("Firebase authentication is unavailable. Check the project configuration.")

    def _token_account(self, id_token, role):
        try:
            claims = auth.verify_id_token(id_token, app=self.app, check_revoked=True,
                                          clock_skew_seconds=TOKEN_CLOCK_SKEW_SECONDS)
        except auth.CertificateFetchError:
            raise StorageUnavailable("Firebase verification certificates are temporarily unavailable. Please retry.") from None
        except (auth.InvalidIdTokenError, auth.UserDisabledError, auth.UserNotFoundError, ValueError):
            raise Unauthorized from None
        actual = "admin" if claims.get("admin") is True else "user"
        if actual != role:
            raise Unauthorized
        user = auth.get_user(claims["uid"], app=self.app)
        if not user.email or user.disabled or user.email.casefold() != claims.get("email", "").casefold():
            raise Unauthorized
        return claims, user

    def _session(self, id_token, role):
        claims, user = self._token_account(id_token, role)
        if not user.email_verified:
            raise EmailVerificationRequired(id_token, user.email, role)
        profile = self._read(self._ref("profiles", claims["uid"])) or {}
        if profile.get("setup_complete") is False:
            raise Unauthorized
        token = secrets.token_urlsafe(48)
        now = self.clock()
        self._ref("sessions", sha256(token.encode()).hexdigest()).create({
            "uid": claims["uid"], "issued_at": now, "expires_at": now + settings.SESSION_SECONDS,
            "expire_at": datetime.fromtimestamp(now + settings.SESSION_SECONDS, timezone.utc),
        }, timeout=5)
        identity = Identity(user.uid, user.display_name or user.email, user.email, role, profile.get("username", ""))
        return token, identity

    @available
    def request_email_verification(self, id_token, role):
        claims, user = self._token_account(id_token, role)
        if user.email_verified:
            return False
        ref = self._ref("verification_requests", user.uid)
        def reserve(tx):
            previous = self._read(ref, tx)
            now = self.clock()
            if previous and now - previous["last_sent_at"] < 60:
                raise LoginLimited
            tx.set(ref, {"last_sent_at": now})
        self._run(reserve)
        self._auth_request("sendOobCode", {"requestType": "VERIFY_EMAIL", "idToken": id_token})
        return True

    @available
    def finish_email_verification(self, id_token, role):
        # Read the current Auth account, since the pending token may predate the
        # email-link click. A client flag or stale JWT is never proof of verification.
        return self._session(id_token, role)

    @available
    def whoami(self, token):
        return self._require(token)

    @available
    def login(self, email, password, role):
        if (not isinstance(email, str) or len(email) > 254 or not isinstance(password, str)
                or not 1 <= len(password) <= 256 or role not in {"user", "admin"}):
            raise Unauthorized
        email = email.strip().casefold()
        if "@" not in email:
            try:
                username = validate_username(email)
            except ValidationError:
                raise Unauthorized from None
            owner = self._read(self._ref("usernames", username))
            if not owner:
                # Keep invalid username/password errors identical to email failures.
                raise Unauthorized
            try:
                email = auth.get_user(owner["uid"], app=self.app).email
            except auth.UserNotFoundError:
                raise Unauthorized from None
        data = self._auth_request("signInWithPassword", {
            "email": email, "password": password, "returnSecureToken": True})
        return self._session(data["idToken"], role)

    @available
    def register(self, payload):
        values = validate_registration(payload)
        try:
            data = self._auth_request("signUp", {
                "email": values["email"], "password": values["password"], "returnSecureToken": True})
        except Unauthorized:
            raise ValidationError({"email": "Check your account details and try again."}) from None
        try:
            self._claim_username(data["localId"], values["username"], complete=True)
        except ValidationError:
            # Only remove the brand-new Auth account created by this request.
            # Never remove an existing account when a username is already taken.
            auth.delete_user(data["localId"], app=self.app)
            raise
        # The public payload cannot supply custom claims or an admin role.
        # Keep the account recoverable if mail delivery fails. Login returns the
        # user to verification; no app session exists until the email is confirmed.
        auth.update_user(data["localId"], display_name=values["name"], app=self.app)
        try:
            sent = self.request_email_verification(data["idToken"], "user")
        except (StorageUnavailable, LoginLimited):
            sent = False
        raise EmailVerificationRequired(data["idToken"], values["email"], "user", sent=sent)

    def _claim_username(self, uid, username, complete):
        username = validate_username(username)
        def commit(tx):
            ref = self._ref("usernames", username)
            profile_ref = self._ref("profiles", uid)
            owner = self._read(ref, tx)
            profile = self._read(profile_ref, tx) or {}
            old = profile.get("username", "")
            old_owner = self._read(self._ref("usernames", old), tx) if old and old != username else None
            if owner and owner["uid"] != uid:
                raise ValidationError({"username": "This username is already taken."})
            if old and old != username and profile.get("setup_complete"):
                raise ValidationError({"username": "Use the username already chosen for this account."})
            if old_owner and old_owner["uid"] == uid:
                tx.delete(self._ref("usernames", old))
            if not owner:
                tx.set(ref, {"uid": uid})
            updated = {**profile, "username": username,
                       "setup_complete": bool(complete or profile.get("setup_complete"))}
            if updated != profile:
                tx.set(profile_ref, updated)
        self._run(commit)

    def _google_identity(self, id_token, role):
        if not isinstance(id_token, str) or not 20 <= len(id_token) <= 16000:
            raise Unauthorized
        try:
            claims = auth.verify_id_token(id_token, app=self.app, check_revoked=True,
                                          clock_skew_seconds=TOKEN_CLOCK_SKEW_SECONDS)
        except auth.CertificateFetchError:
            raise StorageUnavailable("Firebase verification certificates are temporarily unavailable. Please retry.") from None
        except (auth.InvalidIdTokenError, auth.UserDisabledError, auth.UserNotFoundError, ValueError):
            raise Unauthorized from None
        if (claims.get("firebase", {}).get("sign_in_provider") != "google.com"
                or not claims.get("email_verified") or not claims.get("email")
                or not -TOKEN_CLOCK_SKEW_SECONDS <= self.clock() - claims.get("auth_time", 0) <= 300):
            raise Unauthorized
        actual_role = "admin" if claims.get("admin") is True else "user"
        if actual_role != role:
            raise Unauthorized
        user = auth.get_user(claims["uid"], app=self.app)
        if not user.email_verified:
            raise Unauthorized
        has_password = any(provider.provider_id == "password" for provider in user.provider_data)
        return claims, user, has_password

    @available
    def google_login(self, id_token, role):
        claims, user, has_password = self._google_identity(id_token, role)
        profile = self._read(self._ref("profiles", user.uid)) or {}
        if profile.get("username") and profile.get("setup_complete") and has_password:
            token, identity = self._session(id_token, role)
            return token, identity, False, False
        identity = Identity(user.uid, user.display_name or claims["email"], claims["email"], role, profile.get("username", ""))
        return "", identity, True, not has_password

    @available
    def complete_google_signup(self, id_token, role, payload):
        claims, user, has_password = self._google_identity(id_token, role)
        username = validate_username(payload.get("username", ""))
        values = None
        if not has_password:
            values = validate_registration({**payload, "email": claims["email"],
                "name": user.display_name or claims["email"], "username": username})
        self._claim_username(user.uid, username, complete=False)
        if values:
            # Link password to the same Firebase UID using the Google-authenticated
            # ID token. Never reset an existing account's password with Admin SDK.
            linked = self._auth_request("update", {"idToken": id_token,
                "password": values["password"], "returnSecureToken": True})
            id_token = linked["idToken"]
        self._claim_username(user.uid, username, complete=True)
        return self._session(id_token, role)

    @available
    def logout(self, token):
        if isinstance(token, str) and token:
            self._ref("sessions", sha256(token.encode()).hexdigest()).delete(timeout=5)
            self.feed.publish("session:" + sha256(token.encode()).hexdigest())

    # The shared presenter accepts mappings as well as SQLite Rows.
    _product = Store._product

    @available
    def product_detail(self, token, product_id):
        self._require(token, "user")
        row = self._read(self._ref("products", product_id)) if type(product_id) is int else None
        if not row or row["archived"]:
            raise Conflict("This flower is no longer available in the collection.")
        return self._product(row)

    @available
    def create_product(self, token, payload):
        def commit(tx):
            self._require(token, "admin", tx)
            values = validate_product(payload)
            product_id, now = self._id(), self.clock()
            tx.create(self._ref("products", product_id), {
                **values, "id": product_id, "archived": False, "version": 1,
                "created_at": now, "updated_at": now})
            return product_id
        product_id = self._run(commit)
        self._catalog_changed()
        return product_id

    def _edit_product(self, token, product_id, version, changes):
        def commit(tx):
            self._require(token, "admin", tx)
            values = changes() if callable(changes) else changes
            ref = self._ref("products", product_id)
            row = self._read(ref, tx) if type(product_id) is int else None
            if not row or type(version) is not int or row["version"] != version:
                raise Conflict("This product changed. Close and reopen the editor to review the latest stock.")
            if all(row.get(key) == value for key, value in values.items()):
                return False
            tx.update(ref, {**values, "version": version + 1, "updated_at": self.clock()})
            return True
        if self._run(commit):
            self._catalog_changed()

    @available
    def update_product(self, token, product_id, version, payload):
        self._edit_product(token, product_id, version, lambda: validate_product(payload))

    @available
    def archive_product(self, token, product_id, version, archived):
        if type(archived) is not bool:
            raise Conflict("Choose archive or restore.")
        self._edit_product(token, product_id, version, {"archived": archived})

    def _cart_data(self, uid, tx=None):
        return self._read(self._cart_ref(uid), tx) or {"lines": [], "last_order_id": 0}

    def _products_for(self, lines, tx=None):
        return {pid: self._read(self._ref("products", pid), tx)
                for pid in sorted({line["product_id"] for line in lines})}

    @staticmethod
    def _quote(lines, products):
        data = [[line, products.get(line["product_id"])] for line in sorted(lines, key=lambda x: x["line_id"])]
        return sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

    def _cart(self, cart, products, inventory=None):
        lines, total, count = [], 0, 0
        requested = Counter()
        for line in cart["lines"]:
            requested[line["product_id"]] += line["quantity"]
        for item in sorted(cart["lines"], key=lambda x: (x["product_id"], x["line_id"])):
            row = products.get(item["product_id"])
            if not row:
                raise Conflict("A cart product is missing. Ask the administrator to restore it.")
            kind = arrangement_kind(row["category"])
            available = not row["archived"] and requested[row["id"]] <= row["stock"]
            amount = item["quantity"] * row["price_cents"]
            total += amount
            count += item["quantity"]
            lines.append({**item, "name": row["name"], "category": row["category"], "flower_design": row["art"],
                "image": bouquet_image(row["art"], item["petal_color"], kind),
                "wrap_image": wrap_image(item["wrap_style"], item["ribbon_color"], kind),
                "arrangement_kind": kind, "contents": ARRANGEMENTS[kind]["contents"],
                "options_label": arrangement_label(item["petal_color"], item["wrap_style"], item["ribbon_color"]),
                "stock": row["stock"], "unit_price": money(row["price_cents"]), "line_total": money(amount),
                "unit_price_cents": row["price_cents"], "archived": bool(row["archived"]),
                "available": available, "can_increase": not row["archived"] and requested[row["id"]] < row["stock"],
                "availability": "No longer available" if row["archived"] else
                    f"{row['stock']} in stock" if available else f"Only {row['stock']} available across your arrangements"})
        apply_availability(lines, inventory if inventory is not None else self._components())
        return lines, money(total), self._quote(cart["lines"], products), count, bool(lines) and all(x["available"] for x in lines)

    @available
    def direct_preview(self, token, selection):
        self._require(token, "user")
        cart = {"lines": [direct_item(selection)]}
        products = self._products_for(cart["lines"])
        inventory = self._load_components(keys=self._component_demand(cart, products))
        lines, total, quote, _, valid = self._cart(cart, products, inventory)
        return {"items": lines, "total": total, "quote": quote, "available": valid}

    def _mutate_cart(self, token, mutation, check_components=False):
        def commit(tx):
            user = self._require(token, "user", tx)
            cart = self._cart_data(user.id, tx)
            before = deepcopy(cart)
            mutation(cart, tx)
            changed = cart != before
            if changed and check_components:
                config = self._component_config(tx)
                if config["enabled"]:
                    products = self._products_for(cart["lines"], tx)
                    requested = self._component_demand(cart, products)
                    inventory = self._load_components(tx, requested, config)
                    if any(quantity > inventory["quantities"].get(key, 0) for key, quantity in requested.items()):
                        raise Conflict("There is not enough stock for these colors or finishing touches. Review your cart.")
            if changed:
                tx.set(self._cart_ref(user.id), cart)
            return user.id, changed
        uid, changed = self._run(commit)
        if changed:
            self.feed.publish(f"user:{uid}")

    def _change(self, cart, tx, product_id, delta, petal_color, wrap_style, ribbon_color):
        if type(product_id) is not int or type(delta) is not int or delta not in {-1, 1}:
            raise Conflict("Choose a product and a valid quantity.")
        product = self._read(self._ref("products", product_id), tx)
        if not product:
            raise Conflict("This flower is not available.")
        petal_color = DEFAULT_COLORS[product["art"]] if petal_color == "" else petal_color
        if (not isinstance(petal_color, str) or petal_color not in COLORS or
                not isinstance(wrap_style, str) or wrap_style not in WRAPS or
                not isinstance(ribbon_color, str) or ribbon_color not in RIBBON_COLORS):
            raise Conflict("Choose one of the available flower colors, wraps, and ribbon colors.")
        current = next((line for line in cart["lines"] if (line["product_id"], line["petal_color"],
            line["wrap_style"], line["ribbon_color"]) == (product_id, petal_color, wrap_style, ribbon_color)), None)
        quantity = (current["quantity"] if current else 0) + delta
        requested = sum(line["quantity"] for line in cart["lines"] if line["product_id"] == product_id)
        if quantity < 1:
            raise Conflict("Use Remove to take this arrangement out of your cart.")
        if delta > 0 and (product["archived"] or requested + delta > product["stock"]):
            raise Conflict("There is not enough available stock to add another arrangement.")
        if current:
            current["quantity"] = quantity
        else:
            if len(cart["lines"]) >= 50:
                raise Conflict("Your cart can hold up to 50 arrangements.")
            cart["lines"].append({"line_id": self._id(), "product_id": product_id,
                "quantity": quantity, "petal_color": petal_color, "wrap_style": wrap_style, "ribbon_color": ribbon_color})

    @available
    def change_cart(self, token, product_id, delta, petal_color="", wrap_style="silk_bow", ribbon_color="blue"):
        self._mutate_cart(token, lambda cart, tx: self._change(
            cart, tx, product_id, delta, petal_color, wrap_style, ribbon_color), check_components=delta == 1)

    @available
    def change_cart_line(self, token, line_id, delta):
        def mutate(cart, tx):
            item = next((x for x in cart["lines"] if type(line_id) is int and x["line_id"] == line_id), None)
            if item is None:
                raise Conflict("That arrangement is no longer in your cart.")
            self._change(cart, tx, item["product_id"], delta, item["petal_color"], item["wrap_style"], item["ribbon_color"])
        self._mutate_cart(token, mutate, check_components=delta == 1)

    @available
    def remove_cart_line(self, token, line_id):
        if type(line_id) is not int:
            raise Conflict("Choose an arrangement to remove.")
        self._mutate_cart(token, lambda cart, tx: cart.update(
            lines=[x for x in cart["lines"] if x["line_id"] != line_id]))

    @available
    def remove_cart(self, token, product_id):
        self._mutate_cart(token, lambda cart, tx: cart.update(
            lines=[x for x in cart["lines"] if x["product_id"] != product_id]))

    @staticmethod
    def _order(row):
        return {"id": row["id"], "reference": f"BC-{row['id']:05d}", "customer": row["customer"],
            "total": money(row["total_cents"]),
            "summary": "\n".join(f"{x['quantity']} x {x['product_name']}\n  " +
                ARRANGEMENTS[x["arrangement_kind"]]["contents"] + "\n  " +
                arrangement_label(x["petal_color"], x["wrap_style"], x["ribbon_color"]) for x in row["items"]),
            "placed": datetime.fromtimestamp(row["created_at"], timezone.utc).astimezone(
                timezone(timedelta(hours=8))).strftime("%d %b %Y, %I:%M %p"),
            "payment_method": row.get("payment_method", "demo"),
            "payment_label": PAYMENTS.get(row.get("payment_method", "demo"), "Demo checkout"), "payment_status": "simulated_paid"}

    @available
    def order_history(self, token, page=1):
        user = self._require(token, "user")
        if not settings.FIREBASE_HISTORY_INDEXED:
            rows = self._history_fallback(user.id)
            total = len(rows)
            pages = max(1, (total + settings.PAGE_SIZE - 1) // settings.PAGE_SIZE)
            current = min(max(1, int(page)), pages)
            cart = self._cart_data(user.id)
            return {"identity": user, "orders": [self._order(row) for row in
                    rows[(current - 1) * settings.PAGE_SIZE:current * settings.PAGE_SIZE]],
                    "page": current, "pages": pages, "total": total,
                    "cart_count": sum(item["quantity"] for item in cart["lines"])}
        def count_orders():
            # Start a new page/cursor generation when the count expires. A
            # repeatedly visited cursor must not outlive external order changes.
            self._reads.invalidate(("history", user.id))
            self._reads.invalidate(("history_cursor", user.id))
            return self.db.collection("orders").where(filter=FieldFilter("user_id", "==", user.id))\
                .count().get(timeout=5)[0][0].value
        total = self._reads.remember(("history_count", user.id), count_orders)
        pages = max(1, (total + settings.PAGE_SIZE - 1) // settings.PAGE_SIZE)
        current = min(max(1, int(page)), pages)
        rows, cursor = [], None
        if total:
            for number in range(1, current + 1):
                cached_cursor = self._reads.get(("history_cursor", user.id, number))
                if number > 1 and cached_cursor is not None:
                    cursor = cached_cursor
                if number < current:
                    next_cursor = self._reads.get(("history_cursor", user.id, number + 1))
                    if next_cursor is not None:
                        cursor = next_cursor
                        continue
                rows = self._reads.remember(("history", user.id, number),
                    lambda cursor=cursor: self._fetch_history_page(user.id, cursor))
                if not rows:
                    break
                cursor = {"created_at": rows[-1]["created_at"], "id": rows[-1]["id"]}
                self._reads.put(("history_cursor", user.id, number + 1), cursor)
        cart = self._cart_data(user.id)
        return {"identity": user, "orders": [self._order(row) for row in rows],
                "page": current, "pages": pages, "total": total,
                "cart_count": sum(item["quantity"] for item in cart["lines"])}

    def _fetch_history_page(self, uid, cursor=None):
        query = self.db.collection("orders").where(filter=FieldFilter("user_id", "==", uid))
        ordered = query.order_by("created_at", direction=firestore.Query.DESCENDING).order_by(
            "id", direction=firestore.Query.DESCENDING)
        if cursor is not None:
            ordered = ordered.start_after(cursor)
        try:
            return [doc.to_dict() for doc in ordered.limit(settings.PAGE_SIZE).stream(timeout=5)]
        except FailedPrecondition as error:
            if "index" not in str(error).lower():
                raise
            # Keep old projects usable while the declared index is building.
            # This temporary path still filters by UID and shares its results.
            logging.getLogger(__name__).warning("Order history index is not ready; using a cached owner query.")
            rows = self._history_fallback(uid)
            if cursor is not None:
                rows = [row for row in rows if (row["created_at"], row["id"]) < (cursor["created_at"], cursor["id"])]
            return rows[:settings.PAGE_SIZE]

    def _history_fallback(self, uid):
        def load():
            query = self.db.collection("orders").where(filter=FieldFilter("user_id", "==", uid))
            rows = [doc.to_dict() for doc in query.stream(timeout=5)]
            rows.sort(key=lambda row: (row["created_at"], row["id"]), reverse=True)
            return rows
        return self._reads.remember(("history_fallback", uid), load)

    @available
    def receipt(self, token, order_id):
        user = self._require(token, "user")
        row = self._read(self._ref("orders", order_id)) if type(order_id) is int else None
        if not row or row["user_id"] != user.id:
            raise Conflict("That order is not available for this account.")
        return self._order(row)

    def _owned_gift_order(self, token, order_id, tx=None):
        user = self._require(token, "user", tx)
        row = self._read(self._ref("orders", order_id), tx) if type(order_id) is int else None
        if not row or row["user_id"] != user.id:
            raise Conflict("That purchased order is not available for this account.")
        return user, row

    def _gift_items(self, order, tx=None):
        items = []
        seed_designs = {product[0]: product[5] for product in SEED_PRODUCTS}
        for index, item in enumerate(order["items"]):
            art = item.get("flower_design") or seed_designs.get(item["product_name"])
            if not art:
                product = self._read(self._ref("products", item["product_id"]), tx) or {}
                art = product.get("art", "rose")
            items.append(purchased_flower(index, item["product_name"], art, item.get("arrangement_kind", "bouquet"),
                item.get("petal_color", ""), item.get("wrap_style", ""), item.get("ribbon_color", "")))
        return items

    @available
    def gift_editor(self, token, order_id):
        user, order = self._owned_gift_order(token, order_id)
        row = self._read(self._ref("gifts", order["gift_id"])) if order.get("gift_id") else None
        if row and (row["owner_id"] != user.id or row["order_id"] != order_id):
            raise Conflict("That letter is not available for this account.")
        return {"items": self._gift_items(order), "gift": public_gift(row) if row else None,
                "selected_key": row.get("selected_key", "0") if row else "0", "version": row["version"] if row else 0,
                "active": row.get("active", False) if row else False}

    @available
    def save_gift(self, token, order_id, payload, expected_version=0):
        new_id = secrets.token_urlsafe(24)
        def commit(tx):
            user, order = self._owned_gift_order(token, order_id, tx)
            old = self._read(self._ref("gifts", order["gift_id"]), tx) if order.get("gift_id") else None
            if old and (old["owner_id"] != user.id or old["order_id"] != order_id):
                raise Conflict("That letter is not available for this account.")
            try:
                values = validate_gift(payload, self._gift_items(order, tx))
            except ValueError as error:
                raise ValidationError({"gift": str(error)}) from None
            if old and old.get("active") and all(old.get(key) == value for key, value in values.items()):
                return {"gift": public_gift(old), "version": old["version"]}
            if type(expected_version) is not int or expected_version != (old["version"] if old else 0):
                raise Conflict("This letter changed in another window. Reload it before saving.")
            gift_id, now = (old["id"] if old else new_id), self.clock()
            row = {**values, "id": gift_id, "owner_id": user.id, "order_id": order_id, "active": True,
                   "version": old["version"] + 1 if old else 1,
                   "created_at": old["created_at"] if old else now, "updated_at": now}
            if old:
                tx.set(self._ref("gifts", gift_id), row)
            else:
                tx.create(self._ref("gifts", gift_id), row)
                tx.update(self._ref("orders", order_id), {"gift_id": gift_id})
            return {"gift": public_gift(row), "version": row["version"]}
        return self._run(commit)

    @available
    def disable_gift(self, token, order_id, expected_version):
        def commit(tx):
            user, order = self._owned_gift_order(token, order_id, tx)
            row = self._read(self._ref("gifts", order["gift_id"]), tx) if order.get("gift_id") else None
            if not row:
                raise Conflict("That letter is not available for this account.")
            if row["owner_id"] != user.id or row["order_id"] != order_id:
                raise Conflict("That letter is not available for this account.")
            if type(expected_version) is not int or expected_version != row["version"]:
                raise Conflict("This letter changed. Reload it before changing sharing.")
            if row["active"]:
                tx.update(self._ref("gifts", row["id"]), {"active": False, "version": row["version"] + 1, "updated_at": self.clock()})
            return row["version"] + int(bool(row["active"]))
        return self._run(commit)

    @available
    def public_gift(self, gift_id):
        if not isinstance(gift_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{32}", gift_id):
            raise Conflict("This flower letter is unavailable. Check the link with its sender.")
        # A single fresh read allows turning off a link immediately; there is no
        # view counter write and no authorization-sensitive public cache.
        row = self._read(self._ref("gifts", gift_id))
        if not row or not row.get("active"):
            raise Conflict("This flower letter is unavailable. Check the link with its sender.")
        return public_gift(row)

    @available
    def checkout(self, token, request_key, expected_quote, payment_method="demo", selection=None, cart_line_ids=None):
        if not isinstance(request_key, str) or not re.fullmatch(r"[a-f0-9]{32}", request_key):
            raise Conflict("Reload your cart and try again.")
        try:
            payment_label(payment_method)
        except ValueError as error:
            raise Conflict(str(error)) from None
        def commit(tx):
            user = self._require(token, "user", tx)
            # Full hash for idempotency; public order IDs remain numeric.
            request_ref = self._ref("checkout_requests", sha256(f"{user.id}:{request_key}".encode()).hexdigest())
            previous = self._read(request_ref, tx)
            if previous:
                return self._order(self._read(self._ref("orders", previous["order_id"]), tx)), user.id, False
            if selection is not None and cart_line_ids is not None:
                raise Conflict("Choose either a direct purchase or selected cart items.")
            saved_cart = self._cart_data(user.id, tx)
            cart = {"lines": [direct_item(selection)]} if selection is not None else saved_cart
            if cart_line_ids is not None:
                cart = {"lines": select_cart_lines(saved_cart["lines"], cart_line_ids)}
            products = self._products_for(cart["lines"], tx)
            requested_components = self._component_demand(cart, products)
            inventory = self._load_components(tx, requested_components)
            lines, _, quote, _, valid = self._cart(cart, products, inventory)
            if cart_line_ids is not None:
                selected = selected_cart_summary(lines, cart_line_ids, inventory)
                lines, quote, valid = selected["items"], selected["quote"], selected["available"]
            if not lines:
                raise Conflict("Your cart is empty. Add a flower first.")
            if not valid:
                raise Conflict("This arrangement or its supplies are unavailable. Choose another finish or flower." if selection is not None else "Some items are unavailable at the requested quantity. Review your cart.")
            if not hmac.compare_digest(str(expected_quote), quote):
                raise Conflict("This flower's details changed. Review the refreshed total and confirm again." if selection is not None else "Your cart or product prices changed. Review the refreshed total and try checkout again.")
            order_id, now = self._id(), self.clock()
            items, requested = [], Counter()
            for item in cart["lines"]:
                product = products[item["product_id"]]
                requested[product["id"]] += item["quantity"]
                items.append({**item, "product_name": product["name"], "unit_price_cents": product["price_cents"],
                              "arrangement_kind": arrangement_kind(product["category"]), "flower_design": product["art"]})
            row = {"id": order_id, "user_id": user.id, "customer": user.name, "created_at": now,
                   "total_cents": sum(x["quantity"] * x["unit_price_cents"] for x in items), "items": items,
                   "payment_method": payment_method, "payment_status": "simulated_paid"}
            # All reads precede writes. Firestore retries concurrent stock/cart edits.
            for pid, quantity in requested.items():
                tx.update(self._ref("products", pid), {"stock": products[pid]["stock"] - quantity,
                          "version": products[pid]["version"] + 1, "updated_at": now})
            if inventory["enabled"]:
                for key, quantity in requested_components.items():
                    tx.update(self._ref("component_stock", key), {"stock": inventory["quantities"][key] - quantity,
                              "version": inventory["versions"][key] + 1})
            tx.create(self._ref("orders", order_id), row)
            tx.create(request_ref, {"order_id": order_id, "user_id": user.id})
            remaining = (saved_cart["lines"] if selection is not None else
                [line for line in saved_cart["lines"] if line["line_id"] not in cart_line_ids] if cart_line_ids is not None else [])
            tx.set(self._cart_ref(user.id), {"lines": remaining, "last_order_id": order_id})
            return self._order(row), user.id, True
        result, uid, created = self._run(commit)
        if created:
            self._reads.invalidate(("components",))
            self._reads.invalidate(("catalog",))
            self._reads.invalidate(("admin_orders",))
            self._invalidate_history(uid)
            self.feed.publish("catalog", "admin", f"user:{uid}")
        return result

    @available
    def snapshot(self, token, view, page=1, search="", archived=False, selected_product_id=0,
                 category_filter="", sort_order="featured"):
        if view not in {"user", "admin"}:
            raise Forbidden
        def read(tx):
            user = self._require(token, view, tx)
            all_products = self._catalog_rows()
            active = [row for row in all_products if not row["archived"]]
            needle = search[:100].casefold() if isinstance(search, str) else ""
            rows = [row for row in all_products if bool(row["archived"]) == (bool(archived) if view == "admin" else False)
                    and (needle in row["name"].casefold() or needle in row["category"].casefold())
                    and (view == "admin" or not category_filter or row["category"] == category_filter)]
            rows.sort(key=lambda row: row["id"])
            if view == "user":
                if sort_order in {"price_low", "price_high"}:
                    rows.sort(key=lambda row: row["price_cents"], reverse=sort_order == "price_high")
                elif sort_order == "name":
                    rows.sort(key=lambda row: row["name"].casefold())
            total = len(rows)
            pages = max(1, (total + settings.PAGE_SIZE - 1) // settings.PAGE_SIZE)
            current = min(max(1, int(page)), pages)
            inventory = self._components()
            result = {"identity": user, "components": inventory, "products": [self._product(row) for row in
                rows[(current - 1) * settings.PAGE_SIZE:current * settings.PAGE_SIZE]],
                "page": current, "pages": pages, "total": total}
            if view == "admin":
                result.update(**self._admin_order_summary(),
                    active_products=len(active), total_units=sum(row["stock"] for row in active),
                    low_products=sum(row["stock"] <= settings.LOW_STOCK for row in active))
            else:
                cart = self._cart_data(user.id, tx)
                products = {row["id"]: row for row in all_products}
                lines, amount, quote, count, valid = self._cart(cart, products, inventory)
                selected = products.get(selected_product_id)
                result.update(categories=sorted({row["category"] for row in active}, key=str.casefold),
                    cart=lines, cart_total=amount, cart_quote=quote, cart_count=count, checkout_allowed=valid,
                    last_order_id=cart.get("last_order_id", 0),
                    selected_product=self._product(selected) if selected and not selected["archived"] else None)
            return result
        # Display data may be cached. Authorization and the customer's cart are
        # read fresh; checkout and all writes still use fresh transactions.
        return read(None)

    @available
    def seed_catalog(self):
        """Explicit operator command: seed catalog once, never seed demo accounts."""
        def commit(tx):
            marker = self._ref("app_meta", "catalog_seed_v1")
            if self._read(marker, tx):
                return False
            refs = [self._ref("products", index) for index in range(1, len(SEED_PRODUCTS) + 1)]
            existing = [self._read(ref, tx) for ref in refs]
            for index, (product, ref, old) in enumerate(zip(SEED_PRODUCTS, refs, existing), 1):
                if old:
                    continue
                name, category, description, price, stock, art = product
                tx.create(ref, {"id": index, "name": name, "category": category, "description": description,
                    "price_cents": price, "stock": stock, "art": art, "archived": False, "version": 1,
                    "created_at": self.clock(), "updated_at": self.clock()})
            tx.create(marker, {"seeded_at": self.clock()})
            return True
        result = self._run(commit)
        if result:
            self._catalog_changed()
        return result
