"""Typed presentation state; credentials and session keys are never public State."""
import asyncio
from secrets import token_hex
from hashlib import sha256

import reflex as rx

from bloomcart.art_catalog import (FLOWERS, COLORS, WRAPS, RIBBON_COLORS, DEFAULT_COLORS, ARRANGEMENTS,
                                  arrangement_kind, bouquet_image, wrap_image)
from bloomcart.inventory import COMPONENTS, ComponentField, demand, requirements
from bloomcart.live import LIVE
from bloomcart.backend import create_store
from bloomcart.browser_session import read_cookie, session_script
from bloomcart.settings import BACKEND
from bloomcart.store import (ProductView, CartLine, OrderView, Unauthorized, Forbidden,
                             Conflict, StorageUnavailable, ValidationError, LoginLimited, EmailVerificationRequired,
                             selected_cart_summary, money)

STORE = create_store()
EMPTY_ORDER: OrderView = {"id":0,"reference":"","customer":"","total":"","summary":"","placed":"",
                         "payment_method":"demo","payment_label":"Demo checkout","payment_status":""}

EMPTY_PRODUCT: ProductView = {"id":0,"name":"","category":"","description":"","price":"","price_input":"",
    "stock":0,"status":"","status_key":"out","art":"rose","image":"","archived":False,"version":0,"default_color":"rose","arrangement_kind":"bouquet","contents":"7 flower stems"}

