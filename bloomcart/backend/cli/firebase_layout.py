"""Consolidate legacy Firestore collections into users and system subcollections.

Default execution only reviews counts. Apply requires exclusive database use:
stop running apps or explicitly retire the old release and stop the local app.
Products, orders, gifts and Firebase Auth are untouched.
"""
from datetime import datetime, timezone
import argparse
import json

from bloomcart.backend.cli.firebase_maintenance import write_backup
from bloomcart.backend.persistence.firestore_schema import LAYOUT_MARKER, MOVED_COLLECTIONS, document_path
from bloomcart.domain.errors import Conflict

MAX_RECORDS = 180
LEGACY_COLLECTIONS = (*MOVED_COLLECTIONS, "verification_requests")
GROUPS = {
    "system/auth": {"name": "Authentication"},
    "system/checkout": {"name": "Checkout protection"},
    "system/inventory": {"name": "Customization inventory"},
    "system/app": {"name": "Application configuration"},
}


def _rows(store, collection, transaction=None):
    query = store.db.collection(collection).limit(MAX_RECORDS + 1)
    snapshots = query.stream(transaction=transaction, timeout=15)
    rows = {doc.id: doc.to_dict() for doc in snapshots}
    if len(rows) > MAX_RECORDS:
        raise Conflict("The layout migration exceeds its bounded transaction size. No changes applied.")
    return rows


def build_layout_plan(store):
    sources = {name: _rows(store, name) for name in LEGACY_COLLECTIONS}
    if sum(map(len, sources.values())) > MAX_RECORDS:
        raise Conflict("The layout migration exceeds its bounded transaction size. No changes applied.")
    marker = store._read(store.db.document(LAYOUT_MARKER))
    if marker and marker.get("version") == 2:
        if any(sources.values()):
            raise Conflict("Legacy records appeared after migration. Stop the old app and review those records.")
        return {"sources": sources, "actions": [], "already_organized": True}
    if marker is not None:
        raise Conflict("An unknown layout marker already exists. Review it before migrating.")
    profiles = sources["profiles"]
    if not set(sources["carts"]).issubset(profiles):
        raise Conflict("A legacy cart has no matching account profile. Review it before migrating.")
    for username, row in sources["usernames"].items():
        profile = profiles.get(row.get("uid"))
        if not profile or profile.get("username") != username:
            raise Conflict("A legacy username index disagrees with its account profile.")
    actions = []
    for name, rows in sources.items():
        for doc_id, row in rows.items():
            retired = name == "verification_requests" or (
                name == "sessions" and isinstance(row.get("expires_at"), (int, float))
                and row["expires_at"] <= store.clock())
            if not retired:
                target = document_path(name, doc_id, "organized")
                if target == LAYOUT_MARKER:
                    raise Conflict("A legacy record conflicts with the reserved layout marker.")
                previous = store._read(store.db.document(target))
                if previous is not None and previous != row:
                    raise Conflict("A destination already contains different data. No records will be overwritten.")
                actions.append({"path": target, "before": previous, "after": row})
            actions.append({"path": f"{name}/{doc_id}", "before": row, "after": None})
    for path, value in GROUPS.items():
        previous = store._read(store.db.document(path))
        actions.append({"path": path, "before": previous, "after": previous if previous is not None else value})
    actions.append({"path": LAYOUT_MARKER, "before": None,
        "after": {"version": 2, "migrated_at": datetime.fromtimestamp(store.clock(), timezone.utc)}})
    return {"sources": sources, "actions": actions, "already_organized": False}


def layout_summary(plan):
    return {"already_organized": plan["already_organized"],
        "legacy_records_by_collection": {name: len(rows) for name, rows in plan["sources"].items()},
        "writes": sum(a["before"] != a["after"] for a in plan["actions"]),
        "target_top_level_collections": ["users", "products", "orders", "gifts", "system"]}


def _validate_plan(plan):
    if set(plan["sources"]) != set(LEGACY_COLLECTIONS) or len(plan["actions"]) > 400:
        raise Conflict("Invalid or oversized layout migration plan.")
    allowed = set(GROUPS) | {LAYOUT_MARKER}
    for name, rows in plan["sources"].items():
        for doc_id in rows:
            allowed.add(document_path(name, doc_id, "legacy"))
            if name != "verification_requests":
                allowed.add(document_path(name, doc_id, "organized"))
    seen = set()
    for action in plan["actions"]:
        if action["path"] not in allowed or action["path"] in seen:
            raise Conflict("Layout migration cannot modify unrelated records.")
        seen.add(action["path"])


def commit_layout_plan(store, plan):
    _validate_plan(plan)
    if not plan["actions"]:
        return

    def commit(tx):
        # Query again inside the transaction, catching added or removed records
        # as well as edits between review and apply. Every read precedes writes.
        for name, expected in plan["sources"].items():
            if _rows(store, name, tx) != expected:
                raise Conflict("Legacy data changed after review. No migration applied; review a new plan.")
        refs = [(store.db.document(a["path"]), a) for a in plan["actions"]]
        for ref, action in refs:
            if store._read(ref, tx) != action["before"]:
                raise Conflict("A migration source or destination changed. No migration applied.")
        for ref, action in refs:
            if action["before"] == action["after"]:
                continue
            if action["after"] is None:
                tx.delete(ref)
            elif action["before"] is None:
                tx.create(ref, action["after"])
            else:
                tx.set(ref, action["after"])
    store._run(commit)
    store._data_layout = None
    store._reads.invalidate()


def apply_layout_plan(store, plan, *, legacy_app_stopped=False, legacy_app_retired=False):
    if not (legacy_app_stopped or legacy_app_retired):
        raise Conflict("Stop all app instances or retire the old release and stop the local app before migrating.")
    _validate_plan(plan)
    if not plan["actions"]:
        return None
    backup = write_backup(store, {"kind": "layout_migration", "plan": plan, "actions": plan["actions"]})
    commit_layout_plan(store, plan)
    return backup


def main():
    from bloomcart.backend.persistence.firebase_store import FirebaseStore
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--legacy-app-stopped", action="store_true")
    parser.add_argument("--retire-legacy-app", action="store_true",
        help="Use only the updated local app; the old hosted release will no longer work and must stay out of use.")
    args = parser.parse_args()
    store = FirebaseStore()
    plan = build_layout_plan(store)
    result = {"dry_run": not args.apply, **layout_summary(plan)}
    if args.apply:
        backup = apply_layout_plan(store, plan, legacy_app_stopped=args.legacy_app_stopped,
            legacy_app_retired=args.retire_legacy_app)
        result["backup"] = str(backup) if backup else None
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
