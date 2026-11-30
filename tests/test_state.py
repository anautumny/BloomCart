"""Focused presentation-state tests; persistence and permissions use Store tests."""
import unittest
import json
import re
import asyncio
from threading import Event
from reflex.istate.data import RouterData
from unittest.mock import patch, Mock
from bloomcart.state import AppState, EMPTY_ORDER
from bloomcart.store import Identity, Unauthorized, StorageUnavailable, ValidationError, EmailVerificationRequired, LoginLimited, Conflict

async def collect(generator):
    return [event async for event in generator]

class StateTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.state=AppState(_reflex_internal_init=True)
        self.state._auth_token="server-only-session-value"
        self.state._view="user"

    def cart_fixture(self, line_id=1, product_id=1, quantity=1, cents=54900):
        return {"line_id": line_id, "product_id": product_id, "quantity": quantity,
            "name": "Test flower", "unit_price_cents": cents, "archived": False, "stock": 8,
            "flower_design": "rose", "category": "Bouquets", "arrangement_kind": "bouquet",
            "petal_color": "rose", "wrap_style": "silk_bow", "ribbon_color": "blue"}

    async def test_cart_selection_updates_total_without_store_reads_or_writes(self):
        self.state.cart = [self.cart_fixture(quantity=2), self.cart_fixture(2, 2, cents=18900)]
        self.state.cart_count = 3
        with patch("bloomcart.state.STORE") as store:
            self.state._sync_cart_selection()
            self.assertEqual((self.state.selected_cart_total, self.state.selected_cart_count), ("\u20b10.00", 0))
            self.assertFalse(self.state.selected_checkout_allowed)
            self.state.set_cart_selected(1, True)
            self.assertEqual((self.state.selected_cart_total, self.state.selected_cart_count), ("\u20b11,098.00", 2))
            self.state._checkout_key = "old-request"
            self.state.set_all_cart_selected(True)
            self.assertEqual((self.state.selected_cart_total, self.state.selected_cart_count), ("\u20b11,287.00", 3))
            self.assertTrue(self.state.all_cart_selected)
            self.assertEqual(self.state._checkout_key, "")
            self.state.set_cart_selected(1, False)
            self.assertEqual((self.state.selected_cart_total, self.state.selected_cart_count), ("\u20b1189.00", 1))
            self.assertFalse(self.state.all_cart_selected)
            self.state.set_all_cart_selected(False)
            self.assertFalse(self.state.selected_checkout_allowed)
            store.assert_not_called()
            self.assertEqual(store.mock_calls, [])

    async def test_cart_refresh_keeps_selection_and_updates_quantities_and_removed_lines(self):
        self.state.cart = [self.cart_fixture(), self.cart_fixture(2, 2)]
        self.state.set_cart_selected(1, True)
        self.state.cart = [self.cart_fixture(quantity=3), self.cart_fixture(2, 2)]
        self.state._sync_cart_selection()
        self.assertEqual((self.state.selected_cart_ids, self.state.selected_cart_count), ([1], 3))
        self.assertEqual(self.state.selected_cart_total, "\u20b11,647.00")
        self.state.cart = [self.cart_fixture(2, 2)]
        self.state._sync_cart_selection()
        self.assertEqual(self.state.selected_cart_ids, [])
        self.assertEqual(self.state.selected_cart_total, "\u20b10.00")

    async def test_cart_selection_cannot_change_during_payment_and_empty_selection_cannot_checkout(self):
        self.state.cart = [self.cart_fixture()]
        self.state.payment_method = "gcash"
        with patch("bloomcart.state.STORE.checkout") as checkout:
            await collect(self.state.checkout())
        checkout.assert_not_called()
        self.assertIn("Select", self.state.payment_error)
        self.state.set_cart_selected(1, True)
        self.state.checking_out = True
        self.state.set_cart_selected(1, False)
        self.state.set_all_cart_selected(False)
        self.assertEqual(self.state.selected_cart_ids, [1])

    async def test_selected_checkout_preserves_unselected_items_when_refresh_fails(self):
        self.state.cart = [self.cart_fixture(), self.cart_fixture(2, 2, cents=18900)]
        self.state.cart_count = 2
        self.state.payment_method = "maya"
        self.state.set_cart_selected(1, True)
        with patch("bloomcart.state.STORE.checkout", return_value={**EMPTY_ORDER, "id": 42}) as checkout, \
                patch.object(AppState, "_refresh", side_effect=StorageUnavailable):
            await collect(self.state.checkout())
        self.assertEqual(checkout.call_args.kwargs, {"cart_line_ids": [1]})
        self.assertEqual([line["line_id"] for line in self.state.cart], [2])
        self.assertEqual((self.state.cart_count, self.state.cart_total), (1, "\u20b1189.00"))
        self.assertEqual(self.state.selected_cart_ids, [])
        self.assertEqual(self.state.selected_cart_total, "\u20b10.00")
        self.assertTrue(self.state.receipt_open)
        self.assertIn("saved", self.state.sync_error)

    async def test_search_restores_catalog_view_from_route_and_keeps_filters(self):
        self.state._view = ""
        self.state.page = 4
        self.state.category_filter, self.state.sort_order = "Bouquets", "price_low"
        self.state.router = RouterData.from_router_data({"asPath": "/shop"})
        with patch("bloomcart.state.STORE.snapshot", return_value={"query": "Rose"}) as snapshot, \
                patch.object(AppState, "_apply"):
            await collect(self.state.search_catalog("Rose"))
        self.assertEqual(snapshot.call_args.args[1:4], ("user", 1, "Rose"))
        self.assertEqual(snapshot.call_args.args[-2:], ("Bouquets", "price_low"))
        self.assertEqual(self.state.search, "Rose")

    async def test_latest_search_runs_after_a_slow_request_and_old_results_are_not_applied(self):
        started, release = Event(), Event()
        self.state.ready = True
        def snapshot(*args):
            if args[3] == "Daisy":
                started.set()
                if not release.wait(3):
                    raise RuntimeError("Search test did not release the request.")
            return {"query": args[3]}
        with patch("bloomcart.state.STORE.snapshot", side_effect=snapshot) as reads, \
                patch.object(AppState, "_apply") as apply:
            first = asyncio.create_task(collect(self.state.search_catalog("Daisy")))
            try:
                self.assertTrue(await asyncio.to_thread(started.wait, 2))
                await collect(self.state.search_catalog("Rose"))
            finally:
                release.set()
            await first
            self.assertEqual(reads.call_count, 2)
            apply.assert_called_once_with({"query": "Rose"})
            await collect(self.state.search_catalog("Rose"))
            self.assertEqual(reads.call_count, 2, "An already displayed query should not read again.")
        self.assertEqual(self.state.search, "Rose")
        self.assertFalse(self.state.loading)

    async def test_search_ignores_debounced_text_from_before_a_clear_or_page_change(self):
        self.state.search_reset_epoch = 2
        with patch("bloomcart.state.STORE.snapshot") as snapshot:
            await collect(self.state.search_catalog("Old text", 1))
        snapshot.assert_not_called()
        self.assertEqual(self.state.search, "")

    async def test_product_close_prompts_only_for_changed_fields_and_cancel_preserves_them(self):
        self.state.new_product()
        self.assertFalse(self.state.product_dirty)
        self.state.set_form_open(False)
        self.assertFalse(self.state.form_open)
        self.assertFalse(self.state.discard_product_open)
        self.state.new_product()
        self.state.set_edit_name("New bloom")
        self.assertTrue(self.state.product_dirty)
        self.state.set_form_open(False)
        self.assertTrue(self.state.form_open)
        self.assertTrue(self.state.discard_product_open)
        self.state.set_discard_product_open(False)
        self.assertTrue(self.state.form_open)
        self.assertEqual(self.state.edit_name, "New bloom")
        self.state.set_form_open(False)
        self.state.discard_product_edits()
        self.assertFalse(self.state.form_open)
        self.assertFalse(self.state.discard_product_open)

    async def test_reverting_product_edits_removes_prompt_and_saving_cannot_be_discarded(self):
        self.state.new_product()
        self.state.set_edit_stock("4")
        self.assertTrue(self.state.product_dirty)
        self.state.set_edit_stock("0")
        self.assertFalse(self.state.product_dirty)
        self.state.set_edit_art("tulip")
        self.state.form_saving = True
        self.state.set_form_open(False)
        self.state.discard_product_edits()
        self.assertTrue(self.state.form_open)
        self.assertTrue(self.state.product_dirty)

    async def test_logout_clears_its_original_cookie_if_revocation_wakes_a_watcher(self):
        from bloomcart.browser_session import HANDOFFS
        def revoked(token):
            self.state._auth_token = ""
        with patch("bloomcart.state.STORE.logout", side_effect=revoked):
            events = await collect(self.state.logout())
        code = next(value for key, value in events[-1].args if str(key) == "javascript_code")
        script = json.loads(str(code))
        nonce = re.search(r'handoff: "([A-Za-z0-9_-]{43})"', script)[1]
        self.assertEqual(HANDOFFS.consume(nonce, "clear"), "server-only-session-value")
        self.assertNotIn("server-only-session-value", script)
        self.assertFalse(self.state.signing_out)

    async def test_demo_checkout_requires_payment_selection_without_creating_an_order(self):
        with patch("bloomcart.state.STORE.checkout") as checkout:
            await collect(self.state.checkout())
        checkout.assert_not_called()
        self.assertTrue(self.state.payment_error)
        self.assertFalse(self.state.checking_out)
        self.assertEqual(self.state._checkout_key, "")

    async def test_buy_now_prepares_one_selection_without_writing_to_cart(self):
        self.state.customizer_open, self.state._selected_product_id = True, 1
        self.state.petal_color, self.state.wrap_style, self.state.ribbon_color = "sky", "parchment", "sage"
        preview = {"items": [], "total": "₱549.00", "quote": "private-direct-quote", "available": True}
        with patch("bloomcart.state.STORE.direct_preview", return_value=preview) as prepare, \
                patch("bloomcart.state.STORE.change_cart") as change:
            await collect(self.state.prepare_buy_now())
        self.assertEqual(prepare.call_args.args[1], {"product_id": 1, "petal_color": "sky", "wrap_style": "parchment", "ribbon_color": "sage"})
        change.assert_not_called()
        self.assertTrue(self.state.buy_now_open)
        self.assertTrue(self.state.customizer_open)
        self.assertFalse(self.state.buying_now)
        self.assertEqual(self.state.direct_total, "₱549.00")
        self.assertNotIn("private-direct-quote", str(self.state.dict()))
        self.state.set_buy_now_open(False)
        self.assertFalse(self.state.buy_now_open)
        self.assertEqual(self.state.cart, [])

    async def test_buy_now_uses_the_displayed_product_when_the_cart_and_private_selection_are_empty(self):
        self.state.customizer_open, self.state._selected_product_id = True, 0
        self.state.selected_product = {**self.state.selected_product, "id": 3, "stock": 24}
        self.state.petal_color, self.state.wrap_style, self.state.ribbon_color = "ivory", "twine_cord", "blush"
        preview = {"items": [], "total": "₱429.00", "quote": "direct-quote", "available": True}
        with patch("bloomcart.state.STORE.direct_preview", return_value=preview) as prepare, \
                patch("bloomcart.state.STORE.change_cart") as change:
            await collect(self.state.prepare_buy_now())
        self.assertEqual(prepare.call_args.args[1], {"product_id": 3, "petal_color": "ivory", "wrap_style": "twine_cord", "ribbon_color": "blush"})
        change.assert_not_called()
        self.assertTrue(self.state.buy_now_open)
        self.assertTrue(self.state.direct_available)
        self.assertEqual(self.state.cart, [])

    async def test_buy_now_shows_review_before_fetch_and_keeps_errors_in_that_step(self):
        self.state.customizer_open = True
        self.state.selected_product = {**self.state.selected_product, "id": 3, "stock": 24}
        self.state.petal_color, self.state.wrap_style, self.state.ribbon_color = "ivory", "twine_cord", "blush"
        operation = self.state.prepare_buy_now()
        await anext(operation)
        self.assertTrue(self.state.buy_now_open)
        self.assertTrue(self.state.buying_now)
        self.assertTrue(self.state.customizer_open)
        with patch("bloomcart.state.STORE.direct_preview", side_effect=StorageUnavailable):
            await collect(operation)
        self.assertTrue(self.state.buy_now_open)
        self.assertFalse(self.state.buying_now)
        self.assertTrue(self.state.buy_now_error)
        self.state.back_to_customization()
        self.assertTrue(self.state.customizer_open)
        self.assertFalse(self.state.buy_now_open)
        self.assertEqual((self.state.petal_color,self.state.wrap_style,self.state.ribbon_color), ("ivory","twine_cord","blush"))

    async def test_close_cancels_pending_review_and_ignores_its_late_result(self):
        self.state.customizer_open = True
        self.state.selected_product = {**self.state.selected_product, "id": 3, "stock": 24}
        operation = self.state.prepare_buy_now()
        await anext(operation)
        epoch = self.state.purchase_epoch
        self.state.close_purchase(epoch)
        self.assertFalse(self.state.customizer_open)
        self.assertFalse(self.state.buy_now_open)
        self.assertFalse(self.state.buying_now)
        with patch("bloomcart.state.STORE.direct_preview", return_value={"items": [], "total": "₱429.00", "quote": "old", "available": True}):
            await collect(operation)
        self.assertFalse(self.state.customizer_open)
        self.assertFalse(self.state.direct_available)
        self.assertEqual(self.state.direct_items, [])

    async def test_close_from_an_old_window_cannot_close_the_new_purchase(self):
        self.state.customizer_open = True
        self.state.purchase_epoch = 4
        self.state.close_purchase(3)
        self.assertTrue(self.state.customizer_open)
        self.state.close_purchase(4)
        self.assertFalse(self.state.customizer_open)

    async def test_closing_during_confirmed_payment_does_not_reopen_the_receipt(self):
        self.state.customizer_open = self.state.buy_now_open = self.state.direct_available = True
        self.state._direct_selection = {"product_id": 3, "petal_color": "ivory", "wrap_style": "silk_bow", "ribbon_color": "blue"}
        self.state.direct_payment_method, self.state._direct_quote = "maya", "quote"
        operation = self.state.confirm_buy_now()
        await anext(operation)
        self.assertTrue(self.state.checking_out)
        self.state.close_purchase(self.state.purchase_epoch)
        with patch("bloomcart.state.STORE.checkout", return_value={**EMPTY_ORDER, "id": 42}) as checkout:
            await collect(operation)
        checkout.assert_called_once()
        self.assertFalse(self.state.customizer_open)
        self.assertFalse(self.state.receipt_open)
        self.assertFalse(self.state.checking_out)

    async def test_purchase_flow_done_closes_the_inline_payment_receipt(self):
        self.state.receipt_open = self.state.payment_success = True
        self.state.set_purchase_flow_open(False)
        self.assertFalse(self.state.receipt_open)
        self.assertFalse(self.state.customizer_open)
        self.assertFalse(self.state.buy_now_open)

    async def test_buy_now_requires_payment_and_reuses_the_request_key_after_network_failure(self):
        self.state.buy_now_open = self.state.direct_available = True
        self.state._direct_selection = {"product_id": 1, "petal_color": "rose", "wrap_style": "silk_bow", "ribbon_color": "blue"}
        self.state._direct_quote = "quote"
        with patch("bloomcart.state.STORE.checkout", side_effect=StorageUnavailable) as checkout:
            await collect(self.state.confirm_buy_now())
            checkout.assert_not_called()
            self.assertTrue(self.state.buy_now_error)
            self.state.set_direct_payment_method("gcash")
            await collect(self.state.confirm_buy_now())
            request_key = self.state._direct_request_key
            await collect(self.state.confirm_buy_now())
        self.assertEqual(checkout.call_count, 2)
        self.assertEqual(checkout.call_args_list[0].args[1], request_key)
        self.assertEqual(checkout.call_args_list[1].args[1], request_key)
        self.assertFalse(self.state.checking_out)
        self.assertTrue(self.state.buy_now_open)
        self.assertEqual(self.state.cart, [])

    async def test_buy_now_counts_available_stock_without_reserving_saved_cart_items(self):
        self.state.selected_product = {**self.state.selected_product, "id": 1, "stock": 1}
        self.state.cart = [{"product_id": 1, "quantity": 1}]
        self.assertEqual(self.state.selected_remaining, 0)
        self.assertEqual(self.state.direct_remaining, 1)

    async def test_availability_explains_real_shortages_and_ignores_disabled_supply_tracking(self):
        self.state.selected_product = {**self.state.selected_product, "id": 1, "stock": 8}
        self.assertEqual(self.state.selection_availability, "8 available")
        self.state.component_tracking = True
        self.state.component_quantities = {"flower__rose__rose": 5, "wrap__silk_bow": 1, "ribbon__blue": 1}
        self.assertIn("Dusty rose: 5 of 7 stems", self.state.selection_availability)
        self.state.component_quantities["flower__rose__rose"] = 7
        self.state.component_quantities["wrap__silk_bow"] = 0
        self.assertIn("Silk Bow is out of stock", self.state.selection_availability)
        self.state.component_quantities["wrap__silk_bow"] = 1
        self.state.component_quantities["ribbon__blue"] = 0
        self.assertIn("Dusty blue ribbon is out of stock", self.state.selection_availability)
        self.state.component_quantities["ribbon__blue"] = 1
        self.assertEqual(self.state.selection_availability, "1 available")
        self.state.selected_product["stock"] = 0
        self.assertIn("Sold out", self.state.selection_availability)

    async def test_direct_availability_reads_selected_inventory(self):
        self.state.customizer_open = True
        self.state.selected_product = {**self.state.selected_product, "id": 3, "art": "tulip", "stock": 24, "category": "Bouquets"}
        self.state.set_petal_color("ivory")
        self.state.set_wrap_style("twine_cord")
        self.state.set_ribbon_color("blush")
        self.assertEqual(self.state.direct_remaining, 24)
        self.state.component_tracking = True
        self.state.component_quantities = {"flower__tulip__ivory": 7, "wrap__twine_cord": 1, "ribbon__blush": 1}
        self.assertEqual(self.state.direct_remaining, 1)
        self.state.component_quantities["flower__tulip__ivory"] = 6
        self.assertEqual(self.state.direct_remaining, 0)
        self.state.component_quantities["flower__tulip__ivory"] = 7
        self.assertEqual(self.state.direct_remaining, 1)
        self.state.selected_product["stock"] = 0
        self.assertEqual(self.state.direct_remaining, 0)

    async def test_component_form_uses_final_submitted_value_and_preserves_conflicting_drafts(self):
        key = "wrap__silk_bow"
        self.state.component_quantities = {key: 10}
        self.state.component_versions = {key: 3}
        self.state.component_entries = {key: "10"}
        self.state.component_config_version = 1
        self.state.component_tracking_edit = True
        with patch("bloomcart.state.STORE.set_component_stock", side_effect=Conflict("Reload quantities")) as save:
            await collect(self.state.save_component_stock({key: "12"}))
        save.assert_called_once_with("server-only-session-value", {key: "12"}, {key: 3}, True, 1)
        self.assertTrue(self.state.component_dirty)
        self.assertFalse(self.state.component_saving)
        self.assertEqual(self.state.component_entries[key], "12")
        self.assertEqual(self.state.component_error, "Reload quantities")

    async def test_order_history_refresh_keeps_customer_data_and_cart_badge(self):
        self.state._view = "orders"
        receipt = {"id": 42, "reference": "BC-00042", "customer": "Mia", "total": "100.00", "summary": "1 x Rose", "placed": "30 Nov 2026"}
        result = {"identity": Identity("uid", "Mia", "mia@example.com", "user"), "orders": [receipt],
                  "page": 2, "pages": 3, "total": 30, "cart_count": 4}
        with patch("bloomcart.state.STORE.order_history", return_value=result), patch("bloomcart.state.STORE.snapshot") as shop:
            await self.state._refresh()
        shop.assert_not_called()
        self.assertTrue(self.state.ready)
        self.assertEqual(self.state.my_orders, [receipt])
        self.assertEqual((self.state.page, self.state.pages, self.state.history_total, self.state.cart_count), (2, 3, 30, 4))
        self.state._signed_out()
        self.assertEqual(self.state.my_orders, [])
        self.assertEqual(self.state.history_total, 0)

    async def test_history_receipt_opening_uses_server_ownership_check_and_clears_pending(self):
        with patch("bloomcart.state.STORE.receipt", side_effect=StorageUnavailable) as receipt:
            await collect(self.state.open_order_receipt(42))
        receipt.assert_called_once_with("server-only-session-value", 42)
        self.assertFalse(self.state.receipt_open)
        self.assertEqual(self.state.opening_order_id, 0)
        self.assertTrue(self.state.error)

    async def test_failed_login_clears_pending_and_keeps_email_without_password_state(self):
        with patch("bloomcart.state.STORE.login",side_effect=Unauthorized):
            await collect(self.state.login({"email":"person@example.com","password":"transient-secret"}))
        self.assertFalse(self.state.signing_in)
        self.assertEqual(self.state.login_email,"person@example.com")
        self.assertTrue(self.state.login_error)
        serialized=str(self.state.dict())
        self.assertNotIn("transient-secret",serialized)
        self.assertNotIn("server-only-session-value",serialized)

    async def test_password_form_selects_workspace_despite_stale_page_state(self):
        for expected, stale in (("admin", "user"), ("user", "admin")):
            with self.subTest(workspace=expected):
                self.state.login_role = stale
                identity = Identity("uid", "Mia", "mia@example.com", expected)
                handler = self.state.login_admin if expected == "admin" else self.state.login
                with patch("bloomcart.state.STORE.login", return_value=("private-session", identity)) as login:
                    events = await collect(handler({"email": "mia_bloom", "password": "PrivatePassword12"}))
                login.assert_called_once_with("mia_bloom", "PrivatePassword12", expected)
                self.assertEqual(self.state.role, expected)
                self.assertNotIn("private-session", str(events[-1]))
                redirect = self.state.session_persisted(True)
                redirect_path = next(value for key, value in redirect.args if str(key) == "path")
                self.assertEqual(str(redirect_path), '"/admin"' if expected == "admin" else '"/shop"')
                self.assertFalse(self.state.signing_in)
                self.assertNotIn("PrivatePassword12", str(self.state.dict()))

    async def test_email_signup_opens_verification_without_issuing_an_app_session(self):
        pending = EmailVerificationRequired("private-verification-token", "mia@example.com", "user", True)
        with patch("bloomcart.state.STORE.register", side_effect=pending):
            events = await collect(self.state.register({"name": "Mia", "email": "mia@example.com", "username": "mia_bloom",
                "password": "PrivatePassword12", "password_confirmation": "PrivatePassword12"}))
        self.assertTrue(events)
        self.assertEqual(self.state._auth_token, "")
        self.assertEqual(self.state.verification_email, "mia@example.com")
        self.assertTrue(self.state.verification_sent)
        self.assertNotIn("private-verification-token", str(self.state.dict()))
        self.assertNotIn("PrivatePassword12", str(self.state.dict()))

    async def test_unverified_login_opens_verification_and_confirmation_checks_server(self):
        pending = EmailVerificationRequired("private-verification-token", "mia@example.com", "user")
        with patch("bloomcart.state.STORE.login", side_effect=pending):
            await collect(self.state.login({"email": "mia_bloom", "password": "PrivatePassword12"}))
        store = Mock()
        store.finish_email_verification.side_effect = pending
        with patch("bloomcart.state.BACKEND", "firebase"), patch("bloomcart.state.STORE", store):
            await collect(self.state.check_email_verification())
        self.assertEqual(self.state._auth_token, "")
        self.assertIn("isn't confirmed", self.state.verification_error)
        self.assertFalse(self.state.checking_verification)
        store.finish_email_verification.side_effect = None
        store.finish_email_verification.return_value = ("verified-session", Identity("uid", "Mia", "mia@example.com", "user"))
        with patch("bloomcart.state.BACKEND", "firebase"), patch("bloomcart.state.STORE", store):
            await collect(self.state.check_email_verification())
        self.assertEqual(self.state._auth_token, "verified-session")
        self.assertEqual(self.state._verification_id_token, "")

    async def test_verification_resend_cooldown_failure_and_cancel_preserve_no_session(self):
        self.state._begin_email_verification(EmailVerificationRequired("private-token", "mia@example.com", "user"))
        store = Mock()
        store.request_email_verification.side_effect = LoginLimited
        with patch("bloomcart.state.BACKEND", "firebase"), patch("bloomcart.state.STORE", store):
            await collect(self.state.resend_verification_email())
        self.assertIn("one minute", self.state.verification_error)
        self.assertFalse(self.state.resending_verification)
        self.assertFalse(self.state.verification_sent)
        store.request_email_verification.side_effect = None
        store.request_email_verification.return_value = True
        with patch("bloomcart.state.BACKEND", "firebase"), patch("bloomcart.state.STORE", store):
            await collect(self.state.resend_verification_email())
        self.assertTrue(self.state.verification_sent)
        self.state.cancel_email_verification()
        self.assertEqual(self.state._verification_id_token, "")
        self.assertEqual(self.state._auth_token, "")

    async def test_new_google_account_gets_setup_without_a_shop_session(self):
        store = Mock()
        store.google_login.return_value = ("", Identity("google-uid", "Mia", "mia@example.com", "user"), True, True)
        with patch("bloomcart.state.BACKEND", "firebase"), patch("bloomcart.state.STORE", store):
            events = await collect(self.state.google_authenticated({"id_token": "private-google-id-token"}))
        self.assertTrue(events)
        self.assertEqual(self.state._auth_token, "")
        self.assertEqual(self.state._google_id_token, "private-google-id-token")
        self.assertEqual(self.state.google_setup_email, "mia@example.com")
        self.assertTrue(self.state.google_password_required)
        self.assertNotIn("private-google-id-token", str(self.state.dict()))

    async def test_google_setup_validation_keeps_username_and_hides_password(self):
        store = Mock()
        store.complete_google_signup.side_effect = ValidationError({"username": "Taken"})
        self.state._google_id_token = "private-google-id-token"
        with patch("bloomcart.state.BACKEND", "firebase"), patch("bloomcart.state.STORE", store):
            await collect(self.state.complete_google_setup({"username": "mia_bloom", "password": "PrivatePassword12",
                "password_confirmation": "PrivatePassword12"}))
        self.assertFalse(self.state.completing_google)
        self.assertEqual(self.state.google_setup_username, "mia_bloom")
        self.assertIn("username", self.state.google_setup_errors)
        self.assertNotIn("PrivatePassword12", str(self.state.dict()))

    async def test_google_setup_success_clears_pending_token_and_opens_session(self):
        store = Mock()
        store.complete_google_signup.return_value = ("new-session", Identity("google-uid", "Mia", "mia@example.com", "user", "mia_bloom"))
        self.state._google_id_token = "private-google-id-token"
        with patch("bloomcart.state.BACKEND", "firebase"), patch("bloomcart.state.STORE", store):
            events = await collect(self.state.complete_google_setup({"username": "mia_bloom", "password": "PrivatePassword12",
                "password_confirmation": "PrivatePassword12"}))
        self.assertTrue(events)
        self.assertEqual(self.state._google_id_token, "")
        self.assertEqual(self.state._auth_token, "new-session")
        self.assertEqual(self.state.role, "user")
        self.state._google_id_token = "another-pending-token"
        self.state.cancel_google_setup()
        self.assertEqual(self.state._google_id_token, "")

    async def test_checkout_failure_keeps_cart_and_request_key_for_safe_retry(self):
        self.state.payment_method="gcash"
        self.state.cart = [self.cart_fixture(quantity=2)]
        self.state.set_cart_selected(1, True)
        self.state.cart_count=2
        self.state.cart_total="10.00"
        self.state._cart_quote="server-quote"
        with patch("bloomcart.state.STORE.checkout",side_effect=StorageUnavailable):
            events=await collect(self.state.checkout())
        first_key=self.state._checkout_key
        self.assertEqual(len(first_key),32)
        self.assertEqual(self.state.cart_count,2)
        self.assertFalse(self.state.checking_out)
        self.assertFalse(self.state.receipt_open)
        self.assertIn("retry",self.state.error)
        self.assertFalse(any(event is not None for event in events))
        with patch("bloomcart.state.STORE.checkout",side_effect=StorageUnavailable) as checkout:
            await collect(self.state.checkout())
        self.assertEqual(checkout.call_args.args[1],first_key)

    async def test_invalid_product_preserves_controlled_fields_and_shows_validation(self):
        self.state.new_product()
        self.state.set_edit_name("A new bouquet")
        self.state.set_edit_price("1.234")
        with patch("bloomcart.state.STORE.create_product",side_effect=ValidationError({"price":"Use two decimal places."})):
            await collect(self.state.save_product({"name":self.state.edit_name,"price":self.state.edit_price}))
        self.assertTrue(self.state.form_open)
        self.assertFalse(self.state.form_saving)
        self.assertEqual(self.state.edit_name,"A new bouquet")
        self.assertEqual(self.state.edit_price,"1.234")
        self.assertIn("price",self.state.field_errors)

    async def test_duplicate_save_while_pending_or_after_closed_form_is_ignored(self):
        with patch("bloomcart.state.STORE.create_product") as create:
            await collect(self.state.save_product({}))
            self.state.form_open=self.state.form_saving=True
            await collect(self.state.save_product({}))
            create.assert_not_called()

    async def test_expired_session_clears_all_private_and_visible_account_data(self):
        self.state.role="admin"
        self.state.user_name="Admin"
        self.state.cart_count=3
        self.state.form_open=self.state.receipt_open=True
        self.state.edit_name="Unsaved draft"
        with patch("bloomcart.state.STORE.snapshot",side_effect=Unauthorized):
            await collect(self.state.retry())
        self.assertEqual(self.state._auth_token,"")
        self.assertEqual(self.state.role,"")
        self.assertEqual(self.state.user_name,"")
        self.assertEqual(self.state.cart_count,0)
        self.assertFalse(self.state.form_open)
        self.assertFalse(self.state.receipt_open)
        self.assertEqual(self.state.edit_name,"")
        self.assertFalse(self.state.loading)

    async def test_login_page_recognizes_existing_server_session(self):
        with patch("bloomcart.state.STORE.whoami",return_value=Identity(2,"Ava","user@bloomcart.local","user")):
            events=await collect(self.state.load_login())
        self.assertEqual(self.state._auth_token,"server-only-session-value")
        self.assertTrue(events)

    async def test_public_home_does_not_redirect_guests_or_signed_in_users(self):
        self.state._auth_token = ""
        self.assertEqual(await collect(self.state.load_home()), [])
        self.assertEqual(self.state.role, "")
        self.state._auth_token = "server-only-session-value"
        with patch("bloomcart.state.STORE.whoami", return_value=Identity(2, "Ava", "user@bloomcart.local", "user")):
            events = await collect(self.state.load_home())
        self.assertFalse(any(event is not None for event in events))
        self.assertEqual(self.state.role, "user")
        self.assertFalse(self.state.checking_home)

    async def test_public_home_recovers_from_session_check_failure(self):
        with patch("bloomcart.state.STORE.whoami", side_effect=StorageUnavailable):
            await collect(self.state.load_home())
        self.assertTrue(self.state.home_error)
        self.assertFalse(self.state.checking_home)
        self.assertEqual(self.state._auth_token, "server-only-session-value")

    async def test_customer_and_admin_login_entries_set_their_own_workspace(self):
        self.state._auth_token = ""
        await collect(self.state.load_admin_login())
        self.assertEqual(self.state.login_role, "admin")
        await collect(self.state.load_login())
        self.assertEqual(self.state.login_role, "user")

    async def test_signup_validation_keeps_name_email_and_never_serializes_passwords(self):
        with patch("bloomcart.state.STORE.register", side_effect=ValidationError({"email": "Already registered."})):
            await collect(self.state.register({"name": "Mia", "email": "mia@example.com",
                                               "password": "SignupSecret12", "password_confirmation": "SignupSecret12"}))
        self.assertEqual(self.state.signup_name, "Mia")
        self.assertEqual(self.state.signup_email, "mia@example.com")
        self.assertIn("email", self.state.signup_errors)
        self.assertFalse(self.state.signing_up)
        self.assertNotIn("SignupSecret12", str(self.state.dict()))

    async def test_signup_failure_resets_pending_and_does_not_claim_success(self):
        with patch("bloomcart.state.STORE.register", side_effect=StorageUnavailable):
            events = await collect(self.state.register({"name": "Mia", "email": "mia@example.com"}))
        self.assertTrue(self.state.signup_error)
        self.assertFalse(self.state.signing_up)
        self.assertEqual(self.state.role, "")
        self.assertFalse(any(event is not None and getattr(event.handler.fn, "__name__", "") == "_redirect"
                             for event in events))

    async def test_failed_arrangement_add_keeps_options_and_clears_pending(self):
        self.state.customizer_open = True
        self.state._selected_product_id = 1
        self.state.petal_color, self.state.wrap_style, self.state.ribbon_color = "sky", "parchment", "sage"
        with patch("bloomcart.state.STORE.change_cart", side_effect=StorageUnavailable):
            await collect(self.state.add_arrangement())
        self.assertTrue(self.state.customizer_open)
        self.assertTrue(self.state.customizer_error)
        self.assertFalse(self.state.adding_arrangement)
        self.assertEqual((self.state.petal_color,self.state.wrap_style,self.state.ribbon_color),("sky","parchment","sage"))

if __name__=="__main__": unittest.main()
