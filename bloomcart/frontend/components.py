"""Reusable Python Reflex controls, inventory rows, and confirmations."""
import reflex as rx
from bloomcart.domain.art_catalog import FLOWERS
from bloomcart.backend.state import AppState as S
from bloomcart.frontend.shopping import bouquet_preview
from bloomcart.domain.models import ProductView, CartLine, OrderView
from bloomcart.frontend.validation import error_props, field_error
from bloomcart.frontend.confirmations import confirm_action, confirmation_content, logout_button

def brand() -> rx.Component:
    return rx.link(rx.hstack(rx.image(src="/favicon.svg",width="28px",height="28px",alt=""),
        rx.text("Bloom",as_="span"),rx.text("Cart",as_="span",class_name="brand-accent"),spacing="1",align="center"),
        href="/",class_name="brand")

def public_header() -> rx.Component:
    return rx.box(rx.hstack(
        brand(),
        rx.cond(S.checking_home,
            rx.hstack(rx.spinner(size="1"), rx.text("Checking session...", size="1"),
                      align="center", spacing="2"),
            rx.cond(S.role == "",
                rx.hstack(
                    rx.link("Log in", href="/login", class_name="header-link"),
                    rx.link("Sign up", href="/signup", class_name="primary-link"),
                    align="center", spacing="5"),
                rx.hstack(
                    rx.link(rx.cond(S.role == "admin", "Dashboard", "Flower shop"),
                            href=rx.cond(S.role == "admin", "/admin", "/shop"), class_name="header-link"),
                    rx.text(S.user_name, class_name="header-name"),
                    logout_button(),
                    align="center", spacing="4"))),
        justify="between", align="center", width="100%", wrap="wrap", spacing="4"),
        as_="header", class_name="app-header home-header")


def header() -> rx.Component:
    return rx.box(rx.hstack(brand(),rx.hstack(
        rx.cond(S.role=="user",rx.hstack(
            rx.link("Shop",href="/shop",class_name="header-link"),
            rx.link(rx.hstack(rx.icon("shopping-bag",size=16),rx.text("Cart"),rx.text(S.cart_count,class_name="cart-count"),spacing="2",align="center"),
                    href="/cart",class_name="header-link"),
            rx.link("My orders",href="/orders",class_name="header-link"),spacing="5",align="center")),
        rx.cond(S.role=="admin",rx.hstack(
            rx.link("Inventory",href="/admin#inventory",class_name="header-link"),
            rx.link("Supplies",href="/admin#customization-stock",class_name="header-link"),
            rx.link("Orders",href="/admin#recent-orders",class_name="header-link"),
            rx.badge("Admin",variant="soft",color_scheme="grass"),spacing="4",align="center")),
        rx.text(S.user_name,class_name="header-name"),
        logout_button(),
        spacing="5",align="center",class_name="header-actions"),
        justify="between",align="center",width="100%",spacing="4",wrap="wrap"),as_="header",class_name="app-header")

def feedback(show_icons: bool = True) -> rx.Component:
    return rx.vstack(
        rx.cond(S.loading & S.ready, rx.hstack(rx.spinner(size="1"), rx.text("Updating this view...", size="2"),
            align="center", spacing="2", class_name="inline-loading", role="status", aria_live="polite")),
        rx.cond(S.checking_out, rx.hstack(rx.spinner(size="1"), rx.text("Processing your payment...",size="2"),
            align="center",spacing="2",class_name="inline-loading",role="status",aria_live="polite")),
        rx.cond(S.error!="",rx.vstack(
            rx.callout(S.error,**({"icon":"circle-alert"} if show_icons else {}),color_scheme="red",role="alert",width="100%"),
            rx.button("Retry",on_click=S.retry,disabled=S.loading,loading=S.loading,variant="outline",size="1"),
            spacing="3",width="100%",align="start")),
        rx.cond(S.sync_error!="",rx.vstack(
            rx.callout(S.sync_error,**({"icon":"wifi-off"} if show_icons else {}),color_scheme="amber",role="status",width="100%"),
            rx.button("Reconnect",on_click=S.retry,disabled=S.loading,loading=S.loading,variant="outline",size="1"),
            spacing="3",width="100%",align="start")),
        width="100%",spacing="3",class_name="feedback")

