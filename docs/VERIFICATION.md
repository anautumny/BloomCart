# Verification

Verified on Windows with Python 3.13.18, Reflex 0.11.0 and Uvicorn 0.54.0.

## Inline validation and refresh persistence - 1 December 2026

- Audited login, signup, product editing, supply quantities, flower letters,
  selection/payment guidance and customization errors. Findings and boundaries
  are recorded in `docs/VALIDATION_AUDIT.md`.
- Empty/invalid form submissions show errors under the relevant controls rather
  than relying on browser validation bubbles. Inputs expose invalid state and
  error associations, submission focuses the first invalid control, and editing
  clears the matching stale error. Form-level authentication, network, stale-edit
  and stock conflicts remain separate. Shared persistence validators still apply.
- Refresh preserves the tab's framework routing identifier and private server
  authentication. A fresh tab still starts signed out; role checks, expiry and
  logout remain enforced. An actual WebSocket test reconnected the same signed-in
  routing State and then checked a separate signed-out tab.
- Passed 216 discovered Python tests (163 passes, 53 emulator-only skips),
  10 JavaScript tests, all 56 separate Firebase emulator tests and the production
  frontend build. Production HTML checks confirmed login/signup custom validation
  forms and semantic required controls. Invalid-form tests verified no database
  or authentication calls, per-field errors, valid zero stock and draft retention.
- This was source/transport/compiled-HTML verification; no interactive browser or
  assistive-technology check was performed. Changes remain local until requested.

## Firestore collection consolidation - 1 December 2026

- Applied the reviewed migration to the live Firebase project for exclusive
  local use, after the user explicitly retired the old hosted release. The
  database now has exactly five top-level collections: `users`, `products`,
  `orders`, `gifts`, and `system`. The old Render source is incompatible and
  must stay out of use until updated.
- Moved three complete profiles and their existing hashes into `users`, one
  cart under its owner, and username indexes, active sessions, configuration and
  checkout retry records under `system`. Removed the retired verification
  collection. Eight products, five orders and one gift remained unchanged.
- A private local backup was written before the atomic transaction. Every
  affected path matched its reviewed result afterward; all original profile
  hashes matched exactly. A fresh dry run reported zero remaining writes.
- The app supports legacy databases until migration and resolves the layout
  once per process. Both layouts keep direct username lookup, ownership checks,
  cached display reads and transactional checkout. Architecture boundaries remain
  enforced.
- Main suite: 154 Python passes, 52 emulator-only skips (206 discovered), plus
  8 JavaScript passes before the additional retirement-option test. Separate
  Firebase tests passed all 55 cases; the focused migration suite then passed
  all 6 cases including the explicit retirement option. Production export passed.
  Migration tests cover preserved credentials, cart data, stocks, receipts and
  gift links, idempotence, refusal of unreviewed cutovers, conflicting target
  records, new/changed source records, and unknown cart owners.
- Exported the exact staged source without local configuration or credentials:
  the app imported with SQLite defaults and all 25 store tests passed. The
  existing live administrator also signed in by username on the new layout and
  retained the admin role; the temporary check session was revoked.

## Frontend/backend source organization - 1 December 2026

- Separated Python UI into `bloomcart/frontend/`, server State and infrastructure
  into `bloomcart/backend/`, public contracts and pure rules into
  `bloomcart/domain/`, and environment/deployment settings into `bloomcart/config/`.
  Database adapters and operator commands have their own backend subpackages.
- Updated application imports, test patch targets, Node source paths, operator
  commands, asset generation and Render's ASGI import. Nested settings resolve
  the same repository root. Root Reflex assets/config and deployment discovery
  files retain their supported locations.
- Firebase no longer imports the SQLite adapter for public types, validation or
  product projection. Added architecture checks against direct frontend database
  access and domain/UI/infrastructure dependency cycles.
