"""Gift editor authorization and public, sanitized letter presentation."""
import asyncio
from urllib.parse import urlsplit
import reflex as rx
import bloomcart.backend.state as app_state
from bloomcart.config import settings
from bloomcart.domain.art_catalog import COLORS, WRAPS, RIBBON_COLORS
from bloomcart.domain.gifts import EMPTY_GIFT, GiftView, PurchasedFlower, GIFT_THEMES, gift_image, gift_wrap, validate_gift
from bloomcart.domain.errors import Unauthorized, Forbidden, Conflict, ValidationError, StorageUnavailable


class GiftState(rx.State):
    items: list[PurchasedFlower] = []
    selected_key: str = "0"
    sender: str = ""
    recipient: str = ""
    letter_title: str = "A little bloom for you"
    message: str = ""
    purchase_notice: str = ""
    theme: str = "rose"
    editor_ready: bool = False
    loading: bool = False
    saving: bool = False
    disabling: bool = False
    error: str = ""
    field_errors: dict[str, str] = {}
    share_url: str = ""
    saved_active: bool = False
    dirty: bool = False
    public_ready: bool = False
    received: GiftView = dict(EMPTY_GIFT)
    _order_id: int = 0
    _version: int = 0

    def _selected(self):
        return next((item for item in self.items if item["key"] == self.selected_key), None)

    @rx.var
    def draft(self) -> GiftView:
        item = self._selected()
        return {**EMPTY_GIFT, "flower_name": item["name"] if item else "Your purchased flower",
                "art": item["art"] if item else "rose", "kind": item["kind"] if item else "bouquet",
                "sender": self.sender, "recipient": self.recipient, "title": self.letter_title,
                "message": self.message, "theme": self.theme,
                **{key: item[key] if item else EMPTY_GIFT[key] for key in ("petal", "wrap", "ribbon")}}

    @rx.var
    def purchased_finishes(self) -> dict[str, str]:
        item = self._selected()
        if not item:
            return {"petal": "", "wrap": "", "ribbon": ""}
        return {"petal": COLORS[item["petal"]]["name"], "wrap": WRAPS[item["wrap"]]["name"],
                "ribbon": RIBBON_COLORS[item["ribbon"]]["name"]}

    @rx.var
    def preview_image(self) -> str:
        return gift_image(self.draft)

    @rx.var
    def preview_wrap(self) -> str:
        return gift_wrap(self.draft)

    @rx.var
    def received_image(self) -> str:
        return gift_image(self.received)

    @rx.var
    def received_wrap(self) -> str:
        return gift_wrap(self.received)

    @rx.var
    def is_local_link(self) -> bool:
        return urlsplit(self.share_url).hostname in {"localhost", "127.0.0.1", "::1"}

    def _link(self, gift_id):
        base = settings.PUBLIC_APP_URL or self.router.url.origin
        parsed = urlsplit(base)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.username:
            base = "http://localhost:3001"
        return base.rstrip("/") + "/g/" + gift_id

    @rx.event
    def clear_editor(self):
        self.items, self.editor_ready = [], False
        self.sender = self.recipient = self.message = self.share_url = self.error = ""
        self.field_errors = {}
        self.purchase_notice = ""
        self.letter_title, self.selected_key = "A little bloom for you", "0"
        self.saved_active, self._order_id, self._version = False, 0, 0
        self.dirty = False

    @rx.event
    async def load_editor(self):
        self.clear_editor()
        self.loading, self.error = True, ""
        self.field_errors = {}
        yield
        account = await self.get_state(app_state.AppState)
        account._check_tab_session()
        try:
            order_id = int(self.router.url.path.rstrip("/").rsplit("/", 1)[-1])
            result = await asyncio.to_thread(app_state.STORE.gift_editor, account._auth_token, order_id)
        except (Unauthorized, Forbidden):
            self.clear_editor()
            yield rx.redirect("/")
        except (ValueError, Conflict) as error:
            self.error = str(error) if isinstance(error, Conflict) else "Choose a purchased order from My orders."
        except StorageUnavailable:
            self.error = "We couldn't open this order. Try again in a moment."
        else:
            self._order_id, self._version = order_id, result["version"]
            self.items, self.selected_key = result["items"], result["selected_key"]
            saved = result["gift"]
            if saved:
                self.sender, self.recipient, self.message = saved["sender"], saved["recipient"], saved["message"]
                self.letter_title, self.theme = saved["title"], saved["theme"]
                self.saved_active = result["active"]
                self.share_url = self._link(saved["id"]) if self.saved_active else ""
            else:
                self.sender = account.user_name[:80] if "@" not in account.user_name else ""
                self.set_selected_key(self.selected_key)
            self.editor_ready = bool(self.items)
            purchased = self._selected()
            changed_finishes = bool(saved and purchased and any(saved[key] != purchased[key] for key in ("petal", "wrap", "ribbon")))
            self.dirty = saved is None or changed_finishes
            if changed_finishes:
                self.purchase_notice = "Save this letter again to update its shared preview to your purchased flower options."
            if not self.items:
                self.error = "There are no flower arrangements in this order."
        finally:
            self.loading = False

    @rx.event
    def set_selected_key(self, value: str):
        item = next((item for item in self.items if item["key"] == value), None)
        if item and not self.saving:
            self.selected_key = value
            self._clear_field_error("selected_key")
            if self.editor_ready: self.dirty = True

    @rx.event
    def set_sender(self, value: str):
        if isinstance(value, str) and not self.saving:
            self.sender, self.dirty = value[:80], True
            self._clear_field_error("sender")
    @rx.event
    def set_recipient(self, value: str):
        if isinstance(value, str) and not self.saving:
            self.recipient, self.dirty = value[:80], True
            self._clear_field_error("recipient")
    @rx.event
    def set_letter_title(self, value: str):
        if isinstance(value, str) and not self.saving:
            self.letter_title, self.dirty = value[:100], True
            self._clear_field_error("title")
    @rx.event
    def set_message(self, value: str):
        if isinstance(value, str) and not self.saving:
            self.message, self.dirty = value[:4000], True
            self._clear_field_error("message")
    @rx.event
    def set_theme(self, value: str):
        if value in GIFT_THEMES and not self.saving:
            self.theme, self.dirty = value, True
            self._clear_field_error("theme")

    def _clear_field_error(self, key):
        self.field_errors = {k: v for k, v in self.field_errors.items() if k != key}
        self.error = ""

    @rx.event
    async def save_letter(self, form_data: dict):
        if self.saving or not self.editor_ready:
            return
        if not isinstance(form_data, dict):
            self.error = "Enter your letter details."
            return
        payload = {"selected_key": self.selected_key, "theme": self.theme,
                   "sender": form_data.get("sender", self.sender), "recipient": form_data.get("recipient", self.recipient),
                   "title": form_data.get("title", self.letter_title), "message": form_data.get("message", self.message)}
        self.field_errors, self.error = {}, ""
        try:
            validate_gift(payload, self.items)
        except ValidationError as error:
            self.field_errors = error.errors
            key = next(k for k in ("selected_key", "recipient", "sender", "title", "message", "theme") if k in error.errors)
            yield rx.set_focus("letter-" + ("item" if key == "selected_key" else key))
            return
        self.saving, self.error = True, ""
        yield
        account = await self.get_state(app_state.AppState)
        try:
            result = await asyncio.to_thread(app_state.STORE.save_gift, account._auth_token, self._order_id, payload, self._version)
        except (Unauthorized, Forbidden):
            self.clear_editor()
            yield rx.redirect("/")
        except ValidationError as error:
            self.field_errors = error.errors
            self.error = error.errors.get("gift", "Check the highlighted fields.")
            key = next(iter(error.errors))
            if key != "gift":
                yield rx.set_focus("letter-" + ("item" if key == "selected_key" else key))
        except Conflict as error:
            self.error = str(error)
        except StorageUnavailable:
            self.error = "We couldn't confirm the save. Your draft is kept; retry to reuse the same link."
        else:
            saved = result["gift"]
            self._version, self.saved_active = result["version"], True
            self.sender, self.recipient, self.message = saved["sender"], saved["recipient"], saved["message"]
            self.letter_title = saved["title"]
            self.purchase_notice = ""
            self.share_url = self._link(saved["id"])
            self.dirty = False
            yield rx.toast.success("Your flower letter is ready to share.")
        finally:
            self.saving = False

    @rx.event
    async def disable_link(self):
        if self.saving or not self.saved_active:
            return
        self.saving, self.disabling, self.error = True, True, ""
        yield
        account = await self.get_state(app_state.AppState)
        try:
            self._version = await asyncio.to_thread(app_state.STORE.disable_gift, account._auth_token, self._order_id, self._version)
        except (Unauthorized, Forbidden):
            self.clear_editor()
            yield rx.redirect("/")
        except (Conflict, StorageUnavailable):
            self.error = "We couldn't confirm the sharing change. Reload the saved letter and retry."
        else:
            self.saved_active, self.share_url = False, ""
            yield rx.toast.success("Sharing is turned off. The old link no longer opens this letter.")
        finally:
            self.saving = self.disabling = False

    @rx.event
    async def load_public(self):
        self.clear_editor()
        self.loading, self.public_ready, self.error = True, False, ""
        self.received = dict(EMPTY_GIFT)
        yield
        code = self.router.url.path.rstrip("/").rsplit("/", 1)[-1]
        try:
            self.received = await asyncio.to_thread(app_state.STORE.public_gift, code)
        except Conflict as error:
            self.error = str(error)
        except StorageUnavailable:
            self.error = "This flower letter couldn't be opened right now. Please retry."
        else:
            self.public_ready = True
        finally:
            self.loading = False
