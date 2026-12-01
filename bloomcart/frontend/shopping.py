"""Shopping preview and arrangement controls; all selections are validated in Store."""
import reflex as rx
from bloomcart.domain.art_catalog import COLORS, RIBBON_COLORS, WRAPS, wrap_thumbnail_image
from bloomcart.backend.state import AppState as S
from bloomcart.frontend.confirmations import confirm_action
from bloomcart.frontend.purchase_ui import PurchaseFlow


def bouquet_preview(image, overlay, alt, class_name: str = "") -> rx.Component:
    return rx.box(
        rx.image(src=image, alt=alt, loading="lazy"),
        rx.image(src=overlay, alt="", aria_hidden=True, loading="lazy"),
        class_name="bouquet-preview " + class_name)


def _option_heading(step: str, label: str) -> rx.Component:
    return rx.hstack(
        rx.el.span(step, class_name="customization-step", aria_hidden=True),
        rx.el.h3(label, class_name="option-label"),
        align="center", spacing="2", class_name="customization-section-heading")


def _palette(step: str, label: str, colors: dict, current, handler, availability) -> rx.Component:
    return rx.vstack(
        _option_heading(step, label),
        rx.grid(*[
            rx.el.button(
                rx.el.span(
                    rx.cond(current == key, rx.icon("check", size=14, color='var(--text)')),
                    style={"background_color": color["hex"]}, class_name="color-swatch"),
                rx.el.span(rx.el.span(color["name"],class_name="swatch-name"),
                    rx.cond(S.component_tracking,rx.el.span(
                        rx.cond(availability[key]>0,availability[key].to_string()+" available","Out of stock"),class_name="option-stock")),
                    class_name="swatch-copy"),
                type="button", on_click=handler(key), aria_pressed=current == key,
                aria_label=label + ": " + color["name"], disabled=S.adding_arrangement | S.buying_now | (S.component_tracking & (availability[key]==0)),
                class_name=rx.cond(current == key, "swatch-option selected", "swatch-option"))
            for key, color in colors.items()
        ], columns="3", spacing="2", width="100%", role="group", aria_label=label,
            class_name="color-option-grid"),
        spacing="3", width="100%", class_name="customization-section")


def _wrapping() -> rx.Component:
    return rx.vstack(
        _option_heading("02", "Wrapping"),
        rx.grid(*[
            rx.el.button(
                rx.el.span(rx.image(src=rx.match(S.selected_product["arrangement_kind"],
                    ("single",wrap_thumbnail_image(key,"single")),("gift",wrap_thumbnail_image(key,"gift")),
                    wrap_thumbnail_image(key)), alt=""), class_name="wrap-thumbnail"),
                rx.el.span(rx.el.span(value["name"],class_name="wrap-name"),
                    rx.cond(S.component_tracking,rx.el.span(
                        rx.cond(S.direct_wrap_availability[key]>0,S.direct_wrap_availability[key].to_string()+" available","Out of stock"),class_name="option-stock")),
                    class_name="swatch-copy"),
                type="button", on_click=S.set_wrap_style(key), aria_pressed=S.wrap_style == key,
                disabled=S.adding_arrangement | S.buying_now | (S.component_tracking & (S.direct_wrap_availability[key]==0)), title=value["description"],
                class_name=rx.cond(S.wrap_style == key, "wrap-option selected", "wrap-option"))
            for key, value in WRAPS.items()
        ], columns="2", spacing="2", width="100%", role="group", aria_label="Wrapping"),
        spacing="3", width="100%", class_name="customization-section")