- Main discovery: 198 tests, with 151 passing and 47 emulator-only skips. All 8
  JavaScript tests passed. Separate demo Firebase emulators passed all 50 tests.
  Dependency/import checks, production frontend export and combined production
  ASGI smoke checks passed. The latter used a temporary SQLite database and
  verified routes, guest shop redirection and shared admin login.
- Source archive includes the new packages and locked frontend dependencies;
  checked that local credentials, databases, caches and generated builds are
  excluded. Local credentials moved under ignored `.secrets/`, with the local
  environment path updated. No live database migration, Git push or deployment
  was performed for this reorganization. Docker/Render execution remains outside
  these local checks.

## Firestore account schema and safe cleanup - 1 December 2026

- Standardized the three live profile documents with UID, name, email, username,
  trusted-role snapshot, schema version, timestamps, existing password hash and
  an explicit `pbkdf2_sha256` algorithm label. All three original hashes were
  preserved exactly; Firebase Authentication accounts/passwords were not changed.
- Kept `usernames` as a minimal UID-only uniqueness index. Removed seven expired
  session documents after a private Git-ignored backup; three active sessions
  remained. Orders, stock, carts, gifts and retry records were not modified.
- The live Render frontend still used the older verification flow during this
  audit, so its verification record was retained. Source changes were kept local
  because the user requested no further pushes.
- Local signup now writes a complete private account profile in its username
  transaction. Successful password login maintains the classroom hash mirror
  without redundant profile writes. Firebase remains the credential authority;
  the mirror is distinct from its native internal scrypt password hash.
- The normal suite passed 194 tests with 47 emulator-only skips and 8 JavaScript
  controller tests. All 50 separate Firebase tests passed, including private-hash
  exposure prevention, no-op login writes, password-change synchronization,
  backed-up cleanup/restore, and rejection of concurrent maintenance conflicts.
  The local production frontend build passed. A second live dry run had zero
  remaining actions for the selected cleanup scope.

## Classroom authentication and modal quantity - 1 December 2026

- Replaced the persistent cookie bridge with private authentication bound to the
  current tab connection. New tabs ignore old cookies and signed-out protected
  links return to the public homepage. Refresh/reconnect requires a fresh login.
- One password login handles both roles using the database account or trusted
  Firebase admin claim. Removed the separate admin login, Google sign-in/setup,
  confirmation screens, verification-mail writes and their public handlers.
  Registration accepts email/password immediately without marking email verified.
- Added quantity −/+ and a live total to the flower modal. Add to cart submits
  the selected quantity in one transaction; Buy now quotes/purchases that quantity.
  Cart −/+ controls remain. Server checks enforce integer quantity, prices,
  product stock and shared supplies, with no partial cart writes on failure.
- Ordinary suite: 184 tests, 43 emulator-only skips, and 8 JavaScript controller
  tests passed. Separate Auth/Firestore emulator suite: all 46 tests passed.
  Transport tests cover tab isolation, ignored legacy cookies, role restrictions,
  modal/cart quantities, direct checkout and preservation of unrelated cart items.
- A once-per-document bootstrap resets copied framework routing IDs before
  hydration, so a cloned tab starts independently without clearing its opener.
  The exported HTML was checked to place it before the frontend module scripts.
- Entries below describe earlier revisions; this section supersedes their
  Google/email-confirmation and persistent-cookie behavior.

## Render deployment preparation - 1 December 2026

- Added one Docker Web Service for the frontend and Python backend, using
  Render's public HTTPS origin and assigned port. Firebase data remains external
  to the container, with the existing history fallback and one state worker.
- The Docker source allowlist excludes local credentials, databases, caches and
  exports. Only public Firebase client configuration enters the frontend build;
  the private service-account file is required at runtime as a Render Secret File.
- All 192 ordinary tests passed with 47 emulator-only skips, plus 5 JavaScript
  controller tests. Production export passed. The combined production ASGI check
  served nine frontend/API routes, exchanged a Secure/HttpOnly/SameSite=Lax cookie,
  and restored an authenticated WebSocket session using temporary SQLite data.