def loading() -> rx.Component:
    return rx.center(rx.vstack(rx.spinner(size="3"),rx.text("Opening your workspace...",size="2",color='var(--muted)'),
        align="center",spacing="4"),min_height="420px",role="status")

def guard(contents: rx.Component, role: str) -> rx.Component:
    return rx.cond(S.ready & rx.State.is_hydrated & (S.role==role),contents,
        rx.cond(S.loading | ~rx.State.is_hydrated,loading(),rx.center(rx.vstack(
            rx.heading("This workspace could not be opened.",size="5"),rx.button("Try again",on_click=S.retry),
            align="center",spacing="4"),min_height="320px")))

def stock_badge(product: rx.Var[ProductView]) -> rx.Component:
    return rx.badge(product["status"],class_name="stock-badge status-"+product["status_key"],variant="soft")

def product_card(product: rx.Var[ProductView]) -> rx.Component:
    return rx.el.button(
        rx.el.span(
            rx.el.span(product["category"], class_name="product-category"),
            rx.image(src=product["image"], alt="", class_name="product-art", loading="lazy"),
            rx.el.span(
                rx.el.span(style={"background_color":"#b85f80"}),
                rx.el.span(style={"background_color":"#5a8bb2"}),
                rx.el.span(style={"background_color":"#b6a58a"}),
                aria_hidden=True, class_name="product-color-preview"),
            class_name="product-art-stage"),
        rx.el.span(
            rx.el.span(product["name"], class_name="product-name"),
            rx.el.span(product["contents"], class_name="product-description"),
            rx.el.span(stock_badge(product),
                       rx.el.span(product["stock"], " available", class_name="stock-quantity"),
                       class_name="product-meta-row"),
            rx.el.span(
                rx.el.span(product["price"], class_name="product-price"),
                rx.el.span("Customize", rx.el.span(rx.icon("arrow-up-right", size=16),
                                                 class_name="product-arrow"),
                           class_name="choose-options"),
                class_name="product-card-footer"),
            class_name="product-copy"),
        type="button", on_click=S.open_product(product["id"]), aria_haspopup="dialog",
        aria_label="Customize " + product["name"], disabled=S.customizer_loading | S.loading,
        class_name="product-card")


def pagination(show_icons: bool = True) -> rx.Component:
    return rx.cond(S.pages>1,rx.hstack(
        rx.button(*([rx.icon("chevron-left",size=16)] if show_icons else []),"Previous",on_click=S.turn_page(-1),disabled=(S.page==1) | S.loading,variant="outline"),
        rx.text("Page ",S.page," of ",S.pages,size="2",color='var(--muted)'),
        rx.button("Next",*([rx.icon("chevron-right",size=16)] if show_icons else []),on_click=S.turn_page(1),disabled=(S.page==S.pages) | S.loading,variant="outline"),
        justify="center",align="center",spacing="5",width="100%",class_name="pagination"))

def search_form(placeholder: str = "Search names or categories") -> rx.Component:
    return rx.box(
        rx.el.input(id="catalog-search",name="search",type="text",default_value=S.search,
            key=S.search_reset_epoch,on_change=lambda value:S.search_catalog(value,S.search_reset_epoch).debounce(300),
            placeholder=placeholder,max_length=100,
            aria_label="Search products",auto_complete="off",class_name="search-input live-search-input"),
        role="search",class_name="search-form")

def archive_action(product: rx.Var[ProductView]) -> rx.Component:
    return rx.cond(product["archived"],
        confirm_action(rx.button(rx.cond(S.busy_id==product["id"],"Restoring...","Restore"),
            loading=S.busy_id==product["id"],disabled=S.busy_id!=0,type="button",variant="outline",size="1"),
            "Restore this product?", product["name"] + " will return to the storefront with its current price and stock.",
            S.archive_product(product["id"],product["version"],False), confirm_label="Restore product"),
        confirm_action(rx.button(rx.cond(S.busy_id==product["id"],"Archiving...","Archive"),
            loading=S.busy_id==product["id"],disabled=S.busy_id!=0,type="button",variant="ghost",size="1"),
            "Archive this product?", product["name"] + " will leave the storefront. Saved orders stay intact, and you can restore it later.",
            S.archive_product(product["id"],product["version"],True), confirm_label="Archive product", cancel_label="Keep active"))

