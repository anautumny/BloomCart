"""Payment and gift-sharing contracts shared by the two persistence backends."""
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
from bloomcart.domain.gifts import EMPTY_GIFT
from bloomcart.domain.errors import Conflict, Forbidden, Unauthorized, ValidationError


class GiftCases:
    def gift_admin(self):
        return self.inventory_admin() if hasattr(self, "inventory_admin") else self.admin

    def purchase_for_gift(self):
        self.store.change_cart(self.token, 1, 1, "sky", "kraft_paper", "blush")
        quote = self.store.snapshot(self.token, "user")["cart_quote"]
        return self.store.checkout(self.token, uuid4().hex, quote, "maya")

    def letter_payload(self, **changes):
        return {"selected_key": "0", "sender": "Mia", "recipient": "Sam", "title": "For your little wins",
                "message": "Thank you for being here.\nA little bloom for you. 🦋", "theme": "sage", **changes}

    def test_demo_payment_method_is_saved_and_invalid_method_preserves_cart(self):
        self.store.change_cart(self.token, 1, 1)
        quote = self.store.snapshot(self.token, "user")["cart_quote"]
        with self.assertRaises(Conflict):
            self.store.checkout(self.token, uuid4().hex, quote, "charge-real-card")
        self.assertEqual(self.store.snapshot(self.token, "user")["cart_count"], 1)
        request = uuid4().hex
        order = self.store.checkout(self.token, request, quote, "gcash")
        self.assertEqual((order["payment_method"], order["payment_status"]), ("gcash", "simulated_paid"))
        self.assertEqual(self.store.receipt(self.token, order["id"])["payment_label"], "GCash (demo)")
        self.assertEqual(self.store.checkout(self.token, request, quote, "card"), order)

    def test_gift_uses_purchased_snapshot_and_public_view_omits_private_purchase_data(self):
        order = self.purchase_for_gift()
        product = self.store.product_detail(self.token, 1)
        self.store.update_product(self.gift_admin(), 1, product["version"], {
            "name": "Changed later", "category": "Single stems", "description": "Changed later",
            "price": "99.00", "stock": product["stock"], "art": "tulip"})
        editor = self.store.gift_editor(self.token, order["id"])
        self.assertEqual((editor["items"][0]["art"], editor["items"][0]["kind"]), ("rose", "bouquet"))
        result = self.store.save_gift(self.token, order["id"], self.letter_payload(art="lily", flower_name="Forged flower",
            petal="butter", wrap="parchment", ribbon="sage"))
        gift = self.store.public_gift(result["gift"]["id"])
        self.assertEqual((gift["art"], gift["flower_name"]), ("rose", order["summary"].split("\n")[0][4:]))
        self.assertEqual((gift["petal"], gift["wrap"], gift["ribbon"]), ("sky", "kraft_paper", "blush"))
        self.assertEqual(gift["message"], self.letter_payload()["message"])
        self.assertEqual(set(gift), set(EMPTY_GIFT))
        self.assertEqual(len(gift["id"]), 32)
        for private in ("owner_id", "order_id", "user_id", "email", "payment_method", "total_cents"):
            self.assertNotIn(private, gift)

    def test_gift_creation_and_edits_require_the_purchasing_customer(self):
        order = self.purchase_for_gift()
        other, _ = self.other_user()
        for action in (
            lambda: self.store.gift_editor(other, order["id"]),
            lambda: self.store.save_gift(other, order["id"], self.letter_payload()),
            lambda: self.store.disable_gift(other, order["id"], 1),
            lambda: self.store.save_gift(self.token, 999999999, self.letter_payload())):
            with self.assertRaises(Conflict): action()
        with self.assertRaises(Unauthorized):
            self.store.gift_editor("forged-session", order["id"])
        with self.assertRaises(Forbidden):
            self.store.save_gift(self.gift_admin(), order["id"], self.letter_payload())
        for changes in ({"selected_key": "99"}, {"message": "x"*4001}, {"theme": "javascript:invalid"}, {"recipient": ""}):
            with self.assertRaises(ValidationError):
                self.store.save_gift(self.token, order["id"], self.letter_payload(**changes))
        self.assertIsNone(self.store.gift_editor(self.token, order["id"])["gift"])

    def test_gift_save_retries_are_idempotent_stale_edits_rejected_and_links_can_be_disabled(self):
        order = self.purchase_for_gift()
        payload = self.letter_payload()
        first = self.store.save_gift(self.token, order["id"], payload)
        self.assertEqual(self.store.save_gift(self.token, order["id"], payload, 0), first)
        changed = self.store.save_gift(self.token, order["id"], self.letter_payload(message="A new note"), first["version"])
        self.assertEqual(changed["gift"]["id"], first["gift"]["id"])
        with self.assertRaises(Conflict):
            self.store.save_gift(self.token, order["id"], self.letter_payload(message="Stale note"), first["version"])
        version = self.store.disable_gift(self.token, order["id"], changed["version"])
        with self.assertRaises(Conflict): self.store.public_gift(first["gift"]["id"])
        self.assertEqual(self.store.disable_gift(self.token, order["id"], version), version)
        reopened = self.store.save_gift(self.token, order["id"], payload, version)
        self.assertEqual(reopened["gift"]["id"], first["gift"]["id"])
        self.assertEqual(self.store.public_gift(reopened["gift"]["id"])["message"], payload["message"])
        with self.assertRaises(Conflict): self.store.public_gift(str(order["id"]))

    def test_letter_and_envelope_edits_preserve_purchased_finishes_and_do_not_consume_stock(self):
        before = self.store.snapshot(self.gift_admin(), "admin")["components"]
        self.store.set_component_stock(self.gift_admin(), {"flower__rose__sky": 7, "wrap__kraft_paper": 1, "ribbon__blush": 1},
                                       before["versions"], True, before["config_version"])
        order = self.purchase_for_gift()
        stock = self.store.product_detail(self.token, 1)["stock"]
        inventory = self.store.snapshot(self.gift_admin(), "admin")["components"]
        revision = self.store.feed.revision
        result = self.store.save_gift(self.token, order["id"], self.letter_payload())
        result = self.store.save_gift(self.token, order["id"], self.letter_payload(message="A new note", theme="ivory",
            petal="butter", wrap="parchment", ribbon="sage"), result["version"])
        self.assertEqual(self.store.product_detail(self.token, 1)["stock"], stock)
        self.assertEqual(self.store.snapshot(self.gift_admin(), "admin")["components"], inventory)
        self.assertEqual(self.store.feed.revision, revision)
        gift = self.store.public_gift(result["gift"]["id"])
        self.assertEqual((gift["petal"], gift["wrap"], gift["ribbon"]), ("sky", "kraft_paper", "blush"))
        self.assertEqual((gift["message"], gift["theme"]), ("A new note", "ivory"))

    def test_selecting_another_purchased_arrangement_uses_its_exact_finishes(self):
        self.store.change_cart(self.token, 1, 1, "sky", "kraft_paper", "blush")
        self.store.change_cart(self.token, 2, 1, "ivory", "twine_cord", "blue")
        order = self.store.checkout(self.token, uuid4().hex, self.store.snapshot(self.token, "user")["cart_quote"], "maya")
        result = self.store.save_gift(self.token, order["id"], self.letter_payload(selected_key="1", petal="rose", wrap="silk_bow", ribbon="sage"))
        self.assertEqual((result["gift"]["art"], result["gift"]["kind"]), ("daisy", "single"))
        self.assertEqual((result["gift"]["petal"], result["gift"]["wrap"], result["gift"]["ribbon"]), ("ivory", "twine_cord", "blue"))

    def test_simultaneous_gift_retries_produce_one_link_and_one_version(self):
        order = self.purchase_for_gift()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.store.save_gift(self.token, order["id"], self.letter_payload()), range(2)))
        self.assertEqual(results[0], results[1])
        self.assertEqual(results[0]["version"], 1)