- Docker image execution and a live Render deployment still require a Docker
  engine and Render account access. No hosted URL has been verified yet.

## Selected cart checkout - 30 November 2026

- Added individual and Select all checkboxes. Nothing is selected initially;
  the order summary and payment confirmation use only selected quantities and
  prices. Selection changes use loaded data without database reads or writes.
- Both stores validate owned line IDs, current prices, quantities and shared
  supplies before atomic checkout. Only purchased lines are removed. Firestore
  loads product and supply documents for selected arrangements only.
- Regression tests cover partial checkout, remaining cart contents, stale prices
  and quantities, invalid/foreign IDs, idempotent retries, concurrent purchases,
  and unselected shortages. State checks cover live totals and failed refreshes;
  the real Reflex transport checks selected totals, checkout, and remaining items.
- Ordinary suite: 187 tests, 47 emulator-only skips, plus 5 JavaScript controller
  tests passed. Separate Auth/Firestore emulator suite: all 50 tests passed.
  No live Firebase orders or inventory were changed by tests.

## Product editor viewport correction - 30 November 2026

- Replaced the fixed-height editor with intrinsic sizing capped to the viewport
  minus its actual overlay padding. Scoped the Radix scroll wrapper to center the
  editor with symmetric margins, leaving one scrollable form body and persistent
  header/footer actions instead of competing outer/inner scrollers.
- Put Category and Flower design together near Product name, removed duplicate
  headings/help copy, reduced preview/textarea height and tightened spacing. Narrow
  screens stack fields/preview and retain body scrolling with bottom padding.
  Opening focuses Product name instead of automatically outlining Close.
- Production export and all 23 presentation-state tests passed. Generated controls
  retained all input bindings and the focus event. Browser screenshot interaction
  remained unavailable; the change addresses the supplied clipping screenshot.

## Simulated payments and shareable flower letters - 30 November 2026

- Added GCash, Maya and Bank card demo choices, required selection before checkout,
  a simulated-payment confirmation popup and saved receipt labels. No gateway or
  real payment credentials are used. Payment choice is stored atomically with
  the existing order/stock/cart transaction; idempotent retries preserve the
  original order and its selected method.
- Purchased-order receipts/history open a flower-letter editor. It selects only
  arrangements from the owned order, permits digital color/wrap/ribbon styling,
  and saves sender/recipient names, a bounded plain-text message, title and theme.
  New purchase items snapshot flower design; later catalog changes do not alter
  that purchased design. Digital gifting does not consume stock again.
- Gifts use stable random 192-bit links, one editable letter per order, optimistic
  edit versions and safe identical-save retries. Public pages show only intended
  letter/flower content. They exclude account/order IDs, prices and account-email
  fields, work for signed-out recipients and request no search indexing. Owners
  can disable sharing; public opens read fresh and write no view counts. The live
  Firestore gifts collection rejected anonymous direct access with HTTP 403.
- Added a CSS envelope/flap reveal, a letter-and-flower layout, eight animated
  butterfly instances, keyboard-accessible open/replay buttons and reduced-motion
  alternatives. Envelope interaction is client-local and causes no database
  operation. The butterfly SVG was rasterized and visually reviewed. Browser
  automation was unavailable for a full animation/layout interaction check.
- The final local suite passed: 127 discovered, 93 passed and 34 emulator-only
  skipped. The separate Firebase suite passed all 37 tests. Shared backend cases
  cover demo-method persistence, invalid-method rollback, immutable purchased art,
  ownership/validation, public-field privacy, idempotent/concurrent saves, stale
  edits, immediate link disablement and unchanged product/supply quantities.
- The Reflex transport test completes a demo purchase, creates its saved gift and
  opens the link through a separate signed-out WebSocket session. Presentation
  checks cover final submitted text, private-token exclusion and clearing the
  editor on expired ownership authentication. Dependency/compile checks and
  production frontend export passed. Tests created no live customer orders or
  letters; databases used isolated emulators or temporary SQLite files.
