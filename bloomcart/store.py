"""SQLite business rules. Every public read/write verifies the server session."""
from __future__ import annotations

from contextlib import contextmanager
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from hashlib import pbkdf2_hmac, sha256
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
from time import time
from typing import Callable, Iterator, TypedDict, NotRequired

from bloomcart.art_catalog import (FLOWERS, COLORS, WRAPS, RIBBON_COLORS, DEFAULT_COLORS,
    bouquet_image, wrap_image, arrangement_label, arrangement_kind, product_image, ARRANGEMENTS)
from bloomcart.live import LIVE, ChangeFeed
from bloomcart.settings import LOW_STOCK, OVERSTOCK, PAGE_SIZE, SESSION_SECONDS
from bloomcart.inventory import apply_availability, demand, validate_quantities
from bloomcart.gifts import PAYMENTS, payment_label, purchased_flower, validate_gift, public_gift

class Unauthorized(Exception): pass
class Forbidden(Exception): pass
class StorageUnavailable(Exception): pass
class Conflict(Exception): pass
class LoginLimited(Exception): pass


def direct_item(selection: dict) -> dict:
    """Validate a bounded arrangement quantity; all prices remain server-owned."""
    fields = {"product_id", "petal_color", "wrap_style", "ribbon_color"}
    if not isinstance(selection, dict) or set(selection) not in (fields, fields | {"quantity"}):
        raise Conflict("Choose a flower and its finishing touches again.")
    if (type(selection["product_id"]) is not int or selection["product_id"] <= 0 or
            not isinstance(selection["petal_color"], str) or selection["petal_color"] not in COLORS or
            not isinstance(selection["wrap_style"], str) or selection["wrap_style"] not in WRAPS or
            not isinstance(selection["ribbon_color"], str) or selection["ribbon_color"] not in RIBBON_COLORS):
        raise Conflict("Choose an available flower, color, wrap and ribbon.")
    quantity = selection.get("quantity", 1)
    if type(quantity) is not int or not 1 <= quantity <= 99:
        raise Conflict("Choose a quantity from 1 to 99.")
    return {**selection, "line_id": 0, "quantity": quantity}


class ValidationError(ValueError):
    def __init__(self, errors: dict[str, str]):
        self.errors = errors
        super().__init__("Check the highlighted fields.")

@dataclass(frozen=True)
class Identity:
    id: int | str
    name: str
    email: str
    role: str
    username: str = ""

class ProductView(TypedDict):
    id: int
    name: str
    category: str
    description: str
    price: str
    price_input: str
    stock: int
    status: str
    status_key: str
    art: str
    image: str
    archived: bool
    version: int
    default_color: str
    arrangement_kind: str
    contents: str

class CartLine(TypedDict):
    unit_price_cents: int
    archived: bool
    flower_design: str
    arrangement_kind: str
    contents: str
    line_id: int
    petal_color: str
    wrap_style: str
    ribbon_color: str
    options_label: str
    wrap_image: str
    can_increase: bool
    product_id: int
    name: str
    category: str
    image: str
    quantity: int
    stock: int
    unit_price: str
    line_total: str
    available: bool
    availability: str

class OrderView(TypedDict):
    payment_method: NotRequired[str]
    payment_label: NotRequired[str]
    payment_status: NotRequired[str]
    id: int
    reference: str
    customer: str
    total: str
    summary: str
    placed: str

def money(cents: int) -> str:
    return "\u20b1" + format(Decimal(cents) / 100, ",.2f")


def select_cart_lines(lines, line_ids):
    """Select only existing owned lines; reject stale or forged identifiers."""
    if (not isinstance(line_ids, list) or len(line_ids) > 50 or
            any(type(value) is not int or value <= 0 for value in line_ids) or
            len(set(line_ids)) != len(line_ids)):
        raise Conflict("Select the arrangements you want to order.")
    wanted = set(line_ids)
    if not wanted.issubset({line["line_id"] for line in lines}):
        raise Conflict("A selected arrangement changed or was removed. Review your cart again.")
    return [dict(line) for line in lines if line["line_id"] in wanted]


def selected_cart_summary(lines, line_ids, inventory):
    """Calculate a selection from loaded data, also used for fresh checkout checks."""
    chosen = select_cart_lines(lines, line_ids)
    requested = Counter()
    for line in chosen:
        requested[line["product_id"]] += line["quantity"]
    for line in chosen:
        available = not line["archived"] and requested[line["product_id"]] <= line["stock"]
        line["available"] = available
        line["can_increase"] = not line["archived"] and requested[line["product_id"]] < line["stock"]
        line["availability"] = ("No longer available" if line["archived"] else
            f"{line['stock']} in stock" if available else f"Only {line['stock']} available across your selected arrangements")
    apply_availability(chosen, inventory)
    fields = ("line_id", "product_id", "quantity", "unit_price_cents", "name", "flower_design",
              "arrangement_kind", "petal_color", "wrap_style", "ribbon_color")
    quote = [[line[key] for key in fields] for line in sorted(chosen, key=lambda line: line["line_id"])]
    return {"items": chosen, "total": money(sum(line["quantity"] * line["unit_price_cents"] for line in chosen)),
            "count": sum(line["quantity"] for line in chosen),
            "quote": sha256(json.dumps(quote, separators=(",", ":")).encode()).hexdigest(),
            "available": bool(chosen) and all(line["available"] for line in chosen)}

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    iterations = 600_000
    digest = pbkdf2_hmac("sha256", password.encode(), salt, iterations)
    return f"{iterations}$" + salt.hex() + "$" + digest.hex()

def verify_password(password: str, encoded: str) -> bool:
    try:
        iterations, salt, expected = encoded.split("$")
        actual = pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iterations))
        return hmac.compare_digest(actual.hex(), expected)
    except (ValueError, TypeError):
        return False

DUMMY_HASH = "600000$" + "00" * 16 + "$" + "00" * 32

def stock_status(quantity: int) -> tuple[str, str]:
    if quantity == 0: return "Out of stock", "out"
    if quantity <= LOW_STOCK: return "Low stock", "low"
    if quantity >= OVERSTOCK: return "Overstock", "over"
    return "In stock", "healthy"

