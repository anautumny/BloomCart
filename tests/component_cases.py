"""The same inventory contract exercised against SQLite and Firestore."""
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from uuid import uuid4
from bloomcart.domain.errors import Conflict, Forbidden, Unauthorized, ValidationError


class ComponentInventoryCases:
    def inventory_admin(self):
        if not hasattr(self, "_inventory_admin"):
            self._inventory_admin = self.admin() if callable(self.admin) else self.admin
        return self._inventory_admin

    def inventory(self):
        return self.store.snapshot(self.inventory_admin(), "admin")["components"]

    def save_components(self, quantities, enabled=True, previous=None):
        before = previous if previous is not None else self.inventory()
        self.store.set_component_stock(self.inventory_admin(), quantities, before["versions"], enabled, before["config_version"])

    def test_components_consume_stems_wrap_and_ribbon_atomically_and_idempotently(self):
        keys = {"flower__rose__rose": 14, "wrap__silk_bow": 2, "ribbon__blue": 2}
        self.save_components(keys)
        self.store.change_cart(self.token, 1, 1)
        self.store.change_cart(self.token, 1, 1)
        with self.assertRaises(Conflict):
            self.store.change_cart(self.token, 1, 1)
        self.assertEqual(self.inventory()["quantities"], keys, "Carts must not reserve or deduct supplies.")
        stale = self.inventory()
        quote = self.store.snapshot(self.token, "user")["cart_quote"]
        request = uuid4().hex
        receipt = self.store.checkout(self.token, request, quote)
        self.assertEqual(self.store.checkout(self.token, request, quote), receipt)
        with self.assertRaises(Conflict):
            self.save_components(keys, previous=stale)
        self.assertEqual(self.inventory()["quantities"], {key: 0 for key in keys})
        self.assertEqual(self.store.product_detail(self.token, 1)["stock"], 6)

    def test_component_colors_are_independent_and_wrapping_is_shared_between_products(self):
        self.save_components({"flower__rose__rose": 7, "flower__rose__sky": 7, "flower__daisy__ivory": 2,
                              "wrap__kraft_paper": 2, "ribbon__blue": 3})
        self.store.change_cart(self.token, 1, 1, "rose", "kraft_paper", "blue")
        with self.assertRaises(Conflict):
            self.store.change_cart(self.token, 1, 1, "rose", "kraft_paper", "blue")
        self.store.change_cart(self.token, 1, 1, "sky", "kraft_paper", "blue")
        with self.assertRaises(Conflict):
            self.store.change_cart(self.token, 2, 1, "ivory", "kraft_paper", "blue")
        lines = self.store.snapshot(self.token, "user")["cart"]
        # Firestore line IDs are random, so display order is not insertion order.
        sky = next(line for line in lines if line["petal_color"] == "sky")
        self.store.remove_cart_line(self.token, sky["line_id"])
        self.store.change_cart(self.token, 2, 1, "ivory", "kraft_paper", "blue")
        quote = self.store.snapshot(self.token, "user")["cart_quote"]
        self.store.checkout(self.token, uuid4().hex, quote)
        counts = self.inventory()["quantities"]
        self.assertEqual((counts["flower__rose__rose"], counts["flower__rose__sky"], counts["flower__daisy__ivory"]), (0, 7, 1))
        self.assertEqual((counts["wrap__kraft_paper"], counts["ribbon__blue"]), (0, 1))

    def test_restock_conflicts_do_not_overwrite_checkout_and_shortages_preserve_cart(self):
        self.save_components({"flower__rose__rose": 14, "wrap__silk_bow": 2, "ribbon__blue": 2})
        self.store.change_cart(self.token, 1, 1)
        quote = self.store.snapshot(self.token, "user")["cart_quote"]
        stale = self.inventory()
        self.save_components({"flower__rose__rose": 0})
        view = self.store.snapshot(self.token, "user")
        self.assertFalse(view["checkout_allowed"])
        self.assertIn("restocking", view["cart"][0]["availability"])
        with self.assertRaises(Conflict):
            self.store.checkout(self.token, uuid4().hex, quote)
        self.assertEqual(self.store.snapshot(self.token, "user")["cart_count"], 1)
        with self.assertRaises(Conflict):
            self.save_components({"flower__rose__rose": 20}, previous=stale)
        self.assertEqual(self.inventory()["quantities"]["flower__rose__rose"], 0)
        self.assertEqual(self.store.product_detail(self.token, 1)["stock"], 8)

    def test_component_stock_requires_admin_validates_and_skips_unchanged_writes(self):
        self.save_components({"wrap__silk_bow": 4}, enabled=False)
        before = self.inventory()
        revision = self.store.feed.revision
        self.save_components({"wrap__silk_bow": 4}, enabled=False)
        self.assertEqual(self.inventory(), before)
        self.assertEqual(self.store.feed.revision, revision)
        for bad in ({"wrap__silk_bow": -1}, {"invented": 5}, {"wrap__silk_bow": "1.5"}):
            with self.assertRaises(ValidationError):
                self.save_components(bad, enabled=False)
        with self.assertRaises(Forbidden):
            self.store.set_component_stock(self.token, {}, {}, True, before["config_version"])
        with self.assertRaises(Unauthorized):
            self.store.set_component_stock("forged-session", {}, {}, True, before["config_version"])
        self.assertEqual(self.inventory(), before)

    def test_two_customers_cannot_buy_the_last_shared_wrapper(self):
        self.save_components({"flower__rose__rose": 14, "wrap__silk_bow": 1, "ribbon__blue": 2})
        other, _ = self.other_user()
        tokens = (self.token, other)
        for token in tokens:
            self.store.change_cart(token, 1, 1)
        quotes = [self.store.snapshot(token, "user")["cart_quote"] for token in tokens]
        def buy(pair):
            token, quote = pair
            try:
                return self.store.checkout(token, uuid4().hex, quote)
            except Conflict:
                return None
        with ThreadPoolExecutor(max_workers=2) as pool:
            receipts = list(pool.map(buy, zip(tokens, quotes)))
        self.assertEqual(sum(receipt is not None for receipt in receipts), 1)
        self.assertEqual(self.inventory()["quantities"], {"flower__rose__rose": 7, "wrap__silk_bow": 0, "ribbon__blue": 1})
        self.assertEqual(self.store.product_detail(self.token, 1)["stock"], 7)
        self.assertEqual(sum(self.store.snapshot(token, "user")["cart_count"] for token in tokens), 1)

    def test_component_deductions_roll_back_with_failed_order(self):
        self.save_components({"flower__rose__rose": 7, "wrap__silk_bow": 1, "ribbon__blue": 1})
        self.store.change_cart(self.token, 1, 1)
        before = self.inventory()
        quote = self.store.snapshot(self.token, "user")["cart_quote"]
        with patch.object(self.store, "_order", side_effect=RuntimeError("receipt failed")):
            with self.assertRaises(RuntimeError):
                self.store.checkout(self.token, uuid4().hex, quote)
        self.assertEqual(self.inventory(), before)
        self.assertEqual(self.store.product_detail(self.token, 1)["stock"], 8)
        self.assertEqual(self.store.snapshot(self.token, "user")["cart_count"], 1)