- After restart, cart/history, gift-editor and public-gift routes and the butterfly
  asset returned HTTP 200. A signed-out WebSocket session exercised the live
  Firestore-backed public loader and safely received an unavailable message for
  an unknown link. No live records were created or modified during that smoke
  check. Current frontend schemas require a hard refresh of previously open tabs.
- Local links are preview links. Public sharing requires deployment of both the
  frontend and backend and the public URL/API URL configuration described in the
  setup guide; connecting Firestore alone does not publish the local server.

## Text-only admin sidebar and scrolling - 30 November 2026

- Replaced the stacked admin dashboard with a dedicated workspace: a collapsible
  sidebar selects Products, Supplies or Orders, showing one work area at a time.
  Desktop minimization keeps compact text navigation; mobile minimization hides
  the menu until expanded. Selection moves to the work-area heading, with an
  offset for the sticky header. Navigation changes presentation state only.
- The admin header displays the fixed name Admin. Removed decorative icons from
  summary panels, navigation, admin search/actions, empty states, supply forms,
  feedback and product-editor controls. Neutral surfaces, a compact summary strip,
  aligned tables and simpler supply rows replace the colored card treatment.
- Added consistently styled scrollbars without hiding them, visible hover states,
  stable page gutters and keyboard focus for scrollable tables. Product editing
  scrolls within the form body while its header and footer remain visible. Forced
  colors retain native scrollbar colors and reduced-motion preferences remain
  supported.
- The full local suite passed: 112 discovered, 84 passed, 28 emulator checks
  skipped. Dependency/compile checks and production export passed. No persistence
  or checkout rules changed in this UI pass.
- Live Firebase WebSocket checks verified all three navigation sections,
  minimization, navigation while minimized, expansion and opening/closing the
  product editor. The diagnostic session was logged out; no products, orders or
  stock quantities changed. Admin/shop routes returned HTTP 200. Generated
  sidebar controls and the fixed Admin label were checked. No connected browser
  was available for screenshot-based layout verification.

## Admin redesign and separate customization inventory - 30 November 2026

- Reworked the dashboard hierarchy with aligned summary cards, a prominent Add
  product action, inventory navigation, readable numeric columns, grouped filters
  and expandable order details. The product editor now has full-width controls,
  price/quantity columns, information sections, a live format/design preview and
  a persistent action footer. Shared form widths, typography, spacing and radii
  were refined across customer pages and customization controls.
- Added admin inventory for each flower design/color's stems, each wrapper and
  each ribbon color. Existing stores start with enforcement disabled so actual
  physical quantities can be entered before enabling it. No counts were invented.
  Product stock remains a separate complete-product limit. Singles consume one
  stem, bouquets seven and gift sets five, plus a wrapper and ribbon per unit.
- Both SQLite and Firebase validate combined cart demand across shared supplies.
  Checkout deducts supplies atomically with product stock/order/cart/request-key
  writes. Missing supplies disable choices once tracking is enabled. Carts do not
  reserve stock. Admin edits use component versions to reject stale overwrites.
  Unchanged counts skip writes; display reads use shared caches and invalidation.
- The local suite passed: 112 discovered, 84 passed and 28 emulator-only skipped.
  The separate Firebase suite passed all 31 tests. Six shared supply cases run
  against both backends: exact consumption/idempotency, independent colors and
  shared wrappers, shortages and stale edits, authorization/validation/no-op
  writes, concurrent purchase of the last wrapper, and complete rollback after
  an order failure. A final targeted case also verified stale admin quantities
  cannot overwrite a checkout deduction on either backend.
- Presentation checks cover final submitted stock values before debounce and
  preserved drafts after a conflict. Existing account, cart, product, history,
  permission and two-client checkout/admin-sync tests passed. Compile/dependency
  checks and the production frontend export passed.
