"""Transport-level checks with independent Reflex clients and a temporary database."""
import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Timer
import unittest
from unittest.mock import patch
from uuid import uuid4

from starlette.testclient import TestClient
from bloomcart.backend.live import LIVE, ChangeFeed
from bloomcart.backend.persistence.sqlite_store import Store
import bloomcart.backend.state as state_module
from bloomcart.backend.state import AppState

class FeedTests(unittest.IsolatedAsyncioTestCase):
    async def test_cart_changes_only_wake_the_owner_and_global_notifications_still_work(self):
        feed = ChangeFeed()
        async with feed.subscribe({"user:alice", "catalog"}) as alice, feed.subscribe({"user:bob", "catalog"}) as bob, feed.subscribe({"admin"}) as admin:
            before = feed.revision
            feed.publish("user:alice")
            self.assertGreater(await feed.wait(alice, before, .01), before)
            self.assertEqual(await feed.wait(bob, before, .01), before)
            self.assertEqual(await feed.wait(admin, before, .01), before)
            feed.publish("catalog", "admin")
            self.assertEqual(await feed.wait(bob, before, .01), feed.revision)
            self.assertEqual(await feed.wait(admin, before, .01), feed.revision)
            current = feed.revision
            feed.publish()
            self.assertGreater(await feed.wait(alice, current, .01), current)

    async def test_commits_wake_subscribers_from_another_thread(self):
        feed=ChangeFeed()
        async with feed.subscribe() as subscription:
            previous=feed.revision
            waiter=asyncio.create_task(feed.wait(subscription,previous,2))
            await asyncio.to_thread(feed.publish)
            self.assertEqual(await asyncio.wait_for(waiter,1),previous+1)
        self.assertEqual(len(feed._listeners),0)

    async def test_already_published_revision_is_not_lost(self):
        feed=ChangeFeed()
        async with feed.subscribe() as subscription:
            previous=feed.revision
            feed.publish()
            self.assertEqual(await asyncio.wait_for(feed.wait(subscription,previous,2),1),previous+1)

class Peer:
    def __init__(self,ws):
        self.ws,self.values,self.frames=ws,{},[]
        self.redirects=[]
        self.states={}
        self.route="/login"

    def send(self,name,payload=None):
        self.ws.send_text("42/_event,"+json.dumps(["event",{
            "name":name,"payload":payload or {},
            "router_data":{"pathname":self.route,"asPath":self.route}}]))

    def start(self):
        assert self.ws.receive_text().startswith("0")
        self.ws.send_text("40/_event,"+json.dumps({"event":{
            "name":"reflex___state____state.hydrate_and_load","payload":{},
            "router_data":{"pathname":self.route,"asPath":self.route}}}))

    def until(self,predicate):
        timeout=Timer(8,self.ws.close)
        timeout.start()
        try:
            for _ in range(200):
                raw=self.ws.receive_text()
                self.frames.append(raw)
                if raw=="2":
                    self.ws.send_text("3")
                if not raw.startswith("42/_event,"): continue
                update=json.loads(raw[len("42/_event,"):])[1]
                if isinstance(update,str): update=json.loads(update)
                for name,values in update.get("delta",{}).items():
                    self.states.setdefault(name,{}).update({key.removesuffix("_rx_state_"):value for key,value in values.items()})
                    if name==AppState.get_full_name():
                        self.values.update({key.removesuffix("_rx_state_"):value for key,value in values.items()})
                # The browser enqueues these server-scheduled lifecycle events.
                for event in update.get("events",[]):
                    name=event.get("name","")
                    if name == "_redirect":
                        self.redirects.append(event.get("payload",{}).get("path"))
                    if name.endswith(".watch_changes") or name.endswith(".on_load_internal"):
                        self.send(name,event.get("payload",{}))
                if predicate(self.values): return
            raise AssertionError("Expected state update did not arrive.")
        finally: timeout.cancel()

    def action(self,name,payload=None):
        self.send(AppState.get_full_name()+"."+name,payload)

    def login(self,role):
        self.route="/login"
        self.action("load_login")
        self.until(lambda values:values.get("login_role")=="user")
        # Match browser FormData serialization, rather than bypassing the
        # frontend envelope with a plain dict. The form selects its handler.
        self.action("login",{"form_data":{
            "__reflex_form_data__": [
                ["email",role+"@bloomcart.local"],
                ["password","AdminBloom!2026" if role=="admin" else "UserBloom!2026"]]}})
        self.until(lambda values:values.get("role")==role and not values.get("signing_in",False))
        self.route="/admin" if role=="admin" else "/shop"
        self.action("load_admin" if role=="admin" else "load_shop")
        self.until(lambda values:values.get("ready") and not values.get("loading",False))

