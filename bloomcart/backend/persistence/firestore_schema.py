"""Physical Firestore paths, independent of business rules and UI code."""
from bloomcart.domain.errors import Conflict

LAYOUT_MARKER = "system/app/metadata/layout"
ORGANIZED_COLLECTIONS = {
    "profiles": "users",
    "usernames": "system/auth/usernames",
    "sessions": "system/auth/sessions",
    "checkout_requests": "system/checkout/requests",
    "component_stock": "system/inventory/components",
    "app_meta": "system/app/metadata",
    "products": "products",
    "orders": "orders",
    "gifts": "gifts",
}
MOVED_COLLECTIONS = ("profiles", "usernames", "sessions", "carts", "checkout_requests", "component_stock", "app_meta")


def collection_path(name, layout):
    if layout not in {"legacy", "organized"}:
        raise Conflict("Unknown Firestore data layout.")
    return ORGANIZED_COLLECTIONS.get(name, name) if layout == "organized" else name


def document_path(name, document, layout):
    document = str(document)
    if not document or "/" in document:
        raise Conflict("Invalid database document identifier.")
    if layout == "organized" and name == "carts":
        return f"users/{document}/private/cart"
    return f"{collection_path(name, layout)}/{document}"