- Against the restarted live Firebase app, WebSocket checks authenticated the
  admin, loaded the dashboard, opened Add product, verified single-daisy preview
  changes, and switched the five wrapping/six ribbon stock controls. No live
  products, supply quantities or orders were modified; the diagnostic session was
  logged out. Homepage, admin, shop, signup, cart and history routes returned 200.
- Generated frontend controls and stylesheet structure were checked. An
  authenticated browser screenshot/visual interaction pass was unavailable;
  desktop/mobile layouts compile, including stacked editor fields and inventory
  cards below the table breakpoint.

## Firebase sign-in clock tolerance - 30 November 2026

- Reproduced the reported admin failure through the running app's WebSocket form
  handler. Firebase accepted the password but rejected the freshly issued token
  because its timestamp was one second ahead of the backend clock. Added the
  Admin SDK's five-second clock tolerance to password/Google token verification
  and the same small future-time allowance to Google's recent-authentication
  check. Signature, audience, issuer, expiry and revocation checks remain enabled.
- Customer and admin password forms now submit to separate server handlers that
  select their workspace explicitly. A delayed or stale page-load role no longer
  makes the admin form request customer login. The store continues to verify the
  account's actual Firebase claim or SQLite role before issuing a session.
- A regression uses locally signed RSA tokens with a fixed verifier clock. It
  reproduces the one-second default failure, accepts that small drift through
  both password and Google paths, and rejects tokens six seconds in the future,
  expired tokens, altered signatures, revoked tokens and wrong-role login.
- Another regression checks both forms with stale opposite-role state, correct
  redirects and password privacy. The two-client transport test uses the browser's
  encoded FormData envelope and verifies login and protected operations.
- Final validation passed: 99 tests discovered (77 passed, 22 emulator-only
  skipped), and all 25 tests passed in the separate Firebase emulator run.
  Dependency/compile checks and production export passed. The restarted app's
  actual WebSocket admin form authenticated the existing Firebase admin account
  and loaded its dashboard, even with stale customer-role state. The diagnostic
  session was logged out afterward; no account reset or live order edits occurred.

## Password visibility - 30 November 2026

- Added independent Show/Hide buttons to customer/admin login, email signup,
  signup confirmation and Google account-setup password fields. Each starts
  hidden and uses tree-scoped Reflex client state; toggling sends no backend or
  Firebase request. Buttons have explicit non-submit types, field associations,
  accessible labels/pressed states and keyboard focus outlines.
- The 20 existing presentation-state tests passed, including password privacy,
  failed-login cleanup and signup/Google setup flows. Python/dependency checks
  and production frontend export passed. Generated controls were inspected to
  confirm local toggles, independent states and preserved form names/autocomplete.
  A full browser visual interaction check was unavailable.

## Firebase read/write optimization - 30 November 2026

- The local suite discovered 97 tests: 75 passed and 22 emulator-only checks
  skipped. The separate Firebase suite passed all 24 tests, including the 22
  emulator checks. Dependency compatibility, compilation and app import passed.
- Repeated customer views shared one catalog query, including a cart edit;
  a checkout invalidated the catalog and the next customer saw reduced stock.
  A disabled Firebase account was denied even with a warm display cache.
- Indexed history loaded two pages with two queries across four visits. The
  default owner-filtered fallback loaded all three page visits with one order
  query and matched the indexed results. Both histories were invalidated by a
  successful checkout; another customer's orders remained inaccessible.
- Unchanged cart removals, username claims, inventory saves and archive actions
  retained their Firestore document update timestamps. No-op cart edits also
  retained the notification revision. Transaction/idempotency tests still passed.
- Cache checks cover concurrent requests sharing a loader, independent copies,
  expiry, entry limits and owner-specific invalidation. Scoped notifications
  avoid waking other customers/admins for a cart edit, while the two-client
  Reflex checkout/admin update test still passed.
