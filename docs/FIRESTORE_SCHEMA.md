# Firestore architecture

The organized layout has five top-level collections: `users`, `products`,
`orders`, `gifts`, and `system`. Each user document contains the complete account
profile, including email, username and the classroom password-hash mirror.
Username lookup remains a small UID-only index inside `system/auth/usernames`.
It supports direct login lookup and transactional uniqueness without scanning users.

Existing databases stay on their legacy layout until the backed-up migration
is applied. See [the migration guide](FIRESTORE_MIGRATION.md); deploying new code
alone does not delete or rename existing collections.

| Path | Purpose |
| --- | --- |
| `users/{uid}` | Private name, email, username, role snapshot, password hash and schema timestamps |
| `system/auth/usernames/{normalized_username}` | Only `{uid}`; uniqueness and lookup index |
| `products/{id}` | Product descriptions, integer prices, inventory and edit versions |
| `users/{uid}/private/cart` | Account-owned arrangement lines and last order reference |
| `orders/{id}` | Purchased quantities, finishes, prices, total and account ownership |
| `system/checkout/requests/{key}` | Prevent duplicate payment/order writes on retries |
| `system/inventory/components/{key}` | Independently tracked stems, wraps and ribbons, when enabled |
| `gifts/{id}` | Owned flower letters with a restricted public presentation |
| `system/auth/sessions/{token_hash}` | Expiring server authentication records; never plaintext session tokens |
| `system/app/metadata/{key}` | Configuration, seeding markers and the layout version |

## Private profile fields

```text
users/{Firebase UID}
  uid
  name
  email
  username
  role                      user or admin, mirrored from trusted Auth claims
  password_hash             iterations$salt_hex$digest_hex
  password_hash_algorithm   pbkdf2_sha256
  setup_complete
  schema_version            1
  created_at                Firestore timestamp
  updated_at                Firestore timestamp
```

New hashes use PBKDF2-HMAC-SHA256, 600,000 iterations, a random 16-byte salt and
a 32-byte digest. Firebase Authentication still verifies the real password.
The professor-visible Firestore hash is a separate application mirror, not a
copy of Firebase Auth's internal scrypt hash. Plaintext passwords are never
stored. Successful password login updates the mirror only if needed; failed
login never changes it. Unchanged profile synchronization skips Firestore writes.
Signup creates the complete profile and username index in the same transaction.

Role authorization always uses current Firebase claims, not the editable profile
role field. Profiles and their hashes never enter public Reflex State or storefront
snapshots. The deployed Firestore rules deny all direct browser reads and writes;
private fields can be inspected in the Firebase Console by authorized project
administrators, including during the classroom demonstration.

## Maintenance

Prepare a read-only plan:

```powershell
.venv\Scripts\python.exe -m bloomcart.backend.cli.firebase_maintenance --prune-expired
```

Apply the reviewed plan with a private local backup:

```powershell
.venv\Scripts\python.exe -m bloomcart.backend.cli.firebase_maintenance --prune-expired --apply
```

Only changed profiles, missing username indexes and already-expired sessions are
changed. Active sessions, Auth accounts, product stock, carts, orders, purchase
retry records and gifts are preserved. The transaction aborts if reviewed records
changed concurrently. Backups are written first under the Git-ignored directory
`.secrets/firestore-backups/`; they contain sensitive account metadata and hashes.

The old `verification_requests` collection stays while an older deployed app
still uses email verification. The full layout migration retires it only after
all old app instances have stopped. Account-only maintenance does not prune it
by default.

To restore a backup, first review its path and run:

```powershell
.venv\Scripts\python.exe -m bloomcart.backend.cli.firebase_maintenance --restore .secrets/firestore-backups/your-backup.json --apply
```

Restoration checks the project and current document values. It refuses to overwrite
records edited since maintenance. This tool never prints email addresses, hashes,
passwords, private keys or tokens.
