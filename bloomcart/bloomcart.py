"""Register the complete Python Reflex application."""
import reflex as rx
from bloomcart.frontend.pages import home,shop,cart,admin,order_history
from bloomcart.frontend.auth_pages import login,signup
from bloomcart.backend.state import AppState,STORE
from bloomcart.frontend.gift_pages import gift_editor,public_gift_page
from bloomcart.backend.gift_state import GiftState
from bloomcart.frontend.tab_session import TAB_BOOTSTRAP

STORE.initialize()


app=rx.App(stylesheets=["/styles.css"],
    head_components=[rx.el.script(TAB_BOOTSTRAP,id="bloomcart-tab-session"),
                     rx.el.meta(name="color-scheme",content="light"),
                     rx.el.meta(name="theme-color",content="#faf8f4"),rx.el.link(rel="icon",type="image/svg+xml",href=rx.asset("favicon.svg"))])
app.add_page(home,route="/",title="BloomCart | Binary blooms",on_load=AppState.load_home)
app.add_page(login,route="/login",title="Log in | BloomCart",on_load=AppState.load_login)
app.add_page(signup,route="/signup",title="Sign up | BloomCart",on_load=AppState.load_signup)
app.add_page(shop,route="/shop",title="The collection | BloomCart",on_load=AppState.load_shop)
app.add_page(cart,route="/cart",title="Your cart | BloomCart",on_load=AppState.load_cart)
app.add_page(order_history,route="/orders",title="My orders | BloomCart",on_load=AppState.load_orders)
app.add_page(admin,route="/admin",title="Inventory | BloomCart",on_load=AppState.load_admin)
app.add_page(gift_editor,route="/make-gift/[purchase_id]",title="Create a flower letter | BloomCart",
             on_load=GiftState.load_editor)
app.add_page(public_gift_page,route="/g/[gift_code]",title="A flower letter for you | BloomCart",
             on_load=GiftState.load_public,meta=[{"name":"robots","content":"noindex, nofollow, noarchive"}])
