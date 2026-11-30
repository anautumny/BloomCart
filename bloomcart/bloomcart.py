"""Register the complete Python Reflex application."""
import reflex as rx
from bloomcart.pages import home,shop,cart,admin,order_history
from bloomcart.auth_pages import login,signup,admin_login,account_setup,verify_email
from bloomcart.state import AppState,STORE
from bloomcart.gift_pages import gift_editor,public_gift_page
from bloomcart.gift_state import GiftState
from bloomcart.browser_session import session_api
import bloomcart.state as app_state

STORE.initialize()

def attach_session_api(api):
    bridge = session_api(lambda: app_state.STORE)
    bridge.mount("", api)
    return bridge

app=rx.App(stylesheets=["/styles.css"], api_transformer=attach_session_api,
    head_components=[rx.el.meta(name="color-scheme",content="light"),
                     rx.el.meta(name="theme-color",content="#faf8f4"),rx.el.link(rel="icon",type="image/svg+xml",href=rx.asset("favicon.svg"))])
app.add_page(home,route="/",title="BloomCart | Binary blooms",on_load=AppState.load_home)
app.add_page(login,route="/login",title="Log in | BloomCart",on_load=AppState.load_login)
app.add_page(signup,route="/signup",title="Sign up | BloomCart",on_load=AppState.load_signup)
app.add_page(account_setup,route="/account/setup",title="Finish account setup | BloomCart",on_load=AppState.load_account_setup)
app.add_page(verify_email,route="/verify-email",title="Confirm email | BloomCart",on_load=AppState.load_email_verification)
app.add_page(admin_login,route="/admin/login",title="Admin login | BloomCart",on_load=AppState.load_admin_login)
app.add_page(shop,route="/shop",title="The collection | BloomCart",on_load=AppState.load_shop)
app.add_page(cart,route="/cart",title="Your cart | BloomCart",on_load=AppState.load_cart)
app.add_page(order_history,route="/orders",title="My orders | BloomCart",on_load=AppState.load_orders)
app.add_page(admin,route="/admin",title="Inventory | BloomCart",on_load=AppState.load_admin)
app.add_page(gift_editor,route="/make-gift/[purchase_id]",title="Create a flower letter | BloomCart",
             on_load=GiftState.load_editor)
app.add_page(public_gift_page,route="/g/[gift_code]",title="A flower letter for you | BloomCart",
             on_load=GiftState.load_public,meta=[{"name":"robots","content":"noindex, nofollow, noarchive"}])
