"""Atomic modal quantity changes, shared by SQLite and Firebase emulator suites."""
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
from bloomcart.domain.errors import Conflict


class ArrangementQuantityCases:
    def test_modal_quantity_adds_in_one_operation_and_cart_buttons_still_adjust_it(self):
        selection = {**self.selection, "quantity": 3}
        self.store.add_arrangements(self.token, selection)
        line = self.store.snapshot(self.token, "user")["cart"][0]
        self.assertEqual(line["quantity"], 3)
        self.assertEqual(self.store.product_detail(self.token, 1)["stock"], 8)
        self.store.change_cart_line(self.token, line["line_id"], -1)
        self.assertEqual(self.store.snapshot(self.token, "user")["cart"][0]["quantity"], 2)
        self.store.change_cart_line(self.token, line["line_id"], 1)
        self.assertEqual(self.store.snapshot(self.token, "user")["cart"][0]["quantity"], 3)
        preview = self.store.direct_preview(self.token, {**self.selection, "quantity": 2})
        self.assertEqual(preview["total"], "\u20b11,098.00")
        receipt = self.store.checkout(self.token, uuid4().hex, preview["quote"], "maya", {**self.selection, "quantity": 2})
        self.assertEqual(receipt["total"], preview["total"])
        self.assertEqual(self.store.product_detail(self.token, 1)["stock"], 6)
        self.assertEqual(self.store.snapshot(self.token, "user")["cart"][0]["quantity"], 3)

    def test_invalid_and_unavailable_modal_quantities_leave_cart_and_stock_unchanged(self):
        for quantity in (0, -1, 100, True, "2", 1.5):
            with self.subTest(quantity=quantity), self.assertRaises(Conflict):
                self.store.add_arrangements(self.token, {**self.selection, "quantity": quantity})
        with self.assertRaises(Conflict):
            self.store.add_arrangements(self.token, {**self.selection, "quantity": 9})
        self.assertEqual(self.store.snapshot(self.token, "user")["cart"], [])
        self.assertEqual(self.store.product_detail(self.token, 1)["stock"], 8)

    def test_batch_add_rolls_back_all_items_when_a_shared_supply_is_short(self):
        self.save_components({"flower__rose__rose": 14, "wrap__silk_bow": 1, "ribbon__blue": 2})
        with self.assertRaises(Conflict):
            self.store.add_arrangements(self.token, {**self.selection, "quantity": 2})
        self.assertEqual(self.store.snapshot(self.token, "user")["cart"], [])
        self.assertEqual(self.inventory()["quantities"]["wrap__silk_bow"], 1)

    def test_quantity_is_part_of_the_quote_and_concurrent_orders_cannot_oversell(self):
        selection = {**self.selection, "quantity": 5}
        other, _ = self.other_user()
        quote = self.store.direct_preview(self.token, self.selection)["quote"]
        with self.assertRaises(Conflict):
            self.store.checkout(self.token, uuid4().hex, quote, "card", selection)
        quotes = {token: self.store.direct_preview(token, selection)["quote"] for token in (self.token, other)}
        def purchase(token):
            try:
                self.store.checkout(token, uuid4().hex, quotes[token], "card", selection)
                return True
            except Conflict:
                return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(purchase, (self.token, other))), [False, True])
        self.assertEqual(self.store.product_detail(self.token, 1)["stock"], 3)
