from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from bloomcart.backend.live import ChangeFeed
from bloomcart.backend.persistence.sqlite_store import Store
from gift_cases import GiftCases


class SQLiteGiftTests(GiftCases, unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(Path(folder.name) / "gifts.sqlite3", ChangeFeed())
        self.store.initialize()
        self.admin = self.store.login("admin@bloomcart.local", "AdminBloom!2026", "admin")[0]
        self.token = self.store.login("user@bloomcart.local", "UserBloom!2026", "user")[0]

    def other_user(self):
        return self.store.register({"name": "Mia", "username": "mia_gift", "email": "mia@example.com",
                                    "password": "Flower12!", "password_confirmation": "Flower12!"})
