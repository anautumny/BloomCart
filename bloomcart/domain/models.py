"""Public view contracts; never include credentials or password hashes."""
from dataclasses import dataclass
from typing import TypedDict, NotRequired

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