def validate_product(payload: dict) -> dict:
    errors: dict[str, str] = {}
    if not isinstance(payload, dict):
        raise ValidationError({"name": "Enter the product details."})
    result = {}
    for key, maximum, required in (("name", 80, True), ("category", 40, True), ("description", 500, False)):
        value = payload.get(key, "")
        if not isinstance(value, str) or (required and not value.strip()):
            errors[key] = "This field is required." if required else "Use plain text."
        elif len(value.strip()) > maximum:
            errors[key] = f"Use {maximum} characters or fewer."
        else:
            result[key] = value.strip()
    try:
        value = payload.get("price", "")
        if isinstance(value, bool): raise ValueError
        amount = Decimal(str(value))
        if not amount.is_finite() or amount <= 0 or amount > 100000 or amount * 100 != (amount * 100).to_integral_value():
            raise ValueError
        result["price_cents"] = int(amount * 100)
    except (InvalidOperation, ValueError, TypeError):
        errors["price"] = "Enter a price from 0.01 to 100,000 with at most two decimal places."
    value = payload.get("stock", "")
    if isinstance(value, bool) or not re.fullmatch(r"[0-9]{1,6}", str(value)) or int(value) > 100000:
        errors["stock"] = "Enter a whole number from 0 to 100,000."
    else:
        result["stock"] = int(value)
    art = payload.get("art", "rose")
    if not isinstance(art, str) or art not in FLOWERS:
        errors["art"] = "Choose an available flower artwork."
    else:
        result["art"] = art
    if errors: raise ValidationError(errors)
    return result

def validate_username(value) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_]{3,24}", value.strip()):
        raise ValidationError({"username": "Use 3-24 letters, numbers or underscores."})
    return value.strip().lower()


