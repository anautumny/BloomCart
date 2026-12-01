"""Product formats stay distinct across art, inventory, carts and purchase history."""
from math import cos, sin, hypot
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4
from xml.etree import ElementTree as ET

from bloomcart.frontend.art import binary_flower_svg, arrangement_layout, stem_curve
from bloomcart.domain.art_catalog import ARRANGEMENTS, FLOWERS
from bloomcart.backend.live import ChangeFeed
from bloomcart.backend.persistence.sqlite_store import Store
from bloomcart.domain.errors import Conflict

class FormatArtworkTests(unittest.TestCase):
    def test_formats_have_one_seven_and_five_primary_stems(self):
        for kind, count in (("single",1),("bouquet",7),("gift",5)):
            self.assertEqual(len(arrangement_layout(kind)),count)
            svg=binary_flower_svg("tulip","lavender",arrangement=kind)
            document=ET.fromstring(svg)
            self.assertEqual(document.attrib["data-arrangement"],kind)
            self.assertEqual(int(document.attrib["data-primary-stems"]),count)
        single=binary_flower_svg("rose","rose",arrangement="single")
        gift=binary_flower_svg("rose","rose",arrangement="gift")
        self.assertTrue(single != gift)
        # Packaging/card tones exist only in the gift format.
        self.assertTrue("#d5cdbf" in gift)
        self.assertFalse("#d5cdbf" in single)

    def test_stem_tangent_and_actual_tulip_petals_meet_at_the_same_rotated_axis(self):
        for kind in ARRANGEMENTS:
            svg=binary_flower_svg("tulip","rose",layer="bouquet",arrangement=kind)
            floral=[]
            for row in ET.fromstring(svg).iter("{http://www.w3.org/2000/svg}text"):
                y=float(row.attrib["y"])
                for run in row:
                    fill=run.attrib["fill"]
                    if int(fill[1:3],16) <= int(fill[3:5],16)+8:
                        continue
                    x=float(run.attrib["x"])
                    advance=float(run.attrib["textLength"])/len(run.text)
                    floral.extend((x+index*advance,y) for index in range(len(run.text)))
            for head in arrangement_layout(kind):
                points=stem_curve("tulip",head,kind)
                dx,dy=points[3][0]-points[2][0],points[3][1]-points[2][1]
                # The stem enters along the bloom's rotated vertical axis.
                axis=(-sin(head[3]),cos(head[3]))
                self.assertAlmostEqual(dx*axis[1]-dy*axis[0],0,places=7)
                attachment=points[-1]
                self.assertLess(min(hypot(x-attachment[0],y-attachment[1]) for x,y in floral),22*head[2])

    def test_single_and_gift_wraps_are_distinct_from_a_bouquet_finish(self):
        regular=binary_flower_svg("rose","rose","kraft_paper","blue",layer="wrap")
        single=binary_flower_svg("rose","rose","kraft_paper","blue",layer="wrap",arrangement="single")
        gift=binary_flower_svg("rose","rose","kraft_paper","blue",layer="wrap",arrangement="gift")
        self.assertTrue(regular != single and regular != gift and single != gift)

class ProductFormatTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store=Store(Path(self.temp.name)/"formats.sqlite3",ChangeFeed())
        self.store.initialize()
        self.admin=self.store.login("admin@bloomcart.local","AdminBloom!2026","admin")[0]
        self.user=self.store.login("user@bloomcart.local","UserBloom!2026","user")[0]

    def shop(self):
        return self.store.snapshot(self.user,"user")

    def test_category_drives_correct_product_and_cart_artwork(self):
        for product_id,kind in ((2,"single"),(7,"single"),(6,"gift"),(8,"gift"),(1,"bouquet")):
            with self.subTest(product=product_id):
                product=self.store.product_detail(self.user,product_id)
                self.assertEqual(product["arrangement_kind"],kind)
                self.assertEqual(product["contents"],ARRANGEMENTS[kind]["contents"])
        self.store.change_cart(self.user,2,1,"ivory","silk_bow","blue")
        self.store.change_cart(self.user,6,1,"rose","parchment","sage")
        cart=self.shop()["cart"]
        self.assertEqual(cart[0]["image"],"/flowers/singles/daisy-ivory.svg")
        self.assertEqual(cart[0]["wrap_image"],"/flowers/wraps/single-silk_bow-blue.svg")
        self.assertEqual(cart[1]["image"],"/flowers/gifts/peony-rose.svg")
        self.assertEqual(cart[1]["wrap_image"],"/flowers/wraps/gift-parchment-sage.svg")
        receipt=self.store.checkout(self.user,uuid4().hex,self.shop()["cart_quote"])
        self.assertIn("1 flower stem",receipt["summary"])
        self.assertIn("5 flower stems, gift box & keepsake card",receipt["summary"])
        self.assertEqual(receipt["total"],"\u20b1888.00")

    def test_category_change_requires_review_and_purchased_format_is_immutable(self):
        self.store.change_cart(self.user,1,1)
        before=self.shop()["cart_quote"]
        product=self.store.product_detail(self.user,1)
        payload={"name":product["name"],"category":"Gift sets","description":product["description"],
                 "price":product["price_input"],"stock":str(product["stock"]),"art":product["art"]}
        self.store.update_product(self.admin,1,product["version"],payload)
        with self.assertRaises(Conflict):
            self.store.checkout(self.user,uuid4().hex,before)
        self.assertEqual(self.shop()["cart"][0]["arrangement_kind"],"gift")
        receipt=self.store.checkout(self.user,uuid4().hex,self.shop()["cart_quote"])
        current=self.store.product_detail(self.user,1)
        self.store.update_product(self.admin,1,current["version"],{**payload,"category":"Bouquets","stock":str(current["stock"])})
        self.assertIn("gift box & keepsake card",self.store.receipt(self.user,receipt["id"])["summary"])

    def test_catalog_metadata_upgrade_keeps_stock_price_and_admin_written_copy(self):
        with self.store.connection(True) as db:
            db.execute("DELETE FROM app_meta WHERE key='product_formats_v1'")
            db.execute("UPDATE products SET name='Sunlit Daisy Stems',description='A bright little arrangement for everyday moments.',stock=2,price_cents=49900 WHERE id=2")
            db.execute("UPDATE products SET name='My custom gift',description='Admin-written details' WHERE id=6")
        self.store.initialize()
        daisy=self.store.product_detail(self.user,2)
        self.assertEqual((daisy["name"],daisy["stock"],daisy["price_input"]),("Sunlit Daisy Stem",2,"499.00"))
        self.assertEqual(self.store.product_detail(self.user,6)["description"],"Admin-written details")
        version=daisy["version"]
        self.store.initialize()
        self.assertEqual(self.store.product_detail(self.user,2)["version"],version)

    def test_prior_order_table_adds_format_column_without_changing_old_purchase_details(self):
        self.store.change_cart(self.user,1,1)
        receipt=self.store.checkout(self.user,uuid4().hex,self.shop()["cart_quote"])
        with self.store.connection(True) as db:
            db.execute("ALTER TABLE order_items RENAME TO current_items")
            db.execute("CREATE TABLE order_items(item_id INTEGER PRIMARY KEY AUTOINCREMENT,order_id INTEGER NOT NULL REFERENCES orders(id),product_id INTEGER NOT NULL REFERENCES products(id),product_name TEXT NOT NULL,quantity INTEGER NOT NULL,unit_price_cents INTEGER NOT NULL,petal_color TEXT NOT NULL,wrap_style TEXT NOT NULL,ribbon_color TEXT NOT NULL)")
            db.execute("INSERT INTO order_items(item_id,order_id,product_id,product_name,quantity,unit_price_cents,petal_color,wrap_style,ribbon_color) SELECT item_id,order_id,product_id,product_name,quantity,unit_price_cents,petal_color,wrap_style,ribbon_color FROM current_items")
            db.execute("DROP TABLE current_items")
        self.store.initialize()
        old=self.store.receipt(self.user,receipt["id"])
        self.assertIn("1 x Binary Rose Bouquet",old["summary"])
        self.assertIn("Dusty rose / Silk Bow / Dusty blue tie",old["summary"])
        self.assertEqual(old["total"],receipt["total"])

if __name__=="__main__": unittest.main()