def _customization_content() -> rx.Component:
    return rx.fragment(
        rx.hstack(
            rx.vstack(
                rx.text("MAKE IT YOURS", class_name="customization-eyebrow"),
                rx.dialog.title(rx.cond(S.selected_product["id"] > 0, S.selected_product["name"], "Choose your arrangement"),
                                class_name="customization-title"),
                rx.dialog.description("Choose your colors and finishing touches.", class_name="customization-description"),
                spacing="1", align="start", min_width="0"),
            rx.el.button("Close", type="button", aria_label="Close customization",
                custom_attrs={"data-purchase-action":"close"}, class_name="customization-close"),
            justify="between", align="start", spacing="4", width="100%", class_name="customization-header"),
        rx.box(
            rx.cond(S.customizer_loading,
                rx.center(rx.vstack(rx.spinner(size="3"), rx.text("Opening this flower...", size="2"),
                                    align="center", spacing="4"), min_height="240px", role="status"),
                rx.vstack(
                rx.cond(S.customizer_error != "",
                    rx.callout(S.customizer_error, icon="circle-alert", color_scheme="amber", role="alert", width="100%")),
                rx.cond(S.selected_product["id"] > 0,
                    rx.grid(
                        rx.box(bouquet_preview(S.preview_bouquet, S.preview_wrap,
                                               S.selected_product["name"] + " with your selected colors and wrapping.",
                                               "designer-preview"),
                               rx.box(rx.text("Your arrangement", class_name="preview-caption"),
                                      rx.text("A live preview of your choices", class_name="preview-note"),
                                      class_name="customization-preview-caption"),
                               class_name="designer-art-panel"),
                        rx.vstack(
                            rx.vstack(
                            rx.text(S.selected_product["category"], class_name="customization-eyebrow"),
                            rx.hstack(
                                rx.text(S.selected_product["price"], class_name="detail-price"),
                                rx.badge(S.selected_product["status"],
                                         class_name="stock-badge status-" + S.selected_product["status_key"]),
                                justify="between", align="center", wrap="wrap", spacing="3", width="100%"),
                            rx.text(S.selected_product["description"], class_name="detail-description"),
                            rx.text(S.selected_product["contents"], class_name="customization-contents"),
                            rx.hstack(
                                rx.text("Quantity", weight="medium", size="2"),
                                rx.hstack(
                                    rx.button("−", type="button", aria_label="Decrease arrangement quantity",
                                        on_click=S.change_arrangement_quantity(-1),
                                        disabled=(S.arrangement_quantity<=1) | S.adding_arrangement | S.buying_now | S.checking_out,
                                        variant="ghost", class_name="quantity-button"),
                                    rx.text(S.arrangement_quantity, class_name="quantity-value", aria_live="polite"),
                                    rx.button("+", type="button", aria_label="Increase arrangement quantity",
                                        on_click=S.change_arrangement_quantity(1),
                                        disabled=(S.arrangement_quantity>=S.direct_remaining) | (S.arrangement_quantity>=99) |
                                            S.adding_arrangement | S.buying_now | S.checking_out,
                                        variant="ghost", class_name="quantity-button"),
                                    align="center", spacing="2", class_name="cart-quantity"),
                                justify="between", align="center", width="100%", margin_top="12px"),
                            spacing="2", align="start", width="100%", class_name="customization-product-summary"),
                            rx.box(
                                rx.hstack(rx.vstack(rx.text("Product stock",class_name="stock-panel-label"),
                                        rx.text(S.selected_product["stock"]," units",class_name="stock-panel-value"),spacing="1",align="start"),
                                    rx.vstack(rx.text("In your cart",class_name="stock-panel-label"),
                                        rx.text(S.selected_in_cart," units",class_name="stock-panel-value"),spacing="1",align="start"),
                                    justify="between",align="start",width="100%",spacing="4"),
                                rx.text(rx.cond(S.component_tracking,
                                    "Option availability shows your flower stems and finishing supplies.",
                                    "Colors and finishes use the product stock shown above."),class_name="form-help",margin_top="10px"),
                                rx.text("Stock is confirmed at checkout. Items in your cart are not reserved.", class_name="form-help", margin_top="4px"),
                                class_name="customization-stock-panel",width="100%"),
                            _palette("01", "Flower color", COLORS, S.petal_color, S.set_petal_color,S.direct_petal_availability),
                            _wrapping(),
                            _palette("03", "Ribbon / tie color", RIBBON_COLORS, S.ribbon_color, S.set_ribbon_color,S.direct_ribbon_availability),
                            spacing="5", width="100%", align="start", class_name="designer-controls"),
                        columns={"initial":"1","md":"2"}, spacing="6", width="100%", class_name="designer-grid")),
                width="100%", spacing="4")),
            class_name="customization-body", role="region", aria_label="Arrangement preview and customization options", tab_index=0),
        rx.cond((S.selected_product["id"] > 0) & ~S.customizer_loading,
            rx.box(
                rx.vstack(rx.text("Total", class_name="purchase-label"),
                          rx.text(S.arrangement_total, class_name="purchase-price", aria_live="polite"),
                          rx.text(S.selected_product["price"]," each", class_name="purchase-note"),
                          spacing="0", align="start", class_name="customization-total"),
                rx.vstack(
                    rx.text(S.selection_availability, class_name="purchase-availability", role="status", aria_live="polite"),
                    rx.hstack(
                        rx.button(rx.cond(S.adding_arrangement, "Adding...", "Add to cart"),type="button",
                            on_click=S.add_arrangement, loading=S.adding_arrangement, aria_busy=S.adding_arrangement,
                            disabled=S.adding_arrangement | S.buying_now | (S.busy_id != 0) | S.checking_out |
                                S.selected_product["archived"] | (S.selected_remaining < S.arrangement_quantity),
                            variant="outline", class_name="purchase-add-button"),
                        rx.el.button("Buy now",type="button",class_name="primary-button",
                            custom_attrs={"data-purchase-action":"buy"},
                            disabled=S.adding_arrangement | S.checking_out | S.customizer_loading | (S.busy_id != 0)),
                        spacing="2", width="100%", class_name="purchase-button-row"),
                    rx.cond((S.selected_remaining == 0) & (S.direct_remaining > 0),
                        rx.text("Your cart already uses the remaining stock for these options. Buy now checks current availability separately.",class_name="purchase-note")),
                    spacing="2", align="end", class_name="customization-purchase-action"),
                class_name="customization-footer")))


