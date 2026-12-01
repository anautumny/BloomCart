"""Selected-item checkout contract shared by SQLite and Firestore emulators."""
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
from bloomcart.domain.errors import Conflict
from bloomcart.domain.commerce import selected_cart_summary


class SelectedCartCases:
    def selected_summary(self, ids, token=None):
        snapshot = self.store.snapshot(token or self.token, "user")
        return selected_cart_summary(snapshot["cart"], ids, snapshot["components"])

    def test_selected_checkout_orders_only_chosen_quantities_and_preserves_other_lines(self):
        self.store.change_cart(self.token, 1, 1)
        self.store.change_cart(self.token, 1, 1)
        self.store.change_cart(self.token, 2, 1)
        snapshot = self.store.snapshot(self.token, "user")
        ids = [line["line_id"] for line in snapshot["cart"] if line["product_id"] == 1]
        revision = self.store.feed.revision
        summary = selected_cart_summary(snapshot["cart"], ids, snapshot["components"])
        self.assertEqual(self.store.feed.revision, revision)
        self.assertEqual((summary["total"], summary["count"]), ("\u20b11,098.00", 2))
        # An unselected addition after review must be preserved and not added to the bill.
        self.store.change_cart(self.token, 2, 1)
        key = uuid4().hex
        result = self.store.checkout(self.token, key, summary["quote"], "gcash", cart_line_ids=ids)
        self.assertEqual(self.store.checkout(self.token, key, summary["quote"], "gcash", cart_line_ids=ids), result)
        after = self.store.snapshot(self.token, "user")
        self.assertEqual(result["total"], summary["total"])
        self.assertNotIn("Sunlit Daisy", result["summary"])
        self.assertEqual([(line["product_id"], line["quantity"]) for line in after["cart"]], [(2, 2)])
        self.assertEqual(self.store.product_detail(self.token, 1)["stock"], 6)
        self.assertEqual(self.store.product_detail(self.token, 2)["stock"], 4)
        self.assertEqual(len(self.store.order_history(self.token)["orders"]), 1)

    def test_selected_checkout_rejects_empty_duplicate_foreign_and_stale_lines(self):
        self.store.change_cart(self.token, 1, 1)
        other, _ = self.other_user()
        self.store.change_cart(other, 2, 1)
        foreign_id = self.store.snapshot(other, "user")["cart"][0]["line_id"]
        own = self.store.snapshot(self.token, "user")["cart"][0]["line_id"]
        for ids in ([], [own, own], [True], ["1"], [foreign_id], [own, 999999999999999999], "all"):
            with self.assertRaises(Conflict):
                self.store.checkout(self.token, uuid4().hex, "forged", "maya", cart_line_ids=ids)
        summary = self.selected_summary([own])
        self.store.remove_cart_line(self.token, own)
        with self.assertRaises(Conflict):
            self.store.checkout(self.token, uuid4().hex, summary["quote"], "maya", cart_line_ids=[own])
        self.assertEqual(self.store.order_history(self.token)["orders"], [])
        self.assertEqual(self.store.product_detail(self.token, 1)["stock"], 8)

    def test_selected_checkout_rechecks_price_and_quantity_before_writes(self):
        self.store.change_cart(self.token, 1, 1)
        line_id = self.store.snapshot(self.token, "user")["cart"][0]["line_id"]
        summary = self.selected_summary([line_id])
        self.store.change_cart_line(self.token, line_id, 1)
        with self.assertRaises(Conflict):
            self.store.checkout(self.token, uuid4().hex, summary["quote"], "card", cart_line_ids=[line_id])
        fresh = self.selected_summary([line_id])
        product = self.store.product_detail(self.token, 1)
        self.store.update_product(self.inventory_admin(), 1, product["version"], {
            "name": product["name"], "category": product["category"], "description": product["description"],
            "price": "650.00", "stock": str(product["stock"]), "art": product["art"]})
        with self.assertRaises(Conflict):
            self.store.checkout(self.token, uuid4().hex, fresh["quote"], "card", cart_line_ids=[line_id])
        self.assertEqual(self.store.order_history(self.token)["orders"], [])
        self.assertEqual(self.store.product_detail(self.token, 1)["stock"], 8)

    def test_unselected_stock_and_supplies_do_not_block_a_valid_selection(self):
        self.store.change_cart(self.token, 1, 1, "rose")
        self.store.change_cart(self.token, 1, 1, "sky")
        product = self.store.product_detail(self.token, 1)
        self.store.update_product(self.inventory_admin(), 1, product["version"], {
            "name": product["name"], "category": product["category"], "description": product["description"],
            "price": product["price_input"], "stock": "1", "art": product["art"]})
        self.save_components({"flower__rose__rose": 7, "wrap__silk_bow": 1, "ribbon__blue": 1})
        snapshot = self.store.snapshot(self.token, "user")
        self.assertFalse(snapshot["checkout_allowed"])
        ids = [line["line_id"] for line in snapshot["cart"] if line["petal_color"] == "rose"]
        summary = selected_cart_summary(snapshot["cart"], ids, snapshot["components"])
        self.assertTrue(summary["available"])
        receipt = self.store.checkout(self.token, uuid4().hex, summary["quote"], "gcash", cart_line_ids=ids)
        self.assertIn("Dusty rose", receipt["summary"])
        remaining = self.store.snapshot(self.token, "user")["cart"]
        self.assertEqual([line["petal_color"] for line in remaining], ["sky"])
        self.assertFalse(remaining[0]["available"])
        self.assertEqual(self.inventory()["quantities"], {"flower__rose__rose": 0, "wrap__silk_bow": 0, "ribbon__blue": 0})

    def test_simultaneous_selected_checkouts_cannot_oversell_shared_supplies(self):
        self.save_components({"flower__rose__rose": 7, "wrap__silk_bow": 1, "ribbon__blue": 1})
        other, _ = self.other_user()
        selections = {}
        for token in (self.token, other):
            self.store.change_cart(token, 1, 1)
            ids = [line["line_id"] for line in self.store.snapshot(token, "user")["cart"]]
            selections[token] = (ids, self.selected_summary(ids, token)["quote"])
        def purchase(token):
            ids, quote = selections[token]
            try:
                self.store.checkout(token, uuid4().hex, quote, "maya", cart_line_ids=ids)
                return True
            except Conflict:
                return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(purchase, (self.token, other))), [False, True])
        self.assertEqual(self.store.product_detail(self.token, 1)["stock"], 7)
