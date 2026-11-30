"""All generated state and data stay inside this independent project."""
import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env", override=False)
BACKEND = os.environ.get("BLOOMCART_BACKEND", "sqlite").strip().lower()
FIREBASE_PROJECT_ID = os.environ.get("FIREBASE_PROJECT_ID", "").strip()
FIREBASE_API_KEY = os.environ.get("FIREBASE_API_KEY", "").strip()
FIREBASE_AUTH_DOMAIN = os.environ.get("FIREBASE_AUTH_DOMAIN", "").strip() or f"{FIREBASE_PROJECT_ID}.firebaseapp.com"
FIRESTORE_DATABASE = os.environ.get("FIRESTORE_DATABASE", "(default)").strip()
DATABASE = Path(os.environ.get("BLOOMCART_DATABASE", ROOT / "data" / "bloomcart.sqlite3"))
SESSION_SECONDS = 8 * 60 * 60
LOW_STOCK = 5
OVERSTOCK = 50
PAGE_SIZE = 12
FIREBASE_READ_CACHE_SECONDS = max(0, min(300, int(os.environ.get("FIREBASE_READ_CACHE_SECONDS", "60"))))
FIREBASE_REFRESH_SECONDS = max(30, min(300, int(os.environ.get("FIREBASE_REFRESH_SECONDS", "60"))))
FIREBASE_HISTORY_INDEXED = os.environ.get("FIREBASE_HISTORY_INDEXED", "false").strip().lower() in {"1", "true", "yes"}
PUBLIC_APP_URL = (os.environ.get("BLOOMCART_PUBLIC_URL") or os.environ.get("RENDER_EXTERNAL_URL", "")).strip().rstrip("/")