class AppState(rx.State):
    selected_product: ProductView = dict(EMPTY_PRODUCT)
    customizer_open: bool = False
    customizer_loading: bool = False
    customizer_error: str = ""
    adding_arrangement: bool = False
    buying_now: bool = False
    buy_now_open: bool = False
    buy_now_error: str = ""
    purchase_epoch: int = 0
    direct_review_revision: int = 0
    direct_items: list[CartLine] = []
    direct_total: str = "₱0.00"
    direct_available: bool = False
    direct_payment_method: str = ""
    _direct_selection: dict = {}
    _direct_quote: str = ""
    _direct_request_key: str = ""
    petal_color: str = "rose"
    wrap_style: str = "silk_bow"
    ribbon_color: str = "blue"
    _selected_product_id: int = 0
    ready: bool = False
    loading: bool = False
    role: str = ""
    user_name: str = ""
    login_email: str = ""
    login_role: str = "user"
    login_error: str = ""
    signing_in: bool = False
    signing_out: bool = False
    signup_name: str = ""
    signup_email: str = ""
    signup_username: str = ""
    google_setup_email: str = ""
    google_setup_username: str = ""
    google_password_required: bool = True
    google_setup_error: str = ""
    google_setup_errors: dict[str, str] = {}
    completing_google: bool = False
    verification_email: str = ""
    verification_sent: bool = False
    verification_error: str = ""
    verification_notice: str = ""
    checking_verification: bool = False
    resending_verification: bool = False
    signup_error: str = ""
    signup_errors: dict[str, str] = {}
    signing_up: bool = False
    checking_home: bool = False
    home_error: str = ""
    products: list[ProductView] = []
    cart: list[CartLine] = []
    orders: list[OrderView] = []
    my_orders: list[OrderView] = []
    history_total: int = 0
    opening_order_id: int = 0
    cart_count: int = 0
    cart_total: str = "\u20b10.00"
    selected_cart_ids: list[int] = []
    selected_cart_count: int = 0
    selected_cart_total: str = "\u20b10.00"
    selected_checkout_allowed: bool = False
    checkout_allowed: bool = False
    checking_out: bool = False
    payment_method: str = ""
    payment_error: str = ""
    payment_success: bool = False
    search: str = ""
    search_reset_epoch: int = 0
    _search_pending: bool = False
    _last_search_signature: tuple = ()
    category_filter: str = ""
    sort_order: str = "featured"
    categories: list[str] = []
    archived_view: bool = False
    page: int = 1
    pages: int = 1
    total_products: int = 0
    active_products: int = 0
    total_units: int = 0
    low_products: int = 0
    order_count: int = 0
    admin_section: str = "products"
    admin_sidebar_minimized: bool = False
    component_tracking: bool = False
    component_quantities: dict[str, int] = {}
    component_versions: dict[str, int] = {}
    component_config_version: int = 0
    component_group: str = "flowers"
    component_flower: str = "rose"
    component_entries: dict[str, str] = {}
    component_tracking_edit: bool = False
    component_dirty: bool = False
    component_saving: bool = False
    component_error: str = ""
    _component_original: dict[str, int] = {}
    _component_edit_versions: dict[str, int] = {}
    _component_edit_config: int = 0
    busy_id: int = 0
    error: str = ""
    sync_error: str = ""
    notice: str = ""
    form_open: bool = False
    form_saving: bool = False
    discard_product_open: bool = False
    _initial_product: list[str] = []
    form_title: str = "Add a product"
    form_error: str = ""
    field_errors: dict[str,str] = {}
    edit_name: str = ""
    edit_category: str = "Bouquets"
    edit_description: str = ""
    edit_price: str = ""
    edit_stock: str = "0"
    edit_art: str = "rose"
    receipt_open: bool = False
    receipt: OrderView = dict(EMPTY_ORDER)
    last_order_id: int = 0
    _auth_token: str = ""
    _cookie_connection: str = ""
    _google_id_token: str = ""
    _google_role: str = "user"
    _verification_id_token: str = ""
    _verification_role: str = "user"
    _user_id: str = ""
    _last_feed_revision: int = -1
    _view: str = ""
    _generation: int = 0
    _watching_generation: int = -1
    _editing_id: int = 0
    _editing_version: int = 0
    _cart_quote: str = ""
    _checkout_key: str = ""
    _selected_cart_quote: str = ""

    def _clear_view(self):
        self.purchase_epoch += 1
        self._search_pending = False
        self._last_search_signature = ()
        self.buying_now = self.buy_now_open = False
        self.direct_items, self._direct_selection = [], {}
        self.direct_total, self.direct_available = "₱0.00", False
        self._direct_quote = self._direct_request_key = self.direct_payment_method = self.buy_now_error = ""
        self.discard_product_open = False
        self.customizer_open = False
        self.customizer_error = ""
        self.selected_product = dict(EMPTY_PRODUCT)
        self._selected_product_id = 0
        self.ready = self.loading = False
        self.products, self.cart, self.orders = [],[],[]
        self.my_orders, self.history_total, self.opening_order_id = [], 0, 0
        self.categories = []
        self.role = self.user_name = self.error = self.notice = self.sync_error = ""
        self.cart_count = self.total_products = self.active_products = self.total_units = self.low_products = self.order_count = 0
        self.cart_total, self.checkout_allowed = "\u20b10.00",False
        self.selected_cart_ids, self.selected_cart_count = [], 0
        self.selected_cart_total, self.selected_checkout_allowed = money(0), False
        self._selected_cart_quote = ""
        self.busy_id = 0
        self.form_open = self.receipt_open = False
        self.receipt = dict(EMPTY_ORDER)
        self.last_order_id = 0
        self.payment_method, self.payment_error, self.payment_success = "", "", False
        self._user_id = ""
        self.component_quantities, self.component_versions, self.component_entries = {}, {}, {}
        self.component_tracking = self.component_tracking_edit = self.component_dirty = False
        self.component_error = ""
        self._component_original, self._component_edit_versions = {}, {}
        self._cart_quote = self._checkout_key = ""
        self._generation += 1

    def _apply(self, snapshot: dict):
        identity = snapshot["identity"]
        self._user_id = str(identity.id)
        self.role, self.user_name = identity.role, identity.name
        self.products = snapshot["products"]
        self.page, self.pages, self.total_products = snapshot["page"],snapshot["pages"],snapshot["total"]
        inventory = snapshot.get("components", {"enabled": False, "quantities": {}, "versions": {}, "config_version": 0})
        self.component_tracking, self.component_quantities = inventory["enabled"], inventory["quantities"]
        self.component_versions, self.component_config_version = inventory["versions"], inventory["config_version"]
        if identity.role == "admin" and not self.component_dirty:
            self.component_entries = {key: str(inventory["quantities"].get(key, 0)) for key in COMPONENTS}
            self.component_tracking_edit = inventory["enabled"]
        if identity.role=="admin":
            self.orders = snapshot["orders"]
            self.active_products,self.total_units = snapshot["active_products"],snapshot["total_units"]
            self.low_products,self.order_count = snapshot["low_products"],snapshot["order_count"]
        else:
            self.categories = snapshot["categories"]
            self.cart,self.cart_total,self.cart_count = snapshot["cart"],snapshot["cart_total"],snapshot["cart_count"]
            self._cart_quote = snapshot["cart_quote"]
            self.checkout_allowed,self.last_order_id = snapshot["checkout_allowed"],snapshot["last_order_id"]
            self._sync_cart_selection()
            if self.customizer_open and self._selected_product_id:
                selected = snapshot.get("selected_product")
                self.selected_product = selected if selected else {**self.selected_product,"archived":True,"stock":0}
        self.ready = True
        self.sync_error = ""

    def _restore_browser_session(self):
        connection = self.router.session.session_id
        if connection and connection != self._cookie_connection:
            self._cookie_connection = connection
            self._auth_token = read_cookie(self.router.headers.cookie)

    def _remember_session(self):
        self._cookie_connection = self.router.session.session_id
        return rx.call_script(session_script(self._auth_token), callback=AppState.session_persisted)

    @rx.event
    def session_persisted(self, saved: bool):
        if saved is True and self._auth_token:
            return rx.redirect("/admin" if self.role == "admin" else "/shop", replace=True)
        self.login_error = self.signup_error = "We couldn't save your login in this browser. Please sign in again."

    @rx.event
    def session_cleared(self, cleared: bool):
        return rx.redirect("/login", replace=True)

    def _search_signature(self):
        return (self._generation, self._view, self.page, self.search, self.archived_view, self.category_filter, self.sort_order)

    async def _refresh(self):
        self._restore_browser_session()
        revision = LIVE.revision
        if self._view == "orders":
            snapshot = await asyncio.wait_for(asyncio.to_thread(STORE.order_history, self._auth_token, self.page), 8)
            identity = snapshot["identity"]
            self._user_id = str(identity.id)
            self.role, self.user_name = identity.role, identity.name
            self.my_orders, self.history_total = snapshot["orders"], snapshot["total"]
            self.page, self.pages, self.cart_count = snapshot["page"], snapshot["pages"], snapshot["cart_count"]
            self.ready, self.sync_error = True, ""
            self._last_feed_revision = revision
            return
        signature = self._search_signature()
        snapshot = await asyncio.wait_for(asyncio.to_thread(
            STORE.snapshot,self._auth_token,self._view,self.page,self.search,self.archived_view,self._selected_product_id,self.category_filter,self.sort_order),8)
        if signature != self._search_signature():
            return
        self._apply(snapshot)
        self._last_search_signature = self._search_signature()
        self._last_feed_revision = revision

    def _signed_out(self):
        self._auth_token, self._view = "",""
        self._clear_view()
        self.login_email = ""
        self.signup_name = self.signup_email = self.signup_error = ""
        self.signup_username = ""
        self._clear_google_setup()
        self._clear_email_verification()
        self.signup_errors = {}
        self.form_error, self.field_errors = "", {}
        self.edit_name = self.edit_category = self.edit_description = ""
        self.edit_price = self.edit_stock = self.edit_art = ""
        self._editing_id = self._editing_version = 0

    async def _denied(self, error):
        if isinstance(error,Forbidden):
            try:
                identity = await asyncio.to_thread(STORE.whoami,self._auth_token)
                return rx.redirect("/admin" if identity.role=="admin" else "/shop",replace=True)
            except (Unauthorized,StorageUnavailable):
                pass
        self._signed_out()
        self.login_error = "Please log in to continue."
        return rx.redirect("/login",replace=True)

    @rx.event
    def set_login_role(self, value: str):
        if isinstance(value,str) and value in {"admin","user"} and not self.signing_in:
            self.login_role,self.login_error = value,""

    @rx.event
    def set_login_email(self, value: str):
        if isinstance(value,str) and len(value)<=254:
            self.login_email=value

    @rx.event
    async def login(self, form_data: dict):
        async for event in self._password_login(form_data, "user"):
            yield event

    @rx.event
    async def login_admin(self, form_data: dict):
        async for event in self._password_login(form_data, "admin"):
            yield event

    async def _password_login(self, form_data: dict, desired: str):
        if self.signing_in or self.signing_up: return
        self.signing_in,self.login_error = True,""
        email = form_data.get("email","") if isinstance(form_data,dict) else ""
        password = form_data.get("password","") if isinstance(form_data,dict) else ""
        # The form's handler selects the workspace, independently of a delayed
        # page-load event. Store.login still verifies the database-owned role.
        self.login_role = desired
        self.login_email = email[:254] if isinstance(email,str) else ""
        yield
        yield rx.set_value("login-password", "")
        try:
            token,identity = await asyncio.to_thread(STORE.login,email,password,desired)
        except EmailVerificationRequired as pending:
            self._begin_email_verification(pending)
            yield rx.redirect("/verify-email", replace=True)
        except LoginLimited:
            self.login_error="Too many attempts. Please wait and try again."
        except Unauthorized:
            self.login_error="Check your email or username and password for this login."
        except StorageUnavailable:
            self.login_error="Sign-in is temporarily unavailable. Please try again."
        else:
            self._clear_view()
            self._auth_token,self.role,self.user_name = token,identity.role,identity.name
            yield self._remember_session()
        finally:
            # The password was transient form data, never a Reflex state variable.
            password = ""
            self.signing_in=False

    @rx.event
    async def load_home(self):
        self._restore_browser_session()
        self._view = ""
        self._clear_view()
        self.home_error = ""
        if not self._auth_token:
            return
        self.checking_home = True
        yield
        try:
            identity = await asyncio.wait_for(asyncio.to_thread(STORE.whoami, self._auth_token), 8)
        except Unauthorized:
            self._signed_out()
        except (StorageUnavailable, TimeoutError):
            self.home_error = "We couldn't check your session. Please retry."
        else:
            self.role, self.user_name = identity.role, identity.name
        finally:
            self.checking_home = False

    async def _auth_entry(self, role: str):
        self._restore_browser_session()
        self._clear_google_setup()
        self._clear_email_verification()
        self._view = ""
        self._clear_view()
        self.login_role, self.login_error = role, ""
        if not self._auth_token:
            return
        try:
            identity = await asyncio.to_thread(STORE.whoami, self._auth_token)
        except Unauthorized:
            self._auth_token = ""
        except StorageUnavailable:
            self.login_error = "We couldn't check your session. Try logging in."
        else:
            yield rx.redirect("/admin" if identity.role == "admin" else "/shop", replace=True)

    @rx.event
    async def load_login(self):
        async for event in self._auth_entry("user"):
            yield event

    @rx.event
    async def load_admin_login(self):
        async for event in self._auth_entry("admin"):
            yield event

    @rx.event
    async def load_signup(self):
        self.signup_error, self.signup_errors = "", {}
        async for event in self._auth_entry("user"):
            yield event

    @rx.event
    def set_signup_name(self, value: str):
        if isinstance(value, str):
            self.signup_name = value[:80]

    @rx.event
    def set_signup_email(self, value: str):
        if isinstance(value, str):
            self.signup_email = value[:254]

    @rx.event
    def set_signup_username(self, value: str):
        if isinstance(value, str):
            self.signup_username = value[:24]

    def _clear_google_setup(self):
        self._google_id_token = ""
        self.google_setup_email = self.google_setup_username = self.google_setup_error = ""
        self.google_setup_errors = {}
        self.google_password_required = True

    def _clear_email_verification(self):
        self._verification_id_token = ""
        self.verification_email = self.verification_error = self.verification_notice = ""
        self.verification_sent = False

    def _begin_email_verification(self, pending):
        self._auth_token = ""
        self._view = ""
        self._clear_view()
        self._clear_google_setup()
        self._clear_email_verification()
        self._verification_id_token, self._verification_role = pending.id_token, pending.role
        self.verification_email, self.verification_sent = pending.email, pending.sent
        self.login_email = pending.email

    @rx.event
    def load_email_verification(self):
        if not self._verification_id_token:
            return rx.redirect("/login", replace=True)

    @rx.event
    def cancel_email_verification(self):
        self._clear_email_verification()
        return rx.redirect("/login", replace=True)

    @rx.event
    async def resend_verification_email(self):
        if self.resending_verification or self.checking_verification:
            return
        if not self._verification_id_token or BACKEND != "firebase":
            yield rx.redirect("/login", replace=True)
            return
        self.resending_verification, self.verification_error, self.verification_notice = True, "", ""
        yield
        try:
            sent = await asyncio.to_thread(STORE.request_email_verification,
                self._verification_id_token, self._verification_role)
        except LoginLimited:
            self.verification_error = "Please wait at least one minute before requesting another email."
        except Unauthorized:
            self.verification_error = "This verification session expired. Return to login and sign in again."
        except StorageUnavailable:
            self.verification_error = "We couldn't send the email. Please wait a minute and retry."
        else:
            if sent:
                self.verification_sent = True
                self.verification_notice = "Verification email sent. Check your inbox and spam folder."
            else:
                self.verification_notice = "Your email is confirmed. Select I've confirmed my email to continue."
        finally:
            self.resending_verification = False

    @rx.event
    async def check_email_verification(self):
        if self.checking_verification or self.resending_verification:
            return
        if not self._verification_id_token or BACKEND != "firebase":
            yield rx.redirect("/login", replace=True)
            return
        self.checking_verification, self.verification_error, self.verification_notice = True, "", ""
        yield
        try:
            token, identity = await asyncio.to_thread(STORE.finish_email_verification,
                self._verification_id_token, self._verification_role)
        except EmailVerificationRequired:
            self.verification_error = "Your email isn't confirmed yet. Open the link in your verification email first."
        except Unauthorized:
            self.verification_error = "This verification session expired. Return to login and sign in again."
        except StorageUnavailable:
            self.verification_error = "We couldn't check your email. Please try again."
        else:
            self._clear_email_verification()
            self._clear_view()
            self._auth_token, self.role, self.user_name = token, identity.role, identity.name
            self.signup_name = self.signup_email = self.signup_username = ""
            yield self._remember_session()
        finally:
            self.checking_verification = False

    @rx.event
    async def google_authenticated(self, result: dict):
        if self.signing_in or self.signing_up or self.completing_google:
            return
        if BACKEND != "firebase":
            self.login_error = "Google sign-in requires Firebase mode."
            return
        id_token = result.get("id_token", "") if isinstance(result, dict) else ""
        self.signing_in, self.login_error, self.signup_error = True, "", ""
        self._clear_google_setup()
        yield
        try:
            token, identity, needs_setup, needs_password = await asyncio.to_thread(
                STORE.google_login, id_token, self.login_role)
        except Unauthorized:
            self.login_error = self.signup_error = "Google sign-in couldn't verify this account for this login. Try again."
        except (StorageUnavailable, LoginLimited):
            self.login_error = self.signup_error = "Google sign-in is temporarily unavailable. Please try again."
        else:
            self._clear_view()
            if needs_setup:
                self._auth_token = ""
                self._google_id_token, self._google_role = id_token, identity.role
                self.google_setup_email = identity.email
                self.google_setup_username = identity.username
                self.google_password_required = needs_password
                yield rx.redirect("/account/setup", replace=True)
            else:
                self._auth_token, self.role, self.user_name = token, identity.role, identity.name
                yield self._remember_session()
        finally:
            id_token = ""
            self.signing_in = False

    @rx.event
    def load_account_setup(self):
        if not self._google_id_token:
            return rx.redirect("/login", replace=True)

    @rx.event
    def set_google_setup_username(self, value: str):
        if isinstance(value, str):
            self.google_setup_username = value[:24]

    @rx.event
    def cancel_google_setup(self):
        self._clear_google_setup()
        return rx.redirect("/login", replace=True)

    @rx.event
    async def complete_google_setup(self, form_data: dict):
        if self.completing_google:
            return
        if not self._google_id_token or BACKEND != "firebase":
            yield rx.redirect("/login", replace=True)
            return
        self.completing_google, self.google_setup_error, self.google_setup_errors = True, "", {}
        payload = form_data if isinstance(form_data, dict) else {}
        username = payload.get("username", "")
        self.google_setup_username = username[:24] if isinstance(username, str) else ""
        yield
        if self.google_password_required:
            yield rx.set_value("google-password", "")
            yield rx.set_value("google-password-confirmation", "")
        try:
            token, identity = await asyncio.to_thread(STORE.complete_google_signup,
                self._google_id_token, self._google_role, payload)
        except ValidationError as error:
            self.google_setup_errors = error.errors
            self.google_setup_error = "Check the highlighted fields."
        except Unauthorized:
            self._clear_google_setup()
            self.login_error = "Your Google setup session expired. Continue with Google again."
            yield rx.redirect("/login", replace=True)
        except (StorageUnavailable, LoginLimited):
            self.google_setup_error = "We couldn't finish setup. Retry, or continue with Google again if needed."
        else:
            self._clear_view()
            self._clear_google_setup()
            self._auth_token, self.role, self.user_name = token, identity.role, identity.name
            yield self._remember_session()
        finally:
            payload = {}
            self.completing_google = False

    @rx.event
    async def register(self, form_data: dict):
        if self.signing_up or self.signing_in:
            return
        self.signing_up, self.signup_error, self.signup_errors = True, "", {}
        payload = form_data if isinstance(form_data, dict) else {}
        name, email = payload.get("name", ""), payload.get("email", "")
        self.signup_name = name[:80] if isinstance(name, str) else ""
        self.signup_email = email[:254] if isinstance(email, str) else ""
        username = payload.get("username", "")
        self.signup_username = username[:24] if isinstance(username, str) else ""
        yield
        yield rx.set_value("signup-password", "")
        yield rx.set_value("signup-password-confirmation", "")
        try:
            token, identity = await asyncio.to_thread(STORE.register, payload)
        except EmailVerificationRequired as pending:
            self._begin_email_verification(pending)
            yield rx.redirect("/verify-email", replace=True)
        except ValidationError as error:
            self.signup_errors = error.errors
            self.signup_error = "Check the highlighted fields."
        except LoginLimited:
            self.signup_error = "Too many attempts. Please wait before trying again."
        except StorageUnavailable:
            self.signup_error = "We couldn't finish signup. Try logging in if your account was created, or retry signup."
        else:
            self._clear_view()
            self._auth_token, self.role, self.user_name = token, identity.role, identity.name
            self.signup_name = self.signup_email = self.signup_username = ""
            yield self._remember_session()
        finally:
            payload = {}
            self.signing_up = False

    async def _load_view(self, view: str):
        self._clear_view()
        self._view,self.page,self.search,self.archived_view = view,1,"",False
        self.search_reset_epoch += 1
        self.category_filter,self.sort_order = "","featured"
        self.loading=True
        generation=self._generation
        yield
        try:
            await self._refresh()
        except (Unauthorized,Forbidden) as error:
            yield await self._denied(error)
            return
        except (StorageUnavailable,TimeoutError):
            self.error="We couldn't load this workspace. Please try again."
        finally:
            self.loading=False
        if self.ready and generation==self._generation:
            yield AppState.watch_changes(generation)

    @rx.event
    async def load_shop(self):
        async for event in self._load_view("user"): yield event

    @rx.event
    async def load_admin(self):
        async for event in self._load_view("admin"): yield event

    @rx.event
    async def load_cart(self):
        async for event in self._load_view("user"): yield event

    @rx.event
    async def load_orders(self):
        async for event in self._load_view("orders"): yield event

    @rx.event
    def stop_on_leave(self):
        # Ignore React StrictMode's effect cleanup while the page is still active.
        if self.router.url.path.rstrip("/") not in {"/shop","/cart","/orders","/admin"}:
            self._view=""
            self._clear_view()

    @rx.event(background=True)
    async def watch_changes(self, generation: int):
        async with self:
            if generation!=self._generation or generation==self._watching_generation or not self._auth_token:
                return
            self._watching_generation=generation
            topics = {"admin"} if self.role == "admin" else {f"user:{self._user_id}"}
            topics.add("session:" + sha256(self._auth_token.encode()).hexdigest())
            if self.role == "user" and self._view != "orders":
                topics.add("catalog")
            interval = getattr(STORE, "refresh_interval", 15)
            previous = self._last_feed_revision
        try:
            async with LIVE.subscribe(topics) as subscriber:
                revision=previous
                while True:
                    revision=await LIVE.wait(subscriber,revision,timeout=interval)
                    redirect=None
                    async with self:
                        if generation!=self._generation or not self._view:
                            return
                        try:
                            await self._refresh()
                        except (Unauthorized,Forbidden) as error:
                            redirect=await self._denied(error)
                        except (StorageUnavailable,TimeoutError):
                            self.sync_error="Live updates are interrupted. Retry to reconnect."
                    if redirect is not None:
                        yield redirect
                        return
        finally:
            async with self:
                if self._watching_generation==generation:
                    self._watching_generation=-1

    @rx.event
    async def retry(self):
        if self.loading: return
        self.loading,self.error=True,""
        yield
        try:
            while True:
                self._search_pending = False
                try:
                    await self._refresh()
                except (Unauthorized,Forbidden) as error:
                    yield await self._denied(error)
                    break
                except (StorageUnavailable,TimeoutError):
                    self.error="We couldn't refresh this view. Please try again."
                    break
                if not self._search_pending:
                    break
        finally:
            self.loading=False
        if self.ready:
            yield AppState.watch_changes(self._generation)

    @rx.event
    async def logout(self):
        if self.signing_out: return
        token = self._auth_token
        self.signing_out=True
        yield
        try:
            await asyncio.to_thread(STORE.logout,token)
        except StorageUnavailable:
            self.error="We couldn't log you out. Please try again."
        else:
            clear_cookie = rx.call_script(session_script(token, clear=True), callback=AppState.session_cleared)
            self._signed_out()
            self.login_error=""
            yield clear_cookie
        finally:
            self.signing_out=False

    @rx.event
    async def search_catalog(self, value: str, input_epoch: int = -1):
        if not isinstance(value, str) or type(input_epoch) is not int:
            return
        if input_epoch != -1 and input_epoch != self.search_reset_epoch:
            return
        path = self.router.url.path.rstrip("/")
        if path and path not in {"/shop", "/admin"}:
            return
        view = {"/shop": "user", "/admin": "admin"}.get(path, self._view)
        if view not in {"user", "admin"}:
            return
        query = value[:100]
        self._view, self.search, self.page = view, query, 1
        if self._search_signature() == self._last_search_signature and self.ready and not self.error:
            return
        if self.loading:
            self._search_pending = True
            return
        async for event in self.retry():
            yield event

    @rx.event
    async def set_search(self, value: str):
        # Keep already-open clients working while the native field update loads.
        async for event in self.search_catalog(value):
            yield event

    @rx.event
    async def filter_category(self, value: str):
        if self.loading or not isinstance(value,str) or len(value)>40:
            return
        self.category_filter,self.page = value,1
        async for event in self.retry():
            yield event

    @rx.event
    async def set_sort_order(self, value: str):
        if self.loading or not isinstance(value,str) or value not in {"featured","price_low","price_high","name"}:
            return
        self.sort_order,self.page = value,1
        async for event in self.retry():
            yield event

    @rx.event
    async def clear_catalog(self):
        if self.loading:
            return
        self.search,self.category_filter,self.sort_order,self.page = "","","featured",1
        self.search_reset_epoch += 1
        async for event in self.retry():
            yield event

    @rx.event
    async def set_archived_view(self, value: bool):
        if self.loading or self.form_saving: return
        self.archived_view,self.page=value,1
        async for event in self.retry(): yield event

    @rx.event
    async def turn_page(self, delta: int):
        if self.loading or delta not in {-1,1}: return
        self.page=min(max(1,self.page+delta),self.pages)
        async for event in self.retry(): yield event

    @rx.var
    def preview_bouquet(self) -> str:
        return bouquet_image(self.selected_product["art"], self.petal_color, self.selected_product["arrangement_kind"])

    @rx.var
    def preview_wrap(self) -> str:
        return wrap_image(self.wrap_style, self.ribbon_color, self.selected_product["arrangement_kind"])

    @rx.var
    def editor_image(self) -> str:
        return bouquet_image(self.edit_art, DEFAULT_COLORS.get(self.edit_art, "rose"), arrangement_kind(self.edit_category))

    @rx.var
    def editor_wrap(self) -> str:
        return wrap_image("silk_bow", "blue", arrangement_kind(self.edit_category))

    @rx.var
    def editor_contents(self) -> str:
        return ARRANGEMENTS[arrangement_kind(self.edit_category)]["contents"]

    @rx.var
    def selected_in_cart(self) -> int:
        return sum(line["quantity"] for line in self.cart if line["product_id"] == self.selected_product["id"])

    @rx.var
    def selected_remaining(self) -> int:
        main = max(0, self.selected_product["stock"] - self.selected_in_cart)
        if not self.component_tracking:
            return main
        return min(main, self.petal_availability.get(self.petal_color, 0),
                   self.wrap_availability.get(self.wrap_style, 0), self.ribbon_availability.get(self.ribbon_color, 0))

    @rx.var
    def direct_petal_availability(self) -> dict[str, int]:
        return {key: self.component_quantities.get(f"flower__{self.selected_product['art']}__{key}", 0) // self.selected_stems
                for key in COLORS}

    @rx.var
    def direct_wrap_availability(self) -> dict[str, int]:
        return {key: self.component_quantities.get(f"wrap__{key}", 0) for key in WRAPS}

    @rx.var
    def direct_ribbon_availability(self) -> dict[str, int]:
        return {key: self.component_quantities.get(f"ribbon__{key}", 0) for key in RIBBON_COLORS}

    @rx.var(cache=False)
    def direct_remaining(self) -> int:
        stock = max(0, self.selected_product["stock"])
        if not self.component_tracking:
            return stock
        needs = requirements(self.selected_product["art"], self.selected_product["category"],
                             self.petal_color, self.wrap_style, self.ribbon_color)
        return max(0, min(stock, *(self.component_quantities.get(key, 0) // count for key, count in needs.items())))

    @rx.var
    def selection_availability(self) -> str:
        if self.customizer_loading:
            return "Checking availability..."
        if not self.selected_product["id"]:
            return ""
        if self.selected_product["archived"]:
            return "This flower is no longer offered. Choose another flower."
        stock = self.selected_product["stock"]
        if stock <= 0:
            return "Sold out. Please choose another flower."
        if self.component_tracking:
            if self.direct_petal_availability.get(self.petal_color, 0) == 0:
                count = self.component_quantities.get(f"flower__{self.selected_product['art']}__{self.petal_color}", 0)
                return (f"{COLORS[self.petal_color]['name']}: {count} of {self.selected_stems} stems needed. " +
                        ("Choose another color." if any(self.direct_petal_availability.values()) else "Stems need restocking."))
            if self.direct_wrap_availability.get(self.wrap_style, 0) == 0:
                return (f"{WRAPS[self.wrap_style]['name']} is out of stock. " +
                        ("Choose another wrap." if any(self.direct_wrap_availability.values()) else "Wrapping needs restocking."))
            if self.direct_ribbon_availability.get(self.ribbon_color, 0) == 0:
                return (f"{RIBBON_COLORS[self.ribbon_color]['name']} ribbon is out of stock. " +
                        ("Choose another ribbon color." if any(self.direct_ribbon_availability.values()) else "Ribbons need restocking."))
        return f"{self.direct_remaining} available"

    @rx.var
    def selected_stems(self) -> int:
        return ARRANGEMENTS[self.selected_product["arrangement_kind"]]["stems"]

    @rx.var
    def petal_availability(self) -> dict[str, int]:
        used = demand([line for line in self.cart if "flower_design" in line])
        art = self.selected_product["art"]
        return {key: max(0, self.component_quantities.get(f"flower__{art}__{key}", 0) - used[f"flower__{art}__{key}"]) // self.selected_stems
                for key in COLORS}

    @rx.var
    def wrap_availability(self) -> dict[str, int]:
        used = demand([line for line in self.cart if "flower_design" in line])
        return {key: max(0, self.component_quantities.get(f"wrap__{key}", 0) - used[f"wrap__{key}"]) for key in WRAPS}

    @rx.var
    def ribbon_availability(self) -> dict[str, int]:
        used = demand([line for line in self.cart if "flower_design" in line])
        return {key: max(0, self.component_quantities.get(f"ribbon__{key}", 0) - used[f"ribbon__{key}"]) for key in RIBBON_COLORS}

    @rx.var
    def component_fields(self) -> list[ComponentField]:
        return [{"key": key, "name": entry["name"], "unit": entry["unit"], "color": entry["color"],
                 "value": self.component_entries.get(key, str(self.component_quantities.get(key, 0)))}
                for key, entry in COMPONENTS.items() if entry["group"] == self.component_group
                and (self.component_group != "flowers" or entry["flower"] == self.component_flower)]

    def _start_component_edit(self):
        if not self.component_dirty:
            self._component_original = dict(self.component_quantities)
            self._component_edit_versions = dict(self.component_versions)
            self._component_edit_config = self.component_config_version
        self.component_dirty = True

    @rx.event
    def set_component_group(self, value: str):
        if value in {"flowers", "wraps", "ribbons"} and not self.component_saving:
            self.component_group = value

    @rx.event
    def set_component_flower(self, value: str):
        if value in FLOWERS and not self.component_saving:
            self.component_flower = value

    @rx.event
    def set_component_quantity(self, key: str, value: str):
        if key in COMPONENTS and isinstance(value, str) and len(value) <= 6 and not self.component_saving:
            self._start_component_edit()
            self.component_entries[key] = value

    @rx.event
    def set_component_tracking_edit(self, value: bool):
        if type(value) is bool and not self.component_saving:
            self._start_component_edit()
            self.component_tracking_edit = value

    @rx.event
    async def reload_component_stock(self):
        if self.component_saving:
            return
        self.component_dirty, self.component_error = False, ""
        async for event in self.retry():
            yield event

    @rx.event
    async def save_component_stock(self, form_data: dict):
        if self.component_saving:
            return
        # Read the form's current DOM values as well as drafts from other groups;
        # the final keystroke may precede a debounced change event.
        if isinstance(form_data, dict):
            for key, value in form_data.items():
                if key in COMPONENTS and str(value) != self.component_entries.get(key, "0"):
                    self._start_component_edit()
                    self.component_entries[key] = str(value)
        if not self.component_dirty:
            return
        values = {key: value for key, value in self.component_entries.items()
                  if value != str(self._component_original.get(key, 0))}
        self.component_saving, self.component_error = True, ""
        yield
        try:
            await asyncio.to_thread(STORE.set_component_stock, self._auth_token, values,
                self._component_edit_versions, self.component_tracking_edit, self._component_edit_config)
        except (Unauthorized, Forbidden) as error:
            yield await self._denied(error)
        except (Conflict, ValidationError) as error:
            self.component_error = str(error) if isinstance(error, Conflict) else error.errors.get("components", str(error))
        except StorageUnavailable:
            self.component_error = "We couldn't confirm the stock update. Reload quantities before trying again."
        else:
            self.component_dirty = False
            try:
                await self._refresh()
            except (StorageUnavailable, TimeoutError):
                self.component_error = "Stock saved. Reload quantities to see the latest counts."
            except (Unauthorized, Forbidden) as error:
                yield await self._denied(error)
            else:
                yield rx.toast.success("Customization stock saved.")
        finally:
            self.component_saving = False

    @rx.event
    async def open_product(self, product_id: int):
        if self.adding_arrangement or self.buying_now or self.customizer_loading or self.checking_out:
            return
        self.customizer_open, self.customizer_loading, self.customizer_error = True, True, ""
        self.purchase_epoch += 1
        self.buy_now_open = self.receipt_open = self.payment_success = False
        self.direct_items, self.buy_now_error = [], ""
        self.selected_product = dict(EMPTY_PRODUCT)
        self._selected_product_id = 0
        yield
        try:
            product = await asyncio.to_thread(STORE.product_detail, self._auth_token, product_id)
        except (Unauthorized, Forbidden) as error:
            yield await self._denied(error)
        except Conflict as error:
            self.customizer_error = str(error)
        except StorageUnavailable:
            self.customizer_error = "We couldn't open this flower. Close and try again."
        else:
            self.selected_product = product
            self._selected_product_id = product["id"]
            self.petal_color, self.wrap_style, self.ribbon_color = product["default_color"], "silk_bow", "blue"
            if self.component_tracking:
                if self.direct_petal_availability.get(self.petal_color, 0) == 0:
                    self.petal_color = next((key for key, count in self.direct_petal_availability.items() if count > 0), self.petal_color)
                if self.direct_wrap_availability.get(self.wrap_style, 0) == 0:
                    self.wrap_style = next((key for key, count in self.direct_wrap_availability.items() if count > 0), self.wrap_style)
                if self.direct_ribbon_availability.get(self.ribbon_color, 0) == 0:
                    self.ribbon_color = next((key for key, count in self.direct_ribbon_availability.items() if count > 0), self.ribbon_color)
        finally:
            self.customizer_loading = False

    @rx.event
    def set_customizer_open(self, value: bool):
        if not self.adding_arrangement and not self.buying_now:
            self.customizer_open = value
            if not value:
                self._selected_product_id = 0

    @rx.event
    def set_petal_color(self, value: str):
        if isinstance(value, str) and value in COLORS and not self.adding_arrangement and not self.buying_now:
            self.petal_color = value

    @rx.event
    def set_wrap_style(self, value: str):
        if isinstance(value, str) and value in WRAPS and not self.adding_arrangement and not self.buying_now:
            self.wrap_style = value

    @rx.event
    def set_ribbon_color(self, value: str):
        if isinstance(value, str) and value in RIBBON_COLORS and not self.adding_arrangement and not self.buying_now:
            self.ribbon_color = value

    @rx.event
    async def add_arrangement(self):
        if self.adding_arrangement or self.buying_now or self.busy_id or self.checking_out or not self._selected_product_id:
            return
        self.adding_arrangement, self.customizer_error = True, ""
        product_id = self._selected_product_id
        petal, wrap, ribbon = self.petal_color, self.wrap_style, self.ribbon_color
        yield
        try:
            await asyncio.to_thread(STORE.change_cart, self._auth_token, product_id, 1, petal, wrap, ribbon)
        except (Unauthorized, Forbidden) as error:
            yield await self._denied(error)
        except Conflict as error:
            self.customizer_error = str(error)
            try:
                await self._refresh()
            except (Unauthorized, Forbidden, StorageUnavailable, TimeoutError):
                pass
        except StorageUnavailable:
            self.customizer_error = "We couldn't confirm the addition. Your choices are kept; please retry."
        else:
            self._checkout_key = ""
            self.customizer_open, self._selected_product_id = False, 0
            try:
                await self._refresh()
            except (Unauthorized, Forbidden) as error:
                yield await self._denied(error)
                return
            except (StorageUnavailable, TimeoutError):
                self.sync_error = "Your arrangement was added. Reconnect to refresh your cart."
            yield rx.toast.success("Your arrangement was added to the cart.")
        finally:
            self.adding_arrangement = False

    def _apply_direct(self, preview):
        self.direct_items, self.direct_total = preview["items"], preview["total"]
        self._direct_quote, self.direct_available = preview["quote"], preview["available"]

    @rx.event
    async def prepare_buy_now(self):
        if self.buying_now or self.adding_arrangement or self.checking_out or self.busy_id or self.customizer_loading:
            return
        product_id = self.selected_product["id"] or self._selected_product_id
        if not product_id:
            self.customizer_error = "Choose a flower before opening Buy now."
            return
        self.buying_now, self.customizer_error = True, ""
        selection = {"product_id": product_id, "petal_color": self.petal_color,
                     "wrap_style": self.wrap_style, "ribbon_color": self.ribbon_color}
        self._direct_selection, self._direct_request_key, self._direct_quote = selection, "", ""
        self.direct_items, self.direct_available, self.direct_total = [], False, "₱0.00"
        self.direct_payment_method = self.buy_now_error = ""
        # Keep the same dialog mounted while switching to the review step.
        self.customizer_open, self.buy_now_open = True, True
        generation = self._generation
        epoch = self.purchase_epoch
        yield
        try:
            preview = await asyncio.wait_for(asyncio.to_thread(STORE.direct_preview, self._auth_token, selection), 8)
        except (Unauthorized, Forbidden) as error:
            yield await self._denied(error)
        except Conflict as error:
            if epoch == self.purchase_epoch:
                self.buy_now_error = str(error)
        except (StorageUnavailable, TimeoutError):
            if epoch == self.purchase_epoch:
                self.buy_now_error = "We couldn't prepare checkout. Your choices are kept; please try again."
        else:
            if generation != self._generation or epoch != self.purchase_epoch:
                return
            self._apply_direct(preview)
        finally:
            if epoch == self.purchase_epoch:
                self.buying_now = False
                self.direct_review_revision += 1

    @rx.event
    def set_purchase_flow_open(self, value: bool):
        if not value:
            self.purchase_epoch += 1
            self.customizer_open = self.buy_now_open = False
            self.buying_now = False
            self._selected_product_id = 0
            if self.payment_success:
                self.receipt_open = False

    @rx.event
    def close_purchase(self, epoch: int):
        if type(epoch) is int and epoch == self.purchase_epoch:
            self.set_purchase_flow_open(False)

    @rx.event
    def back_to_customization(self):
        if self.buying_now or self.checking_out:
            return
        self._selected_product_id = self.selected_product["id"]
        self.buy_now_open, self.customizer_open = False, True

    @rx.event
    def set_buy_now_open(self, value: bool):
        if not self.checking_out and not self.buying_now:
            self.buy_now_open = value

    @rx.event
    def set_direct_payment_method(self, value: str):
        if value in {"gcash", "maya", "card"} and not self.checking_out:
            self.direct_payment_method, self.buy_now_error = value, ""

    @rx.event
    async def confirm_buy_now(self):
        if self.checking_out or self.buying_now or self.busy_id or not self.buy_now_open or not self._direct_selection:
            return
        if self.direct_payment_method not in {"gcash", "maya", "card"}:
            self.buy_now_error = "Choose a demo payment method to continue."
            return
        self.checking_out, self.buy_now_error = True, ""
        if not self._direct_request_key:
            self._direct_request_key = token_hex(16)
        token, key, quote = self._auth_token, self._direct_request_key, self._direct_quote
        selection, payment = dict(self._direct_selection), self.direct_payment_method
        generation = self._generation
        epoch = self.purchase_epoch
        yield
        try:
            result = await asyncio.to_thread(STORE.checkout, token, key, quote, payment, selection)
        except (Unauthorized, Forbidden) as error:
            yield await self._denied(error)
        except Conflict as error:
            if epoch != self.purchase_epoch:
                return
            self.buy_now_error = str(error)
            self._direct_request_key = ""
            try:
                preview = await asyncio.to_thread(STORE.direct_preview, token, selection)
                if epoch == self.purchase_epoch:
                    self._apply_direct(preview)
            except (Unauthorized, Forbidden) as denied:
                yield await self._denied(denied)
            except (Conflict, StorageUnavailable):
                self.direct_available = False
        except StorageUnavailable:
            if epoch == self.purchase_epoch:
                self.buy_now_error = "We couldn't confirm payment. Retry safely; your cart is unchanged."
        else:
            if generation != self._generation:
                return
            if epoch != self.purchase_epoch:
                yield rx.toast.success("Your confirmed order was saved in My orders.")
                return
            self.buy_now_open, self.receipt_open, self.payment_success = False, True, True
            self.receipt, self._direct_request_key = result, ""
            try:
                await self._refresh()
            except (Unauthorized, Forbidden) as error:
                yield await self._denied(error)
                return
            except (StorageUnavailable, TimeoutError):
                self.sync_error = "Your order is saved. Reconnect to refresh stock and your cart."
            yield rx.toast.success("Your flower is yours! No real money was charged.")
        finally:
            self.checking_out = False

    @rx.event
    async def change_line(self, line_id: int, delta: int):
        if self.busy_id or self.checking_out:
            return
        self.busy_id, self.error = line_id, ""
        yield
        try:
            await asyncio.to_thread(STORE.change_cart_line, self._auth_token, line_id, delta)
            self._checkout_key = ""
            await self._refresh()
        except (Unauthorized, Forbidden) as error:
            yield await self._denied(error)
        except Conflict as error:
            self.error = str(error)
            try:
                await self._refresh()
            except (Unauthorized, Forbidden, StorageUnavailable, TimeoutError):
                pass
        except (StorageUnavailable, TimeoutError):
            self.error = "We couldn't confirm the quantity change. Please retry."
        finally:
            self.busy_id = 0

    @rx.event
    async def remove_line(self, line_id: int):
        if self.busy_id or self.checking_out:
            return
        self.busy_id, self.error = line_id, ""
        yield
        try:
            await asyncio.to_thread(STORE.remove_cart_line, self._auth_token, line_id)
            self._checkout_key = ""
            await self._refresh()
        except (Unauthorized, Forbidden) as error:
            yield await self._denied(error)
        except Conflict as error:
            self.error = str(error)
        except (StorageUnavailable, TimeoutError):
            self.error = "We couldn't confirm the removal. Please retry."
        finally:
            self.busy_id = 0

    @rx.event
    async def change_cart(self, product_id: int, delta: int):
        if self.busy_id or self.checking_out: return
        self.busy_id,self.error,self.notice=product_id,"",""
        yield
        try:
            await asyncio.to_thread(STORE.change_cart,self._auth_token,product_id,delta)
            self._checkout_key=""
            await self._refresh()
        except (Unauthorized,Forbidden) as error:
            yield await self._denied(error)
        except Conflict as error:
            self.error=str(error)
            try: await self._refresh()
            except (Unauthorized,Forbidden,StorageUnavailable,TimeoutError): pass
        except (StorageUnavailable,TimeoutError):
            self.error="We couldn't confirm the cart change. Your cart will refresh when reconnected."
        else:
            if delta>0: yield rx.toast.success("Added to your cart.")
        finally:
            self.busy_id=0

    @rx.event
    async def remove_cart(self, product_id: int):
        if self.busy_id or self.checking_out: return
        self.busy_id,self.error=product_id,""
        yield
        try:
            await asyncio.to_thread(STORE.remove_cart,self._auth_token,product_id)
            self._checkout_key=""
            await self._refresh()
        except (Unauthorized,Forbidden) as error:
            yield await self._denied(error)
        except (StorageUnavailable,TimeoutError):
            self.error="We couldn't confirm the removal. Please retry."
        finally:
            self.busy_id=0

    def _cart_selection(self):
        existing = {line["line_id"] for line in self.cart}
        return selected_cart_summary(self.cart, [value for value in self.selected_cart_ids if value in existing],
            {"enabled": self.component_tracking, "quantities": self.component_quantities})

    def _sync_cart_selection(self):
        existing = {line["line_id"] for line in self.cart}
        self.selected_cart_ids = [value for value in self.selected_cart_ids if value in existing]
        summary = self._cart_selection()
        if summary["quote"] != self._selected_cart_quote:
            self._checkout_key = ""
        self._selected_cart_quote = summary["quote"]
        self.selected_cart_count, self.selected_cart_total = summary["count"], summary["total"]
        self.selected_checkout_allowed = summary["available"]

    @rx.var
    def cart_display(self) -> list[CartLine]:
        selected = {line["line_id"]: line for line in self._cart_selection()["items"]}
        return [{**line, **{key: selected[line["line_id"]][key] for key in ("available", "availability")}}
                if line["line_id"] in selected else line for line in self.cart]

    @rx.var
    def all_cart_selected(self) -> bool:
        return bool(self.cart) and len(self.selected_cart_ids) == len(self.cart)

    @rx.event
    def set_cart_selected(self, line_id: int, value: bool):
        if self.checking_out or self.busy_id or type(line_id) is not int or type(value) is not bool:
            return
        if not any(line["line_id"] == line_id for line in self.cart):
            return
        chosen = set(self.selected_cart_ids)
        if value:
            chosen.add(line_id)
        else:
            chosen.discard(line_id)
        self.selected_cart_ids = [line["line_id"] for line in self.cart if line["line_id"] in chosen]
        self.payment_error = ""
        self._sync_cart_selection()

    @rx.event
    def set_all_cart_selected(self, value: bool):
        if self.checking_out or self.busy_id or type(value) is not bool:
            return
        self.selected_cart_ids = [line["line_id"] for line in self.cart] if value else []
        self.payment_error = ""
        self._sync_cart_selection()

    @rx.event
    def set_payment_method(self, value: str):
        if value in {"gcash", "maya", "card"} and not self.checking_out:
            self.payment_method, self.payment_error = value, ""

    @rx.event
    async def checkout(self):
        if self.checking_out or self.busy_id: return
        if self.payment_method not in {"gcash", "maya", "card"}:
            self.payment_error = "Choose a demo payment method to continue."
            return
        self._sync_cart_selection()
        if not self.selected_cart_ids:
            self.payment_error = "Select at least one arrangement to order."
            return
        if not self.selected_checkout_allowed:
            self.payment_error = "Review stock for your selected arrangements before checkout."
            return
        self.checking_out,self.error=True,""
        if not self._checkout_key: self._checkout_key=token_hex(16)
        token,key,quote=self._auth_token,self._checkout_key,self._selected_cart_quote
        chosen_ids = list(self.selected_cart_ids)
        yield
        try:
            result=await asyncio.to_thread(STORE.checkout,token,key,quote,self.payment_method,cart_line_ids=chosen_ids)
        except (Unauthorized,Forbidden) as error:
            yield await self._denied(error)
        except Conflict as error:
            self.error=str(error)
            self._checkout_key=""
            try: await self._refresh()
            except (Unauthorized,Forbidden,StorageUnavailable,TimeoutError): pass
        except StorageUnavailable:
            self.error="We couldn't confirm checkout. Your cart is kept; retry safely."
        else:
            self.receipt,self.receipt_open=result,True
            self.payment_success = True
            self._checkout_key=""
            self.last_order_id = result["id"]
            self.cart = [line for line in self.cart if line["line_id"] not in chosen_ids]
            self.cart_count = sum(line["quantity"] for line in self.cart)
            self.cart_total = money(sum(line["quantity"] * line["unit_price_cents"] for line in self.cart))
            self.selected_cart_ids = []
            self._sync_cart_selection()
            try: await self._refresh()
            except (Unauthorized,Forbidden) as error:
                yield await self._denied(error)
                return
            except (StorageUnavailable,TimeoutError):
                self.sync_error="Your order is saved. Retry to refresh the storefront."
            yield rx.toast.success("Simulated payment complete. No money was charged.")
        finally:
            self.checking_out=False

    @rx.event
    async def open_latest_receipt(self):
        async for event in self.open_order_receipt(self.last_order_id):
            yield event

    @rx.event
    async def open_order_receipt(self, order_id: int):
        if self.opening_order_id or self.checking_out:
            return
        self.opening_order_id, self.error = order_id, ""
        self.payment_success = False
        yield
        try:
            result=await asyncio.to_thread(STORE.receipt,self._auth_token,order_id)
        except (Unauthorized,Forbidden) as error:
            yield await self._denied(error)
        except (Conflict,StorageUnavailable):
            self.error="We couldn't open that order. Please try again."
        else:
            self.receipt,self.receipt_open=result,True
        finally:
            self.opening_order_id = 0

    @rx.event
    def set_receipt_open(self,value:bool):
        self.receipt_open=value

    @rx.event
    def set_admin_section(self, value: str):
        if value in {"products", "supplies", "orders"}:
            self.admin_section = value
            return rx.scroll_to("admin-workspace")

    @rx.event
    def toggle_admin_sidebar(self):
        self.admin_sidebar_minimized = not self.admin_sidebar_minimized

    @rx.event
    def new_product(self):
        self._editing_id,self._editing_version=0,0
        self.form_title,self.form_error,self.field_errors="Add a product","",{}
        self.edit_name,self.edit_description,self.edit_price="","",""
        self.edit_category,self.edit_stock,self.edit_art="Bouquets","0","rose"
        self._initial_product = self._product_fields()
        self.discard_product_open = False
        self.form_open=True

    @rx.event
    def edit_product(self,product_id:int):
        product=next((p for p in self.products if p["id"]==product_id),None)
        if product is None: return
        self._editing_id,self._editing_version=product["id"],product["version"]
        self.form_title,self.form_error,self.field_errors="Edit product","",{}
        self.edit_name,self.edit_category,self.edit_description=product["name"],product["category"],product["description"]
        self.edit_price,self.edit_stock,self.edit_art=product["price_input"],str(product["stock"]),product["art"]
        self._initial_product = self._product_fields()
        self.discard_product_open = False
        self.form_open=True

    def _product_fields(self):
        return [self.edit_name, self.edit_category, self.edit_description, self.edit_price, self.edit_stock, self.edit_art]

    @rx.var
    def product_dirty(self) -> bool:
        return self.form_open and self._product_fields() != self._initial_product

    @rx.event
    def set_form_open(self,value:bool):
        if self.form_saving: return
        if not value and self.form_open and self.product_dirty:
            self.discard_product_open = True
        else:
            self.form_open = value

    @rx.event
    def set_discard_product_open(self, value: bool):
        if not self.form_saving:
            self.discard_product_open = value

    @rx.event
    def discard_product_edits(self):
        if not self.form_saving:
            self.discard_product_open = self.form_open = False

    @rx.event
    def set_edit_name(self,value:str): self.edit_name=value[:80]
    @rx.event
    def set_edit_category(self,value:str): self.edit_category=value[:40]
    @rx.event
    def set_edit_description(self,value:str): self.edit_description=value[:500]
    @rx.event
    def set_edit_price(self,value:str): self.edit_price=value[:20]
    @rx.event
    def set_edit_stock(self,value:str): self.edit_stock=value[:12]
    @rx.event
    def set_edit_art(self,value:str): self.edit_art=value

    @rx.event
    async def save_product(self,form_data:dict):
        if self.form_saving or not self.form_open: return
        self.form_saving,self.form_error,self.field_errors=True,"",{}
        token,product_id,version=self._auth_token,self._editing_id,self._editing_version
        payload={key:form_data.get(key,"") for key in ("name","category","description","price","stock")}
        payload["art"]=self.edit_art
        yield
        try:
            if product_id:
                await asyncio.to_thread(STORE.update_product,token,product_id,version,payload)
            else:
                await asyncio.to_thread(STORE.create_product,token,payload)
        except (Unauthorized,Forbidden) as error:
            yield await self._denied(error)
        except ValidationError as error:
            self.field_errors,self.form_error=error.errors,"Check the highlighted fields."
        except Conflict as error:
            self.form_error=str(error)
        except StorageUnavailable:
            self.form_error="We couldn't confirm the save. Your entries are still here; please retry."
        else:
            self.form_open=False
            try: await self._refresh()
            except (Unauthorized,Forbidden) as error:
                yield await self._denied(error)
                return
            except (StorageUnavailable,TimeoutError): self.sync_error="Product saved. Retry to refresh your inventory."
            yield rx.toast.success("Product updated." if product_id else "Product added.")
        finally:
            self.form_saving=False

    @rx.event
    async def archive_product(self,product_id:int,version:int,archived:bool):
        if self.busy_id: return
        self.busy_id,self.error=product_id,""
        yield
        try:
            await asyncio.to_thread(STORE.archive_product,self._auth_token,product_id,version,archived)
            await self._refresh()
        except (Unauthorized,Forbidden) as error:
            yield await self._denied(error)
        except Conflict as error:
            self.error=str(error)
            try: await self._refresh()
            except (Unauthorized,Forbidden,StorageUnavailable,TimeoutError): pass
        except (StorageUnavailable,TimeoutError):
            self.error="We couldn't confirm this change. Review the refreshed inventory before retrying."
        else:
            yield rx.toast.success("Product archived." if archived else "Product restored.")
        finally:
            self.busy_id=0
