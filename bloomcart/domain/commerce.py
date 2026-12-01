"""Pure validation, prices, product views and checkout selection rules."""
from collections import Counter
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
import re
from bloomcart.config.settings import LOW_STOCK, OVERSTOCK
from bloomcart.domain.art_catalog import (FLOWERS, COLORS, WRAPS, RIBBON_COLORS,
    DEFAULT_COLORS, ARRANGEMENTS, arrangement_kind, product_image)
from bloomcart.domain.errors import Conflict, ValidationError
from bloomcart.domain.inventory import apply_availability
from bloomcart.domain.models import ProductView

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
    if not isinstance(confirmation, str) or not confirmation:
        errors["password_confirmation"] = "Confirm your password."
    elif password != confirmation:
        errors["password_confirmation"] = "Your passwords must match."
    if errors:
        raise ValidationError(errors)
    return {"name": name.strip(), "email": email.strip().casefold(), "password": password, "username": username}


def validate_login(payload):
    payload = payload if isinstance(payload, dict) else {}
    errors = {}
    identity, password = payload.get("email", ""), payload.get("password", "")
    if not isinstance(identity, str) or not identity.strip():
        errors["email"] = "Enter your email or username."
    elif len(identity) > 254:
        errors["email"] = "Use 254 characters or fewer."
    if not isinstance(password, str) or not password:
        errors["password"] = "Enter your password."
    elif len(password) > 256:
        errors["password"] = "Use 256 characters or fewer."
    if errors:
        raise ValidationError(errors)



def product_view(row) -> ProductView:
    label,key = stock_status(row["stock"])
    kind = arrangement_kind(row["category"])
    return {"id":row["id"],"name":row["name"],"category":row["category"],"description":row["description"],
            "price":money(row["price_cents"]),"price_input":format(Decimal(row["price_cents"])/100,".2f"),
            "stock":row["stock"],"status":label,"status_key":key,"art":row["art"],"image":product_image(row["art"],kind),
            "archived":bool(row["archived"]),"version":row["version"],"default_color":DEFAULT_COLORS[row["art"]],"arrangement_kind":kind,"contents":ARRANGEMENTS[kind]["contents"]}
