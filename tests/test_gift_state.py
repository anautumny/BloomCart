from types import SimpleNamespace
import unittest
from unittest.mock import patch, AsyncMock
from bloomcart.backend.gift_state import GiftState
from bloomcart.domain.gifts import EMPTY_GIFT, purchased_flower
from bloomcart.domain.errors import Unauthorized, StorageUnavailable
from reflex.istate.data import RouterData


class GiftPresentationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.state = GiftState(_reflex_internal_init=True)
        self.state.items = [purchased_flower(0, "Rose bouquet", "rose", "bouquet", "rose", "silk_bow", "blue")]
        self.state.editor_ready, self.state.dirty = True, True
        self.state._order_id, self.state._version = 42, 3
        self.account = SimpleNamespace(_auth_token="private-auth-token", user_name="Mia")

    async def test_sharing_progress_stops_on_failure_and_preserves_letter_and_link(self):
        self.state.saved_active = True
        self.state.share_url = "https://flowers.example/g/" + "A" * 32
        self.state.message = "Keep this draft"
        operation = self.state.disable_link()
        await anext(operation)
        self.assertTrue(self.state.saving)
        self.assertTrue(self.state.disabling)
        with patch.object(GiftState, "get_state", new=AsyncMock(return_value=self.account)), \
                patch("bloomcart.backend.gift_state.app_state.STORE.disable_gift", side_effect=StorageUnavailable):
            _ = [event async for event in operation]
        self.assertFalse(self.state.saving)
        self.assertFalse(self.state.disabling)
        self.assertTrue(self.state.saved_active)
        self.assertTrue(self.state.share_url)
        self.assertEqual(self.state.message, "Keep this draft")
        self.assertTrue(self.state.error)

    async def test_gift_save_uses_final_form_text_and_keeps_auth_token_private(self):
        self.state.message = "Older draft"
        saved = {**EMPTY_GIFT, "id": "A"*32, "sender": "Mia", "recipient": "Sam",
                 "title": "A bloom", "message": "Final typed message", "flower_name": "Rose bouquet"}
        with patch.object(GiftState, "get_state", new=AsyncMock(return_value=self.account)), \
                patch("bloomcart.backend.gift_state.app_state.STORE.save_gift", return_value={"gift": saved, "version": 4}) as save, \
                patch("bloomcart.backend.gift_state.settings.PUBLIC_APP_URL", "https://flowers.example"):
            _ = [event async for event in self.state.save_letter({"sender": "Mia", "recipient": "Sam", "title": "A bloom", "message": "Final typed message"})]
        self.assertEqual(save.call_args.args[0:2], ("private-auth-token", 42))
        self.assertEqual(save.call_args.args[2]["message"], "Final typed message")
        for fixed in ("petal", "wrap", "ribbon"):
            self.assertNotIn(fixed, save.call_args.args[2])
        self.assertEqual(save.call_args.args[3], 3)
        self.assertEqual(self.state.share_url, "https://flowers.example/g/"+"A"*32)
        self.assertFalse(self.state.dirty)
        self.assertFalse(self.state.saving)
        self.assertNotIn("private-auth-token", str(self.state.dict()))

    async def test_letter_preview_uses_the_selected_purchases_finishes(self):
        self.state.items.append(purchased_flower(1, "Sunflowers", "sunflower", "bouquet", "butter", "twine_cord", "blush"))
        self.state.message, self.state.theme = "My note", "ivory"
        self.state.set_selected_key("1")
        draft = self.state.draft
        self.assertEqual((draft["petal"], draft["wrap"], draft["ribbon"]), ("butter", "twine_cord", "blush"))
        self.assertEqual((draft["message"], draft["theme"]), ("My note", "ivory"))
        self.assertEqual(self.state.purchased_finishes["wrap"], "Rustic Twine")

    async def test_loading_an_older_restyled_letter_uses_order_finishes_and_requests_a_resave(self):
        self.state.router = RouterData.from_router_data({"asPath": "/make-gift/42"})
        self.account._check_tab_session = lambda: None
        old = {**EMPTY_GIFT, "id": "A" * 32, "sender": "Mia", "recipient": "Sam", "message": "Keep my note",
               "petal": "butter", "wrap": "parchment", "ribbon": "sage"}
        result = {"items": list(self.state.items), "selected_key": "0", "version": 3, "gift": old, "active": True}
        with patch.object(GiftState, "get_state", new=AsyncMock(return_value=self.account)), \
                patch("bloomcart.backend.gift_state.app_state.STORE.gift_editor", return_value=result), \
                patch("bloomcart.backend.gift_state.settings.PUBLIC_APP_URL", "https://flowers.example"):
            _ = [event async for event in self.state.load_editor()]
        self.assertEqual((self.state.draft["petal"], self.state.draft["wrap"], self.state.draft["ribbon"]), ("rose", "silk_bow", "blue"))
        self.assertEqual(self.state.message, "Keep my note")
        self.assertTrue(self.state.purchase_notice)
        self.assertTrue(self.state.dirty)
        self.assertEqual(self.state.share_url, "https://flowers.example/g/" + "A" * 32)

    async def test_expired_owner_session_clears_editor_before_redirect(self):
        self.state.share_url = "https://flowers.example/g/"+"A"*32
        with patch.object(GiftState, "get_state", new=AsyncMock(return_value=self.account)), \
                patch("bloomcart.backend.gift_state.app_state.STORE.save_gift", side_effect=Unauthorized):
            events = [event async for event in self.state.save_letter({"sender": "Mia", "recipient": "Sam", "title": "A bloom", "message": "Hello"})]
        self.assertEqual(self.state.items, [])
        self.assertEqual(self.state.share_url, "")
        self.assertFalse(self.state.editor_ready)
        self.assertFalse(self.state.saving)
        paths = [str(value) for event in events if event is not None for key, value in event.args if str(key) == "path"]
        self.assertIn('"/"', paths)
