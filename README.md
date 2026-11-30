# BloomCart

A binary flower shop built with **Python Reflex**. Admins manage inventory; users browse flowers, maintain a cart, and complete a simulated checkout. A confirmed checkout pushes stock changes and incoming orders to connected admin sessions.

In the cart, select individual arrangements or **Select all** to build your order.
The selected quantity and total update from the loaded cart without database
reads or writes. Checkout validates and purchases only selected lines, leaving
unselected arrangements in the cart. Nothing is selected automatically.

## Firebase database and authentication

BloomCart supports **Firebase Authentication (Google and email/password)**, **unique usernames**, and **Cloud Firestore** for accounts, inventory, carts, orders and server sessions. New Google signups choose a username and create an app password on the account setup page. Returning users can use Google or log in with an email/username and password. Copy [.env.example](.env.example) to `.env`, fill in your project settings and local server-credential path, then follow [the Firebase setup guide](docs/FIREBASE.md). It includes Google provider/domain configuration, connection checks, optional catalog seeding, admin-account setup, Firestore rules and emulator tests.

Firebase mode requires **email confirmation for email/password signups** before login or protected access. Signup sends a Firebase verification link and opens a confirmation page with resend support. Google uses its already verified email. Firebase mode also uses trusted custom claims for admin access, checks account status on protected requests, and keeps checkout stock changes/order creation atomic. Demo accounts are hidden and never seeded in Firebase. Without Firebase configuration, the original SQLite demo described below remains available. Existing SQLite data is preserved separately; it is not automatically migrated.

Password fields on customer/admin login, signup and Google account setup include
independent **Show/Hide** controls. Passwords start hidden; visibility changes stay
in the browser and do not cause Firebase reads or writes.

This is an independent project. It has its own environment, database, assets, and ports. It does not import or connect to Flobit.

## Run on Windows

For public hosting, follow [Render deployment](docs/RENDER.md). One Render service
hosts the frontend and Python backend together. Firebase remains the database
and authentication provider.

Install Node.js 22.22 or newer, then open PowerShell:

```powershell
cd C:\Users\Matt\Documents\NewProject
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/dev.ps1 setup
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/dev.ps1 run
```

Open **http://localhost:3001**. Keep the terminal running; press Ctrl+C to stop it.

Setup downloads uv from its official GitHub release, installs project-local Python 3.13 and the locked dependencies, generates the binary SVGs, and initializes Reflex. Internet is needed for the first setup. Node/npm are Reflex's generated frontend tooling; application layouts, state, event handlers, authentication, and business rules are written in Python. There is no hand-written JavaScript or separate frontend framework.

