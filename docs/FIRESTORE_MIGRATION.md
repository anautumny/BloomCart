# Consolidate Firestore collections

The target layout has five main collections:

```text
users/{uid}                      Complete account profile
  private/cart                   Saved cart document
products/{product_id}            Product details and quantities
orders/{order_id}                Purchase history and receipt data
gifts/{gift_id}                  Saved flower letters and shared links
system/
  auth/
    usernames/{username}         Unique username -> Firebase UID
    sessions/{token_hash}        Expiring server sessions
  checkout/
    requests/{request_hash}      Checkout retry protection
  inventory/
    components/{component_key}   Stem, wrap and ribbon stock
  app/
    metadata/{key}               Configuration, seed and layout markers
```

`profiles`, `carts`, `usernames`, `sessions`, `checkout_requests`,
`component_stock`, and `app_meta` move to these paths. The retired
`verification_requests` collection is removed. Existing products, orders and
gifts are left exactly where they are. Firebase Auth accounts, claims, passwords,
UIDs, purchase IDs and gift URLs do not change. Account documents retain
their existing salted password hashes exactly.

## Review

From the project root, with the existing local `.env` and server credential:

```powershell
.venv\Scripts\python.exe -m bloomcart.backend.cli.firebase_layout
```

This prints counts without private document contents and makes no changes.
Plans are bounded to 180 source records and one transaction of at most 400
document actions. Larger databases need a separately reviewed migration.

## Switch the running app

1. Update the Render service repository to `anautumny/BloomCart` and deploy the
   current code. Keep existing environment variables and the Secret File.
   The updated code supports legacy data while preparing the switch.
2. Stop every local app and suspend any Render app using this database.
   An older Render release cannot use the new paths. Do not delete collections
   while that release is still serving requests.
3. Review again, then apply while the apps are stopped:

   ```powershell
   .venv\Scripts\python.exe -m bloomcart.backend.cli.firebase_layout --apply --legacy-app-stopped
   ```

4. Restart the updated local app and resume the updated Render service. Check
   username login, admin role access, carts, orders and saved gift links.
5. Refresh Firebase Console. Expand `users` for account/cart data and `system`
   for internal records. Repeat the dry run: it should report
   `already_organized: true` and zero writes.

For a project used only locally, stop the local app before step 3 and restart it
afterward. Any abandoned hosted release must stay out of use: it no longer
understands the database paths.

If you explicitly retire the old hosted release and will only use the updated
local app, use `--apply --retire-legacy-app` instead. Stop the local app first.
This deliberately makes the old hosted release incompatible; do not use or
redeploy old source against the migrated database.

For an empty Firebase database, run the reviewed migration before seeding the
catalog. It creates the namespace and marker without creating sample accounts.

## Integrity and backups

Before writing, the migration saves all affected source and destination values
under `.secrets/firestore-backups/`. This private backup contains account hashes
and must stay excluded from Git. The transaction checks source collection sets
and each source/destination again. Concurrent changes, conflicting destinations,
unknown cart owners and inconsistent username indexes abort the whole migration.

Old records are removed in the same transaction that creates the new records and
the version-2 marker. A repeated successful migration performs no writes.
The account-maintenance restore command handles account-only backups; layout
backups require a reviewed reversal of the full migration while apps are stopped.

Runtime reads the layout marker once per store/process and caches the decision.
Restart every app instance after migration. Username lookup, cart access and
checkout retain direct reads and existing transactions; nesting adds no
per-operation reads.
