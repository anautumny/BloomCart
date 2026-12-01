"""Empty/invalid submissions identify fields before any account or stock calls."""
import unittest
from unittest.mock import patch, AsyncMock

from bloomcart.backend.state import AppState
from bloomcart.backend.gift_state import GiftState
from bloomcart.domain.gifts import purchased_flower
from bloomcart.domain.inventory import COMPONENTS, validate_quantities
from bloomcart.domain.errors import ValidationError, Unauthorized


async def collect(operation):
    return [event async for event in operation]


class InlineValidationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.state = AppState(_reflex_internal_init=True)

    async def test_empty_login_reports_both_fields_and_makes_no_authentication_attempt(self):
        with patch("bloomcart.backend.state.STORE.login") as login:
            events = await collect(self.state.login({"email": "   ", "password": ""}))
        login.assert_not_called()
        self.assertEqual(set(self.state.login_errors), {"email", "password"})
        self.assertFalse(self.state.signing_in)
        self.assertIn("ref_login_email", str(events))

    async def test_bad_credentials_remain_a_generic_form_error(self):
        with patch("bloomcart.backend.state.STORE.login", side_effect=Unauthorized):
            await collect(self.state.login({"email": "customer", "password": "incorrect"}))
        self.assertEqual(self.state.login_errors, {})
        self.assertIn("Check your email", self.state.login_error)

    async def test_empty_signup_reports_every_required_field_without_creating_account(self):
        with patch("bloomcart.backend.state.STORE.register") as register:
            events = await collect(self.state.register({}))
        register.assert_not_called()
        self.assertEqual(set(self.state.signup_errors), {"name", "username", "email", "password", "password_confirmation"})
        self.assertIn("ref_signup_name", str(events))
        self.state.set_signup_name("Customer")
        self.assertNotIn("name", self.state.signup_errors)
        self.assertIn("email", self.state.signup_errors)

    async def test_product_reports_blank_fields_and_allows_zero_stock(self):
        self.state.new_product()
        with patch("bloomcart.backend.state.STORE.create_product") as create:
            await collect(self.state.save_product({"stock": "0"}))
        create.assert_not_called()
        self.assertEqual(set(self.state.field_errors), {"name", "category", "price"})
        self.state.set_edit_name("A flower")
        self.assertNotIn("name", self.state.field_errors)

    async def test_supply_errors_identify_each_bad_quantity_without_writes(self):
        keys = list(COMPONENTS)[:2]
        self.state.component_entries = {keys[0]: "", keys[1]: "-1"}
        self.state.component_dirty = True
        with patch("bloomcart.backend.state.STORE.set_component_stock") as save:
            events = await collect(self.state.save_component_stock({}))
        save.assert_not_called()
        self.assertEqual(set(self.state.component_errors), set(keys))
        self.assertIn("ref_component_" + keys[0], str(events))
        self.state.set_component_quantity(keys[0], "1")
        self.assertNotIn(keys[0], self.state.component_errors)

    async def test_letter_reports_all_blank_fields_and_never_loads_account_or_saves(self):
        state = GiftState(_reflex_internal_init=True)
        state.editor_ready = True
        state.items = [purchased_flower(0, "Roses", "rose", "bouquet", "rose", "silk_bow", "blue")]
        with patch.object(GiftState, "get_state", new=AsyncMock()) as get_account, \
                patch("bloomcart.backend.gift_state.app_state.STORE.save_gift") as save:
            events = await collect(state.save_letter({"sender": "", "recipient": "", "title": "", "message": ""}))
        save.assert_not_called(); get_account.assert_not_called()
        self.assertEqual(set(state.field_errors), {"sender", "recipient", "title", "message"})
        self.assertIn("ref_letter_recipient", str(events))
        state.set_recipient("Sam")
        self.assertNotIn("recipient", state.field_errors)

    def test_quantity_validator_retains_valid_zero_and_names_all_invalid_fields(self):
        first, second = list(COMPONENTS)[:2]
        self.assertEqual(validate_quantities({first: "0"}), {first: 0})
        with self.assertRaises(ValidationError) as raised:
            validate_quantities({first: "1.5", second: "100001"})
        self.assertEqual(set(raised.exception.errors), {first, second})
