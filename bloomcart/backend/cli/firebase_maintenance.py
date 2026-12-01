"""Backed-up, transactional cleanup of account metadata and expired sessions.

Default execution is a dry run. No accounts, products, orders, gifts, carts, or
checkout idempotency records are deleted. Credential values are never printed.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from uuid import uuid4
from firebase_admin import auth
from google.cloud.firestore_v1.base_query import FieldFilter
from bloomcart.config import settings
from bloomcart.backend.account_profiles import is_password_hash, profile_document
from bloomcart.domain.errors import Conflict
from bloomcart.domain.models import Identity
from bloomcart.domain.commerce import validate_username
from bloomcart.backend.persistence.firestore_schema import document_path


def plan_documents(accounts, profiles, usernames, sessions, verification, now, *, layout="legacy"):
    actions = []
    for uid, previous in profiles.items():
        account = accounts.get(uid)
        if account is None:
            raise Conflict("A profile has no Firebase Auth account. Review it before cleanup.")
        username = validate_username(previous.get("username", ""))
        owner = usernames.get(username)
        if owner and owner.get("uid") != uid:
            raise Conflict("A username index points at a different account. Review it before cleanup.")
        if not is_password_hash(previous.get("password_hash")):
            raise Conflict("An account needs a successful password login to populate its real password hash before cleanup.")
        identity = Identity(uid, account["name"], account["email"], account["role"], username)
        updated = profile_document(identity, previous, now, created_at=account.get("created_at"))
        if updated != previous:
            actions.append({"path": document_path("profiles", uid, layout), "before": previous, "after": updated})
        if owner is None:
            actions.append({"path": document_path("usernames", username, layout), "before": None, "after": {"uid": uid}})
    for doc_id, row in sessions.items():
        if isinstance(row.get("expires_at"), (int, float)) and row["expires_at"] <= now:
            actions.append({"path": document_path("sessions", doc_id, layout), "before": row, "after": None})
    for doc_id, row in verification.items():
        actions.append({"path": f"verification_requests/{doc_id}", "before": row, "after": None})
    return actions


def build_plan(store, *, prune_expired=False, prune_verification=False):
    accounts = {}
    for user in auth.list_users(app=store.app).iterate_all():
        created = user.user_metadata.creation_timestamp
        accounts[user.uid] = {"name": user.display_name or user.email or "Customer", "email": user.email or "",
            "role": "admin" if (user.custom_claims or {}).get("admin") is True else "user",
            "created_at": created / 1000 if created else None}
    profiles = {doc.id: doc.to_dict() for doc in store._collection("profiles").stream(timeout=15)}
    usernames = {doc.id: doc.to_dict() for doc in store._collection("usernames").stream(timeout=15)}
    now = store.clock()
    sessions = ({doc.id: doc.to_dict() for doc in store._collection("sessions").where(
        filter=FieldFilter("expires_at", "<=", now)).stream(timeout=15)} if prune_expired else {})
    verification = ({doc.id: doc.to_dict() for doc in store.db.collection("verification_requests").stream(timeout=15)}
        if prune_verification else {})
    return plan_documents(accounts, profiles, usernames, sessions, verification, now, layout=store.data_layout)


def summary(actions):
    return {"profiles_to_standardize": sum(a["path"].startswith(("profiles/", "users/")) for a in actions),
        "username_indexes_to_create": sum(a["path"].startswith(("usernames/", "system/auth/usernames/")) for a in actions),
        "expired_sessions_to_remove": sum(a["path"].startswith(("sessions/", "system/auth/sessions/")) for a in actions),
        "retired_verification_records_to_remove": sum(a["path"].startswith("verification_requests/") for a in actions)}


def _json_value(value):
    if isinstance(value, datetime):
        return {"__timestamp__": value.isoformat()}
    if isinstance(value, dict):
        return {key: _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    return value


def _from_json(value):
    if isinstance(value, dict) and set(value) == {"__timestamp__"}:
        return datetime.fromisoformat(value["__timestamp__"])
    if isinstance(value, dict):
        return {key: _from_json(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_from_json(item) for item in value]
    return value


def _validate_actions(actions):
    if len(actions) > 400:
        raise Conflict("This maintenance run exceeds the single-transaction limit. Review a bounded migration first.")
    allowed = {"profiles", "usernames", "sessions", "verification_requests"}
    seen = set()
    for action in actions:
        parts = action["path"].split("/")
        legacy = len(parts) == 2 and parts[0] in allowed
        organized = ((len(parts) == 2 and parts[0] == "users") or
            (len(parts) == 4 and parts[:2] == ["system", "auth"] and parts[2] in {"usernames", "sessions"}))
        if not (legacy or organized) or not all(parts) or action["path"] in seen:
            raise Conflict("Maintenance is restricted to reviewed account metadata and temporary records.")
        seen.add(action["path"])


def apply_plan(store, actions):
    _validate_actions(actions)
    if not actions:
        return None
    path = write_backup(store, {"kind": "account_cleanup", "actions": actions})
    commit_plan(store, actions)
    return path


def write_backup(store, data):
    """Write a private local backup before any reviewed transaction is executed."""
    root = settings.ROOT.resolve()
    directory = (root / ".secrets/firestore-backups").resolve()
    if not directory.is_relative_to(root):
        raise Conflict("The backup directory must stay inside the project workspace.")
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:8] + ".json")
    backup = {"project_id": store.app.project_id, "created_at": datetime.now(timezone.utc), **data}
    # Back up every affected record before the transaction can change anything.
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as output:
        json.dump(_json_value(backup), output, indent=2)
    return path


def commit_plan(store, actions):
    _validate_actions(actions)
    def commit(tx):
        refs = [(store.db.document(action["path"]), action) for action in actions]
        for ref, action in refs:
            if ref.get(transaction=tx, timeout=5).to_dict() != action["before"]:
                raise Conflict("A reviewed record changed. No cleanup was applied; run a new dry run.")
        for ref, action in refs:
            if action["after"] is None:
                tx.delete(ref)
            elif action["before"] is None:
                tx.create(ref, action["after"])
            else:
                tx.set(ref, action["after"])
    if actions:
        store._run(commit)


def restore_backup(store, path):
    with Path(path).open(encoding="utf-8") as source:
        backup = _from_json(json.load(source))
    if backup["project_id"] != store.app.project_id:
        raise Conflict("This backup belongs to a different Firebase project.")
    actions = [{"path": action["path"], "before": action["after"], "after": action["before"]}
        for action in backup["actions"]]
    # Restoring also aborts if any document changed since maintenance.
    commit_plan(store, actions)
    return summary(backup["actions"])


def main():
    from bloomcart.backend.persistence.firebase_store import FirebaseStore
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--prune-expired", action="store_true")
    parser.add_argument("--prune-verification", action="store_true", help="Only after the old deployed verification flow has been removed.")
    parser.add_argument("--restore", type=Path)
    args = parser.parse_args()
    store = FirebaseStore()
    if args.restore:
        if not args.apply:
            parser.error("Restoration requires --apply.")
        print(json.dumps({"restored": restore_backup(store, args.restore)}))
        return
    actions = build_plan(store, prune_expired=args.prune_expired, prune_verification=args.prune_verification)
    result = {"dry_run": not args.apply, **summary(actions)}
    if args.apply:
        backup = apply_plan(store, actions)
        result["backup"] = str(backup) if backup else None
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