def inventory_row(product: rx.Var[ProductView]) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.hstack(rx.box(rx.image(src=product["image"],alt="",object_fit="contain"),class_name="inventory-thumb"),
            rx.vstack(rx.text(product["name"],class_name="inventory-name"),
                rx.text(product["contents"],class_name="inventory-detail"),spacing="1",align="start"),spacing="3",align="center")),
        rx.table.cell(rx.text(product["category"],size="2")),
        rx.table.cell(rx.text(product["price"],class_name="inventory-price")),
        rx.table.cell(rx.text(product["stock"],class_name="inventory-quantity")),
        rx.table.cell(stock_badge(product)),
        rx.table.cell(rx.hstack(rx.button("Edit",on_click=S.edit_product(product["id"]),variant="outline",size="1",disabled=S.busy_id!=0),
            archive_action(product),spacing="2",align="center",justify="end",class_name="inventory-actions")))

def inventory_mobile(product: rx.Var[ProductView]) -> rx.Component:
    return rx.box(rx.hstack(rx.image(src=product["image"],alt="",width="70px",height="100px",object_fit="contain"),
        rx.vstack(rx.heading(product["name"],as_="h3",size="3"),rx.text(product["category"],size="1",color='var(--muted)'),
            rx.text(product["price"]),stock_badge(product),spacing="2"),spacing="4",align="center"),
        rx.hstack(rx.text(product["stock"]," units",size="2"),
            rx.hstack(rx.button("Edit",on_click=S.edit_product(product["id"]),variant="outline",size="1",disabled=S.busy_id!=0),archive_action(product),spacing="3"),
            justify="between",align="center",margin_top="16px",spacing="3",wrap="wrap"),class_name="mobile-inventory-card")

def order_row(order: rx.Var[OrderView]) -> rx.Component:
    return rx.table.row(rx.table.cell(rx.text(order["reference"],weight="medium")),
        rx.table.cell(rx.text(order["customer"],size="2")),
        rx.table.cell(rx.el.details(rx.el.summary("View arrangement details"),
            rx.text(order["summary"],class_name="order-summary"),class_name="admin-order-details")),
        rx.table.cell(rx.text(order["total"],white_space="nowrap")),
        rx.table.cell(rx.text(order["placed"],size="1",white_space="nowrap",color='var(--muted)')))

def _field(label: str, name: str, control: rx.Component) -> rx.Component:
    return rx.vstack(rx.el.label(label,html_for="product-"+name),control,
        field_error(S.field_errors, name, "product-"+name),
        spacing="2",width="100%",class_name="form-field")