def _direct_purchase_content() -> rx.Component:
    return rx.fragment(
        rx.hstack(rx.vstack(
            rx.text("BUY NOW",class_name="customization-eyebrow"),
            rx.dialog.title("Your flower, ready to order",class_name="customization-title"),
            rx.dialog.description("Buy your selected quantity and finishes. Other cart items stay saved.",
                                  class_name="customization-description"),spacing="1",align="start"),
            rx.el.button("Close",type="button",custom_attrs={"data-purchase-action":"close"},
                class_name="customization-close"),justify="between",align="start",spacing="4",class_name="customization-header"),
        rx.box(
            rx.cond(S.buying_now,
                rx.center(rx.vstack(rx.spinner(size="3"),rx.text("Preparing your order...",weight="medium"),
                    rx.text("Checking your selected flower, finishes and current price.",class_name="form-help",text_align="center"),
                    spacing="3",align="center"),min_height="220px",role="status",aria_live="polite"),
                rx.vstack(
            rx.el.button("Back to customization",type="button",custom_attrs={"data-purchase-action":"back"},
                disabled=S.checking_out,class_name="purchase-local-back"),
            rx.foreach(S.direct_items, lambda item: rx.hstack(
                bouquet_preview(item["image"],item["wrap_image"],item["name"],"direct-purchase-art"),
                rx.vstack(rx.heading(item["name"],as_="h3",size="4"),
                    rx.text(item["options_label"],class_name="cart-options"),
                    rx.text("Quantity: ",item["quantity"],class_name="form-help"),
                    rx.text(item["availability"],class_name="form-help"),spacing="2",align="start"),
                align="center",spacing="4",class_name="direct-purchase-item")),
            rx.text("Payment method",class_name="payment-heading",margin_top="20px"),
            rx.text("Simulation only. No real money or account details are needed.",class_name="payment-note"),
            rx.vstack(*[rx.el.button(rx.el.span(label,class_name="payment-option-name"),
                rx.el.span("Demo",class_name="payment-demo-tag"),type="button",
                on_click=S.set_direct_payment_method(key),aria_pressed=S.direct_payment_method==key,
                disabled=S.checking_out,class_name=rx.cond(S.direct_payment_method==key,"payment-option selected","payment-option"))
                for key,label in (("gcash","GCash"),("maya","Maya"),("card","Bank card"))],
                spacing="2",width="100%",role="group",aria_label="Buy now demo payment method",margin_top="12px"),
            rx.cond(S.direct_payment_method=="",rx.text("Choose a payment method to continue.",class_name="form-help",margin_top="12px")),
            rx.cond((S.direct_items.length()>0) & ~S.direct_available,rx.callout("This arrangement is unavailable. Choose another flower or finish before paying.",
                color_scheme="amber",role="status",margin_top="16px")),
            rx.cond(S.buy_now_error!="",rx.callout(S.buy_now_error,color_scheme="red",role="alert",margin_top="16px")),
            rx.cond((S.buy_now_error!="") & (S.direct_items.length()==0),rx.el.button("Try again",type="button",
                custom_attrs={"data-purchase-action":"buy"},disabled=S.checking_out,class_name="primary-button",margin_top="12px")),
            rx.cond(S.checking_out,rx.text("Processing your demo payment...",role="status",class_name="inline-loading",margin_top="16px")),
            align="stretch",spacing="0",width="100%")),
            class_name="direct-purchase-body"),
        rx.box(rx.vstack(rx.text("Order total",class_name="purchase-label"),
                         rx.text(rx.cond(S.buying_now,"Checking total...",S.direct_total),class_name="purchase-price"),spacing="1",align="start"),
            confirm_action(rx.button(rx.cond(S.checking_out,"Processing...","Pay with demo funds"),type="button",
                loading=S.checking_out | S.buying_now,aria_busy=S.checking_out | S.buying_now,
                disabled=S.checking_out | S.buying_now | ~S.direct_available | (S.direct_payment_method==""),
                width="100%",class_name="primary-button"),
                "Buy this arrangement?", "Confirm " + S.direct_total + " using " +
                    rx.match(S.direct_payment_method,("gcash","GCash"),("maya","Maya"),"Bank card").to(str) +
                    " demo funds for your selected quantity. Other cart items stay saved. No real money will be charged.",
                S.confirm_buy_now,confirm_label="Confirm demo payment",cancel_label="Review order"),
            class_name="customization-footer direct-purchase-footer"))


