"""Arrangement persistence, shared stock, ownership, migration and artwork checks."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4
from xml.etree import ElementTree as ET

from bloomcart.frontend.art import binary_flower_svg
from bloomcart.domain.art_catalog import RIBBON_COLORS
from bloomcart.backend.live import ChangeFeed
from bloomcart.backend.persistence.sqlite_store import Store
from bloomcart.domain.errors import Conflict, Forbidden

class ArrangementTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = Store(Path(self.temp.name)/"arrangements.sqlite3", ChangeFeed())
        self.store.initialize()
        self.admin = self.store.login("admin@bloomcart.local","AdminBloom!2026","admin")[0]
        self.user = self.store.login("user@bloomcart.local","UserBloom!2026","user")[0]

    def shop(self):
        return self.store.snapshot(self.user,"user")

    def add(self,petal="rose",wrap="silk_bow",ribbon="blue"):
        self.store.change_cart(self.user,1,1,petal,wrap,ribbon)

    def test_same_choices_merge_but_different_arrangements_stay_separate_and_persist(self):
        self.add(); self.add()
        self.add("sky","kraft_paper","blush")
        cart = self.shop()["cart"]
        self.assertEqual(len(cart),2)
        self.assertEqual([line["quantity"] for line in cart],[2,1])
        self.assertIn("Dusty rose",cart[0]["options_label"])
        self.assertEqual(cart[1]["image"],"/flowers/bouquets/rose-sky.svg")
        self.assertEqual(cart[1]["wrap_image"],"/flowers/wraps/kraft_paper-blush.svg")
        self.store.initialize()
        self.assertEqual(self.shop()["cart"],cart)
        self.store.change_cart_line(self.user,cart[1]["line_id"],1)
        self.store.remove_cart_line(self.user,cart[0]["line_id"])
        cart=self.shop()["cart"]
        self.assertEqual(len(cart),1)
        self.assertEqual((cart[0]["petal_color"],cart[0]["quantity"]),("sky",2))

    def test_all_arrangements_share_one_product_stock_limit(self):
        for _ in range(7): self.add()
        self.add("sky","parchment","sage")
        self.assertFalse(any(line["can_increase"] for line in self.shop()["cart"]))
        with self.assertRaises(Conflict): self.add("ivory","twine_cord","sand")
        with self.assertRaises(Conflict):
            self.store.change_cart_line(self.user,self.shop()["cart"][1]["line_id"],1)
        self.assertEqual(self.shop()["cart_count"],8)

    def test_reduced_stock_invalidates_combined_arrangements_until_quantities_are_corrected(self):
        self.add(); self.add("sky")
        product=self.store.product_detail(self.user,1)
        self.store.update_product(self.admin,1,product["version"],{
            "name":product["name"],"category":product["category"],"description":product["description"],
            "price":product["price_input"],"stock":"1","art":product["art"]})
        snapshot=self.shop()
        self.assertFalse(snapshot["checkout_allowed"])
        self.assertTrue(all(not line["available"] for line in snapshot["cart"]))
        with self.assertRaises(Conflict):
            self.store.checkout(self.user,uuid4().hex,snapshot["cart_quote"])
        self.store.remove_cart_line(self.user,snapshot["cart"][1]["line_id"])
        self.assertTrue(self.shop()["checkout_allowed"])

    def test_checkout_keeps_both_options_in_receipt_and_admin_order(self):
        self.add("sky","kraft_paper","blush")
        self.add("ivory","parchment","sage")
        receipt=self.store.checkout(self.user,uuid4().hex,self.shop()["cart_quote"])
        self.assertIn("Powder blue / Florist Kraft Wrap / Blush tie",receipt["summary"])
        self.assertIn("Ivory / Parchment Wrapper / Sage tie",receipt["summary"])
        self.assertEqual(receipt["total"],"\u20b11,098.00")
        self.assertEqual(self.store.product_detail(self.user,1)["stock"],6)
        self.assertFalse(self.shop()["cart"])
        dashboard=self.store.snapshot(self.admin,"admin")
        self.assertEqual(dashboard["orders"][0]["summary"],receipt["summary"])
        with self.store.connection() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM order_items").fetchone()[0],2)

    def test_line_actions_are_owned_and_unsupported_options_cannot_be_saved(self):
        self.add()
        line=self.shop()["cart"][0]
        other=self.store.register({"name":"Other","username":"other_user","email":"other@example.com","password":"Flower12","password_confirmation":"Flower12"})[0]
        with self.assertRaises(Conflict):
            self.store.change_cart_line(other,line["line_id"],1)
        self.store.remove_cart_line(other,line["line_id"])
        self.assertEqual(self.shop()["cart_count"],1)
        for options in (("neon","silk_bow","blue"),("rose","not-a-wrap","blue"),("rose","silk_bow","invalid")):
            with self.subTest(options=options),self.assertRaises(Conflict):
                self.add(*options)
        self.assertEqual(self.shop()["cart_count"],1)
        with self.assertRaises(Forbidden): self.store.product_detail(self.admin,1)

    def test_legacy_cart_and_order_migrate_without_losing_stock_or_purchase_history(self):
        self.add()
        receipt=self.store.checkout(self.user,uuid4().hex,self.shop()["cart_quote"])
        self.add(); self.add()
        # Reconstruct the previous release's table layouts using real saved records.
        with self.store.connection(True) as db:
            db.execute("ALTER TABLE cart_items RENAME TO new_cart")
            db.execute("CREATE TABLE cart_items(user_id INTEGER NOT NULL REFERENCES users(id),product_id INTEGER NOT NULL REFERENCES products(id),quantity INTEGER NOT NULL,PRIMARY KEY(user_id,product_id))")
            db.execute("INSERT INTO cart_items SELECT user_id,product_id,quantity FROM new_cart")
            db.execute("DROP TABLE new_cart")
            db.execute("ALTER TABLE order_items RENAME TO new_items")
            db.execute("CREATE TABLE order_items(order_id INTEGER NOT NULL REFERENCES orders(id),product_id INTEGER NOT NULL REFERENCES products(id),product_name TEXT NOT NULL,quantity INTEGER NOT NULL,unit_price_cents INTEGER NOT NULL,PRIMARY KEY(order_id,product_id))")
            db.execute("INSERT INTO order_items SELECT order_id,product_id,product_name,quantity,unit_price_cents FROM new_items")
            db.execute("DROP TABLE new_items")
        self.store.initialize()
        cart=self.shop()["cart"]
        self.assertEqual((cart[0]["quantity"],cart[0]["petal_color"],cart[0]["wrap_style"],cart[0]["ribbon_color"]),(2,"rose","silk_bow","blue"))
        restored=self.store.receipt(self.user,receipt["id"])
        self.assertEqual(restored["summary"],"1 x Binary Rose Bouquet")
        self.assertEqual(restored["total"],receipt["total"])
        self.assertEqual(self.store.product_detail(self.user,1)["stock"],7)
        self.store.initialize()
        self.assertEqual(self.shop()["cart"],cart)

    def test_binary_layers_use_muted_selected_colors_and_no_glow(self):
        bouquet=binary_flower_svg("rose","sky",layer="bouquet")
        blue=binary_flower_svg("rose","sky","silk_bow","blue",layer="wrap")
        blush=binary_flower_svg("rose","sky","silk_bow","blush",layer="wrap")
        fills = [node.attrib.get("fill","") for node in ET.fromstring(bouquet).iter()]
        self.assertTrue(any(fill.startswith("#") and int(fill[5:7],16) > int(fill[1:3],16) + 20 for fill in fills))
        self.assertTrue(RIBBON_COLORS["blue"]["hex"] in blue, "Chosen blue tie is missing.")
        self.assertTrue(RIBBON_COLORS["blush"]["hex"] in blush, "Chosen blush tie is missing.")
        self.assertTrue(blue != blush, "Ribbon colors must change the rendered artwork.")
        for svg in (bouquet,blue,blush):
            document=ET.fromstring(svg)
            self.assertNotIn("filter",svg)
            glyphs=[node.text for node in document.iter() if node.text]
            self.assertTrue(glyphs)
            self.assertTrue(all(set(text)<={"0","1"} for text in glyphs))

if __name__=="__main__": unittest.main()