- Firebase's default heartbeat is now 60 seconds, with a 60-second display cache.
  External edits were checked to remain cached until expiry. Authorization and
  checkout continue to read fresh data. External console/other-process changes
  can take up to two minutes to appear with the default cache and polling periods.
- The user chose to retain cached history without creating a composite index.
  `FIREBASE_HISTORY_INDEXED` defaults to false; the optional index declaration is
  included for future deployment. No live orders were created or edited for tests.
- Production frontend export passed. After restarting with Firebase access, the
  homepage, shop, order-history route and backend ping returned HTTP 200. A
  read-only live check found eight products; two catalog loads used one query
  and performed no writes. These HTTP checks do not replace an authenticated
  browser visual pass.

## Cart interface and customer order history — 30 November 2026

- Redesigned the cart empty state with decorative artwork, readable primary and
  secondary actions, a customer order-history link and a clearer page heading.
  Filled carts have larger thumbnails, grouped quantity controls and a distinct
  order-summary panel. Receipt dialogs can be closed without leaving the page.
- Added `/orders` and a My orders navigation link. Customer-owned history is
  newest first, paginated at 12 orders, with dates including the year, totals,
  purchase summaries and receipt access. Existing orders need no migration.
- The local suite passed 70 tests, with 19 emulator-only checks skipped. The
  separate Firebase suite passed all 20 tests, including the 19 emulator checks.
- History tests cover ownership, stable ordering, pagination, empty history,
  expired/forged sessions, admin-role denial, cart-badge counts and preservation
  of original purchase details. A two-client WebSocket test now checks opening
  customer history and reopening the purchased receipt after checkout.
- Tests used temporary SQLite databases and isolated Firebase emulators. No
  live customer orders were created, changed or deleted.
- Production export, Python import/compilation, package compatibility and generated
  cart/history route checks passed. A full browser visual check was unavailable.

## Flower visibility — 30 November 2026

- Regenerated all 258 product/color/wrapping SVGs with shaded, continuous color
  beneath their binary texture. This removes the pale, perforated appearance at
  storefront size while retaining the original flower shapes and selected colors.
- Tightened framing for each format, with identical viewBoxes for bouquet/wrap
  layers so customization remains aligned. Increased the shop art panels from
  300px to 340px and retained full artwork opacity during loading.
- Rendered and reviewed all eight default products together at card size. The
  14 existing arrangement/format tests passed, including shared-stock behavior,
  selected ribbon colors, binary texture, stem attachment and category history.
- Python compilation/import and dependency checks passed. The live server was
  checked to serve the enhanced rose, single-daisy and peony-gift assets.

## Botanical palette and homepage artwork — 30 November 2026

- Replaced the yellow-cream, blue-gray header and dusty-pink blocks with warm
  ivory, forest green, pale sage and peach accents across shared UI tokens.
- The homepage now uses an original decorative SVG at `assets/home-garden.svg`,
  separate from catalog artwork. It has no product ID, price or inventory link.
- The SVG was rasterized with resvg and visually reviewed. Python app import,
  XML validation, catalog-asset separation and production frontend export passed.
- Twelve interface text/background pairs passed 4.5:1 contrast, with a minimum
  measured ratio of 4.87:1. Decorative illustration details are excluded.
- No connected browser was available for a complete page screenshot. Responsive
  breakpoints are retained; the homepage now uses a serif headline and a frameless
  illustration in place of the product bouquet.

## Required email confirmation — 30 November 2026

- The local suite passed: 84 discovered tests, 66 run successfully and 18 emulator
  integration tests skipped in that run. The separate Firebase run passed all 19
  tests, including those 18 emulator checks and the transaction-failure test.
- Email signup sent a real Auth-emulator verification action and issued no app
  session before confirmation. Email/username login and the confirmation button
  refused access until the action code was applied through Firebase's API.
- Resend cooldowns, failed-send recovery, invalid tokens, incorrect admin roles,
  and verification checks on existing protected sessions were tested.
