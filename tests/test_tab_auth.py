"""Tab-scoped authentication, unified role routing, and retired login flows."""
from pathlib import Path
import unittest
from unittest.mock import patch
from reflex.istate.data import RouterData
from bloomcart.backend.state import AppState
from bloomcart.domain.models import Identity
from bloomcart.domain.errors import Unauthorized


async def collect(generator):
    return [event async for event in generator]


class TabAuthenticationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.state = AppState(_reflex_internal_init=True)

    async def test_shared_login_routes_by_database_role_ignoring_form_role(self):
        for role in ("user", "admin"):
            identity = Identity("uid", "Customer", "person@example.com", role)
            with patch("bloomcart.backend.state.STORE.login", return_value=("private-session", identity)) as login:
                events = await collect(self.state.login({"email": "person", "password": "Password12", "role": "admin"}))
            login.assert_called_once_with("person", "Password12")
            self.assertEqual(self.state.role, role)
            self.assertIn('"/admin"' if role == "admin" else '"/shop"', str(events[-1]))
            self.assertNotIn("private-session", str(events))
            self.assertNotIn("private-session", str(self.state.dict()))

    async def test_refresh_connection_keeps_the_same_tab_login(self):
        self.state._auth_token = "private-old-session"
        self.state.role = "admin"
        self.state._auth_connection = "old-connection"
        self.state.router = RouterData.from_router_data({"session_id": "new-connection",
            "headers": {"cookie": "bloomcart_session=private-old-session"}, "asPath": "/shop"})
        # RouterData uses transport-specific session metadata in real connections.
        with patch.object(type(self.state.router.session), "session_id", "new-connection", create=True):
            self.state._check_tab_session()
        self.assertEqual(self.state._auth_token, "private-old-session")
        self.assertEqual(self.state.role, "admin")

    async def test_fresh_tab_state_does_not_restore_a_cookie(self):
        self.state.router = RouterData.from_router_data({"headers": {"cookie": "bloomcart_session=private-old-session"}})
        self.state._check_tab_session()
        self.assertEqual(self.state._auth_token, "")
        self.assertEqual(self.state.role, "")

    async def test_signed_out_protected_route_redirects_home_and_exposes_no_products(self):
        with patch("bloomcart.backend.state.STORE.snapshot", side_effect=Unauthorized):
            events = await collect(self.state.load_shop())
        self.assertEqual(self.state.products, [])
        self.assertIn('"/"', str(events))
        self.assertNotIn('"/login"', str(events))

    async def test_registration_enters_shop_without_cookie_or_verification_step(self):
        identity = Identity("uid", "New customer", "person@gmail.com", "user")
        with patch("bloomcart.backend.state.STORE.register", return_value=("private-session", identity)):
            events = await collect(self.state.register({"name": "New customer", "email": "person@gmail.com",
                "username": "person", "password": "Password12", "password_confirmation": "Password12"}))
        self.assertEqual(self.state.role, "user")
        self.assertIn('"/shop"', str(events[-1]))
        self.assertNotIn("call_script", str(events))

    async def test_logout_revokes_only_current_session_and_returns_home(self):
        self.state._auth_token = "private-session"
        with patch("bloomcart.backend.state.STORE.logout") as logout:
            events = await collect(self.state.logout())
        logout.assert_called_once_with("private-session")
        self.assertEqual(self.state._auth_token, "")
        self.assertIn('"/"', str(events[-1]))

    def test_no_public_google_admin_login_or_verification_routes(self):
        root = Path(__file__).resolve().parent.parent
        source = (root / "bloomcart/bloomcart.py").read_text()
        for route in ("/admin/login", "/account/setup", "/verify-email"):
            self.assertNotIn(route, source)
        for name in ("google_authenticated", "login_admin", "check_email_verification"):
            self.assertFalse(hasattr(AppState, name))