def validate_registration(payload: dict) -> dict[str, str]:
    errors: dict[str, str] = {}
    if not isinstance(payload, dict):
        raise ValidationError({"name": "Enter your account details."})
    name = payload.get("name", "")
    email = payload.get("email", "")
    password = payload.get("password", "")
    confirmation = payload.get("password_confirmation", "")
    try:
        username = validate_username(payload.get("username", ""))
    except ValidationError as error:
        errors.update(error.errors)
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
        errors["name"] = "Enter your name using 1-80 characters."
    if not isinstance(email, str) or len(email.strip()) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email.strip()):
        errors["email"] = "Enter a valid email address."
    if not isinstance(password, str) or not 8 <= len(password) <= 256 or not password.strip():
        errors["password"] = "Use 8-256 characters."
    if not isinstance(confirmation, str) or password != confirmation:
        errors["password_confirmation"] = "Your passwords must match."
    if errors:
        raise ValidationError(errors)
    return {"name": name.strip(), "email": email.strip().casefold(), "password": password, "username": username}

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE COLLATE NOCASE,
 password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('admin','user'))
);
CREATE TABLE IF NOT EXISTS sessions(
 token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
 expires_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS login_attempts(
 identity TEXT PRIMARY KEY, failures INTEGER NOT NULL, last_failure REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS products(
 id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, category TEXT NOT NULL,
 description TEXT NOT NULL, price_cents INTEGER NOT NULL CHECK(price_cents>0),
 stock INTEGER NOT NULL CHECK(stock>=0), art TEXT NOT NULL,
 archived INTEGER NOT NULL DEFAULT 0 CHECK(archived IN (0,1)),
 version INTEGER NOT NULL DEFAULT 1, created_at REAL NOT NULL, updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS cart_items(
 line_id INTEGER PRIMARY KEY AUTOINCREMENT,
 user_id INTEGER NOT NULL REFERENCES users(id),
 product_id INTEGER NOT NULL REFERENCES products(id), quantity INTEGER NOT NULL CHECK(quantity>0),
 petal_color TEXT NOT NULL, wrap_style TEXT NOT NULL, ribbon_color TEXT NOT NULL,
 UNIQUE(user_id,product_id,petal_color,wrap_style,ribbon_color)
);
CREATE TABLE IF NOT EXISTS orders(
 id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id),
 request_key TEXT NOT NULL, total_cents INTEGER NOT NULL CHECK(total_cents>0), created_at REAL NOT NULL,
 payment_method TEXT NOT NULL DEFAULT 'demo',
 UNIQUE(user_id,request_key)
);
CREATE TABLE IF NOT EXISTS order_items(
 item_id INTEGER PRIMARY KEY AUTOINCREMENT,
 order_id INTEGER NOT NULL REFERENCES orders(id), product_id INTEGER NOT NULL REFERENCES products(id),
 product_name TEXT NOT NULL, quantity INTEGER NOT NULL CHECK(quantity>0),
 unit_price_cents INTEGER NOT NULL CHECK(unit_price_cents>0),
 petal_color TEXT NOT NULL DEFAULT '', wrap_style TEXT NOT NULL DEFAULT '', ribbon_color TEXT NOT NULL DEFAULT '',
 arrangement_kind TEXT NOT NULL DEFAULT '', flower_design TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS app_meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS component_stock(key TEXT PRIMARY KEY,stock INTEGER NOT NULL CHECK(stock>=0),version INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS gifts(
 id TEXT PRIMARY KEY,order_id INTEGER NOT NULL UNIQUE REFERENCES orders(id),
 user_id INTEGER NOT NULL REFERENCES users(id),payload TEXT NOT NULL,
 active INTEGER NOT NULL DEFAULT 1,version INTEGER NOT NULL,created_at REAL NOT NULL,updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS order_recent ON orders(created_at DESC,id DESC);
CREATE INDEX IF NOT EXISTS order_customer_recent ON orders(user_id,created_at DESC,id DESC);
"""

SEED_PRODUCTS = (
 ("Binary Rose Bouquet","Bouquets","Soft rose-pink petals, written in tiny 0s and 1s.",54900,8,"rose"),
 ("Sunlit Daisy Stem","Single stems","One daisy stem with simple foliage, finished your way.",18900,4,"daisy"),
 ("Lavender Tulip Collection","Bouquets","A gentle lavender bouquet with a flowing silk bow.",42900,24,"tulip"),
 ("Golden Hour Sunflowers","Bouquets","Warm binary blooms that bring a little sunshine.",47900,62,"sunflower"),
 ("Moonlight Lily Bouquet","Bouquets","Ivory trumpets and delicate greenery in binary art.",59900,12,"lily"),
 ("Blush Peony Gift Set","Gift sets","Five peony stems in a gift box with a keepsake card.",69900,3,"peony"),
 ("Quiet Lavender Stem","Single stems","One lavender stem with a quiet cluster of tiny florets.",22900,0,"lavender_bouquet"),
 ("Cherry Blossom Keepsake","Gift sets","Five cherry blossom stems in a gift box with a keepsake card.",45900,32,"cherry_blossom"),
)

class Store:
    def __init__(self, path: Path, feed: ChangeFeed = LIVE, clock: Callable[[], float] = time):
        self.path, self.feed, self.clock = Path(path), feed, clock

    @contextmanager
    def connection(self, write: bool = False) -> Iterator[sqlite3.Connection]:
        db = None
        try:
            db = sqlite3.connect(self.path, timeout=5, isolation_level=None)
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA busy_timeout=5000")
            if write: db.execute("BEGIN IMMEDIATE")
            yield db
            if write: db.commit()
        except sqlite3.Error:
            if db is not None and db.in_transaction: db.rollback()
            raise StorageUnavailable("The local store is temporarily unavailable. Please try again.") from None
        except Exception:
            if db is not None and db.in_transaction: db.rollback()
            raise
        finally:
            if db is not None: db.close()

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)
        with self.connection(True) as db:
            self._migrate_arrangements(db)
            if "payment_method" not in {row["name"] for row in db.execute("PRAGMA table_info(orders)")}:
                db.execute("ALTER TABLE orders ADD COLUMN payment_method TEXT NOT NULL DEFAULT 'demo'")
            if "flower_design" not in {row["name"] for row in db.execute("PRAGMA table_info(order_items)")}:
                db.execute("ALTER TABLE order_items ADD COLUMN flower_design TEXT NOT NULL DEFAULT ''")
            for name,email,role,password in (
                ("BloomCart Admin","admin@bloomcart.local","admin",os.environ.get("BLOOMCART_ADMIN_PASSWORD","AdminBloom!2026")),
                ("Ava Bloom","user@bloomcart.local","user",os.environ.get("BLOOMCART_USER_PASSWORD","UserBloom!2026")),
            ):
                if not db.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone():
                    db.execute("INSERT INTO users(name,email,role,password_hash) VALUES(?,?,?,?)", (name,email,role,hash_password(password)))
            if not db.execute("SELECT value FROM app_meta WHERE key='seeded'").fetchone():
                now = self.clock()
                db.executemany("INSERT INTO products(name,category,description,price_cents,stock,art,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
                               [(*product,now,now) for product in SEED_PRODUCTS])
                db.execute("INSERT INTO app_meta VALUES('seeded','1')")
            self._migrate_product_formats(db)
            if "username" not in {row["name"] for row in db.execute("PRAGMA table_info(users)")}:
                db.execute("ALTER TABLE users ADD COLUMN username TEXT COLLATE NOCASE")
            for row in db.execute("SELECT id,email FROM users WHERE username IS NULL"):
                username = {"admin@bloomcart.local": "admin", "user@bloomcart.local": "user"}.get(row["email"], f"member_{row['id']}")
                db.execute("UPDATE users SET username=? WHERE id=?", (username, row["id"]))
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS users_username ON users(username COLLATE NOCASE)")

    def _migrate_product_formats(self, db: sqlite3.Connection) -> None:
        if db.execute("SELECT 1 FROM app_meta WHERE key='product_formats_v1'").fetchone():
            return
        changes = (('Sunlit Daisy Stems', 'A bright little arrangement for everyday moments.', 'Sunlit Daisy Stem', 'One daisy stem with simple foliage, finished your way.', 'daisy', 'Single stems'), ('Quiet Lavender Sprigs', 'A small bundle of calm, made from binary glyphs.', 'Quiet Lavender Stem', 'One lavender stem with a quiet cluster of tiny florets.', 'lavender_bouquet', 'Single stems'), ('Blush Peony Gift Set', 'Full, ruffled blossoms with a little extra joy.', 'Blush Peony Gift Set', 'Five peony stems in a gift box with a keepsake card.', 'peony', 'Gift sets'), ('Cherry Blossom Keepsake', 'Delicate pink branches for a thoughtful little gift.', 'Cherry Blossom Keepsake', 'Five cherry blossom stems in a gift box with a keepsake card.', 'cherry_blossom', 'Gift sets'))
        for old_name,old_desc,new_name,new_desc,flower,category in changes:
            # Preserve admin-written names/descriptions and all stock/price changes.
            db.execute("UPDATE products SET name=?,description=?,version=version+1,updated_at=? WHERE name=? AND description=? AND art=? AND category=?",
                       (new_name,new_desc,self.clock(),old_name,old_desc,flower,category))
        db.execute("INSERT INTO app_meta VALUES('product_formats_v1','1')")

    def _migrate_arrangements(self, db: sqlite3.Connection) -> None:
        """Transactional upgrade: preserve existing carts and purchased item details."""
        if "line_id" not in {row["name"] for row in db.execute("PRAGMA table_info(cart_items)")}:
            db.execute("ALTER TABLE cart_items RENAME TO cart_items_legacy")
            definition = SCHEMA.split("CREATE TABLE IF NOT EXISTS cart_items(", 1)[1].split(");", 1)[0]
            db.execute("CREATE TABLE cart_items(" + definition + ")")
            rows = db.execute("SELECT c.*,p.art FROM cart_items_legacy c JOIN products p ON p.id=c.product_id").fetchall()
            db.executemany("INSERT INTO cart_items(user_id,product_id,quantity,petal_color,wrap_style,ribbon_color) VALUES(?,?,?,?,?,?)",
                           [(row["user_id"],row["product_id"],row["quantity"],DEFAULT_COLORS[row["art"]],"silk_bow","blue") for row in rows])
            db.execute("DROP TABLE cart_items_legacy")
        if "item_id" not in {row["name"] for row in db.execute("PRAGMA table_info(order_items)")}:
            db.execute("ALTER TABLE order_items RENAME TO order_items_legacy")
            definition = SCHEMA.split("CREATE TABLE IF NOT EXISTS order_items(", 1)[1].split(");", 1)[0]
            db.execute("CREATE TABLE order_items(" + definition + ")")
            db.execute("INSERT INTO order_items(order_id,product_id,product_name,quantity,unit_price_cents) SELECT order_id,product_id,product_name,quantity,unit_price_cents FROM order_items_legacy")
            db.execute("DROP TABLE order_items_legacy")
        if "arrangement_kind" not in {row["name"] for row in db.execute("PRAGMA table_info(order_items)")}:
            db.execute("ALTER TABLE order_items ADD COLUMN arrangement_kind TEXT NOT NULL DEFAULT ''")

    def _require(self, db: sqlite3.Connection, token: str, role: str | None = None) -> Identity:
        if not isinstance(token,str) or not 32 <= len(token) <= 128:
            raise Unauthorized
        row = db.execute("SELECT u.id,u.name,u.email,u.role,u.username FROM users u JOIN sessions s ON s.user_id=u.id WHERE s.token_hash=? AND s.expires_at>?",
                         (sha256(token.encode()).hexdigest(),self.clock())).fetchone()
        if not row: raise Unauthorized
        if role is not None and row["role"] != role: raise Forbidden
        return Identity(**dict(row))

    def whoami(self, token: str) -> Identity:
        with self.connection() as db: return self._require(db,token)

    def login(self, email: str, password: str, role: str | None = None) -> tuple[str,Identity]:
        if not isinstance(email,str) or not isinstance(password,str) or len(email)>254 or not 1 <= len(password)<=256 or (role is not None and (not isinstance(role,str) or role not in {"admin","user"})):
            raise Unauthorized
        email = email.strip().casefold()
        identity = sha256(email.encode()).hexdigest()
        # Failed attempts commit before the exception is raised.
        accepted = None
        with self.connection(True) as db:
            now = self.clock()
            attempt = db.execute("SELECT * FROM login_attempts WHERE identity=?", (identity,)).fetchone()
            if attempt and now-attempt["last_failure"] < 60 and attempt["failures"] >= 5:
                raise LoginLimited
            row = db.execute("SELECT * FROM users WHERE email=? OR username=?", (email,email)).fetchone()
            valid = verify_password(password,row["password_hash"] if row else DUMMY_HASH)
            if row and valid and (role is None or row["role"] == role):
                db.execute("DELETE FROM login_attempts WHERE identity=?", (identity,))
                db.execute("DELETE FROM sessions WHERE expires_at<=?", (now,))
                token = secrets.token_urlsafe(48)
                db.execute("INSERT INTO sessions VALUES(?,?,?)", (sha256(token.encode()).hexdigest(),row["id"],now+SESSION_SECONDS))
                accepted = token, Identity(row["id"],row["name"],row["email"],row["role"],row["username"])
            else:
                failures = attempt["failures"]+1 if attempt and now-attempt["last_failure"] < 60 else 1
                db.execute("INSERT INTO login_attempts VALUES(?,?,?) ON CONFLICT(identity) DO UPDATE SET failures=excluded.failures,last_failure=excluded.last_failure",
                           (identity,failures,now))
        if accepted is None: raise Unauthorized
        return accepted

    def register(self, payload: dict) -> tuple[str, Identity]:
        values = validate_registration(payload)
        # Hash outside the write lock; the unique constraint handles simultaneous signups.
        password_hash = hash_password(values["password"])
        token = secrets.token_urlsafe(48)
        with self.connection(True) as db:
            if db.execute("SELECT 1 FROM users WHERE email=?", (values["email"],)).fetchone():
                raise ValidationError({"email": "An account with this email already exists. Log in instead."})
            if db.execute("SELECT 1 FROM users WHERE username=?", (values["username"],)).fetchone():
                raise ValidationError({"username": "This username is already taken."})
            try:
                cursor = db.execute(
                    "INSERT INTO users(name,email,password_hash,role,username) VALUES(?,?,?,'user',?)",
                    (values["name"], values["email"], password_hash, values["username"]))
            except sqlite3.IntegrityError:
                raise ValidationError({"email": "An account with this email already exists. Log in instead."}) from None
            user_id = int(cursor.lastrowid)
            now = self.clock()
            db.execute("DELETE FROM sessions WHERE expires_at<=?", (now,))
            db.execute("INSERT INTO sessions VALUES(?,?,?)",
                       (sha256(token.encode()).hexdigest(), user_id, now + SESSION_SECONDS))
            identity = Identity(user_id, values["name"], values["email"], "user", values["username"])
        # Account and its session are committed together. Public signup never creates an admin.
        return token, identity

    def logout(self, token: str) -> None:
        if not token: return
        with self.connection(True) as db:
            db.execute("DELETE FROM sessions WHERE token_hash=?", (sha256(token.encode()).hexdigest(),))
        self.feed.publish()

    def _product(self, row: sqlite3.Row) -> ProductView:
        label,key = stock_status(row["stock"])
        kind = arrangement_kind(row["category"])
        return {"id":row["id"],"name":row["name"],"category":row["category"],"description":row["description"],
                "price":money(row["price_cents"]),"price_input":format(Decimal(row["price_cents"])/100,".2f"),
                "stock":row["stock"],"status":label,"status_key":key,"art":row["art"],"image":product_image(row["art"],kind),
                "archived":bool(row["archived"]),"version":row["version"],"default_color":DEFAULT_COLORS[row["art"]],"arrangement_kind":kind,"contents":ARRANGEMENTS[kind]["contents"]}

    def product_detail(self, token: str, product_id: int) -> ProductView:
        with self.connection() as db:
            self._require(db, token, "user")
            if type(product_id) is not int:
                raise Conflict("Choose an available product.")
            row = db.execute("SELECT * FROM products WHERE id=? AND archived=0", (product_id,)).fetchone()
            if row is None:
                raise Conflict("This flower is no longer available in the collection.")
            return self._product(row)

    def create_product(self, token: str, payload: dict) -> int:
        with self.connection(True) as db:
            self._require(db,token,"admin")
            values = validate_product(payload)
            now = self.clock()
            cursor = db.execute("INSERT INTO products(name,category,description,price_cents,stock,art,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
                                (*(values[key] for key in ("name","category","description","price_cents","stock","art")),now,now))
            product_id = cursor.lastrowid
        self.feed.publish()
        return int(product_id)

    def update_product(self, token: str, product_id: int, version: int, payload: dict) -> None:
        with self.connection(True) as db:
            self._require(db,token,"admin")
            values = validate_product(payload)
            row = db.execute("SELECT version FROM products WHERE id=?", (product_id,)).fetchone()
            if not row or type(version) is not int or row["version"]!=version:
                raise Conflict("This product changed, possibly after a checkout. Your entries are still here. Close and reopen the editor to review the latest stock.")
            db.execute("UPDATE products SET name=?,category=?,description=?,price_cents=?,stock=?,art=?,version=version+1,updated_at=? WHERE id=?",
                       (*(values[key] for key in ("name","category","description","price_cents","stock","art")),self.clock(),product_id))
        self.feed.publish()

    def archive_product(self, token: str, product_id: int, version: int, archived: bool) -> None:
        with self.connection(True) as db:
            self._require(db,token,"admin")
            row = db.execute("SELECT version,archived FROM products WHERE id=?", (product_id,)).fetchone()
            if not row or type(version) is not int or row["version"]!=version or type(archived) is not bool:
                raise Conflict("This product changed. Review the refreshed inventory and try again.")
            db.execute("UPDATE products SET archived=?,version=version+1,updated_at=? WHERE id=?", (int(archived),self.clock(),product_id))
        self.feed.publish()

    def _direct_rows(self, db, selection):
        item = direct_item(selection)
        product = db.execute("SELECT * FROM products WHERE id=?", (item["product_id"],)).fetchone()
        if not product:
            raise Conflict("This flower is no longer available.")
        return [{**dict(product), **item, "requested": item["quantity"]}]

    def direct_preview(self, token: str, selection: dict) -> dict:
        with self.connection() as db:
            db.execute("BEGIN")
            user = self._require(db, token, "user")
            lines, total, quote, _, valid = self._cart(db, user.id, selection)
            return {"items": lines, "total": total, "quote": quote, "available": valid}

    def _cart(self, db: sqlite3.Connection, user_id: int, selection=None) -> tuple[list[CartLine],str,str,int,bool]:
        rows = self._direct_rows(db, selection) if selection is not None else db.execute(
            "SELECT p.*,c.line_id,c.quantity,c.petal_color,c.wrap_style,c.ribbon_color,"
            "SUM(c.quantity) OVER(PARTITION BY c.product_id) AS requested "
            "FROM cart_items c JOIN products p ON p.id=c.product_id WHERE c.user_id=? ORDER BY p.id,c.line_id",
            (user_id,)).fetchall()
        lines: list[CartLine] = []
        total, count, valid = 0,0,bool(rows)
        quote = []
        for row in rows:
            kind = arrangement_kind(row["category"])
            available = not row["archived"] and row["requested"] <= row["stock"]
            message = ("No longer available" if row["archived"] else
                       "Only " + str(row["stock"]) + " available across your arrangements" if not available else
                       str(row["stock"]) + " in stock")
            lines.append({
                "line_id":row["line_id"],"product_id":row["id"],"name":row["name"],"category":row["category"],"flower_design":row["art"],
                "image":bouquet_image(row["art"],row["petal_color"],kind),
                "wrap_image":wrap_image(row["wrap_style"],row["ribbon_color"],kind),
                "arrangement_kind":kind,"contents":ARRANGEMENTS[kind]["contents"],
                "petal_color":row["petal_color"],"wrap_style":row["wrap_style"],"ribbon_color":row["ribbon_color"],
                "options_label":arrangement_label(row["petal_color"],row["wrap_style"],row["ribbon_color"]),
                "quantity":row["quantity"],"stock":row["stock"],"unit_price":money(row["price_cents"]),
                "unit_price_cents":row["price_cents"],"archived":bool(row["archived"]),
                "line_total":money(row["quantity"]*row["price_cents"]),"available":available,"availability":message,
                "can_increase":not row["archived"] and row["requested"] < row["stock"]})
            total += row["quantity"]*row["price_cents"]
            count += row["quantity"]
            valid = valid and available
            quote.append([row["line_id"],row["id"],row["quantity"],row["price_cents"],row["archived"],
                          row["petal_color"],row["wrap_style"],row["ribbon_color"],kind])
            if selection is not None:
                quote[-1].extend([row["name"], row["art"]])
        fingerprint = sha256(json.dumps(quote,separators=(",",":")).encode()).hexdigest()
        apply_availability(lines, self._components(db))
        return lines,money(total),fingerprint,count,bool(lines) and all(line["available"] for line in lines)

    def _components(self, db):
        config = db.execute("SELECT value FROM app_meta WHERE key='component_stock'").fetchone()
        config = json.loads(config[0]) if config else {"enabled": False, "version": 0}
        rows = db.execute("SELECT * FROM component_stock").fetchall()
        return {"enabled": config["enabled"], "config_version": config["version"],
                "quantities": {row["key"]: row["stock"] for row in rows},
                "versions": {row["key"]: row["version"] for row in rows}}

    def set_component_stock(self, token, quantities, versions, enabled, config_version):
        changed = False
        with self.connection(True) as db:
            self._require(db, token, "admin")
            try:
                quantities = validate_quantities(quantities)
            except ValueError as error:
                raise ValidationError({"components": str(error)}) from None
            current = self._components(db)
            if type(enabled) is not bool or type(config_version) is not int or not isinstance(versions, dict) or config_version != current["config_version"] or any(
                    versions.get(key, 0) != current["versions"].get(key, 0) for key in quantities):
                raise Conflict("Customization stock changed. Reload quantities before saving.")
            for key, quantity in quantities.items():
                if current["quantities"].get(key, 0) != quantity:
                    db.execute("INSERT INTO component_stock(key,stock,version) VALUES(?,?,1) "
                               "ON CONFLICT(key) DO UPDATE SET stock=excluded.stock,version=component_stock.version+1", (key, quantity))
                    changed = True
            if enabled != current["enabled"]:
                db.execute("INSERT INTO app_meta(key,value) VALUES('component_stock',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                           (json.dumps({"enabled": enabled, "version": current["config_version"] + 1}),))
                changed = True
        if changed:
            self.feed.publish()

    def _change_arrangement(self, db: sqlite3.Connection, user: Identity, product_id: int, delta: int,
                            petal_color: str, wrap_style: str, ribbon_color: str) -> None:
        if type(product_id) is not int or type(delta) is not int or not (delta == -1 or 1 <= delta <= 99):
            raise Conflict("Choose a product and a valid quantity.")
        product = db.execute("SELECT * FROM products WHERE id=?", (product_id,)).fetchone()
        if product is None:
            raise Conflict("This flower is not available.")
        if petal_color == "":
            petal_color = DEFAULT_COLORS[product["art"]]
        if (not isinstance(petal_color,str) or petal_color not in COLORS or
            not isinstance(wrap_style,str) or wrap_style not in WRAPS or
            not isinstance(ribbon_color,str) or ribbon_color not in RIBBON_COLORS):
            raise Conflict("Choose one of the available flower colors, wraps, and ribbon colors.")
        selection = (user.id,product_id,petal_color,wrap_style,ribbon_color)
        current = db.execute(
            "SELECT * FROM cart_items WHERE user_id=? AND product_id=? AND petal_color=? AND wrap_style=? AND ribbon_color=?",
            selection).fetchone()
        previous = current["quantity"] if current else 0
        quantity = previous+delta
        requested = db.execute("SELECT COALESCE(SUM(quantity),0) FROM cart_items WHERE user_id=? AND product_id=?",
                               (user.id,product_id)).fetchone()[0]
        if quantity < 1:
            raise Conflict("Use Remove to take this arrangement out of your cart.")
        if delta > 0 and (product["archived"] or requested+delta > product["stock"]):
            raise Conflict("There is not enough available stock to add another arrangement.")
        if not current and db.execute("SELECT COUNT(*) FROM cart_items WHERE user_id=?", (user.id,)).fetchone()[0] >= 50:
            raise Conflict("Your cart can hold up to 50 arrangements.")
        if current:
            db.execute("UPDATE cart_items SET quantity=? WHERE line_id=? AND user_id=?", (quantity,current["line_id"],user.id))
        else:
            db.execute("INSERT INTO cart_items(user_id,product_id,petal_color,wrap_style,ribbon_color,quantity) VALUES(?,?,?,?,?,?)",
                       (*selection,quantity))
        if delta > 0 and self._components(db)["enabled"] and not self._cart(db, user.id)[4]:
            raise Conflict("There is not enough stock for these colors or finishing touches. Review your cart.")

    def change_cart(self, token: str, product_id: int, delta: int, petal_color: str = "",
                    wrap_style: str = "silk_bow", ribbon_color: str = "blue") -> None:
        with self.connection(True) as db:
            user = self._require(db,token,"user")
            if type(delta) is not int or delta not in {-1, 1}:
                raise Conflict("Choose a valid quantity change.")
            self._change_arrangement(db,user,product_id,delta,petal_color,wrap_style,ribbon_color)
        self.feed.publish()

    def add_arrangements(self, token: str, selection: dict) -> None:
        with self.connection(True) as db:
            user = self._require(db, token, "user")
            item = direct_item(selection)
            self._change_arrangement(db, user, item["product_id"], item["quantity"],
                item["petal_color"], item["wrap_style"], item["ribbon_color"])
        self.feed.publish()

    def change_cart_line(self, token: str, line_id: int, delta: int) -> None:
        with self.connection(True) as db:
            user = self._require(db,token,"user")
            if type(delta) is not int or delta not in {-1, 1}:
                raise Conflict("Choose a valid quantity change.")
            if type(line_id) is not int:
                raise Conflict("That arrangement is no longer in your cart.")
            row = db.execute("SELECT * FROM cart_items WHERE line_id=? AND user_id=?", (line_id,user.id)).fetchone()
            if row is None:
                raise Conflict("That arrangement is no longer in your cart.")
            self._change_arrangement(db,user,row["product_id"],delta,row["petal_color"],row["wrap_style"],row["ribbon_color"])
        self.feed.publish()

    def remove_cart_line(self, token: str, line_id: int) -> None:
        with self.connection(True) as db:
            user = self._require(db,token,"user")
            if type(line_id) is not int:
                raise Conflict("Choose an arrangement to remove.")
            db.execute("DELETE FROM cart_items WHERE line_id=? AND user_id=?", (line_id,user.id))
        self.feed.publish()

    def remove_cart(self, token: str, product_id: int) -> None:
        with self.connection(True) as db:
            user = self._require(db,token,"user")
            db.execute("DELETE FROM cart_items WHERE user_id=? AND product_id=?", (user.id,product_id))
        self.feed.publish()

    def _order(self, db: sqlite3.Connection, row: sqlite3.Row) -> OrderView:
        items = db.execute("SELECT product_name,quantity,petal_color,wrap_style,ribbon_color,arrangement_kind FROM order_items WHERE order_id=? ORDER BY product_id,item_id", (row["id"],)).fetchall()
        return {"id":row["id"],"reference":f"BC-{row['id']:05d}","customer":row["customer"],"total":money(row["total_cents"]),
                "summary":"\n".join(f"{item['quantity']} x {item['product_name']}" +
                    ("\n  " + ARRANGEMENTS[item["arrangement_kind"]]["contents"] if item["arrangement_kind"] else "") +
                    ("\n  " + arrangement_label(item["petal_color"],item["wrap_style"],item["ribbon_color"]) if item["petal_color"] else "")
                    for item in items),
                "placed":datetime.fromtimestamp(row["created_at"],timezone.utc).astimezone(timezone(timedelta(hours=8))).strftime("%d %b %Y, %I:%M %p"),
                "payment_method": row["payment_method"], "payment_label": PAYMENTS.get(row["payment_method"], "Demo checkout"),
                "payment_status": "simulated_paid"}

    def order_history(self, token: str, page: int = 1) -> dict:
        with self.connection() as db:
            db.execute("BEGIN")
            user = self._require(db, token, "user")
            total = db.execute("SELECT COUNT(*) FROM orders WHERE user_id=?", (user.id,)).fetchone()[0]
            pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
            page = min(max(1, int(page)), pages)
            rows = db.execute(
                "SELECT o.*,u.name AS customer FROM orders o JOIN users u ON u.id=o.user_id "
                "WHERE o.user_id=? ORDER BY o.created_at DESC,o.id DESC LIMIT ? OFFSET ?",
                (user.id, PAGE_SIZE, (page - 1) * PAGE_SIZE)).fetchall()
            count = db.execute("SELECT COALESCE(SUM(quantity),0) FROM cart_items WHERE user_id=?", (user.id,)).fetchone()[0]
            return {"identity": user, "orders": [self._order(db, row) for row in rows],
                    "page": page, "pages": pages, "total": total, "cart_count": count}

    def receipt(self, token: str, order_id: int) -> OrderView:
        with self.connection() as db:
            user = self._require(db,token,"user")
            row = db.execute("SELECT o.*,u.name AS customer FROM orders o JOIN users u ON u.id=o.user_id WHERE o.id=? AND o.user_id=?", (order_id,user.id)).fetchone()
            if not row: raise Conflict("That order is not available for this account.")
            return self._order(db,row)

    def _gift_items(self, db, order_id):
        rows = db.execute("SELECT i.*,p.art AS current_design,p.category AS current_category FROM order_items i "
                          "JOIN products p ON p.id=i.product_id WHERE i.order_id=? ORDER BY i.item_id", (order_id,)).fetchall()
        seed_designs = {product[0]: product[5] for product in SEED_PRODUCTS}
        return [purchased_flower(index, row["product_name"], row["flower_design"] or seed_designs.get(row["product_name"], row["current_design"]),
                    row["arrangement_kind"] or arrangement_kind(row["current_category"]), row["petal_color"], row["wrap_style"], row["ribbon_color"])
                for index, row in enumerate(rows)]

    def gift_editor(self, token, order_id):
        with self.connection() as db:
            db.execute("BEGIN")
            user = self._require(db, token, "user")
            if type(order_id) is not int or not db.execute("SELECT 1 FROM orders WHERE id=? AND user_id=?", (order_id, user.id)).fetchone():
                raise Conflict("That purchased order is not available for this account.")
            row = db.execute("SELECT * FROM gifts WHERE order_id=? AND user_id=?", (order_id, user.id)).fetchone()
            payload = {**json.loads(row["payload"]), "id": row["id"]} if row else {}
            return {"items": self._gift_items(db, order_id), "gift": public_gift(payload) if row else None,
                    "selected_key": payload.get("selected_key", "0"), "version": row["version"] if row else 0,
                    "active": bool(row["active"]) if row else False}

    def save_gift(self, token, order_id, payload, expected_version=0):
        with self.connection(True) as db:
            user = self._require(db, token, "user")
            if type(order_id) is not int or not db.execute("SELECT 1 FROM orders WHERE id=? AND user_id=?", (order_id, user.id)).fetchone():
                raise Conflict("That purchased order is not available for this account.")
            try:
                values = validate_gift(payload, self._gift_items(db, order_id))
            except ValueError as error:
                raise ValidationError({"gift": str(error)}) from None
            old = db.execute("SELECT * FROM gifts WHERE order_id=? AND user_id=?", (order_id, user.id)).fetchone()
            if old and json.loads(old["payload"]) == values and old["active"]:
                return {"gift": public_gift({**values, "id": old["id"]}), "version": old["version"]}
            if type(expected_version) is not int or expected_version != (old["version"] if old else 0):
                raise Conflict("This letter changed in another window. Reload it before saving.")
            gift_id = old["id"] if old else secrets.token_urlsafe(24)
            version, now = (old["version"] + 1 if old else 1), self.clock()
            db.execute("INSERT INTO gifts(id,order_id,user_id,payload,active,version,created_at,updated_at) VALUES(?,?,?,?,1,?,?,?) "
                       "ON CONFLICT(order_id) DO UPDATE SET payload=excluded.payload,active=1,version=excluded.version,updated_at=excluded.updated_at",
                       (gift_id, order_id, user.id, json.dumps(values, ensure_ascii=False), version, now, now))
            return {"gift": public_gift({**values, "id": gift_id}), "version": version}

    def disable_gift(self, token, order_id, expected_version):
        with self.connection(True) as db:
            user = self._require(db, token, "user")
            row = db.execute("SELECT * FROM gifts WHERE order_id=? AND user_id=?", (order_id, user.id)).fetchone()
            if not row:
                raise Conflict("That letter is not available for this account.")
            if type(expected_version) is not int or expected_version != row["version"]:
                raise Conflict("This letter changed. Reload it before changing sharing.")
            if row["active"]:
                db.execute("UPDATE gifts SET active=0,version=version+1,updated_at=? WHERE id=?", (self.clock(), row["id"]))
            return row["version"] + int(bool(row["active"]))

    def public_gift(self, gift_id):
        if not isinstance(gift_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{32}", gift_id):
            raise Conflict("This flower letter is unavailable. Check the link with its sender.")
        with self.connection() as db:
            row = db.execute("SELECT id,payload FROM gifts WHERE id=? AND active=1", (gift_id,)).fetchone()
            if not row:
                raise Conflict("This flower letter is unavailable. Check the link with its sender.")
            return public_gift({**json.loads(row["payload"]), "id": row["id"]})

    def checkout(self, token: str, request_key: str, expected_quote: str, payment_method: str = "demo", selection=None, cart_line_ids=None) -> OrderView:
        if not isinstance(request_key,str) or not re.fullmatch(r"[a-f0-9]{32}",request_key):
            raise Conflict("Reload your cart and try again.")
        try:
            payment_label(payment_method)
        except ValueError as error:
            raise Conflict(str(error)) from None
        with self.connection(True) as db:
            user = self._require(db,token,"user")
            previous = db.execute("SELECT o.*,u.name AS customer FROM orders o JOIN users u ON u.id=o.user_id WHERE o.user_id=? AND o.request_key=?", (user.id,request_key)).fetchone()
            if previous: return self._order(db,previous)
            if selection is not None and cart_line_ids is not None:
                raise Conflict("Choose either a direct purchase or selected cart items.")
            lines,_,quote,_,valid = self._cart(db,user.id,selection)
            if cart_line_ids is not None:
                selected = selected_cart_summary(lines, cart_line_ids, self._components(db))
                lines, quote, valid = selected["items"], selected["quote"], selected["available"]
            if not lines: raise Conflict("Your cart is empty. Add a flower first.")
            if not valid: raise Conflict("This arrangement or its supplies are unavailable. Choose another finish or flower." if selection is not None else "Some items are unavailable at the requested quantity. Review your cart.")
            if not hmac.compare_digest(str(expected_quote),quote):
                raise Conflict("This flower's details changed. Review the refreshed total and confirm again." if selection is not None else "Your cart or product prices changed. Review the refreshed total and try checkout again.")
            rows = self._direct_rows(db, selection) if selection is not None else db.execute("SELECT p.*,c.line_id,c.quantity,c.petal_color,c.wrap_style,c.ribbon_color FROM cart_items c JOIN products p ON p.id=c.product_id WHERE c.user_id=?", (user.id,)).fetchall()
            if cart_line_ids is not None:
                rows = [row for row in rows if row["line_id"] in cart_line_ids]
            total = sum(row["quantity"]*row["price_cents"] for row in rows)
            cursor = db.execute("INSERT INTO orders(user_id,request_key,total_cents,created_at,payment_method) VALUES(?,?,?,?,?)", (user.id,request_key,total,self.clock(),payment_method))
            order_id = cursor.lastrowid
            if self._components(db)["enabled"]:
                for key, quantity in demand(lines).items():
                    db.execute("UPDATE component_stock SET stock=stock-?,version=version+1 WHERE key=?", (quantity, key))
            for row in rows:
                db.execute("UPDATE products SET stock=stock-?,version=version+1,updated_at=? WHERE id=?", (row["quantity"],self.clock(),row["id"]))
                db.execute("INSERT INTO order_items(order_id,product_id,product_name,quantity,unit_price_cents,petal_color,wrap_style,ribbon_color,arrangement_kind,flower_design) VALUES(?,?,?,?,?,?,?,?,?,?)",
                           (order_id,row["id"],row["name"],row["quantity"],row["price_cents"],row["petal_color"],row["wrap_style"],row["ribbon_color"],arrangement_kind(row["category"]),row["art"]))
            if selection is None:
                if cart_line_ids is None:
                    db.execute("DELETE FROM cart_items WHERE user_id=?", (user.id,))
                else:
                    db.executemany("DELETE FROM cart_items WHERE user_id=? AND line_id=?", [(user.id, value) for value in cart_line_ids])
            row = db.execute("SELECT o.*,u.name AS customer FROM orders o JOIN users u ON u.id=o.user_id WHERE o.id=?", (order_id,)).fetchone()
            receipt = self._order(db,row)
        self.feed.publish()
        return receipt

    def snapshot(self, token: str, view: str, page: int = 1, search: str = "", archived: bool = False, selected_product_id: int = 0, category_filter: str = "", sort_order: str = "featured") -> dict:
        if view not in {"admin","user"}: raise Forbidden
        with self.connection() as db:
            # Keep products, totals, and orders from the same committed database snapshot.
            db.execute("BEGIN")
            user = self._require(db,token,"admin" if view=="admin" else "user")
            search = search[:100] if isinstance(search,str) else ""
            escaped = search.replace("\\","\\\\").replace("%","\\%").replace("_","\\_")
            pattern = "%"+escaped+"%"
            clause = "archived=? AND (name LIKE ? ESCAPE '\\' OR category LIKE ? ESCAPE '\\')"
            params = (int(archived) if view=="admin" else 0,pattern,pattern)
            category_filter = category_filter if isinstance(category_filter,str) and len(category_filter)<=40 else ""
            ordering = "id"
            if view == "user":
                if category_filter:
                    clause += " AND category=?"
                    params = (*params,category_filter)
                ordering = {
                    "featured":"id", "price_low":"price_cents,id",
                    "price_high":"price_cents DESC,id", "name":"name COLLATE NOCASE,id",
                }.get(sort_order if isinstance(sort_order,str) else "featured","id")
            total = db.execute("SELECT COUNT(*) FROM products WHERE "+clause,params).fetchone()[0]
            pages = max(1,(total+PAGE_SIZE-1)//PAGE_SIZE)
            page = min(max(1,int(page)),pages)
            products = db.execute("SELECT * FROM products WHERE "+clause+" ORDER BY "+ordering+" LIMIT ? OFFSET ?", (*params,PAGE_SIZE,(page-1)*PAGE_SIZE)).fetchall()
            result = {"identity":user,"products":[self._product(row) for row in products],"page":page,"pages":pages,"total":total,
                      "components": self._components(db)}
            if view=="admin":
                active = db.execute("SELECT COUNT(*) AS count,COALESCE(SUM(stock),0) AS units,COALESCE(SUM(stock<=?),0) AS low FROM products WHERE archived=0", (LOW_STOCK,)).fetchone()
                orders = db.execute("SELECT o.*,u.name AS customer FROM orders o JOIN users u ON u.id=o.user_id ORDER BY o.created_at DESC,o.id DESC LIMIT 20").fetchall()
                result.update(active_products=active["count"],total_units=active["units"],low_products=active["low"],
                              order_count=db.execute("SELECT COUNT(*) FROM orders").fetchone()[0],orders=[self._order(db,row) for row in orders])
            else:
                result["categories"] = [row[0] for row in db.execute(
                    "SELECT DISTINCT category FROM products WHERE archived=0 ORDER BY category COLLATE NOCASE")]
                lines,total_price,quote,count,valid = self._cart(db,user.id)
                selected = db.execute("SELECT * FROM products WHERE id=? AND archived=0", (selected_product_id,)).fetchone()
                result["selected_product"] = self._product(selected) if selected else None
                latest = db.execute("SELECT id FROM orders WHERE user_id=? ORDER BY id DESC LIMIT 1", (user.id,)).fetchone()
                result.update(cart=lines,cart_total=total_price,cart_quote=quote,cart_count=count,checkout_allowed=valid,last_order_id=latest["id"] if latest else 0)
            return result
