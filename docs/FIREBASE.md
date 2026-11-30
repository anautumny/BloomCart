# Connect BloomCart to Firebase

BloomCart supports Firebase Authentication (Google and email/password), unique
usernames, and Cloud Firestore.
The Python Reflex backend uses the Firebase Admin SDK. The service-account key
stays on the server; the session token uses an HttpOnly cookie and never enters
JavaScript storage or serialized UI State. All protected operations check
the Firebase account and its current admin claim on the server.

## 1. Prepare your Firebase project

In the [Firebase console](https://console.firebase.google.com/):

1. Open your project and enable **Authentication > Sign-in method > Email/Password**
   and **Google**. Set the Google provider's support email when prompted.
2. Create a **Cloud Firestore** database in **production mode**. This integration
   uses Firestore, rather than Firebase Realtime Database.
3. Under **Project settings > General**, copy your **Project ID** and **Web API Key**.
   Register a Web app there if needed to obtain the API key.
4. Under **Project settings > Service accounts**, generate a private key for local
   development. Save it as `.secrets/firebase-service-account.json` in this project.
   Keep it local. On Google Cloud hosting, prefer Application Default Credentials
   with an attached service account and omit `GOOGLE_APPLICATION_CREDENTIALS`.
5. Under **Authentication > Settings > Authorized domains**, add `localhost` for
   local development and your actual hosting domain for deployment. Copy
   `authDomain` from your Firebase Web app configuration into `.env`. Use HTTPS
   when hosting the app; localhost is supported for local development.

The backend needs Firebase Authentication administration and Firestore read/write
IAM permissions. See the [Admin SDK setup](https://firebase.google.com/docs/admin/setup).

## 2. Configure the app

From the project root in PowerShell:

```powershell
Copy-Item .env.example .env
```

Edit `.env`:

```dotenv
BLOOMCART_BACKEND=firebase
FIREBASE_PROJECT_ID=your-actual-project-id
FIREBASE_API_KEY=your-actual-web-api-key
FIREBASE_AUTH_DOMAIN=your-actual-project-id.firebaseapp.com
GOOGLE_APPLICATION_CREDENTIALS=.secrets/firebase-service-account.json
FIRESTORE_DATABASE=(default)
FIREBASE_READ_CACHE_SECONDS=60
FIREBASE_REFRESH_SECONDS=60
FIREBASE_HISTORY_INDEXED=false
```

`.env` and `.secrets/` are ignored by Git and excluded from the source ZIP.
Paths are relative to the project root; absolute credential paths also work.
Existing environment variables take precedence over `.env`. Restart the backend
after changing configuration. Firebase mode never falls back to SQLite on errors.

Install the updated locked dependencies using the existing setup command, then
check your Firebase connection:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/dev.ps1 setup
.venv\Scripts\python.exe -m bloomcart.firebase_setup check
```

For a small sample catalog, run this optional command once. It creates products
only; it never creates demo accounts or resets existing inventory:

```powershell
.venv\Scripts\python.exe -m bloomcart.firebase_setup seed-catalog
```

Alternatively, create products from the admin dashboard after granting admin
access. Firebase starts with a separate database: existing SQLite accounts,
products, carts and order history are kept locally and are not migrated.

## 3. Create your accounts

Start the app:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/dev.ps1 run
```

Visit http://localhost:3001/signup and create your account. Signup always creates a
customer, even if someone sends an extra `role` field. Existing email/password
Firebase accounts can also log in after confirming their email. The local demo credentials do not
work in Firebase mode and are hidden on the login screens.

### Required email confirmation

Email/password signup creates the Firebase account and username, sends Firebase's
verification email, and opens `/verify-email`. No BloomCart session is issued yet.
The user must open the confirmation link in their inbox, then select **I've
confirmed my email** or return to login. Both email and username password login
require a verified email. Existing unverified Firebase accounts, including admin
accounts, also need confirmation before they can access a workspace.

The verification page supports **Resend verification email**, with a shared
60-second cooldown per account plus Firebase's own rate limits. If email delivery
fails, the account is kept and the page offers retry; signing in again with the
same credentials also returns to confirmation. Check the spam folder if needed.
If the pending session expires or the backend restarts, return to login.

Firebase sends and validates the link through its standard hosted action handler;
the app does not expose a verification code or mark email as verified itself.
Customize the sender, subject and message under **Authentication > Templates >
Email address verification** in the Firebase console. Keep its standard action
URL unless you have implemented your own handler. No SMTP password is needed by
BloomCart. See Firebase's [email verification API](https://firebase.google.com/docs/reference/rest/auth/#section-send-email-verification).

The server checks Firebase's current verified-email status when creating a
session and on every protected read/write. The confirmation button and browser
flags cannot bypass this check. Google sign-in already supplies a verified email
and does not require a second confirmation message. SQLite mode remains a local
demo and does not send email; use `BLOOMCART_BACKEND=firebase` for this requirement.

### Google signup, password linking, and usernames

Both login pages offer **Continue with Google**; signup offers **Sign up with
Google**. New Google users land on `/account/setup` and choose a username plus a
new **BloomCart password** and its confirmation. This is a separate app password;
the app never asks for the user's Google password. Passwords must meet both the
app's eight-character minimum and the Firebase project's password policy.

The password is linked to the existing Google-authenticated Firebase UID using
Firebase's [email/password linking endpoint](https://firebase.google.com/docs/reference/rest/auth).
It does not create a second account. Later logins can use Google or the account's
email/username and app password. Existing linked password credentials are
preserved: accounts that already have a password are never forced to replace it.
Existing password accounts without a username can choose one when using Google.
Keep Firebase's **one account per email address** setting enabled so a Google
identity and a password account with the same email can share a UID. Provider
conflicts show a message to use the existing sign-in method; accounts are never
merged by copying carts or orders based on a browser-supplied email address.

Usernames are unique without case distinctions and contain 3-24 ASCII letters,
numbers or underscores. They cannot contain `@`, so email and username login are
unambiguous. Firestore transactions enforce ownership of each username. Private
username records map to a UID; the backend fetches that account's current email
before authenticating its password. Usernames do not grant roles.

The popup bridge loads the pinned Firebase Web SDK 12.19.0 from Google's CDN.
Browser Firebase credentials stay in memory and are signed out after token
handoff. The server verifies the Firebase signature, project, revocation status,
Google provider, verified email, role and recent authentication before accepting
the handoff. Initial Google setup has a five-minute window and does not issue an
app session until completed. Leaving setup can be recovered by continuing with
Google again. Passwords and the pending ID token are never public Reflex State
variables. The UI handles popup cancellation/blocking, network errors, disabled
providers and unauthorized domains.

Regular email signup also asks for a username. Existing Firebase password accounts
can still use email login. In SQLite mode, existing local accounts are upgraded
without resetting passwords: demo usernames are `admin` and `user`, and other
legacy accounts receive `member_<database user id>`. Google buttons appear only
in Firebase mode.

To give an existing account admin access, run this operator command locally:

```powershell
.venv\Scripts\python.exe -m bloomcart.firebase_setup grant-admin your-email@example.com
```

Log in again at http://localhost:3001/admin/login. This command sets the trusted
Firebase custom claim `admin: true`; browser state and Firestore profile edits
cannot grant admin access. It preserves unrelated custom claims and revokes old
sessions. To remove admin access:

```powershell
.venv\Scripts\python.exe -m bloomcart.firebase_setup revoke-admin your-email@example.com
```

## 4. Apply Firestore rules

Paste `firestore.rules` into the Firestore console's **Rules** editor and publish,
or use the Firebase CLI:

```powershell
firebase deploy --only firestore:rules --project your-actual-project-id
```

The rules deny direct browser reads/writes. This is intentional: the
[Admin SDK uses IAM and bypasses Firestore rules](https://firebase.google.com/docs/firestore/security/insecure-rules).
BloomCart therefore enforces account status, session expiry, role, cart ownership,
and receipt ownership in Python on every protected operation.

## Stored data and behavior

Customers can open **My orders** from the shop/cart header or visit `/orders`.
Their purchase history is shown newest first, 12 orders per page, with dates,
totals, saved arrangement details and a **View receipt** action. Existing orders
are available immediately; no migration or seeding is needed. Both the history
query and individual receipts enforce the signed-in customer's Firebase UID.
History remains available after cart clearing or later product changes.

By default, the history query filters by UID, then caches, sorts and paginates
that customer's orders on the server. Revisiting pages within the cache lifetime
reuses the same owner-scoped query; a successful checkout invalidates that user's
history immediately. This fallback needs no composite index and remains enabled
for the current project. It reads all of that customer's orders on a cache miss.

For large histories, `firestore.indexes.json` declares an optional collection-scope
index on `orders`: `user_id` ascending, `created_at` descending, `id` descending.
Deploy it using `firebase deploy --only firestore:indexes --project your-project-id`
with an account allowed to manage indexes. Once the index is ready, set
`FIREBASE_HISTORY_INDEXED=true` and restart. This uses cached counts and bounded
12-order queries with cursors, without offsets. If an enabled index is still
building, the owner-scoped cached fallback keeps history available.

| Collection | Contents |
| --- | --- |
| `products` | Inventory, integer centavo prices, stock and edit versions |
| `carts` | One document per Firebase UID, up to 50 arrangement lines and latest order ID |
| `orders` | Purchased names, prices, arrangement choices and customer-name snapshot |
| `checkout_requests` | Per-user idempotency records preventing duplicate checkout |
| `sessions` | Hashed server-session tokens, UID and expiry; no passwords |
| `profiles` | Username and account-setup completion status; no passwords |
| `usernames` | Unique normalized username mapped to its Firebase UID |
| `verification_requests` | Last send-attempt time per UID, enforcing the resend cooldown |
| `app_meta` | Marker preventing sample-catalog reseeding |
| `component_stock` | Quantities and edit versions for flower design/color stems, wrapping styles and ribbon colors |
| `gifts` | Opaque share IDs, purchased-flower snapshots, intended letter content, owner/order references, edit versions and sharing status |

Passwords are handled by Firebase Authentication. The app uses its
[email/password REST endpoints](https://firebase.google.com/docs/reference/rest/auth)
and verifies the returned ID token before creating an eight-hour server session.
Every operation also checks Firebase account disablement, token revocation and
current admin claims. Logout deletes that session record. Optional Firestore TTL
on the `sessions.expire_at` timestamp can clean up expired records; expiry is
enforced by the app regardless of TTL cleanup timing.

Firebase token verification allows five seconds of clock difference between
Google and the backend, using the Admin SDK's `clock_skew_seconds` option. This
prevents a fresh token one second ahead of the computer's clock from being
reported as incorrect credentials. Signature, audience, issuer, expiry and
revocation checks remain enabled; keep the host's automatic time sync enabled
for larger clock differences. Google setup also allows that same tiny future
timestamp difference while retaining its five-minute recent-login requirement.

Checkout reads stock, the current cart and the displayed quote in one Firestore
transaction. It writes the order, deducts stock, records the request key and
clears the cart together. Conflicting operations retry; failed stock/quote checks
preserve the cart. Admin version checks prevent overwriting a concurrent stock
deduction. Checkout remains a simulated purchase; no payment is collected.

Orders now record `payment_method` and `payment_status=simulated_paid`. The UI
offers GCash, Maya and Bank card as demo choices; it never collects their real
credentials or contacts a payment gateway. Existing orders display as Demo
checkout. New order items also snapshot `flower_design` so later catalog edits
cannot change the purchased flower used in a letter. Older orders without that
snapshot use the known seed design or their remaining catalog metadata.

### Purchased-flower letters and links

Customers open `/make-gift/{order_id}` from their receipt or My orders. Every load,
save or sharing change verifies current authentication and purchase ownership.
Flower color, wrapping and ribbon are read-only in the editor and are derived
from the owned order snapshot on every save. Browser-supplied alternatives cannot
change those finishes. The letter text and envelope theme remain editable.
First save creates an unguessable 192-bit share ID and records its pointer on the
owned order atomically. Later edits reuse that letter/link and use version checks
to prevent overwrites; identical saves safely reuse their result without writes.

Recipients open `/g/{share_id}` without an account. Python reads that document and
returns an explicit public subset: the sender-chosen names, title, message,
theme and flower design/options. Owner UID, order ID, prices, account email and
edit metadata are excluded. Raw browser access to Firestore stays denied by the
existing wildcard rules. Public opens use one fresh document read and no view
counter writes; disabling sharing therefore affects the next open immediately.
Envelope opening and butterflies use local UI state/CSS and make no database
requests. Letter styling never changes purchased products or consumes supplies.

Letters are public to anyone holding their active link. The editor states this
before saving and includes **Turn off sharing**. Recipient pages request no search
indexing. Sharing off prevents new reads; it does not erase a recipient's copy.

For sharing beyond the local machine, publicly deploy the Reflex frontend and
backend and configure `BLOOMCART_PUBLIC_URL`/`BLOOMCART_API_URL` as described in
README. A Firestore database by itself does not expose the local Python server.

### Customization supplies

The admin sidebar's **Supplies** section saves independent supply
counts in Firestore. Flower design/color pairs use keys like `flower__rose__rose`;
wrapping and ribbons use `wrap__silk_bow` and `ribbon__blue`. Each document has
`stock` and `version`. `app_meta/component_stock` holds the tracking flag and its
configuration version. No new composite index is required.

Enter actual counts, save, then enable **Enforce customization stock at checkout**.
Unconfigured entries count as zero once enabled. Tracking starts disabled for
existing projects so physical quantities can be entered without fabricating stock
or unexpectedly disabling existing purchases. Product stock, users and prior
orders are preserved. SQLite demo mode implements the same behavior locally.

Singles consume 1 stem; bouquets consume 7; gift sets consume 5. Each arrangement
also consumes one selected wrapper and one ribbon piece. These shared supplies
and the product's own quantity are validated across the entire cart. Cart adds
check current availability but do not reserve supplies. Checkout reads only the
needed supply documents fresh and deducts them in the same transaction as product
stock, order creation, request-key storage and cart clearing. Concurrent checkouts
cannot oversell shared supplies. Component versions reject stale admin saves.

Display counts use the existing shared display cache. Supply edits and checkouts
invalidate it and notify relevant catalog/admin views. Only changed quantities
are written; zero defaults and unchanged saves do not generate stock documents.

## Read/write usage and freshness

Firebase sessions poll every 60 seconds by default, rather than every 15 seconds.
Local commit notifications wake relevant sessions immediately: a cart edit wakes
only its owner, inventory edits wake catalog/admin views, and checkout also wakes
the purchaser's history. Opening a view does not trigger a second startup read.

The catalog and admin's latest 20 orders/count share a process-local display
cache. Customer history is cached by Firebase UID. Entries expire after 60 seconds
by default, are returned as independent copies, and are limited to 128 entries.
Concurrent requests share one loader per cache miss. Filtering, sorting and page
changes reuse cached results. App writes invalidate affected data before sending
notifications. Unchanged inventory saves, repeated username claims and cart
removals that change nothing skip document writes and unnecessary notifications.
Idempotent checkout retries do not write another order.

Cart selection checkboxes use loaded cart and inventory data, so selecting or
deselecting items generates no Firestore reads or writes. Checkout reads products
and supplies only for selected lines, checks their current quantities and prices,
and atomically removes only purchased lines from the saved cart. Unselected lines
remain available for a later order and do not contribute to checkout stock demand.

Authorization is never cached: every protected operation still checks its server
session, current Firebase account/claims and profile. Carts, product detail,
individual receipts and all transactional stock/price/quote checks read fresh
data. Checkout still commits the order, stock, request key and cart atomically.

`FIREBASE_READ_CACHE_SECONDS` accepts 0–300 seconds (0 disables caching), and
`FIREBASE_REFRESH_SECONDS` accepts 30–300 seconds. Restart after changing either.
Console edits and changes from another backend can take up to cache lifetime plus
poll interval to appear: up to two minutes with the defaults. Notifications and
caches are local to one backend process. This uses polling, not Firestore snapshot
listeners. Catalog cache misses still read the entire small catalog; large
catalogs need indexed search/pagination. Actual billing depends on usage and
Firestore pricing; these changes reduce redundant operations, not all reads.

The browser stores an eight-hour host-only HttpOnly session cookie. Tabs,
refreshes and backend restarts restore the same database session, with fresh
expiry, account and role checks; restoration does not write another session.
Logout revokes the session and clears its cookie. Other browsers and incognito
profiles still require login. Sign in once after upgrading to create the cookie.
The token never enters localStorage or public Reflex State. A single-use
30-second handoff sets the cookie through the origin-checked `/auth/session`
endpoint. HTTPS API URLs enable Secure cookies; keep frontend and API on the
same site for SameSite=Lax. Firebase data persists independently of the app process.
Password-reset UI is not included. Live Google consent
requires your configured Firebase project; emulator tests use simulated Google
provider credentials without contacting real Google accounts.

## Emulator integration tests

Install a Firebase CLI version compatible with your local Node/Java versions.
The tests are compatible with Firebase CLI 13.35.1 and Java 17. Use a `demo-*`
project: these tests clear Auth and Firestore emulator data between test cases.
They refuse a non-demo project and skip when either emulator host is absent.
No live Firebase credentials or project are needed.

```powershell
$env:FIREBASE_PROJECT_ID='demo-bloomcart'
firebase emulators:exec --only auth,firestore --project demo-bloomcart '.venv\Scripts\python.exe -m unittest discover -s tests -p test_firebase.py -v'
```

The CLI supplies `FIREBASE_AUTH_EMULATOR_HOST` and `FIRESTORE_EMULATOR_HOST` to
the test process. Tests cover real Auth signup/login, custom claims, expiry,
logout, disabled/revoked sessions, CRUD/version checks, cart ownership/shared
stock, stale quotes, receipt ownership/history, idempotent/concurrent checkout,
Google password linking with the same UID, existing-password preservation,
username validation/uniqueness, simultaneous username claims, wrong-provider and
expired-token rejection, real email confirmation action codes, rejection before
confirmation, resend limits, recoverable send failures, and browser-denying rules.
The ordinary suite remains available through
`scripts/dev.ps1 test`; Firebase tests skip unless explicitly enabled.

Unset emulator environment variables before connecting to a live Firebase project.
Keep `BLOOMCART_BACKEND=sqlite` (or omit it) to run the original local demo.