def product_dialog() -> rx.Component:
    return rx.dialog.root(rx.dialog.content(
        rx.hstack(
            rx.vstack(rx.dialog.title(S.form_title,class_name="editor-title"),
                rx.dialog.description("Update the product details. Fields marked * are required.",class_name="editor-description"),
                spacing="2",align="start"),
            rx.dialog.close(rx.button("Close",type="button",variant="outline",
                aria_label="Close product editor",disabled=S.form_saving,class_name="editor-close")),
            justify="between",align="start",spacing="4",class_name="editor-header"),
        rx.form(
            rx.grid(
                rx.vstack(
                    _field("Product name *","name",rx.input(id="product-name",**error_props(S.field_errors,"name","product-name"),name="name",value=S.edit_name,
                        on_change=S.set_edit_name,placeholder="e.g. Garden Rose Bouquet",required=True,
                        max_length=80,disabled=S.form_saving,width="100%")),
                    rx.grid(
                        _field("Category *","category",rx.input(id="product-category",**error_props(S.field_errors,"category","product-category"),name="category",value=S.edit_category,
                            on_change=S.set_edit_category,placeholder="Choose or type a category",list="product-categories",
                            required=True,max_length=40,disabled=S.form_saving,width="100%")),
                        _field("Flower design","art",rx.select.root(rx.select.trigger(id="product-art",**error_props(S.field_errors,"art","product-art"),width="100%"),
                            rx.select.content(*[rx.select.item(value["name"],value=key) for key,value in FLOWERS.items()]),
                            value=S.edit_art,on_change=S.set_edit_art,disabled=S.form_saving)),
                        columns={"initial":"1","xs":"2"},spacing="4",width="100%",class_name="editor-detail-grid"),
                    rx.el.datalist(*[rx.el.option(value=category) for category in ("Bouquets","Single stems","Gift sets")],id="product-categories"),
                    _field("Description","description",rx.text_area(id="product-description",**error_props(S.field_errors,"description","product-description"),name="description",
                        value=S.edit_description,on_change=S.set_edit_description,
                        placeholder="Describe the flowers, occasion, or feeling behind this arrangement.",
                        max_length=500,rows="3",disabled=S.form_saving,width="100%")),
                    rx.separator(width="100%",class_name="editor-divider"),
                    rx.heading("Price & availability",as_="h3",class_name="form-section-title"),
                    rx.grid(
                        _field("Price (PHP) *","price",rx.input(id="product-price",**error_props(S.field_errors,"price","product-price"),name="price",value=S.edit_price,
                            on_change=S.set_edit_price,type="number",placeholder="0.00",min="0.01",max="100000",step="0.01",
                            required=True,disabled=S.form_saving,width="100%")),
                        _field("Stock quantity *","stock",rx.input(id="product-stock",**error_props(S.field_errors,"stock","product-stock"),name="stock",value=S.edit_stock,
                            on_change=S.set_edit_stock,type="number",min="0",max="100000",step="1",required=True,
                            disabled=S.form_saving,width="100%")),
                        columns="2",spacing="4",width="100%",class_name="editor-price-grid"),
                    rx.text("Stock counts complete arrangements. Manage stems, wraps and ribbons in Supplies.",class_name="form-help"),
                    rx.cond(S.form_error!="",rx.callout(S.form_error,color_scheme="red",role="alert",width="100%")),
                    spacing="3",align="stretch",width="100%",class_name="editor-fields"),
                rx.box(
                    rx.text("SHOP PREVIEW",class_name="eyebrow"),
                    bouquet_preview(S.editor_image,S.editor_wrap,"Preview of this product",class_name="editor-preview-art"),
                    rx.text(rx.cond(S.edit_category!="",S.edit_category,"Your category"),class_name="editor-preview-category"),
                    rx.heading(rx.cond(S.edit_name!="",S.edit_name,"Your new bloom"),as_="h3",class_name="editor-preview-name"),
                    rx.text(S.editor_contents,class_name="form-help"),
                    rx.hstack(rx.text(rx.cond(S.edit_price!="","₱"+S.edit_price,"Set a price"),class_name="editor-preview-price"),
                        rx.text(rx.cond(S.edit_stock!="",S.edit_stock,"0")," units",class_name="form-help"),
                        justify="between",align="center",width="100%",margin_top="18px",wrap="wrap",spacing="2"),
                    rx.box(rx.text(rx.cond(S.form_title=="Add a product",
                        "Your product appears in the shop after you save it.","Save to update this product's details.")),class_name="editor-publish-note"),
                    class_name="editor-preview"),
                class_name="editor-body",width="100%"),
            rx.hstack(rx.text("You can edit these details anytime.",class_name="form-help"),
                rx.hstack(rx.button("Cancel",type="button",on_click=S.set_form_open(False),disabled=S.form_saving,variant="outline"),
                    rx.button(rx.cond(S.form_saving,"Saving...","Save product"),type="submit",
                        disabled=S.form_saving,loading=S.form_saving,aria_busy=S.form_saving,class_name="primary-button"),spacing="3"),
                justify="between",align="center",spacing="4",wrap="wrap",class_name="editor-footer"),
            on_submit=S.save_product,no_validate=True,reset_on_submit=False,width="100%"),
        rx.alert_dialog.root(
            confirmation_content("Discard product edits?", "Your unsaved product changes will be lost.",
                S.discard_product_edits, confirm_label="Discard edits", cancel_label="Keep editing", destructive=True),
            open=S.discard_product_open, on_open_change=S.set_discard_product_open),
        max_width="960px",on_open_auto_focus=rx.set_focus("product-name").prevent_default,
        class_name="product-dialog admin-product-dialog"),open=S.form_open,on_open_change=S.set_form_open)