- Google signup/password linking and returning Google login still passed without
  a second verification email. Linking the app password preserves the verified
  Google email instead of rewriting the email field.
- Presentation-state tests passed for pending-token privacy, verification routing,
  premature confirmation, successful confirmation, resend feedback and cancellation.
- Firebase-mode production export and dependency checks passed. Exported HTML
  includes `/verify-email`, confirmation/resend controls and signup instructions.

Email delivery to a real inbox remains dependent on the user's live Firebase
configuration. Tests used only isolated emulators; no live accounts were created
or emailed. SQLite remains a local demo and does not send email. The Firebase
setup guide documents the default hosted action handler and email template.

## Google sign-in and usernames — 29 November 2026

- Email or username login, username validation/uniqueness, legacy SQLite account
  migration and the existing WebSocket checkout flow passed in the local suite.
- All 15 Firebase tests passed against the Auth/Firestore emulators, including
  Google signup followed by app-password linking with the same UID, Google
  returning login without repeating setup, email and username password login,
  preservation of existing passwords, concurrent username ownership, duplicate
  signup cleanup, and rejection of forged, stale and wrong-provider tokens.
- All 15 presentation-state tests passed, including Google setup routing without
  issuing a shop session, private pending-token handling, password non-disclosure,
  validation feedback, setup completion and cancellation.
- Firebase-mode production frontend export passed with Google buttons on login
  and signup, text inputs accepting email or username, and `/account/setup`.
- Firestore transactions now include a short jittered backoff when immediate SDK
  retries exhaust under contention; concurrent stock and idempotency checks passed.

The local application started successfully, but browser automation reported no
available browsers, so a new visual browser check was not completed. Real Google
consent remains untested because live project settings and credentials have not
been supplied. Enable Google and Email/Password, authorize your app domain and set
`FIREBASE_AUTH_DOMAIN` as described in [FIREBASE.md](FIREBASE.md).

## Earlier Firebase integration — 29 November 2026

- All 57 existing business, artwork, registration, State and WebSocket tests passed.
- All 10 Firebase checks passed: nine Auth/Firestore emulator integration tests
  plus the exhausted-transaction-retry failure test. Emulator checks covered
  email/password signup/login, trusted admin claims, disablement/revocation,
  expiry/logout, CRUD/version checks, cart ownership/shared stock, receipt
  ownership/history, stale quotes, concurrent stock checkout, concurrent
  idempotent retries, and browser-denying Firestore rules.
- Locked dependency and installed-package compatibility checks passed with
  Firebase Admin 7.8.0 and google-cloud-firestore 2.34.1.
- Python compilation and both SQLite/Firebase app imports passed.
- Firebase-mode production frontend export passed. Exported login pages and
  frontend JavaScript were checked to contain no demo account disclosure.
- Tests used only the local Auth/Firestore emulators for `demo-bloomcart`, with
  Firebase CLI 13.35.1 and Java 17. The emulators were stopped afterward.

A live Firebase project was not connected because project settings and server
credentials have not been supplied. Follow [FIREBASE.md](FIREBASE.md) to configure
the project, check its connection, seed inventory if desired, grant admin access
and publish the Firestore rules. Existing SQLite data was preserved; it is not
automatically migrated. Password-reset UI remains outside this change. Email
verification was added on 30 November as documented above. Firebase catalog reads use the existing small-catalog
filtering/pagination model; the setup guide documents read-usage and session limits.

## Earlier SQLite/UI checks

