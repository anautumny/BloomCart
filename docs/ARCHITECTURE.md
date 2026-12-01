# Source architecture

BloomCart uses Python Reflex: Python screen definitions compile to a React
frontend, while State events execute on the Python server. Frontend and backend
source are separated inside the `bloomcart` package. They still run through one
Reflex application and one Render service.

```text
bloomcart/
  bloomcart.py               Thin Reflex entry point and route registration
  frontend/                  Pages, reusable controls and browser interactions
    pages.py                 Home, shop, cart, orders and admin layouts
    auth_pages.py            Shared login and customer signup
    gift_pages.py            Letter editor and public envelope
    shopping.py              Customization and checkout presentation
    admin_inventory.py       Admin forms and navigation
    components.py            Shared presentation components
    confirmations.py         Confirmation dialogs
    purchase_ui.py           Browser-local purchase dialog controller
    tab_session.py           Per-tab startup script
    art.py                   SVG artwork generation
  backend/                   Server state, authentication and infrastructure
    state.py                 AppState event handling and request coordination
    gift_state.py            GiftState event handling
    factory.py               Explicit Firebase/SQLite selection
    account_profiles.py      Private account document construction
    security.py              Password hashing utilities
    live.py                  Commit notifications
    read_cache.py            Bounded display cache
    asgi.py                  Production ASGI factory
    persistence/
      firebase_store.py      Firebase Auth and Firestore transactions
      firestore_schema.py    Legacy/organized physical collection paths
      sqlite_store.py        Local demo authentication and SQL transactions
      seed_data.py           Explicit sample product catalog
    cli/
      firebase_setup.py      Operator checks, catalog seeding and role grants
      firebase_maintenance.py Backed-up account metadata maintenance
      firebase_layout.py      Transactional collection consolidation
  domain/                    Shared data contracts and pure rules
    models.py                Identity, product, cart and order types
    errors.py                Application exceptions
    commerce.py              Validation, totals and checkout selection
    inventory.py             Component stock requirements and availability
    gifts.py                 Gift validation and public gift projection
    art_catalog.py           Flower designs, finishes and public asset paths
  config/
    settings.py              Environment settings and repository paths
    deployment.py            Render build/runtime validation
assets/                      Reflex public CSS, illustrations and flower SVGs
scripts/                     Setup, run, build, Render startup and packaging
tests/                       Business, state, transport and interaction checks
docs/                        Setup, architecture and verification guides
reflex.lock/                 Locked generated frontend dependencies
```

`frontend` calls server State events and uses public domain contracts. It does
not import database adapters, private account construction, or password hashing.
`backend` handles sessions, permissions, storage and transactions. It does not
import screen implementations. Both adapters use the same domain validation and
view projection; Firebase does not depend on the SQLite implementation.
`domain` has no Reflex, Firebase or SQLite dependency. Architecture tests enforce
these boundaries.

Reflex executes State classes on the server even though their public fields
drive the UI. Tokens and server credentials stay private. Moving State into
`backend` does not change its authorization rules.

`rxconfig.py`, `bloomcart/bloomcart.py`, and `assets/` retain their conventional
Reflex locations. `Dockerfile`, `render.yaml`, and Firebase CLI configuration
remain at the repository root so existing tooling can discover them. Generated
`.web/` files are build output; edit `frontend/` and `assets/` instead.

## Commands

Run these from the repository root. The normal development commands are unchanged:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/dev.ps1 run
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/dev.ps1 check
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/dev.ps1 test
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/dev.ps1 build
```

Direct module commands now use their new locations:

```powershell
.venv\Scripts\python.exe -m bloomcart.frontend.art
.venv\Scripts\python.exe -m bloomcart.backend.cli.firebase_setup check
.venv\Scripts\python.exe -m bloomcart.backend.cli.firebase_maintenance --prune-expired
```

The maintenance example only reviews a plan. Folder reorganization itself does
not run maintenance, seed products, change account roles or migrate live data.
The Render launcher imports `bloomcart.backend.asgi:create_app`. The Dockerfile
already copies the complete package, including all new subpackages.

Local credentials belong in `.secrets/`, with their path configured in the root
`.env`. Both are ignored and excluded from the source archive and Docker context.
Databases stay in `data/`, caches and logs in `.cache/`, local tools in `.tools/`,
and packaged source in `dist/`. These are not application source folders.
