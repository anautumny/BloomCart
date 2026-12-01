"""Direct purchase contract shared by SQLite and Firestore tests."""
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
from bloomcart.domain.errors import Conflict, Forbidden, Unauthorized


class DirectCheckoutCases:
    selection = {"product_id": 1, "petal_color": "rose", "wrap_style": "silk_bow", "ribbon_color": "blue"}

    def direct_cart_contents(self):
        return [(x["line_id"], x["product_id"], x["quantity"], x["options_label"])
                for x in self.store.snapshot(self.token, "user")["cart"]]

    def test_buy_now_preview_has_no_writes_and_purchase_preserves_existing_cart(self):
        self.store.change_cart(self.token, 1, 1)
        self.store.change_cart(self.token, 1, 1)
        self.store.change_cart(self.token, 2, 1)
        before, revision = self.direct_cart_contents(), self.store.feed.revision
        chosen = {**self.selection, "petal_color": "lavender", "ribbon_color": "blue"}
        preview = self.store.direct_preview(self.token, chosen)
        self.assertEqual(self.store.feed.revision, revision)
        self.assertEqual(self.direct_cart_contents(), before)
        self.assertTrue(preview["available"])
        self.assertEqual(preview["items"][0]["quantity"], 1)
        key = uuid4().hex
        receipt = self.store.checkout(self.token, key, preview["quote"], "gcash", chosen)
        self.assertEqual(self.store.checkout(self.token, key, preview["quote"], "gcash", chosen), receipt)
        self.assertEqual(receipt["total"], preview["total"])
        self.assertEqual(self.direct_cart_contents(), before)
        self.assertEqual(self.store.product_detail(self.token, 1)["stock"], 7)
        self.assertEqual(self.store.product_detail(self.token, 2)["stock"], 4)
        self.assertIn("Soft lavender", receipt["summary"])
        flower = self.store.gift_editor(self.token, receipt["id"])["items"]
        self.assertEqual(len(flower), 1)
        self.assertEqual(flower[0]["petal"], "lavender")
        self.assertEqual(len(self.store.order_history(self.token)["orders"]), 1)

    def test_buy_now_rechecks_price_before_any_stock_or_order_write(self):
        preview = self.store.direct_preview(self.token, self.selection)
        product = self.store.product_detail(self.token, 1)
        self.store.update_product(self.inventory_admin(), 1, product["version"], {
            "name": product["name"], "category": product["category"], "description": product["description"],
            "price": "650.00", "stock": str(product["stock"]), "art": product["art"]})
        with self.assertRaises(Conflict):
            self.store.checkout(self.token, uuid4().hex, preview["quote"], "maya", self.selection)
        self.assertEqual(self.store.product_detail(self.token, 1)["stock"], 8)
        self.assertEqual(self.store.order_history(self.token)["orders"], [])
        self.assertEqual(self.direct_cart_contents(), [])

    def test_buy_now_supplies_are_atomic_and_cart_is_not_a_reservation(self):
        quantities = {"flower__rose__rose": 7, "wrap__silk_bow": 1, "ribbon__blue": 1}
        self.save_components(quantities)
        self.store.change_cart(self.token, 1, 1)
        before = self.direct_cart_contents()
        preview = self.store.direct_preview(self.token, self.selection)
        self.assertTrue(preview["available"], "A saved cart does not reserve the supplies needed by Buy now.")
        key = uuid4().hex
        self.store.checkout(self.token, key, preview["quote"], "card", self.selection)
        self.store.checkout(self.token, key, preview["quote"], "card", self.selection)
        self.assertEqual(self.inventory()["quantities"], {key: 0 for key in quantities})
        self.assertEqual(self.direct_cart_contents(), before)
        self.assertFalse(self.store.snapshot(self.token, "user")["checkout_allowed"])
        self.assertFalse(self.store.direct_preview(self.token, self.selection)["available"])

    def test_two_buy_now_requests_cannot_sell_the_same_final_supplies(self):
        self.save_components({"flower__rose__rose": 7, "wrap__silk_bow": 1, "ribbon__blue": 1})
        other, _ = self.other_user()
        quotes = {token: self.store.direct_preview(token, self.selection)["quote"] for token in (self.token, other)}
        def purchase(token):
            try:
                self.store.checkout(token, uuid4().hex, quotes[token], "gcash", self.selection)
                return True
            except Conflict:
                return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(purchase, [self.token, other])), [False, True])
        self.assertEqual(self.store.product_detail(self.token, 1)["stock"], 7)

    def test_buy_now_rejects_invalid_selection_and_unverified_permissions(self):
        for selection in ({**self.selection, "product_id": True}, {**self.selection, "petal_color": "invalid"},
                          {**self.selection, "quantity": 100}, {**self.selection, "price_cents": 1}):
            with self.assertRaises(Conflict):
                self.store.direct_preview(self.token, selection)
        with self.assertRaises(Unauthorized):
            self.store.direct_preview("", self.selection)
        with self.assertRaises(Forbidden):
            self.store.direct_preview(self.inventory_admin(), self.selection)
        self.assertEqual(self.store.order_history(self.token)["orders"], [])

    def test_buy_now_and_cart_checkout_cannot_sell_the_same_last_product(self):
        product = self.store.product_detail(self.token, 1)
        self.store.update_product(self.inventory_admin(), 1, product["version"], {
            "name": product["name"], "category": product["category"], "description": product["description"],
            "price": product["price_input"], "stock": "1", "art": product["art"]})
        self.store.change_cart(self.token, 1, 1)
        cart_quote = self.store.snapshot(self.token, "user")["cart_quote"]
        other, _ = self.other_user()
        direct_quote = self.store.direct_preview(other, self.selection)["quote"]
        def purchase(direct):
            try:
                self.store.checkout(other if direct else self.token, uuid4().hex,
                    direct_quote if direct else cart_quote, "maya", self.selection if direct else None)
                return True
            except Conflict:
                return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(purchase, [False, True])), [False, True])
        self.assertEqual(self.store.product_detail(self.token, 1)["stock"], 0)