def cart_line(line: rx.Var[CartLine]) -> rx.Component:
    return rx.box(rx.hstack(
        rx.checkbox(checked=S.selected_cart_ids.contains(line["line_id"]),
            on_change=lambda checked: S.set_cart_selected(line["line_id"], checked),
            disabled=S.checking_out | (S.busy_id!=0),
            aria_label="Select " + line["name"] + " for checkout",class_name="cart-item-checkbox",size="3"),
        bouquet_preview(line["image"],line["wrap_image"],line["name"],"cart-art"),
        rx.vstack(rx.heading(line["name"],as_="h3",size="4"),rx.text(line["contents"],size="1",color='var(--muted)'),
            rx.text(line["unit_price"]," each",size="2"),
            rx.text(line["options_label"],class_name="cart-options"),
            rx.text(line["availability"],class_name=rx.cond(line["available"],"cart-available","cart-unavailable")),
            rx.hstack(rx.hstack(
                rx.button(rx.icon("minus",size=15),aria_label="Decrease "+line["name"],on_click=S.change_line(line["line_id"],-1),
                    disabled=(line["quantity"]==1) | (S.busy_id!=0) | S.checking_out,variant="ghost",class_name="quantity-button"),
                rx.cond(S.busy_id==line["line_id"],rx.spinner(size="1",aria_label="Updating quantity"),
                    rx.text(line["quantity"],class_name="quantity-value")),
                rx.button(rx.icon("plus",size=15),aria_label="Increase "+line["name"],on_click=S.change_line(line["line_id"],1),
                    disabled=~line["can_increase"] | (S.busy_id!=0) | S.checking_out,variant="ghost",class_name="quantity-button"),
                align="center",spacing="2",class_name="cart-quantity"),
                confirm_action(rx.button("Remove",type="button",
                    disabled=(S.busy_id!=0) | S.checking_out,variant="ghost",class_name="remove-line"),
                    "Remove this arrangement?", line["name"] + " and its selected finishes will be removed from your cart.",
                    S.remove_line(line["line_id"]), confirm_label="Remove item", cancel_label="Keep item", destructive=True),
                align="center",spacing="4",wrap="wrap"),spacing="3",class_name="cart-line-copy"),
        rx.text(line["line_total"],class_name="cart-line-total"),
        align="center",spacing="5",width="100%",class_name="cart-line-layout"),
        class_name=rx.cond(S.selected_cart_ids.contains(line["line_id"]),"cart-line cart-line-selected","cart-line"))

def receipt_content() -> rx.Component:
    return rx.fragment(
        rx.icon("circle-check",size=30,color='var(--accent)'),
        rx.dialog.title(rx.cond(S.payment_success,"Simulated payment successful!","Your order receipt"),margin_top="16px"),
        rx.dialog.description("Your order is confirmed. No real money was charged."),
        rx.vstack(
            rx.hstack(rx.text(S.receipt["reference"],weight="medium"),rx.text(S.receipt["placed"],size="1",color='var(--muted)'),justify="between",width="100%",wrap="wrap"),
            rx.text(S.receipt["summary"],white_space="pre-line",size="2",line_height="1.9"),rx.separator(width="100%"),
            rx.hstack(rx.text("Total"),rx.text(S.receipt["total"],weight="bold"),justify="between",width="100%"),
            rx.hstack(rx.text(S.receipt.get("payment_label","Simulated payment"),size="2"),
                rx.badge("Paid · Simulated",class_name="demo-paid-badge"),justify="between",align="center",width="100%",wrap="wrap"),
            rx.text("Saved in My orders, so you can find it again anytime.",size="1",color="var(--muted)"),
            rx.link("Create a flower letter",href="/make-gift/"+S.receipt["id"].to_string(),class_name="primary-link gift-receipt-link"),
            rx.dialog.close(rx.button("Done",class_name="primary-button",width="100%")),
            spacing="5",margin_top="24px"))


def receipt_dialog(exclude_payment: bool = False) -> rx.Component:
    return rx.dialog.root(rx.dialog.content(receipt_content(),max_width="520px",class_name="receipt-dialog"),
        open=S.receipt_open & ~S.payment_success if exclude_payment else S.receipt_open,on_open_change=S.set_receipt_open)