def arrangement_dialog() -> rx.Component:
    from bloomcart.frontend.components import receipt_content
    return PurchaseFlow.create(
        rx.box(_customization_content(),class_name="purchase-step"),
        rx.box(_direct_purchase_content(),class_name="purchase-step"),
        rx.box(receipt_content(),class_name="purchase-receipt-content"),
        opened=S.customizer_open,epoch=S.purchase_epoch,revision=S.direct_review_revision,
        paid=S.receipt_open & S.payment_success,on_buy=S.prepare_buy_now,
        on_closed=S.close_purchase,on_back=S.back_to_customization)

def catalog_categories() -> rx.Component:
    def category_button(label, value):
        return rx.el.button(
            label, type="button", on_click=S.filter_category(value),
            aria_pressed=S.category_filter == value, disabled=S.loading,
            class_name=rx.cond(S.category_filter == value, "category-chip selected", "category-chip"))
    return rx.box(rx.hstack(
        category_button("All flowers", ""),
        rx.foreach(S.categories, lambda category: category_button(category, category)),
        spacing="2", align="center", role="group", aria_label="Filter flowers by category",
        class_name="category-list"), class_name="category-scroll")


def catalog_sort() -> rx.Component:
    return rx.hstack(
        rx.cond((S.search != "") | (S.category_filter != "") | (S.sort_order != "featured"),
            rx.button(rx.icon("x", size=13), "Clear", on_click=S.clear_catalog, disabled=S.loading,
                      variant="ghost", class_name="catalog-clear", aria_label="Clear search and filters")),
        rx.el.label("Sort by", html_for="catalog-sort", class_name="sort-label"),
        rx.select.root(
            rx.select.trigger(id="catalog-sort", class_name="catalog-sort"),
            rx.select.content(
                rx.select.item("Featured", value="featured"),
                rx.select.item("Price: low to high", value="price_low"),
                rx.select.item("Price: high to low", value="price_high"),
                rx.select.item("Name: A-Z", value="name")),
            value=S.sort_order, on_change=S.set_sort_order, disabled=S.loading),
        align="center", spacing="3", class_name="catalog-sort-controls")
