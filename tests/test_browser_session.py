"""Browser persistence, cookie isolation and handoff rejection checks."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from starlette.testclient import TestClient
from bloomcart.browser_session import COOKIE_NAME, HANDOFFS, Handoffs, read_cookie, session_api, session_script
from bloomcart.live import LIVE
from bloomcart.store import Store


class BrowserSessionTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.store = Store(Path(self.directory.name) / "sessions.sqlite3", LIVE)
        self.store.initialize()
        self.token, _ = self.store.login("user@bloomcart.local", "UserBloom!2026", "user")
        self.config = SimpleNamespace(api_url="http://localhost:8001", cors_allowed_origins=["http://localhost:3001"])
        self.config_patch = patch("reflex.config.get_config", return_value=self.config)
        self.config_patch.start()
        self.addCleanup(self.config_patch.stop)
        self.client = TestClient(session_api(lambda: self.store), base_url=self.config.api_url)

    def exchange(self, purpose="set", origin="http://localhost:3001"):
        nonce = HANDOFFS.issue(self.token, purpose)
        return self.client.request("DELETE" if purpose == "clear" else "POST", "/auth/session",
            headers={"origin": origin}, json={"handoff": nonce})

    def test_cookie_is_persistent_httponly_host_only_and_body_contains_no_credential(self):
        response = self.exchange()
        self.assertEqual(response.status_code, 200)
        cookie = response.headers["set-cookie"]
        for attribute in ("HttpOnly", "SameSite=lax", "Max-Age=28800", "Path=/"):
            self.assertIn(attribute, cookie)
        self.assertNotIn("Domain=", cookie)
        self.assertNotIn("Secure", cookie)
        self.assertEqual(response.json(), {"ok": True})
        self.assertNotIn(self.token, response.text)
        self.assertEqual(read_cookie(cookie), self.token)
        self.assertEqual(response.headers["cache-control"], "no-store")
        script = session_script(self.token)
        self.assertNotIn(self.token, script)
        self.assertNotIn("localStorage", script)
        self.assertIn('credentials: "include"', script)

    def test_https_cookie_is_secure(self):
        self.config.api_url = "https://api.example.com"
        self.assertIn("Secure", self.exchange().headers["set-cookie"])

    def test_origin_guard_nonce_once_and_expired_or_revoked_session(self):
        self.assertEqual(self.exchange(origin="https://untrusted.example").status_code, 403)
        self.assertEqual(self.exchange(origin="").status_code, 403)
        nonce = HANDOFFS.issue(self.token, "set")
        args = {"headers": {"origin": "http://localhost:3001"}, "json": {"handoff": nonce}}
        self.assertEqual(self.client.post("/auth/session", **args).status_code, 200)
        self.assertEqual(self.client.post("/auth/session", **args).status_code, 401)
        with self.store.connection(True) as db:
            db.execute("UPDATE sessions SET expires_at=0 WHERE token_hash=?", (sha256(self.token.encode()).hexdigest(),))
        self.assertEqual(self.exchange().status_code, 401)
        self.store.logout(self.token)
        self.assertEqual(self.exchange().status_code, 401)

    def test_logout_clears_matching_cookie_without_a_second_database_write(self):
        self.exchange()
        self.store.logout(self.token)
        with patch.object(self.store, "logout") as logout:
            response = self.exchange("clear")
        logout.assert_not_called()
        self.assertIn("Max-Age=0", response.headers["set-cookie"])
        self.assertNotIn(COOKIE_NAME, self.client.cookies)

    def test_old_tab_logout_cannot_clear_a_new_account_cookie(self):
        newer, _ = self.store.login("admin@bloomcart.local", "AdminBloom!2026", "admin")
        self.client.cookies.set(COOKIE_NAME, newer, domain="localhost.local", path="/")
        response = self.exchange("clear")
        self.assertNotIn("set-cookie", response.headers)

    def test_expired_wrong_purpose_handoffs_and_bounded_memory(self):
        clock = [100]
        broker = Handoffs(lambda: clock[0])
        nonce = broker.issue(self.token, "set")
        clock[0] += 31
        self.assertEqual(broker.consume(nonce, "set"), "")
        nonce = broker.issue(self.token, "set")
        self.assertEqual(broker.consume(nonce, "clear"), "")
        for _ in range(1025):
            broker.issue(self.token, "set")
        self.assertEqual(len(broker._entries), 1024)

    def test_malformed_cookies_and_requests_are_rejected(self):
        for cookie in ("", "bloomcart_session=bad", 'bloomcart_session="unterminated', None):
            self.assertEqual(read_cookie(cookie), "")
        response = self.client.post("/auth/session", headers={"origin": "http://localhost:3001"}, content="not json")
        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
