"""Real SQLite tests; all accounts, carts, and orders use temporary databases."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4

from bloomcart.backend.live import ChangeFeed
from bloomcart.backend.persistence.sqlite_store import Store
from bloomcart.domain.errors import Unauthorized, Forbidden, Conflict, ValidationError, StorageUnavailable, LoginLimited
from bloomcart.backend.security import hash_password
from bloomcart.domain.commerce import stock_status, validate_product
from bloomcart.config.settings import SESSION_SECONDS

class StoreTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.now=[1700000000.0]
        self.feed=ChangeFeed()
        self.store=Store(Path(self.temp.name)/"test.sqlite3",self.feed,lambda:self.now[0])
        self.store.initialize()
        self.admin,self.admin_identity=self.store.login("admin@bloomcart.local","AdminBloom!2026","admin")
        self.user,self.user_identity=self.store.login("user@bloomcart.local","UserBloom!2026","user")
        self.payload={"name":"Test Rose","category":"Bouquets","description":"A binary flower.","price":"10.25","stock":"8","art":"rose"}

    def shop(self,token=None,**kwargs):
        return self.store.snapshot(token or self.user,"user",**kwargs)

    def dashboard(self,**kwargs):
        return self.store.snapshot(self.admin,"admin",**kwargs)

    def product(self,product_id):
        with self.store.connection() as db:
            return dict(db.execute("SELECT * FROM products WHERE id=?",(product_id,)).fetchone())

    def add(self,product_id=1,quantity=1,token=None):
        for _ in range(quantity):
            self.store.change_cart(token or self.user,product_id,1)

    def checkout(self,token=None,key=None):
        token=token or self.user
        return self.store.checkout(token,key or uuid4().hex,self.shop(token)["cart_quote"])

    def second_user(self):
        with self.store.connection(True) as db:
            db.execute("INSERT INTO users(name,email,password_hash,role) VALUES(?,?,?,?)",
                ("Noah Bloom","second@bloomcart.local",hash_password("SecondBloom!2026"),"user"))
        return self.store.login("second@bloomcart.local","SecondBloom!2026","user")[0]

    def test_order_history_is_private_newest_first_paginated_and_keeps_purchase_details(self):
        product_id = self.store.create_product(self.admin, {**self.payload, "stock": "100"})
        receipts = []
        for _ in range(14):
            self.store.change_cart(self.user, product_id, 1)
            receipts.append(self.checkout())
            self.now[0] += 1
        other = self.second_user()
        self.add(token=other)
        other_receipt = self.checkout(token=other)
        self.store.update_product(self.admin, product_id, self.product(product_id)["version"],
                                  {**self.payload, "name": "Changed after purchase", "stock": "86"})
        self.add(product_id=2)
        first = self.store.order_history(self.user)
        second = self.store.order_history(self.user, 2)
        self.assertEqual((first["total"], first["pages"], first["cart_count"]), (14, 2, 1))
        self.assertEqual([row["id"] for row in first["orders"] + second["orders"]],
                         [row["id"] for row in reversed(receipts)])
        self.assertEqual(first["orders"][0], receipts[-1])
        self.assertNotIn("Changed after purchase", first["orders"][0]["summary"])
        self.assertEqual(self.store.order_history(other)["orders"], [other_receipt])
        self.assertEqual(self.store.order_history(self.user, 999)["page"], 2)
        with self.assertRaises(Forbidden):
            self.store.order_history(self.admin)
        with self.assertRaises(Unauthorized):
            self.store.order_history("forged-session-token")

    def test_order_history_starts_empty_and_denies_expired_sessions(self):
        empty = self.store.order_history(self.user)
        self.assertEqual((empty["orders"], empty["total"], empty["pages"]), ([], 0, 1))
        self.now[0] += SESSION_SECONDS + 1
        with self.assertRaises(Unauthorized):
            self.store.order_history(self.user)

    def test_passwords_and_session_tokens_are_not_stored_in_plaintext(self):
        with self.store.connection() as db:
            users=db.execute("SELECT password_hash FROM users").fetchall()
            sessions=db.execute("SELECT token_hash FROM sessions").fetchall()
        self.assertTrue(all("Bloom!" not in row[0] and "$" in row[0] for row in users))
        self.assertNotIn(self.user,[row[0] for row in sessions])
        self.assertTrue(all(len(row[0])==64 for row in sessions))

    def test_roles_are_database_owned_and_wrong_workspace_is_denied(self):
        with self.assertRaises(Unauthorized):
            self.store.login("user@bloomcart.local","UserBloom!2026","admin")
        for operation in (
            lambda:self.store.snapshot(self.user,"admin"),
            lambda:self.store.create_product(self.user,self.payload),
            lambda:self.store.update_product(self.user,1,1,self.payload),
            lambda:self.store.archive_product(self.user,1,1,True),
            lambda:self.store.change_cart(self.admin,1,1),
            lambda:self.store.checkout(self.admin,uuid4().hex,"forged"),
        ):
            with self.assertRaises(Forbidden): operation()

    def test_expired_and_logged_out_sessions_deny_protected_operations(self):
        self.store.logout(self.user)
        with self.assertRaises(Unauthorized): self.shop()
        self.now[0]+=SESSION_SECONDS+1
        for operation in (self.dashboard,lambda:self.store.create_product(self.admin,self.payload)):
            with self.assertRaises(Unauthorized): operation()

    def test_invalid_password_and_unknown_account_use_safe_errors_and_throttling(self):
        for _ in range(5):
            with self.assertRaises(Unauthorized):
                self.store.login("missing@bloomcart.local","Incorrect!2026","user")
        with self.assertRaises(LoginLimited):
            self.store.login("missing@bloomcart.local","Incorrect!2026","user")
        self.now[0]+=61
        with self.assertRaises(Unauthorized):
            self.store.login("missing@bloomcart.local","Incorrect!2026","user")

    def test_create_update_archive_restore_persist(self):
        product_id=self.store.create_product(self.admin,self.payload)
        self.assertEqual(self.product(product_id)["stock"],8)
        changed={**self.payload,"name":"A new name","price":"99.99","stock":"55"}
        self.store.update_product(self.admin,product_id,1,changed)
        current=self.product(product_id)
        self.assertEqual((current["price_cents"],current["stock"],current["version"]),(9999,55,2))
        self.store.archive_product(self.admin,product_id,2,True)
        self.assertNotIn(product_id,[p["id"] for p in self.shop()["products"]])
        self.assertIn(product_id,[p["id"] for p in self.dashboard(archived=True)["products"]])
        self.store.archive_product(self.admin,product_id,3,False)
        self.assertFalse(self.product(product_id)["archived"])
        self.assertEqual(self.product(product_id)["stock"],55)
        reopened=Store(self.store.path,self.feed,lambda:self.now[0])
        reopened.initialize()
        self.assertEqual(reopened.snapshot(self.user,"user")["total"],9)

    def test_invalid_product_fields_never_create_partial_records(self):
        before=self.dashboard()["total"]
        for changes in ({"name":" "},{"category":""},{"price":"NaN"},{"price":"-2"},{"price":"1.234"},
                        {"stock":"1.5"},{"stock":"-1"},{"stock":"100001"},{"art":"https://example.test/x.svg"}):
            with self.assertRaises(ValidationError):
                self.store.create_product(self.admin,{**self.payload,**changes})
        self.assertEqual(self.dashboard()["total"],before)

    def test_stock_tags_cover_all_threshold_edges(self):
        expected={0:"out",1:"low",5:"low",6:"healthy",49:"healthy",50:"over",100:"over"}
        for stock,status in expected.items():
            self.assertEqual(stock_status(stock)[1],status)

    def test_cart_increment_decrement_remove_and_limits(self):
        self.add(1,2)
        self.assertEqual(self.shop()["cart"][0]["quantity"],2)
        self.store.change_cart(self.user,1,-1)
        self.assertEqual(self.shop()["cart_count"],1)
        self.store.remove_cart(self.user,1)
        self.assertFalse(self.shop()["cart"])
        self.add(2,4)
        with self.assertRaises(Conflict): self.add(2)
        self.assertEqual(self.shop()["cart"][0]["quantity"],4)
        with self.assertRaises(Conflict): self.add(7)
        self.assertEqual(self.product(2)["stock"],4,"cart operations do not reserve or deduct inventory")

    def test_carts_and_receipts_are_private_to_each_user(self):
        other=self.second_user()
        self.add()
        self.assertFalse(self.shop(other)["cart"])
        receipt=self.checkout()
        with self.assertRaises(Conflict):
            self.store.receipt(other,receipt["id"])
        self.assertEqual(self.store.receipt(self.user,receipt["id"])["id"],receipt["id"])

    def test_checkout_deducts_stock_logs_order_and_clears_cart_atomically(self):
        self.add(1,3)
        receipt=self.checkout()
        snapshot=self.dashboard()
        product=next(p for p in snapshot["products"] if p["id"]==1)
        self.assertEqual((product["stock"],product["status_key"]),(5,"low"))
        self.assertEqual(snapshot["order_count"],1)
        self.assertEqual(snapshot["orders"][0]["reference"],receipt["reference"])
        self.assertEqual(receipt["total"],"\u20b11,647.00")
        self.assertEqual(self.shop()["cart_count"],0)

    def test_checkout_is_idempotent_and_retry_does_not_clear_a_new_cart(self):
        self.add()
        quote=self.shop()["cart_quote"]
        key=uuid4().hex
        first=self.store.checkout(self.user,key,quote)
        self.add(2)
        again=self.store.checkout(self.user,key,quote)
        self.assertEqual(first["id"],again["id"])
        self.assertEqual(self.product(1)["stock"],7)
        self.assertEqual(self.shop()["cart_count"],1)
        self.assertEqual(self.dashboard()["order_count"],1)

    def test_stale_price_quote_rejects_without_deduction_then_can_be_reviewed(self):
        self.add()
        old=self.shop()["cart_quote"]
        row=self.product(1)
        self.store.update_product(self.admin,1,row["version"],{**self.payload,"price":"700.00"})
        with self.assertRaises(Conflict):
            self.store.checkout(self.user,uuid4().hex,old)
        self.assertEqual(self.product(1)["stock"],8)
        self.assertEqual(self.dashboard()["order_count"],0)
        self.assertEqual(self.shop()["cart_count"],1)
        receipt=self.checkout()
        self.assertEqual(receipt["total"],"\u20b1700.00")

    def test_archived_cart_item_is_unavailable_and_cannot_checkout(self):
        self.add()
        self.store.archive_product(self.admin,1,1,True)
        self.assertFalse(self.shop()["checkout_allowed"])
        with self.assertRaises(Conflict): self.checkout()
        self.assertEqual(self.product(1)["stock"],8)
        self.store.archive_product(self.admin,1,2,False)
        self.assertTrue(self.shop()["checkout_allowed"])

    def test_stock_drop_preserves_cart_and_allows_reducing_invalid_quantity(self):
        self.add(1,5)
        self.store.update_product(self.admin,1,1,{**self.payload,"stock":"2"})
        self.assertFalse(self.shop()["checkout_allowed"])
        for _ in range(3): self.store.change_cart(self.user,1,-1)
        self.assertTrue(self.shop()["checkout_allowed"])
        self.assertEqual(self.shop()["cart_count"],2)

    def test_stale_admin_edit_cannot_overwrite_stock_after_checkout(self):
        self.add()
        self.checkout()
        with self.assertRaises(Conflict):
            self.store.update_product(self.admin,1,1,{**self.payload,"stock":"99"})
        self.assertEqual(self.product(1)["stock"],7)

    def test_two_simultaneous_checkouts_cannot_oversell_last_item(self):
        product_id=self.store.create_product(self.admin,{**self.payload,"stock":"1"})
        other=self.second_user()
        self.add(product_id)
        self.add(product_id,token=other)
        quotes={token:self.shop(token)["cart_quote"] for token in (self.user,other)}
        def buy(token):
            try:
                return self.store.checkout(token,uuid4().hex,quotes[token])
            except Conflict:
                return None
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(buy,(self.user,other)))
        self.assertEqual(sum(result is not None for result in results),1)
        self.assertEqual(self.product(product_id)["stock"],0)
        self.assertEqual(self.dashboard()["order_count"],1)

    def test_database_failure_rolls_back_whole_checkout_and_sends_no_notification(self):
        first=self.store.create_product(self.admin,{**self.payload,"name":"First","stock":"3"})
        second=self.store.create_product(self.admin,{**self.payload,"name":"Second","stock":"3"})
        self.add(first);self.add(second)
        with self.store.connection(True) as db:
            db.execute("CREATE TRIGGER stop_second BEFORE UPDATE OF stock ON products WHEN NEW.id="+str(second)+" BEGIN SELECT RAISE(ABORT,'test failure'); END")
        revision=self.feed.revision
        with self.assertRaises(StorageUnavailable): self.checkout()
        self.assertEqual(self.product(first)["stock"],3)
        self.assertEqual(self.product(second)["stock"],3)
        self.assertEqual(self.dashboard()["order_count"],0)
        self.assertEqual(self.shop()["cart_count"],2)
        self.assertEqual(self.feed.revision,revision)

    def test_order_items_keep_original_names_and_prices_after_product_edit(self):
        self.add()
        receipt=self.checkout()
        row=self.product(1)
        self.store.update_product(self.admin,1,row["version"],{**self.payload,"name":"Renamed","price":"1.00"})
        saved=self.store.receipt(self.user,receipt["id"])
        self.assertIn("Binary Rose Bouquet",saved["summary"])
        self.assertEqual(saved["total"],"\u20b1549.00")

    def test_money_totals_use_integer_cents(self):
        product_id=self.store.create_product(self.admin,{**self.payload,"price":"0.10"})
        self.add(product_id,3)
        self.assertEqual(self.checkout()["total"],"\u20b10.30")

    def test_search_is_literal_and_inventory_paginates(self):
        for index in range(6):
            self.store.create_product(self.admin,{**self.payload,"name":"Extra "+str(index)})
        first=self.shop()
        second=self.shop(page=2)
        self.assertEqual((len(first["products"]),len(second["products"])),(12,2))
        self.assertFalse(set(p["id"] for p in first["products"]) & set(p["id"] for p in second["products"]))
        self.assertFalse(self.shop(search="%")["products"])
        self.assertFalse(self.shop(search="' OR 1=1--")["products"])
        self.assertGreater(self.shop(search="Rose")["total"],0)


    def test_catalog_category_search_and_archive_filters_work_together(self):
        filtered=self.shop(category_filter="Bouquets",search="rose")
        self.assertEqual([product["id"] for product in filtered["products"]],[1])
        self.assertIn("Bouquets",filtered["categories"])
        self.store.archive_product(self.admin,1,1,True)
        self.assertEqual(self.shop(category_filter="Bouquets",search="rose")["total"],0)
        self.assertTrue(all(product["category"]=="Single stems"
                            for product in self.shop(category_filter="Single stems")["products"]))
        self.assertEqual(self.shop(category_filter="' OR 1=1 --")["total"],0)

    def test_catalog_sorting_is_stable_across_pages(self):
        from decimal import Decimal
        for index in range(6):
            self.store.create_product(self.admin,{**self.payload,"name":"Extra "+str(index),"price":"10.00"})
        for order,ordering in (
            ("price_low",lambda product:(Decimal(product["price_input"]),product["id"])),
            ("price_high",lambda product:(-Decimal(product["price_input"]),product["id"])),
            ("name",lambda product:(product["name"].casefold(),product["id"])),
        ):
            with self.subTest(order=order):
                first=self.shop(sort_order=order)
                second=self.shop(page=2,sort_order=order)
                products=first["products"]+second["products"]
                self.assertEqual(len(products),14)
                self.assertEqual(len({product["id"] for product in products}),14)
                self.assertEqual(products,sorted(products,key=ordering))

    def test_catalog_sort_input_is_whitelisted_and_admin_view_stays_protected(self):
        snapshot=self.shop(sort_order="price_cents; DROP TABLE products")
        self.assertEqual([product["id"] for product in snapshot["products"]],list(range(1,9)))
        self.assertEqual(self.dashboard()["total"],8)
        with self.assertRaises(Forbidden):
            self.store.snapshot(self.user,"admin",category_filter="Bouquets",sort_order="price_low")
