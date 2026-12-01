"""Operator commands, run locally with Firebase server credentials."""
import argparse

from firebase_admin import auth

from bloomcart.backend.persistence.firebase_store import FirebaseStore
from bloomcart.domain.errors import StorageUnavailable


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["check", "seed-catalog", "grant-admin", "revoke-admin"])
    parser.add_argument("email", nargs="?")
    args = parser.parse_args()
    store = FirebaseStore()
    try:
        if args.command == "check":
            auth.list_users(max_results=1, app=store.app)
            list(store.db.collection("products").limit(1).stream(timeout=5))
            print(f"Connected to Firebase Auth and Firestore: {store.app.project_id}")
        elif args.command == "seed-catalog":
            print("Catalog seeded." if store.seed_catalog() else "Catalog already seeded; existing data preserved.")
        else:
            if not args.email:
                parser.error("Provide the email of an existing Firebase Authentication account.")
            user = auth.get_user_by_email(args.email.strip().casefold(), app=store.app)
            claims = dict(user.custom_claims or {})
            if args.command == "grant-admin":
                claims["admin"] = True
            else:
                claims.pop("admin", None)
            auth.set_custom_user_claims(user.uid, claims, app=store.app)
            auth.revoke_refresh_tokens(user.uid, app=store.app)
            print(f"Updated admin access for {user.email}. Log in again to continue.")
    except StorageUnavailable as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
