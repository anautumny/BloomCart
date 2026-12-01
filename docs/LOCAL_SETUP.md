# Run BloomCart on another Windows laptop

## First setup

1. Install [Git for Windows](https://git-scm.com/install/windows) and
   [Node.js](https://nodejs.org/en/download). Select Node.js 24 to match the
   project's deployment runtime. Reopen PowerShell after installation.
   The project setup script installs its own Python 3.13 and dependencies.
2. Open PowerShell in the folder where you want to keep the project:

   ```powershell
   git clone https://github.com/anautumny/BloomCart.git
   cd BloomCart
   New-Item -ItemType Directory -Force .secrets | Out-Null
   ```

3. Transfer these two local files from your current laptop through a private
   transfer such as your own USB drive:

   | Existing file | Location inside the new clone |
   | --- | --- |
   | `.env` | `BloomCart/.env` |
   | `.secrets/firebase-service-account.json` | `BloomCart/.secrets/firebase-service-account.json` |

   They are intentionally excluded from GitHub. Keep
   `GOOGLE_APPLICATION_CREDENTIALS=.secrets/firebase-service-account.json` in the
   copied `.env` so its path works on both laptops. The same Firebase project
   provides your existing accounts, products, carts and order history; no database
   copy is needed. Leave the Firebase connection settings unchanged.

4. From the `BloomCart` project folder, install and initialize the app:

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File scripts/dev.ps1 setup
   ```

   Internet access is needed for the first setup and for Firebase. Let setup
   finish before continuing. It creates the local environment, generates flower
   artwork and initializes the generated frontend.

5. Check the Firebase connection, then start the app:

   ```powershell
   .venv\Scripts\python.exe -m bloomcart.backend.cli.firebase_setup check
   powershell -NoProfile -ExecutionPolicy Bypass -File scripts/dev.ps1 run
   ```

6. Open **http://localhost:3001** on that laptop. The run command starts both the
   frontend and Python backend. Keep its terminal open; press **Ctrl+C** to stop.

The generated `.web/`, `.venv/`, `.tools/` and cache folders are created locally
by setup. You do not need to copy those from the old laptop.

## Every later start

Open PowerShell in the `BloomCart` folder and run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/dev.ps1 run
```

Then open **http://localhost:3001**.

## Get future updates

Stop the running app with **Ctrl+C**, then run from the project folder:

```powershell
git pull --ff-only
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/dev.ps1 setup
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/dev.ps1 run
```

Your ignored `.env` and `.secrets/` remain local. Restarting the server ends
in-memory logins, so sign in again afterward. A page refresh during the same
server session keeps your valid login; a new tab signs in independently.

## If setup or startup fails

- If `git` or `node` is not recognized, finish installing it and reopen PowerShell.
- If the script says to run setup first, run the `setup` command above once.
- If the Firebase check fails, verify both copied files and the relative key path.
  See [Firebase setup](FIREBASE.md) for configuration details.
- If ports 3001 or 8001 are occupied, stop the older BloomCart terminal before
  starting another copy.