The launcher uses Reflex's supported Uvicorn server because Granian did not serve requests on the tested Windows machine. Frontend port: **3001**. Backend: **127.0.0.1:8001**. See [Reflex's environment settings](https://reflex.dev/docs/api-reference/environment-variables/) for the supported server switch.

If using another operating system or an existing Python 3.11-3.13 environment:

```text
python -m venv .venv
# Activate .venv using the command for your shell.
python -m pip install -r requirements.txt
python -m bloomcart.art
reflex init --template blank --no-agents
reflex run
```

Do not copy another project's .venv or .web into this folder.

## Demo accounts

The public homepage opens first. Use Log in at the top right for customers; scroll to the footer and use Admin login for management.

| Workspace | Email | Password |
| --- | --- | --- |
| Admin | admin@bloomcart.local | AdminBloom!2026 |
| User | user@bloomcart.local | UserBloom!2026 |

These are deliberately public classroom demo credentials for **SQLite mode only**, also shown under "Demo account" on its login pages. Their usernames are `admin` and `user`. Customers can also use Sign up to create their own User account with a name, unique username, email, and matching password of at least 8 characters. Public signup always creates a User; Admin accounts cannot be created there. Checkout is simulated. Google sign-in and required email verification are available in Firebase mode through the setup guide above.

To demonstrate both roles, use a normal browser window for Admin and an incognito window or a different browser for User. Follow [the presentation walkthrough](docs/DEMO.md).

## How the requirements are covered

### Add products and manage customization supplies

The admin workspace uses a text-only sidebar with **Products**, **Supplies** and
**Orders**. **Minimize** makes it compact; **Expand** restores it. On small screens
it becomes a collapsible menu above the work area. The account label is **Admin**.
Each section opens independently without fetching data just for navigation.

In the admin sidebar, open **Products**, click **Add product**, enter the name, category,
description, peso price and complete-product quantity, then choose a flower
design. The full-width form includes a live shop preview. **Save product** adds
it to the persistent catalog. Existing products use **Edit** in Product inventory.

Open **Supplies** in the sidebar to enter the real quantities for each flower design
and color, wrapping style, and ribbon color. Switch between groups/designs and
click **Save stock**. After quantities are ready, turn on **Enforce customization
stock at checkout** and save. Existing quantities are preserved; the app does not
invent physical supply counts or enable tracking before you configure them.

Flower counts are stems: a single uses 1, a bouquet 7, and a gift set 5. Every
arrangement also uses one selected wrapper and one ribbon piece. Supplies are
shared across products. The main product quantity remains a separate limit.
Unavailable options are disabled, and checkout atomically deducts the product,
selected stems, wrapper and ribbon. Carts do not reserve supplies. Concurrent
checkouts and stale admin edits cannot overwrite the remaining stock.

| Requirement | Implemented behavior |
| --- | --- |
| Dual login and role protection | Separate customer and admin login pages; database-owned roles checked on every protected read and write; wrong-role routes redirect to the correct workspace |
| Session/logout | Opaque HttpOnly session cookie and hashed database session; 8-hour expiry; confirmed logout revokes the session and clears visible account state |
| Create/read/update | Admin product form, searchable paginated inventory, editable name/category/description/price/stock/artwork |
| Delete/archive | Confirmed archival removes products from the storefront; Archived view supports restoration; order history stays intact |
| Stock tags | Out of stock at 0; Low stock at 1-5; In stock at 6-49; Overstock at 50+ |
| Storefront/cart | Active products with price, stock and status; add, increase, decrease, remove; stock validation enforced on the server |
| Checkout | Server-calculated peso total, atomic stock deduction/order creation/cart clearing, confirmation receipt |
| Buy now | The customization modal offers Add to cart and Buy now. Buy now reviews one selected arrangement, requires a demo payment choice and confirmation, and preserves all saved cart items. Orders, supply deductions, retries and receipts use the same transaction rules as cart checkout. |
| Customer order history | My orders at /orders lists only the signed-in customer's purchases, newest first, with dates, totals, pagination and receipt access |
| Live admin sync | Python commit notifications wake connected Reflex sessions; dashboard inventory and recent orders update without a manual refresh |
| Architecture/UI | Typed Reflex State separate from reusable components and pages; cream/olive light theme with dusty rose and lavender-gray accents, binary SVG flowers, responsive layouts and request feedback |
| Confirmations | Logout, cart removal, demo payment, product archive/restore, discarding product or supply edits, reloading an edited letter, leaving the letter editor and turning off sharing |
| Loading feedback | Button progress indicators and disabled repeat actions for account requests, saves, cart changes, checkout and receipt loading; inline status during view refreshes |

Shop and admin product search update as you type after a 300ms pause. Search has no icon or submit button; clearing the field restores results. Search still respects active filters, sorting and permissions, and resets pagination to the first page.

Buy now works with an empty cart. Its button pauses only while another request is running; opening the direct review checks current inventory on the server. The payment step explains any shortage and prevents an unavailable arrangement from being purchased. No Add to cart step is required.

Customization, direct review and the paid receipt use one persistent dialog. Buy now immediately switches to a loading review while stock and price are checked, instead of closing one modal and opening another. Errors appear in the review with a retry action, and Back to customization retains the selected finishes.
Dialog dismissal and step navigation run in the browser, so Close does not wait for the server. Canceled requests cannot reopen the window, and a stalled checkout displays a retry message. Stock validation and order creation still run on the server. The standard test command also runs the browser-controller reducer checks with Node.

Stock counts arrangements in this simulated flower shop. The binary bouquet is its product illustration. Styling a purchased flower's digital letter does not consume more stock. Closing an unchanged product editor is immediate; closing an edited one asks whether to discard changes. Canceling a confirmation preserves the current state and performs no database operation.

## Public pages and accounts

- / opens a public binary-flower homepage and never automatically redirects to login.
- /login is customer login; /signup creates a User account.
- /admin/login is reached through the homepage footer.
- /shop, /cart, /orders and /admin remain protected by database-backed role checks.
- Signed-in visitors can return to the homepage and use its shop/dashboard link.
- Signup validates a name, email, and matching 8-256 character password. Passwords are hashed; emails are normalized and unique without case distinctions.
- Registration uses the existing users and sessions tables, so existing databases need no migration or reset. Account creation and its initial login session commit together.

## Visual theme

BloomCart uses warm ivory #FAF8F4, forest green #355B48, pale sage #E8EEE4 and soft peach #F2E3DB. Shared CSS tokens cover all pages, forms, dialogs, tables and notifications. Headers and product cards use light paper surfaces; forest-green buttons and restrained sage/peach panels provide contrast. The homepage uses a serif headline and its own original decorative garden illustration at assets/home-garden.svg. This artwork is separate from the catalog and does not depict an item for sale.

Reflex starts in light appearance and each page shell resets previously saved dark-mode preferences through its built-in color-mode event. Native inputs also use a light color scheme. Flowers use their own visible natural-color palette without brightness or desaturation filters. Solid, shaded petal/stem/wrapping silhouettes sit beneath a subtle binary texture, so flowers remain recognizable in small cards. Tighter framing, especially for single stems, and larger artwork panels improve visibility. Both customization layers use the same framing; stored color-choice keys and flower geometry are preserved. See [Reflex theming](https://reflex.dev/docs/styling/theming/) and [the default color-mode setting](https://reflex.dev/docs/api-reference/config/).

This palette change does not change the database schema, inventory, authentication rules, prices or checkout behavior.

## Demo payment and flower letters

At checkout, choose **GCash**, **Maya** or **Bank card**, each clearly marked
**Demo**, then click **Pay with demo funds**. No payment gateway, bank account,
card number or real money is used. The confirmation popup and saved receipt show
the simulated payment method and status.

After purchasing, choose **Create a flower letter** in the confirmation, or
**Make a flower letter** in My orders. Select an arrangement from that purchase,
write a message and choose an envelope color. The flower color, wrapping and
ribbon are fixed to that order's purchased options, including in server-side
validation. Editing the letter or envelope does not deduct stock again.
Older saved letters with different finishes show a notice to save again, updating
their existing shared link to match the purchased arrangement.
**Save letter & create link** stores the letter; **Copy link** shares its URL.
Recipients open an envelope with butterfly and letter/flower animations without
logging in. Keyboard controls and reduced-motion preferences are supported.

Only the purchasing customer can edit a letter or turn off its link. Anyone with
an active link can read its intended letter content; account emails, purchase
amounts and internal order/account IDs are excluded. One editable letter/link is
saved per order. Saving changes updates that link; **Turn off sharing** disables
new opens immediately. Gift opens do not write view counters to the database.

Local URLs work only on the computer running the app. Sharing outside it requires
deploying both the frontend and Python backend to publicly accessible addresses.
Set `BLOOMCART_PUBLIC_URL` to the frontend's HTTPS origin and `BLOOMCART_API_URL`
to the backend's HTTPS address; set `BLOOMCART_BACKEND_HOST=0.0.0.0` on hosting
that requires it. Existing localhost defaults remain unchanged. Firebase stores
the letters but does not make a localhost Reflex server publicly reachable.

## Shopping catalog

The shop opens directly to its product grid. A compact header contains icon-only search, category chips and sorting by featured order, price or name. Categories come from active inventory, and search/category/sort are applied together on the server before pagination. Clear resets the catalog controls.

Flower cards use larger artwork, quiet color hints, readable prices and stock indicators, and a Customize action. The grid adapts from one column on phones to two, three or four on wider screens. This catalog update requires no database schema change.

### Product formats

Categories describe what the shopper receives, with different drawings and packaging:

| Category | Included |
| --- | --- |
| Single stems | One flower stem with foliage and a small finish |
| Bouquets | Seven primary flower stems with foliage |
| Gift sets | Five primary flower stems in a gift box, plus a keepsake card |

Cards, product details, cart images and new receipts use the same category format. Stock counts complete products (one stem, one bouquet or one gift set), not the number of individual flowers inside. All petal and ribbon colors remain customizable; wrapping adapts to each format.

Known old demo names/descriptions are corrected once without resetting stock or prices. Admin-written product copy is preserved. New orders snapshot the purchased format so later category changes do not rewrite history; old orders keep their original recorded details.

## Flower customization

Click any flower card in the shop to open its arrangement studio. Choose one of six muted petal colors, five bottom wrapping styles, and six ribbon/tie colors. The preview updates immediately using local binary SVG layers, without neon glow.

- Identical choices merge into one cart line; different arrangements stay separate.
- All arrangements of the same product share its stock limit and unit price. There are no customization surcharges.
- The cart shows your exact options and matching artwork. Checkout copies the choices to the receipt and Admin order feed.
- The Search submit control is an accessible icon-only button, matched to the 44px input height.
- Existing carts and order items are upgraded transactionally on startup. Old cart items get their default petal color and blue silk bow; historical orders keep their original purchased details.

## Data and business rules

In **SQLite mode**, SQLite creates **data/bloomcart.sqlite3** automatically on the first app startup. Python's standard-library sqlite3 module handles local persistence. For cloud persistence, select Firebase using [docs/FIREBASE.md](docs/FIREBASE.md).

Eight demo products and two accounts are seeded only when missing. Normal restarts retain edits, archived products, carts and orders; the seed does not reset inventory. For a fresh demonstration, stop the server and point BLOOMCART_DATABASE to a new SQLite file before launching. Keep existing database files if you want to retain them.

- Prices are PHP, stored as integer centavos. Product prices must be 0.01-100,000 with at most two decimal places.
- Stock is a whole number from 0 to 100,000. Name/category are required; description is optional.
- Carts belong to a verified server session's database user. Adding to a cart does not reserve stock.
- Checkout rechecks stock and prices inside one write transaction. Competing checkouts cannot oversell. Failed checkout preserves the cart.
- If price or cart contents changed since the displayed quote, checkout asks the shopper to review the refreshed total.
- A private request key makes checkout retries idempotent. Retrying a confirmed order does not deduct stock twice.
- Product version checks prevent a stale admin form from overwriting stock deducted by a checkout.
- Orders store product names and prices as purchased. Later product edits do not rewrite receipts.
- Search matches literal product names or categories, with 12 products per page. The admin feed shows the latest 20 orders; older orders remain in SQLite.

## Session and live-update design

SQLite passwords use salted PBKDF2-SHA256; Firebase mode uses Firebase Authentication. Raw passwords are never Reflex state variables. The database stores session-token hashes. The opaque session token is kept in private backend State and a host-only HttpOnly browser cookie, never JavaScript storage or serialized UI state. The selected workspace and other browser presentation values are never proof of identity or permission.

Login lasts up to eight hours and is restored across tabs, refreshes and backend restarts in the same browser profile. A new connection restores its cookie and validates the existing database session, expiry and current permissions; it does not create another session document. Logout revokes the session, clears its cookie and wakes connected tabs using that session. Incognito windows and other browsers require their own login. After upgrading, sign in once to create the new cookie.

The browser exchanges a single-use 30-second handoff for the cookie through `/auth/session`, restricted to configured frontend origins. Login navigation waits for that exchange. HTTPS API URLs use Secure cookies; local HTTP development uses HttpOnly/SameSite=Lax cookies. Deploy the frontend and API on the same site so browser cookie policies allow restoration. The handoff bridge and Reflex State target the existing single-process deployment.

Live updates target **one backend process** on the local machine. Successful commits notify relevant Python subscribers; each client reloads its own authorized snapshot. Firebase uses shared 60-second display caches and a 60-second heartbeat by default; SQLite retains its 15-second heartbeat. Cart edits notify only their owner, and unchanged mutations skip writes. Authorization and transactional checkout always read fresh data. External Firebase edits may take up to two minutes to appear with the defaults. Customer history keeps the cached owner-filtered fallback, with optional indexed cursor queries for larger histories. See [Firebase configuration and read usage](docs/FIREBASE.md#readwrite-usage-and-freshness). Notifications carry no account or cart contents. Multiple worker processes or distributed deployment would need a shared notification mechanism and shared session storage; they are outside this classroom scope.

## Module boundaries

```text
bloomcart/
  bloomcart.py      App and route registration
  pages.py          Public homepage, storefront, admin, and cart layouts
  auth_pages.py     Shared customer login/signup and admin login layouts
  shopping.py       Layered bouquet preview and arrangement-studio controls
  components.py     Shared UI controls, tables, dialogs, cards
  state.py          Typed Reflex presentation state and event handlers
  store.py          Authentication, authorization, validation, SQL transactions
  backend.py        Select SQLite or Firebase without automatic fallback
  firebase_store.py Firebase Auth identity checks and Firestore transactions
  firebase_setup.py Operator connection check, sample catalog and admin claims
  google_auth.py    Browser popup bridge for Google sign-in; Python verifies tokens
  live.py           Commit notification subscriptions
  settings.py       Local paths, thresholds, page/session settings
  art.py            Python binary-flower SVG generator
  art_catalog.py    Available flower shapes and colors
assets/
  styles.css        Shared responsive theme
  flowers/          258 category-specific default/color/wrapping SVGs
scripts/
  dev.ps1           Setup, run, check, test, build
  package.py        Source-only submission archive
tests/
  test_store.py     Real temporary-SQLite business/security/concurrency tests
  test_arrangements.py Options, shared stock, ownership, legacy migration, SVGs
  test_product_formats.py Category contents, stem alignment, format history/upgrades
  test_state.py     Loading, auth-page entries, failed requests, session expiry
  test_registration.py User-only signup, validation, uniqueness, persistence
  test_transport.py Two-client Reflex WebSocket sync and permission tests
  test_firebase.py  Emulator Auth, rules, ownership and concurrent checkout checks
docs/
  DEMO.md           Side-by-side presentation walkthrough
  VERIFICATION.md   Checks run and remaining limits
  FIREBASE.md       Firebase setup, operator commands, rules and emulator tests
```

Protected persistence rules live in the selected store implementation: store.py for SQLite or firebase_store.py for Firebase. Shared validation and view types remain in store.py. State coordinates requests and user feedback; components do not mutate the database. Public binary-art geometry was adapted from the earlier design and is now fully local to this app.

## Configuration

Optional environment variables, set before starting the app:

| Variable | Default | Purpose |
| --- | --- | --- |
| BLOOMCART_BACKEND | sqlite | Choose `firebase` for Firebase Auth and Cloud Firestore |
| FIREBASE_PROJECT_ID | unset | Firebase project to connect |
| FIREBASE_API_KEY | unset | Project Web API Key for email/password authentication |
| FIREBASE_AUTH_DOMAIN | <project-id>.firebaseapp.com | Auth domain from the Firebase Web app configuration |
| GOOGLE_APPLICATION_CREDENTIALS | unset | Local service-account key path; omit for hosted Application Default Credentials |
| FIRESTORE_DATABASE | (default) | Firestore database name |
| BLOOMCART_DATABASE | data/bloomcart.sqlite3 | Separate SQLite file; parent folder is created |
| BLOOMCART_ADMIN_PASSWORD | AdminBloom!2026 | Password used only when the demo admin is first created |
| BLOOMCART_USER_PASSWORD | UserBloom!2026 | Password used only when the demo user is first created |

Changing a seed password variable does not change an existing account. The login page lists the default demo passwords, so update/remove that disclosure if using different seed credentials. The launcher supplies project-local cache/tool paths, REFLEX_USE_NPM=1, and REFLEX_USE_GRANIAN=false.

## Check and submit

Stop the development server before build or transport-test commands, then start it again. These commands regenerate frontend modules; restarting keeps the development server cache consistent.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/dev.ps1 check
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/dev.ps1 test
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/dev.ps1 build
.venv\Scripts\python.exe scripts\package.py
```

The source ZIP is **dist/BloomCart-source.zip**. It includes app modules, assets, tests, docs, rxconfig.py, requirements.txt, pyproject.toml, and uv.lock. It excludes .web, environments, downloaded tools, caches, databases, and credentials. Unzip it into a fresh folder, then run setup.

See [verification results and limitations](docs/VERIFICATION.md). The full production frontend export is a compilation check; the provided run command starts the local interactive app.
