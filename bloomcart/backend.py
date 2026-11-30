"""Select persistence explicitly; Firebase failures never fall back to demo data."""
from bloomcart.settings import BACKEND, DATABASE


def create_store():
    if BACKEND == "sqlite":
        from bloomcart.store import Store
        return Store(DATABASE)
    if BACKEND == "firebase":
        from bloomcart.firebase_store import FirebaseStore
        return FirebaseStore()
    raise ValueError("BLOOMCART_BACKEND must be firebase or sqlite.")