| Check | Result |
| --- | --- |
| Locked dependency check and installed-package compatibility | Passed |
| Python compileall and app import | Passed |
| Latest light-theme lifecycle/transport check | 3 focused tests passed, including two-client customized checkout/admin sync |
| Latest flower-color restoration | 14 artwork/format checks passed; pink/lavender/blue/gold comparison reviewed on cream without image filters |
| Prominent pink/blue surface text | Pink ink on pink: 4.56:1; blue ink on blue-gray: 4.76:1 |
| Light-theme text contrast | 18 checked body/secondary/button/status pairs; minimum 4.69:1 |
| Complete unittest suite | 57 tests passed |
| Stronger transport test waiting for the denied write to finish | Passed |
| Reflex production frontend export | Passed |
| Rendered category artwork | Reviewed single daisy, tulip bouquet and peony gift set; distinct packaging and connected stem joins |
| Local frontend request at localhost:3001 | HTTP 200 |
| Live homepage and customer/signup/admin-login modules after restart | Correct routes, header links, footer admin entry and matching CSS served |
| Backend /ping at 127.0.0.1:8001 | HTTP 200, pong |
| Live shop/cart modules, selection handlers, search CSS and SVG layers | Correct controls and assets served; search input/button both 44px |
| Source ZIP exclusions and fresh extracted-source import | Rechecked after packaging; source-only archive with 258 category-specific flower/wrapping SVGs |

The automated checks cover:

- Correct/wrong role login, separate customer/admin entries, database-owned permissions, session expiry/revocation and safe login errors.
- Public homepage for guests and signed-in users; homepage session-check failures.
- Registration validation, eight-character passwords, case-insensitive unique emails, concurrent signup, persisted hashed credentials, and user-only roles.
- Signup failure feedback and preserved name/email without exposing passwords in State.
- Hashed passwords and session records; private server session/quote values absent from transport deltas.
- Product validation, CRUD, archive/restore and persistence across initialization.
- Category/search combinations, archive visibility, safe sorting and stable pagination across prices/names.
- One/seven/five-stem layouts, actual tulip-colored glyphs at stem attachment points, and stem tangents aligned with rotated blooms.
- Category-specific cart artwork and wrapping; purchased format snapshots; prior schema/metadata upgrades preserving stock, prices, admin copy and historical orders.
- Separate customized arrangements, identical-choice merging, option validation, per-user cart-line ownership, and shared stock limits.
- Options persisted into receipts/admin logs; real legacy cart/order migration without resetting stock or purchase history.
- Muted binary SVG layers without glow; ribbon changes affect rendered artwork.
- Failed arrangement additions preserve choices and clear pending state.
- Every stock-tag threshold, literal search and pagination.
- Cart limits, independent-user ownership, quantities/removal and stale or archived products.
- Exact centavo arithmetic, order totals, immutable purchased product details and cart clearing.
- Concurrent checkout of the last item, stale-price refusal and safe retry after confirmation.
- Full transaction rollback if a stock mutation fails; no commit notification after failure.
- Admin edit version conflicts after a checkout.
- Failed-request loading cleanup, preserved fields/cart, duplicate save guards and expired-session cleanup.
- Two independent Reflex WebSocket clients: User customizes a flower, adds it, and checks out; checkout triggers an Admin stock/order update without sending an Admin refresh event.
- A forged Admin mutation from the User transport does not create a product.

Tests use temporary databases and do not buy or edit products in the normal demo database. The transport test exercises actual Reflex event routing using Starlette's local ASGI TestClient; it is not a browser screenshot test. Starlette emits a deprecation notice for its current httpx adapter; the locked test suite passes.

## Limits requiring a presentation pass

The browser automation surface was unavailable in this environment, so an authenticated browser visual check was not completed. The generated SVG artwork was rendered locally and reviewed side-by-side for format differences and stem alignment, and again on the new cream background for visibility; this does not replace a full browser layout check. Desktop and mobile layout rules are implemented and compile, including a mobile inventory-card view, stacked cart, contained order-table scrolling and scrollable dialogs. Follow DEMO.md and inspect these once in your browser before class.

This retains the existing Reflex server-session model. It does not implement payments, shipping, distributed notification delivery or persistent login across backend restarts. Firebase adds persistent cloud data, Google sign-in and required email confirmation as documented above.
