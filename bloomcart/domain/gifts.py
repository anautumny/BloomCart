"""Validated simulated-payment choices and digital flower-letter snapshots."""
from typing import TypedDict
from bloomcart.domain.errors import ValidationError
from bloomcart.domain.art_catalog import (FLOWERS, COLORS, WRAPS, RIBBON_COLORS, DEFAULT_COLORS,
    ARRANGEMENTS, bouquet_image, wrap_image, arrangement_label)

PAYMENTS = {"gcash": "GCash", "maya": "Maya", "card": "Bank card", "demo": "Simulated payment"}
GIFT_THEMES = {"rose": "Blush rose", "sage": "Garden sage", "ivory": "Warm ivory"}


class PurchasedFlower(TypedDict):
    key: str
    name: str
    art: str
    kind: str
    petal: str
    wrap: str
    ribbon: str
    label: str


class GiftView(TypedDict):
    id: str
    flower_name: str
    art: str
    kind: str
    petal: str
    wrap: str
    ribbon: str
    sender: str
    recipient: str
    title: str
    message: str
    theme: str


EMPTY_GIFT: GiftView = {"id": "", "flower_name": "A little bloom", "art": "rose", "kind": "bouquet",
    "petal": "rose", "wrap": "silk_bow", "ribbon": "blue", "sender": "", "recipient": "",
    "title": "A little bloom for you", "message": "", "theme": "rose"}


def payment_label(method):
    if not isinstance(method, str) or method not in PAYMENTS:
        raise ValueError("Choose a payment method.")
    return PAYMENTS[method]


def purchased_flower(index, name, art, kind, petal, wrap, ribbon) -> PurchasedFlower:
    art = art if art in FLOWERS else "rose"
    kind = kind if kind in ARRANGEMENTS else "bouquet"
    petal = petal if petal in COLORS else DEFAULT_COLORS[art]
    wrap = wrap if wrap in WRAPS else "silk_bow"
    ribbon = ribbon if ribbon in RIBBON_COLORS else "blue"
    return {"key": str(index), "name": name, "art": art, "kind": kind, "petal": petal,
            "wrap": wrap, "ribbon": ribbon, "label": name + " · " + COLORS[petal]["name"] + " · " + ARRANGEMENTS[kind]["name"]}


def validate_gift(payload, items):
    if not isinstance(payload, dict):
        raise ValidationError({"gift": "Enter your letter details."})
    item = next((item for item in items if item["key"] == str(payload.get("selected_key", ""))), None)
    errors = {} if item is not None else {"selected_key": "Choose a flower from this purchased order."}
    result = {}
    for key, limit in (("sender", 80), ("recipient", 80), ("title", 100), ("message", 4000)):
        value = payload.get(key, "")
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > limit:
            label = {"sender": "the sender's name", "recipient": "the recipient's name", "title": "a letter title", "message": "your message"}[key]
            errors[key] = f"Enter {label} using 1–{limit} characters."
        else:
            result[key] = value.strip()
    theme = payload.get("theme", "")
    if not isinstance(theme, str) or theme not in GIFT_THEMES:
        errors["theme"] = "Choose an available envelope color."
    if errors:
        raise ValidationError(errors)
    # All flower details come from the authenticated customer's order snapshot.
    # Ignore supplied styling keys so older clients cannot restyle a purchase.
    return {**result, "theme": theme, "selected_key": item["key"], "flower_name": item["name"],
            **{key: item[key] for key in ("art", "kind", "petal", "wrap", "ribbon")}}


def public_gift(row) -> GiftView:
    # Publish only intentional letter content. Never include owner UID, order ID,
    # purchase amounts, account email, sessions or internal edit versions.
    return {key: row.get(key, default) for key, default in EMPTY_GIFT.items()}


def gift_image(gift):
    return bouquet_image(gift["art"], gift["petal"], gift["kind"])


def gift_wrap(gift):
    return wrap_image(gift["wrap"], gift["ribbon"], gift["kind"])
