"""Purchased-flower letter editor and an animated, account-free recipient page."""
import reflex as rx
from reflex.style import set_color_mode
from bloomcart.frontend.components import header
from bloomcart.backend.gift_state import GiftState as G
from bloomcart.domain.gifts import GiftView, GIFT_THEMES
from bloomcart.frontend.shopping import bouquet_preview
from bloomcart.frontend.validation import error_props, field_error
from bloomcart.frontend.confirmations import confirm_action


def _scene(data: rx.Var[GiftView], image, wrapping, preview=False) -> rx.Component:
    opened = rx.client_state(False)
    return rx.box(
        rx.box(
            rx.text("A little something, just for you",class_name="envelope-kicker"),
            rx.el.button(
                rx.el.span(class_name="envelope-back"),rx.el.span(class_name="envelope-letter-hint"),
                rx.el.span(class_name="envelope-flap"),rx.el.span(class_name="envelope-front"),
                rx.el.span("B",class_name="envelope-seal"),
                rx.el.span("To ",rx.cond(data["recipient"]!="",data["recipient"],"someone special"),class_name="envelope-recipient"),
                type="button",on_click=opened.set(True),disabled=opened.value,
                aria_label="Open your flower letter",aria_expanded=opened.value,
                aria_controls="gift-letter-content",class_name="gift-envelope"),
            rx.text("Click the envelope to open",class_name="envelope-instruction"),
            class_name="gift-envelope-stage",aria_hidden=opened.value),
        rx.box(
            *[rx.image(src="/butterfly.svg",alt="",aria_hidden=True,class_name="gift-butterfly",
                style={"--fly-x":f"{(index-3.5)*7}vw","--fly-y":f"{-180-(index%3)*75}px",
                       "--fly-rotation":f"{(index-3)*16}deg","--fly-delay":f"{.45+index*.08}s","--fly-hue":f"{index*22}deg"})
              for index in range(8)],
            rx.box(
                rx.text("A FLOWER LETTER",class_name="eyebrow"),
                rx.heading(rx.cond(data["title"]!="",data["title"],"A little bloom for you"),as_="h2",class_name="gift-letter-title"),
                rx.grid(
                    rx.box(bouquet_preview(image,wrapping,data["flower_name"],"gift-flower-art"),
                        rx.text(data["flower_name"],class_name="gift-flower-name"),class_name="gift-flower-panel"),
                    rx.box(rx.text("Dear ",rx.cond(data["recipient"]!="",data["recipient"],"someone special"),",",class_name="gift-salutation"),
                        rx.text(rx.cond(data["message"]!="",data["message"],"Your letter will appear here. Write a little note to make this bloom their own."),class_name="gift-message"),
                        rx.text("From ",rx.cond(data["sender"]!="",data["sender"],"you"),class_name="gift-signature"),
                        class_name="gift-letter-copy"),class_name="gift-letter-grid"),
                id="gift-letter-content",role="region",aria_label="Your flower letter",class_name="gift-letter-sheet"),
            rx.el.button("Close envelope" if preview else "Read it again",type="button",on_click=opened.set(False),class_name="gift-replay"),
            class_name="gift-letter-reveal",aria_hidden=~opened.value),
        class_name=rx.cond(opened.value,"gift-scene is-open gift-theme-","gift-scene gift-theme-")+data["theme"])


def _field(label, key, control):
    return rx.vstack(rx.el.label(label,html_for="letter-"+key),control,
        field_error(G.field_errors,"selected_key" if key=="item" else key,"letter-"+key),
        spacing="2",width="100%",class_name="form-field")


def _purchased_finish(label, value):
    return rx.box(rx.el.dt(label), rx.el.dd(value), class_name="purchased-finish")


def _reload_letter_button():
    return rx.cond(G.dirty,
        confirm_action(rx.button("Reload saved letter",type="button",disabled=G.saving | G.loading,variant="outline"),
            "Discard letter edits?", "Your unsaved message and envelope changes will be replaced with the saved letter.",
            G.load_editor, confirm_label="Reload saved letter", cancel_label="Keep editing", destructive=True),
        rx.button("Reload saved letter",type="button",on_click=G.load_editor,disabled=G.saving | G.loading,
            loading=G.loading,variant="outline"))