class ReflexTransportTests(unittest.TestCase):
    def test_refresh_reconnects_signed_in_tab_while_new_tab_starts_signed_out(self):
        with TemporaryDirectory() as directory:
            store = Store(Path(directory)/"refresh.sqlite3", LIVE)
            store.initialize()
            with patch.object(Store,"initialize"):
                from bloomcart.bloomcart import app
            token = uuid4().hex
            with patch.object(state_module,"STORE",store), TestClient(app(),base_url="http://localhost:8001") as client:
                def connect(routing):
                    return client.websocket_connect("ws://localhost:8001/_event/?EIO=4&transport=websocket&token="+routing,
                        headers={"origin":"http://localhost:3001","connection":"Upgrade","upgrade":"websocket"},
                        subprotocols=["0.11.0"])
                with connect(token) as ws:
                    first = Peer(ws); first.start(); first.until(lambda v:"login_role" in v)
                    first.action("login", {"form_data":{"__reflex_form_data__":[]}})
                    first.until(lambda v:len(v.get("login_errors",{}))==2)
                    first.login("user")
                with connect(token) as ws:
                    refreshed = Peer(ws); refreshed.route="/shop"; refreshed.start()
                    refreshed.until(lambda v:v.get("role")=="user")
                    refreshed.action("load_shop")
                    refreshed.until(lambda v:v.get("ready") and len(v.get("products",[]))>0)
                    self.assertNotIn("/",refreshed.redirects)
                    with connect(uuid4().hex) as new_ws:
                        new = Peer(new_ws); new.start(); new.until(lambda v:"login_role" in v)
                        new.route="/shop"; new.action("load_shop"); new.until(lambda v:"/" in new.redirects)
                        self.assertEqual(new.values.get("role",""),"")

    def test_new_tab_ignores_legacy_cookie_and_protected_links_return_home(self):
        with TemporaryDirectory() as directory:
            store = Store(Path(directory)/"tab-isolation.sqlite3", LIVE)
            store.initialize()
            with patch.object(Store,"initialize"):
                from bloomcart.bloomcart import app
            with patch.object(state_module,"STORE",store), TestClient(app(),base_url="http://localhost:8001") as client:
                def connect():
                    return client.websocket_connect("ws://localhost:8001/_event/?EIO=4&transport=websocket&token="+uuid4().hex,
                        headers={"origin":"http://localhost:3001","connection":"Upgrade","upgrade":"websocket"},
                        subprotocols=["0.11.0"])
                with connect() as first_ws:
                    first=Peer(first_ws)
                    first.start(); first.until(lambda values:"login_role" in values)
                    first.login("user")
                    legacy, _ = store.login("user@bloomcart.local","UserBloom!2026")
                    client.cookies.set("bloomcart_session",legacy,domain="localhost.local",path="/")
                    with connect() as second_ws:
                        second=Peer(second_ws)
                        second.start(); second.until(lambda values:"login_role" in values)
                        second.route="/shop"
                        second.action("load_shop")
                        second.until(lambda values:"/" in second.redirects)
                        self.assertEqual(second.values.get("role",""),"")
                        self.assertEqual(second.values.get("products",[]),[])
                    first.action("load_shop")
                    first.until(lambda values:values.get("role")=="user" and values.get("ready"))
                    first.redirects.clear()
                    first.route="/admin"
                    first.action("load_admin")
                    first.until(lambda values:"/shop" in first.redirects)
                    self.assertEqual(first.values.get("products",[]),[])

    def test_modal_and_cart_quantity_controls_and_buy_now_use_the_selected_quantity(self):
        with TemporaryDirectory() as directory:
            store=Store(Path(directory)/"modal-quantity.sqlite3",LIVE)
            store.initialize()
            with patch.object(Store,"initialize"):
                from bloomcart.bloomcart import app
            with patch.object(state_module,"STORE",store), TestClient(app(),base_url="http://localhost:8001") as client:
                with client.websocket_connect("/_event/?EIO=4&transport=websocket&token="+uuid4().hex,
                    headers={"origin":"http://localhost:3001","connection":"Upgrade","upgrade":"websocket"},
                    subprotocols=["0.11.0"]) as ws:
                    user=Peer(ws)
                    user.start(); user.until(lambda values:"login_role" in values)
                    user.login("user")
                    user.action("open_product",{"product_id":1})
                    user.until(lambda values:values.get("customizer_open") and not values.get("customizer_loading"))
                    user.action("change_arrangement_quantity",{"delta":1})
                    user.until(lambda values:values.get("arrangement_quantity")==2)
                    self.assertEqual(user.values["arrangement_total"],"\u20b11,098.00")
                    user.action("add_arrangement")
                    user.until(lambda values:values.get("cart_count")==2 and not values.get("adding_arrangement"))
                    line_id=user.values["cart"][0]["line_id"]
                    user.action("change_line",{"line_id":line_id,"delta":-1})
                    user.until(lambda values:values.get("cart_count")==1 and not values.get("busy_id"))
                    user.action("change_line",{"line_id":line_id,"delta":1})
                    user.until(lambda values:values.get("cart_count")==2 and not values.get("busy_id"))
                    user.action("open_product",{"product_id":2})
                    user.until(lambda values:values.get("customizer_open") and not values.get("customizer_loading"))
                    self.assertEqual(user.values["arrangement_quantity"],1)
                    user.action("change_arrangement_quantity",{"delta":1})
                    user.until(lambda values:values.get("arrangement_quantity")==2)
                    user.action("prepare_buy_now")
                    user.until(lambda values:values.get("buy_now_open") and not values.get("buying_now"))
                    self.assertEqual(user.values["direct_items"][0]["quantity"],2)
                    self.assertEqual(user.values["direct_total"],"\u20b1378.00")
                    user.action("set_direct_payment_method",{"value":"maya"})
                    user.action("confirm_buy_now")
                    user.until(lambda values:values.get("receipt_open") and not values.get("checking_out"))
                    self.assertEqual(user.values["cart_count"],2)
                    self.assertEqual(user.values["receipt"]["total"],"\u20b1378.00")

    def test_admin_live_search_updates_and_clearing_restores_products_without_submit(self):
        with TemporaryDirectory() as directory:
            store = Store(Path(directory) / "admin-search.sqlite3", LIVE)
            store.initialize()
            with patch.object(Store, "initialize"):
                from bloomcart.bloomcart import app
            with patch.object(state_module, "STORE", store), TestClient(app(), base_url="http://localhost:8001") as client:
                with client.websocket_connect("/_event/?EIO=4&transport=websocket&token=" + uuid4().hex,
                    headers={"origin": "http://localhost:3001", "connection": "Upgrade", "upgrade": "websocket"},
                    subprotocols=["0.11.0"]) as ws:
                    admin = Peer(ws)
                    admin.start(); admin.until(lambda v: "login_role" in v); admin.login("admin")
                    epoch = admin.values["search_reset_epoch"]
                    admin.action("search_catalog", {"value": "rose", "input_epoch": epoch})
                    admin.until(lambda v: v.get("search") == "rose" and not v.get("loading") and len(v.get("products", [])) == 1)
                    self.assertEqual(admin.values["products"][0]["name"], "Binary Rose Bouquet")
                    admin.action("search_catalog", {"value": "no matching flowers", "input_epoch": epoch})
                    admin.until(lambda v: v.get("search") == "no matching flowers" and not v.get("loading") and v.get("products") == [])
                    admin.action("search_catalog", {"value": "", "input_epoch": epoch})
                    admin.until(lambda v: v.get("search") == "" and not v.get("loading") and len(v.get("products", [])) == 8)
                    admin.action("logout")
                    admin.until(lambda v: v.get("role") == "" and not v.get("signing_out"))

    def test_direct_purchase_from_empty_cart_never_calls_add_to_cart(self):
        with TemporaryDirectory() as directory:
            store = Store(Path(directory) / "direct-empty-cart.sqlite3", LIVE)
            store.initialize()
            with patch.object(Store, "initialize"):
                from bloomcart.bloomcart import app
            with patch.object(state_module, "STORE", store), patch.object(store, "change_cart") as add_to_cart, \
                    TestClient(app(), base_url="http://localhost:8001") as client:
                with client.websocket_connect("/_event/?EIO=4&transport=websocket&token=" + uuid4().hex,
                    headers={"origin": "http://localhost:3001", "connection": "Upgrade", "upgrade": "websocket"},
                    subprotocols=["0.11.0"]) as ws:
                    user = Peer(ws)
                    user.start(); user.until(lambda v: "login_role" in v); user.login("user")
                    self.assertEqual(user.values["cart_count"], 0)
                    user.action("open_product", {"product_id": 3})
                    user.until(lambda v: v.get("customizer_open") and not v.get("customizer_loading"))
                    user.action("prepare_buy_now")
                    user.until(lambda v: v.get("buy_now_open") and v.get("buying_now"))
                    self.assertTrue(user.values["customizer_open"])
                    user.until(lambda v: v.get("buy_now_open") and not v.get("buying_now"))
                    self.assertTrue(user.values["direct_available"])
                    self.assertEqual(user.values["cart_count"], 0)
                    user.action("set_direct_payment_method", {"value": "maya"})
                    user.until(lambda v: v.get("direct_payment_method") == "maya")
                    user.action("confirm_buy_now")
                    user.until(lambda v: v.get("receipt_open") and not v.get("checking_out"))
                    self.assertEqual(user.values["cart_count"], 0)
                    self.assertEqual(user.values["receipt"]["total"], "₱429.00")
                    self.assertEqual(user.values["receipt"]["payment_method"], "maya")
                    self.assertTrue(user.values["payment_success"])
                    self.assertTrue(user.values["customizer_open"], "The purchase dialog stays mounted through the receipt.")
                    add_to_cart.assert_not_called()
                    with store.connection() as db:
                        self.assertEqual(db.execute("SELECT COUNT(*) FROM cart_items").fetchone()[0], 0)
                        self.assertEqual(db.execute("SELECT COUNT(*) FROM orders").fetchone()[0], 1)
                        self.assertEqual(db.execute("SELECT stock FROM products WHERE id=3").fetchone()[0], 23)
                    user.action("set_purchase_flow_open", {"value": False})
                    user.until(lambda v: not v.get("receipt_open"))
                    self.assertFalse(user.values["customizer_open"])
                    user.action("logout")
                    user.until(lambda v: v.get("role") == "" and not v.get("signing_out"))

    def test_buy_now_orders_only_the_selected_flower_and_keeps_cart_items(self):
        with TemporaryDirectory() as directory:
            store = Store(Path(directory) / "buy-now.sqlite3", LIVE)
            store.initialize()
            with patch.object(Store, "initialize"):
                from bloomcart.bloomcart import app
            with patch.object(state_module, "STORE", store), TestClient(app(), base_url="http://localhost:8001") as client:
                with client.websocket_connect("/_event/?EIO=4&transport=websocket&token=" + uuid4().hex,
                    headers={"origin": "http://localhost:3001", "connection": "Upgrade", "upgrade": "websocket"},
                    subprotocols=["0.11.0"]) as ws:
                    user = Peer(ws)
                    user.start(); user.until(lambda v: "login_role" in v); user.login("user")
                    user.action("set_search", {"value": "Daisy"})
                    user.action("search_catalog", {"value": "Rose"})
                    user.until(lambda v: v.get("search") == "Rose" and not v.get("loading") and len(v.get("products", [])) == 1)
                    self.assertEqual(user.values["products"][0]["name"], "Binary Rose Bouquet")
                    user.action("search_catalog", {"value": ""})
                    user.until(lambda v: v.get("search") == "" and not v.get("loading") and len(v.get("products", [])) == 8)
                    user.action("change_cart", {"product_id": 2, "delta": 1})
                    user.until(lambda v: v.get("cart_count") == 1 and not v.get("busy_id"))
                    user.action("open_product", {"product_id": 1})
                    user.until(lambda v: v.get("customizer_open") and not v.get("customizer_loading"))
                    self.assertEqual(user.values["direct_remaining"], 8)
                    self.assertEqual(user.values["selection_availability"], "8 available")
                    user.action("set_customizer_open", {"value": False})
                    user.until(lambda v: not v.get("customizer_open"))
                    user.action("open_product", {"product_id": 3})
                    user.until(lambda v: v.get("customizer_open") and not v.get("customizer_loading"))
                    user.action("set_petal_color", {"value": "ivory"})
                    user.action("set_wrap_style", {"value": "twine_cord"})
                    user.action("set_ribbon_color", {"value": "blush"})
                    user.until(lambda v: v.get("petal_color") == "ivory" and v.get("wrap_style") == "twine_cord" and v.get("ribbon_color") == "blush")
                    self.assertEqual(user.values["direct_remaining"], 24)
                    user.action("prepare_buy_now")
                    user.until(lambda v: v.get("buy_now_open") and not v.get("buying_now"))
                    self.assertEqual(user.values["direct_items"][0]["product_id"], 3)
                    self.assertEqual(user.values["direct_items"][0]["petal_color"], "ivory")
                    self.assertEqual(user.values["direct_items"][0]["wrap_style"], "twine_cord")
                    self.assertEqual(user.values["direct_items"][0]["ribbon_color"], "blush")
                    user.action("set_direct_payment_method", {"value": "gcash"})
                    user.until(lambda v: v.get("direct_payment_method") == "gcash")
                    user.action("confirm_buy_now")
                    user.until(lambda v: v.get("receipt_open") and not v.get("checking_out"))
                    self.assertFalse(user.values["buy_now_open"])
                    self.assertEqual(user.values["cart_count"], 1)
                    self.assertEqual(user.values["cart"][0]["product_id"], 2)
                    self.assertEqual(user.values["receipt"]["total"], "₱429.00")
                    self.assertIn("Rustic Twine", user.values["receipt"]["summary"])
                    self.assertIn("Blush tie", user.values["receipt"]["summary"])
                    for private in ("_auth_token", "_direct_quote", "_direct_request_key", "_direct_selection"):
                        self.assertNotIn(private, "\n".join(user.frames))
                    user.action("logout")
                    user.until(lambda v: v.get("role") == "" and not v.get("signing_out"))


    def test_user_checkout_pushes_admin_stock_and_order_without_refresh(self):
        with TemporaryDirectory() as directory:
            store=Store(Path(directory)/"transport.sqlite3",LIVE)
            store.initialize()
            # Import the app without initializing its normal demo database.
            with patch.object(Store,"initialize"):
                from bloomcart.bloomcart import app
            with patch.object(state_module,"STORE",store):
                with TestClient(app(),base_url="http://localhost:8001") as client:
                    def connect():
                        return client.websocket_connect(
                            "/_event/?EIO=4&transport=websocket&token="+uuid4().hex,
                            headers={"origin":"http://localhost:3001","connection":"Upgrade","upgrade":"websocket"},
                            subprotocols=["0.11.0"])
                    with connect() as admin_ws,connect() as user_ws:
                        admin,user=Peer(admin_ws),Peer(user_ws)
                        admin.start(); admin.until(lambda values:"login_role" in values)
                        user.start(); user.until(lambda values:"login_role" in values)
                        admin.login("admin"); user.login("user")
                        self.assertEqual(admin.values["products"][0]["stock"],8)
                        user.action("open_product",{"product_id":1})
                        user.until(lambda values:values.get("customizer_open") and not values.get("customizer_loading",False))
                        user.action("set_petal_color",{"value":"sky"})
                        user.action("set_wrap_style",{"value":"kraft_paper"})
                        user.action("set_ribbon_color",{"value":"blush"})
                        user.action("add_arrangement")
                        user.until(lambda values:values.get("cart_count")==1 and not values.get("adding_arrangement",False))
                        self.assertEqual(user.values["cart"][0]["petal_color"],"sky")
                        self.assertEqual(user.values["cart"][0]["wrap_style"],"kraft_paper")
                        user.action("change_cart",{"product_id":2,"delta":1})
                        user.until(lambda values:values.get("cart_count")==2 and not values.get("busy_id"))
                        self.assertEqual(user.values["selected_cart_count"],0)
                        user.action("set_cart_selected",{"line_id":user.values["cart"][0]["line_id"],"value":True})
                        user.until(lambda values:values.get("selected_cart_count")==1)
                        self.assertEqual(user.values["selected_cart_total"],"\u20b1549.00")
                        user.action("set_payment_method",{"value":"gcash"})
                        user.action("checkout")
                        user.until(lambda values:values.get("receipt_open") and not values.get("checking_out",False))
                        # No event is sent to the admin here: its watcher must push the change.
                        admin.until(lambda values:values.get("order_count")==1 and values["products"][0]["stock"]==7)
                        self.assertEqual(user.values["cart_count"],1)
                        self.assertEqual(user.values["cart"][0]["product_id"],2)
                        self.assertEqual(user.values["selected_cart_count"],0)
                        self.assertEqual(admin.values["products"][1]["stock"],4)
                        self.assertEqual(admin.values["orders"][0]["total"],"\u20b1549.00")
                        self.assertIn("Powder blue / Florist Kraft Wrap / Blush tie",admin.values["orders"][0]["summary"])
                        purchased_id = user.values["receipt"]["id"]
                        user.route = "/orders"
                        user.action("load_orders")
                        user.until(lambda values:values.get("ready") and values.get("history_total")==1)
                        self.assertEqual(user.values["my_orders"][0]["id"], purchased_id)
                        user.action("open_order_receipt", {"order_id": purchased_id})
                        user.until(lambda values:values.get("receipt_open") and values.get("opening_order_id")==0)
                        self.assertEqual(user.values["receipt"]["total"], "\u20b1549.00")
                        self.assertEqual(user.values["receipt"]["payment_method"], "gcash")
                        from bloomcart.backend.gift_state import GiftState
                        gift_name=GiftState.get_full_name()
                        user.route=f"/make-gift/{purchased_id}"
                        user.send(gift_name+".load_editor")
                        user.until(lambda _:user.states.get(gift_name,{}).get("editor_ready"))
                        user.send(gift_name+".save_letter",{"form_data":{"sender":"Ava","recipient":"Sam",
                            "title":"A small thank you","message":"A flower for your little wins."}})
                        user.until(lambda _:bool(user.states.get(gift_name,{}).get("share_url")))
                        share_code=user.states[gift_name]["share_url"].rsplit("/",1)[-1]
                        with connect() as guest_ws:
                            guest=Peer(guest_ws)
                            guest.route=f"/g/{share_code}"
                            guest.start(); guest.until(lambda values:"login_role" in values)
                            guest.send(gift_name+".load_public")
                            guest.until(lambda _:guest.states.get(gift_name,{}).get("public_ready"))
                            self.assertEqual(guest.values.get("role",""),"")
                            received=guest.states[gift_name]["received"]
                            self.assertEqual(received["message"],"A flower for your little wins.")
                            self.assertEqual(received["flower_name"],"Binary Rose Bouquet")
                            for private in ("order_id","owner_id","total_cents","email"):
                                self.assertNotIn(private,received)
                        transcript="\n".join(admin.frames+user.frames)
                        for secret in ("AdminBloom!2026","UserBloom!2026","_auth_token","_cart_quote"):
                            self.assertNotIn(secret,transcript)
                        # Re-entering a protected view keeps the existing server session.
                        user.route = "/shop"
                        user.action("load_shop")
                        user.until(lambda values:values.get("loading",False))
                        user.until(lambda values:values.get("ready") and not values.get("loading",False))
                        self.assertEqual(user.values["role"],"user")
                        # A forged admin event from the user's connection cannot write.
                        user.action("new_product")
                        user.until(lambda values:values.get("form_open",False))
                        user.action("save_product",{"form_data":{
                            "name":"Unauthorized","category":"Test","description":"","price":"1","stock":"1"}})
                        user.until(lambda values:values.get("form_saving",False))
                        user.until(lambda values:not values.get("form_saving",False))
                        with store.connection() as db:
                            self.assertEqual(db.execute("SELECT COUNT(*) FROM products").fetchone()[0],8)
                        for peer in (user,admin):
                            peer.action("logout")
                            peer.until(lambda values:values.get("role")=="" and not values.get("signing_out",False))

if __name__=="__main__": unittest.main()