def gift_editor() -> rx.Component:
    fields=rx.form(rx.vstack(
        rx.box(rx.heading("Your purchased flower",as_="h2",class_name="section-title"),
            rx.text("Your flower keeps the colors and finishes you ordered.",class_name="section-description"),class_name="gift-editor-section-heading"),
        rx.cond(G.items.length()>1,_field("Flower arrangement","item",rx.select.root(rx.select.trigger(id="letter-item",**error_props(G.field_errors,"selected_key","letter-item"),width="100%"),
            rx.select.content(rx.foreach(G.items,lambda item:rx.select.item(item["label"],value=item["key"]))),
            value=G.selected_key,on_change=G.set_selected_key,disabled=G.saving)),
            rx.text(G.draft["flower_name"],class_name="purchased-flower-name")),
        rx.el.dl(_purchased_finish("Flower color",G.purchased_finishes["petal"]),
            _purchased_finish("Wrapping",G.purchased_finishes["wrap"]),
            _purchased_finish("Ribbon color",G.purchased_finishes["ribbon"]),class_name="purchased-finishes"),
        rx.text("Purchased options are fixed. Personalize your letter and envelope below.",class_name="form-help"),
        rx.cond(G.purchase_notice!="",rx.text(G.purchase_notice,role="status",class_name="form-help")),
        rx.separator(width="100%"),
        rx.heading("Write your letter",as_="h2",class_name="section-title"),
        rx.grid(_field("To","recipient",rx.input(id="letter-recipient",**error_props(G.field_errors,"recipient","letter-recipient"),name="recipient",value=G.recipient,on_change=G.set_recipient,
                    placeholder="Their name",required=True,max_length=80,disabled=G.saving,width="100%")),
            _field("From","sender",rx.input(id="letter-sender",**error_props(G.field_errors,"sender","letter-sender"),name="sender",value=G.sender,on_change=G.set_sender,
                    placeholder="Your name",required=True,max_length=80,disabled=G.saving,width="100%")),
            columns={"initial":"1","sm":"2"},spacing="4",width="100%"),
        _field("Letter title","title",rx.input(id="letter-title",**error_props(G.field_errors,"title","letter-title"),name="title",value=G.letter_title,on_change=G.set_letter_title,
            required=True,max_length=100,disabled=G.saving,width="100%")),
        _field("Your message","message",rx.text_area(id="letter-message",**error_props(G.field_errors,"message","letter-message"),name="message",value=G.message,on_change=G.set_message,
            placeholder="A small thank you, a birthday wish, or a little love…",required=True,max_length=4000,
            disabled=G.saving,rows="7",width="100%")),
        _field("Envelope color","theme",rx.select.root(rx.select.trigger(id="letter-theme",**error_props(G.field_errors,"theme","letter-theme"),width="100%"),
            rx.select.content(*[rx.select.item(label,value=key) for key,label in GIFT_THEMES.items()]),
            value=G.theme,on_change=G.set_theme,disabled=G.saving)),
        rx.cond(G.error!="",rx.vstack(rx.text(G.error,class_name="field-error",role="alert"),
            _reload_letter_button(),
            spacing="2",align="start")),
        rx.text("Anyone with the link can read the letter and see this flower. You can turn off sharing anytime.",class_name="gift-sharing-note"),
        rx.button(rx.cond(G.disabling,"Updating sharing...",rx.cond(G.saving,"Saving your letter…",rx.cond(G.saved_active,"Save changes","Save letter & create link"))),
            type="submit",disabled=G.saving | (G.saved_active & ~G.dirty),loading=G.saving & ~G.disabling,
            aria_busy=G.saving,width="100%",class_name="primary-button"),
        spacing="5",width="100%",align="stretch"),on_submit=G.save_letter,no_validate=True,reset_on_submit=False,class_name="gift-editor-form")
    sharing=rx.cond(G.share_url!="",rx.box(
        rx.heading(rx.cond(G.dirty,"You have unsaved changes","Your letter is ready"),as_="h2",size="4"),
        rx.text(rx.cond(G.dirty,"Save your changes before copying the updated letter's link.",
            "Copy the link and send it to someone special."),class_name="section-description"),
        rx.input(value=G.share_url,read_only=True,aria_label="Shareable flower-letter link",width="100%",margin_top="14px"),
        rx.hstack(rx.button("Copy link",on_click=rx.set_clipboard(G.share_url),disabled=G.dirty,class_name="primary-button"),
            rx.link(rx.cond(G.dirty,"View saved version","Open gift"),href=G.share_url,is_external=True,class_name="secondary-link"),
            confirm_action(rx.button(rx.cond(G.disabling,"Turning off sharing...","Turn off sharing"),
                type="button",disabled=G.saving,loading=G.disabling,variant="ghost"),
                "Turn off this shared link?", "Anyone with the current link will no longer be able to open this letter. Your purchase stays saved.",
                G.disable_link, confirm_label="Turn off sharing", cancel_label="Keep sharing", destructive=True),
            spacing="3",wrap="wrap",align="center",margin_top="14px"),
        rx.cond(G.is_local_link,rx.text("This is a local preview link. Sharing outside this computer requires the app's public web address.",class_name="form-help",margin_top="12px")),
        class_name="gift-share-panel",width="100%"))
    return rx.box(header(),rx.box(
        rx.cond(G.dirty,
            confirm_action(rx.button("Back to My orders",type="button",disabled=G.saving,variant="ghost",class_name="cart-back-link"),
                "Leave without saving?", "Your unsaved letter changes will be lost. Your purchased flowers will stay in My orders.",
                rx.redirect("/orders"), confirm_label="Leave editor", cancel_label="Keep editing", destructive=True),
            rx.link("Back to My orders",href="/orders",class_name="cart-back-link")),
        rx.heading("Send a little bloom.",as_="h1",class_name="page-title customer-title",margin_top="20px"),
        rx.text("Turn a purchased flower into a letter they can open and keep.",class_name="customer-intro",margin_top="12px"),
        rx.cond(G.loading,rx.center(rx.spinner(),rx.text("Opening your purchased flowers…"),gap="14px",min_height="300px"),
            rx.cond(G.editor_ready,rx.vstack(sharing,rx.grid(fields,
                    rx.box(rx.text("RECIPIENT PREVIEW",class_name="eyebrow"),
                        _scene(G.draft,G.preview_image,G.preview_wrap,preview=True),class_name="gift-editor-preview"),
                    class_name="gift-editor-grid",width="100%"),spacing="5",width="100%",margin_top="28px"),
                rx.box(rx.text(G.error,role="alert",class_name="field-error"),
                    rx.button("Try again",on_click=G.load_editor,variant="outline",margin_top="16px"),class_name="gift-load-error"))),
        class_name="page-content gift-editor-content"),class_name="app-shell",on_mount=set_color_mode("light"),on_unmount=G.clear_editor)


def public_gift_page() -> rx.Component:
    return rx.box(
        rx.link("BloomCart",href="/",class_name="gift-public-brand"),
        rx.cond(G.loading,rx.center(rx.vstack(rx.spinner(),rx.text("Preparing your flower letter…"),align="center",spacing="4"),min_height="60vh"),
            rx.cond(G.public_ready,
                _scene(G.received,G.received_image,G.received_wrap),
                rx.center(rx.vstack(rx.heading("This letter isn't available",as_="h1",size="6"),
                    rx.text(G.error,class_name="customer-intro"),
                    rx.button("Try again",on_click=G.load_public,variant="outline"),align="center",spacing="4"),min_height="60vh"))),
        rx.text("A little joy, sent with BloomCart.",class_name="gift-public-footer"),
        class_name="gift-public",on_mount=set_color_mode("light"))
