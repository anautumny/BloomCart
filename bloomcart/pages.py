"""Screens built entirely from Python Reflex components."""
import reflex as rx
from reflex.style import set_color_mode
from bloomcart.components import (brand,header,feedback,guard,product_card,pagination,search_form,
    inventory_row,inventory_mobile,order_row,product_dialog,cart_line,receipt_dialog)
from bloomcart.state import AppState as S
from bloomcart.shopping import arrangement_dialog, catalog_categories, catalog_sort
from bloomcart.store import OrderView
from bloomcart.admin_inventory import component_inventory, admin_header, admin_sidebar
from bloomcart.confirmations import confirm_action

def home() -> rx.Component:
    from bloomcart.components import public_header
    return rx.box(
        public_header(),
        rx.box(
            rx.cond(S.home_error != "", rx.vstack(
                rx.text(S.home_error, role="status", size="2", color='var(--warning)'),
                rx.button("Retry", on_click=S.load_home, variant="outline", disabled=S.checking_home),
                spacing="3", margin_bottom="24px")),
            rx.grid(
                rx.vstack(
                    rx.text("FLOWERS, WRITTEN DIFFERENTLY.", class_name="eyebrow"),
                    rx.heading("Little blooms. Lasting impressions.", as_="h1", class_name="home-headline"),
                    rx.text("A little joy, arranged in 0s and 1s. Discover flowers with a different kind of beauty.",
                            class_name="home-intro"),
                    rx.link(rx.hstack(rx.text("Explore flowers"), rx.icon("arrow-right", size=17),
                                      align="center", spacing="4"),
                            href=rx.cond(S.role == "user", "/shop",
                                         rx.cond(S.role == "admin", "/admin", "/login")),
                            class_name="primary-link"),
                    align="start", justify="center", spacing="6", class_name="home-copy"),
                rx.box(rx.image(src="/home-garden.svg",
                                alt="An original decorative garden with peach and ivory flowers, green leaves and scattered binary marks.",
                                class_name="home-art"),
                       rx.text("A LITTLE WONDER, BY DESIGN.", class_name="home-art-caption"),
                       class_name="home-art-stage"),
                columns={"initial": "1", "md": "2"}, spacing="7", width="100%",
                class_name="home-hero"),
            as_="main", class_name="home-main"),
        rx.box(rx.hstack(
            rx.text("BloomCart / A little joy, kept close.", size="1", color='var(--muted)'),
            rx.link("Admin login", href="/admin/login", class_name="admin-entry"),
            justify="between", align="center", wrap="wrap", spacing="4", width="100%"),
            as_="footer", class_name="home-footer"),
        class_name="app-shell home-page",on_mount=set_color_mode("light"))


def shop() -> rx.Component:
    content = rx.vstack(
        rx.hstack(
            rx.vstack(
                rx.hstack(
                    rx.heading("Flower shop", as_="h1", class_name="catalog-title"),
                    rx.cond(S.loading, rx.spinner(size="2"),
                            rx.text(S.total_products, class_name="catalog-count")),
                    align="center", spacing="3"),
                rx.text("Find a flower. Choose your finishing touches.", class_name="catalog-intro"),
                spacing="2"),
            search_form("Search flowers..."),
            justify="between", align="center", spacing="5", wrap="wrap", width="100%",
            class_name="catalog-heading"),
        rx.hstack(catalog_categories(), catalog_sort(),
                  justify="between", align="center", spacing="4", wrap="wrap", width="100%",
                  class_name="catalog-toolbar"),
        rx.cond(S.products.length() > 0,
            rx.grid(rx.foreach(S.products, product_card), width="100%",
                    class_name="catalog-grid", aria_busy=S.loading),
            rx.center(
                rx.vstack(
                    rx.box(rx.icon("flower-2", size=28), class_name="catalog-empty-icon"),
                    rx.heading("No flowers found.", size="5"),
                    rx.text(rx.cond((S.search != "") | (S.category_filter != ""),
                                    "Try another search or explore a different category.",
                                    "New flowers will appear in the collection soon."),
                            class_name="catalog-empty-copy"),
                    rx.cond((S.search != "") | (S.category_filter != ""),
                            rx.button("Clear filters", on_click=S.clear_catalog,
                                      class_name="primary-button", disabled=S.loading)),
                    align="center", spacing="4"),
                min_height="340px", width="100%", class_name="catalog-empty")),
        pagination(), width="100%", spacing="6", class_name="catalog")
    return rx.box(
        header(),
        rx.box(feedback(), guard(content, "user"), class_name="page-content shop-content"),
        arrangement_dialog(), receipt_dialog(exclude_payment=True), class_name="app-shell", on_mount=set_color_mode("light"), on_unmount=S.stop_on_leave)


def _stat(label: str, value, caption: str) -> rx.Component:
    return rx.box(rx.text(label,class_name="stat-label"),rx.text(value,class_name="stat-value"),
        rx.text(caption,class_name="stat-caption"),class_name="stat-panel")


def _admin_products() -> rx.Component:
    return rx.vstack(
        rx.hstack(
            rx.hstack(rx.el.button("Active",type="button",on_click=S.set_archived_view(False),
                    aria_pressed=~S.archived_view,disabled=S.loading),
                rx.el.button("Archived",type="button",on_click=S.set_archived_view(True),
                    aria_pressed=S.archived_view,disabled=S.loading),
                spacing="1",align="center",class_name="inventory-tabs",role="group",aria_label="Product visibility"),
            search_form("Search products..."),
            justify="between",align="center",spacing="4",wrap="wrap",width="100%",class_name="inventory-toolbar"),
        rx.cond(S.products.length()>0,
            rx.fragment(
                rx.box(rx.table.root(
                    rx.table.header(rx.table.row(*[rx.table.column_header_cell(label) for label in
                        ("Product","Category","Price","Available","Status","Actions")])),
                    rx.table.body(rx.foreach(S.products,inventory_row)),width="100%",variant="surface",size="2"),
                    class_name="desktop-inventory",tab_index=0,role="region",aria_label="Product inventory"),
                rx.grid(rx.foreach(S.products,inventory_mobile),columns="1",spacing="4",width="100%",class_name="mobile-inventory")),
            rx.center(rx.vstack(
                rx.heading(rx.cond(S.archived_view,"No archived products","No products found"),size="5"),
                rx.text("Try another search or add a product to your catalog.",class_name="section-description"),
                rx.cond(~S.archived_view,rx.button("Add product",on_click=S.new_product,class_name="primary-button")),
                align="center",spacing="3"),min_height="240px",width="100%",class_name="inventory-empty")),
        rx.hstack(rx.text(S.total_products," products",class_name="form-help"),
            rx.text("Sold out: 0. Low stock: 1-5. Overstock: 50+.",class_name="form-help"),
            justify="between",align="center",width="100%",spacing="3",wrap="wrap",class_name="inventory-footnote"),
        pagination(show_icons=False),spacing="0",width="100%",class_name="inventory-section",id="inventory")


def _admin_orders() -> rx.Component:
    return rx.vstack(
        rx.hstack(rx.text("Latest 20 orders",class_name="section-title"),
            rx.text("Newest first",class_name="form-help"),justify="between",align="center",
            width="100%",spacing="4",class_name="section-heading"),
        rx.cond(S.orders.length()>0,
            rx.box(rx.table.root(
                rx.table.header(rx.table.row(*[rx.table.column_header_cell(label) for label in
                    ("Order","Customer","Items","Total","Placed")])),
                rx.table.body(rx.foreach(S.orders,order_row)),width="100%",variant="surface",size="2"),
                class_name="orders-table",tab_index=0,role="region",aria_label="Customer orders"),
            rx.vstack(rx.heading("No orders yet",size="4"),
                rx.text("Completed checkouts will appear here with the customer's arrangement details.",class_name="section-description"),
                spacing="2",align="start",class_name="orders-empty",width="100%")),
        spacing="0",width="100%",class_name="orders-section",id="recent-orders")


def admin() -> rx.Component:
    workspace=rx.vstack(
        rx.hstack(
            rx.vstack(rx.text("STORE MANAGEMENT",class_name="eyebrow"),
                rx.heading(rx.match(S.admin_section,("products","Products"),("supplies","Customization stock"),"Orders"),
                    as_="h1",class_name="page-title admin-title"),
                rx.text(rx.match(S.admin_section,
                    ("products","Manage your catalog, prices, and product availability."),
                    ("supplies","Manage flower colors, wrapping, and ribbon quantities."),
                    "Review purchases and the arrangements your customers chose."),class_name="page-intro"),
                spacing="2",align="start"),
            rx.cond(S.admin_section=="products",rx.button("Add product",on_click=S.new_product,
                disabled=S.loading | S.form_saving,class_name="primary-button admin-add-product")),
            justify="between",align="center",width="100%",spacing="5",wrap="wrap",class_name="admin-heading"),
        rx.cond(S.admin_section=="products",rx.grid(
            _stat("Active products",S.active_products,"In your catalog"),
            _stat("Available units",S.total_units,"Across active products"),
            _stat("Needs attention",S.low_products,"Low stock or sold out"),
            _stat("Orders",S.order_count,"Completed checkouts"),
            columns={"initial":"2","lg":"4"},spacing="0",width="100%",class_name="admin-stats")),
        feedback(show_icons=False),
        rx.match(S.admin_section,("products",_admin_products()),("supplies",component_inventory()),_admin_orders()),
        width="100%",spacing="5",class_name="admin-workspace",id="admin-workspace")
    layout=rx.box(admin_sidebar(),workspace,
        class_name=rx.cond(S.admin_sidebar_minimized,"admin-layout sidebar-minimized","admin-layout"))
    return rx.box(admin_header(),rx.box(guard(layout,"admin"),class_name="admin-page"),product_dialog(),
        class_name="app-shell admin-shell",on_mount=set_color_mode("light"),on_unmount=S.stop_on_leave)


def cart() -> rx.Component:
    content=rx.vstack(
        rx.link(rx.icon("arrow-left",size=15),"Back to the collection",href="/shop",class_name="cart-back-link"),
        rx.hstack(
            rx.vstack(rx.text("A LITTLE JOY, GATHERED",class_name="eyebrow"),
                rx.hstack(rx.heading("Your cart",as_="h1",class_name="page-title customer-title"),
                    rx.cond(S.cart_count>0,rx.text(S.cart_count," items",class_name="customer-count")),
                    align="center",spacing="4",wrap="wrap"),
                rx.text("Select the arrangements you want to order. Your total updates as you choose.",class_name="customer-intro"),spacing="3"),
            rx.link(rx.icon("receipt-text",size=17),"My orders",href="/orders",class_name="secondary-link"),
            justify="between",align="end",spacing="5",wrap="wrap",width="100%",class_name="customer-heading"),
        rx.cond(S.cart.length()>0,
            rx.grid(rx.vstack(
                rx.hstack(rx.checkbox("Select all",checked=S.all_cart_selected,on_change=S.set_all_cart_selected,
                        disabled=S.checking_out | (S.busy_id!=0),class_name="cart-select-all",size="2"),
                    rx.text(S.selected_cart_count," of ",S.cart_count," items selected",class_name="cart-selection-count",aria_live="polite"),
                    justify="between",align="center",wrap="wrap",spacing="3",width="100%",class_name="cart-selection-bar"),
                rx.foreach(S.cart_display,cart_line),spacing="4",width="100%"),
                rx.box(rx.text("ALMOST YOURS",class_name="eyebrow"),
                    rx.heading("Your selected order",as_="h2",size="5",margin_top="10px"),
                    rx.text("Only selected arrangements are included. The rest stay in your cart.",class_name="cart-selection-note"),
                    rx.hstack(rx.text("Selected items",color='var(--muted)'),rx.text(S.selected_cart_count),justify="between",margin_top="26px"),
                    rx.hstack(rx.text("Subtotal",color='var(--muted)'),rx.text(S.selected_cart_total),justify="between",margin_top="16px"),
                    rx.separator(width="100%",margin_y="20px"),
                    rx.hstack(rx.text("Total",weight="medium"),rx.text(S.selected_cart_total,class_name="checkout-total",aria_live="polite",aria_atomic=True),justify="between",align="center",wrap="wrap",spacing="3"),
                    rx.cond(S.selected_cart_count==0,
                        rx.text("Select an arrangement to see your order total and continue.",class_name="cart-selection-note",role="status"),
                        rx.cond(~S.selected_checkout_allowed,rx.callout("Stock changed for a selected item. Adjust its quantity or deselect it before checkout.",color_scheme="amber",margin_top="20px"))),
                    rx.box(rx.text("Payment method",class_name="payment-heading"),
                        rx.text("Simulation only. No money or account details are needed.",class_name="payment-note"),
                        rx.vstack(*[rx.el.button(
                            rx.el.span(label,class_name="payment-option-name"),rx.el.span("Demo",class_name="payment-demo-tag"),
                            type="button",on_click=S.set_payment_method(key),aria_pressed=S.payment_method==key,
                            disabled=S.checking_out,class_name=rx.cond(S.payment_method==key,"payment-option selected","payment-option"))
                            for key,label in (("gcash","GCash"),("maya","Maya"),("card","Bank card"))],
                            spacing="2",width="100%",role="group",aria_label="Choose a simulated payment method"),
                        rx.cond(S.payment_error!="",rx.text(S.payment_error,class_name="field-error",role="alert")),
                        class_name="payment-methods"),
                    rx.cond(S.payment_method=="",rx.text("Choose a payment method to continue.",class_name="form-help",margin_top="14px")),
                    confirm_action(rx.button(rx.cond(S.checking_out,"Simulating payment...","Pay " + S.selected_cart_total + " with demo funds"),
                        type="button",loading=S.checking_out,aria_busy=S.checking_out,
                        disabled=~S.selected_checkout_allowed | S.checking_out | (S.busy_id!=0) | (S.payment_method==""),
                        width="100%",class_name="primary-button",margin_top="24px"),
                        "Place this demo order?", "Confirm " + S.selected_cart_total + " for your selected arrangements using " +
                            rx.match(S.payment_method,("gcash","GCash"),("maya","Maya"),"Bank card").to(str) +
                            " demo funds. Unselected items stay in your cart. No real money will be charged.",
                        S.checkout, confirm_label="Confirm demo payment", cancel_label="Review cart"),
                    rx.text("This confirms your order without charging real money.",size="1",color='var(--muted)',margin_top="12px",text_align="center"),
                    rx.link("Keep browsing",href="/shop",class_name="keep-browsing"),class_name="checkout-panel"),
                columns={"initial":"1","lg":"2"},spacing="6",width="100%",class_name="cart-grid"),
            rx.box(
                rx.box(rx.image(src="/home-garden.svg",alt="",class_name="cart-empty-art"),class_name="cart-empty-visual"),
                rx.vstack(
                    rx.box(rx.icon("shopping-bag",size=22),class_name="customer-empty-icon"),
                    rx.heading("A little space for something lovely.",as_="h2",class_name="customer-empty-title"),
                    rx.text("Your cart is empty. Find a flower you love, choose its colors and wrapping, and make it your own.",class_name="customer-empty-copy"),
                    rx.hstack(
                        rx.link("Browse flowers",rx.icon("arrow-right",size=17),href="/shop",class_name="primary-link cart-action"),
                        rx.link("View my orders",href="/orders",class_name="cart-history-link"),
                        spacing="5",align="center",wrap="wrap"),
                    align="start",spacing="4",class_name="cart-empty-copy"),class_name="cart-empty-panel")),
        rx.box(
            rx.hstack(rx.box(rx.icon("receipt-text",size=21),class_name="customer-empty-icon"),
                rx.vstack(rx.heading("Already found your flowers?",as_="h2",size="3"),
                    rx.text("Your past purchases and receipts are waiting in My orders.",size="2",color="var(--muted)"),spacing="2"),
                align="center",spacing="4"),
            rx.link("View order history",rx.icon("arrow-up-right",size=16),href="/orders",class_name="cart-history-link"),
            class_name="cart-history-strip"),
        spacing="6",width="100%")
    return rx.box(header(),rx.box(feedback(),guard(content,"user"),class_name="page-content cart-content"),receipt_dialog(),
        class_name="app-shell",on_mount=set_color_mode("light"),on_unmount=S.stop_on_leave)


def _history_card(order: rx.Var[OrderView]) -> rx.Component:
    return rx.box(
        rx.hstack(
            rx.vstack(rx.text(order["reference"],class_name="history-reference"),
                rx.text(order["placed"],class_name="history-date"),spacing="2"),
            rx.text(rx.icon("circle-check",size=14),"Confirmed",class_name="history-status"),
            align="start",justify="between",spacing="4",wrap="wrap",width="100%"),
        rx.box(rx.text(order["summary"],class_name="history-summary"),class_name="history-items"),
        rx.hstack(
            rx.vstack(rx.text("ORDER TOTAL",class_name="eyebrow"),rx.text(order["total"],class_name="history-total"),spacing="1"),
            rx.button(rx.cond(S.opening_order_id==order["id"],"Opening...","View receipt"),rx.icon("arrow-up-right",size=16),
                on_click=S.open_order_receipt(order["id"]),disabled=S.opening_order_id!=0,loading=S.opening_order_id==order["id"],
                aria_label="View receipt for "+order["reference"],
                variant="outline",class_name="history-receipt-button"),
            justify="between",align="center",spacing="4",wrap="wrap",width="100%"),
        rx.link("Make a flower letter",href="/make-gift/"+order["id"].to_string(),class_name="history-gift-link"),
        class_name="history-card",as_="article")


def order_history() -> rx.Component:
    content = rx.vstack(
        rx.link(rx.icon("arrow-left",size=15),"Back to the collection",href="/shop",class_name="cart-back-link"),
        rx.hstack(
            rx.vstack(rx.text("YOUR BLOOMS, REMEMBERED",class_name="eyebrow"),
                rx.heading("My orders",as_="h1",class_name="page-title customer-title"),
                rx.text("Every little joy, all in one place. View your past purchases and their receipts.",class_name="customer-intro"),spacing="3"),
            rx.link("Browse flowers",rx.icon("arrow-right",size=17),href="/shop",class_name="secondary-link"),
            align="end",justify="between",spacing="5",wrap="wrap",width="100%",class_name="customer-heading"),
        rx.cond(S.my_orders.length()>0,
            rx.vstack(
                rx.hstack(rx.text(S.history_total,rx.cond(S.history_total==1," order"," orders"),class_name="history-count"),
                    rx.text("Newest first",size="1",color="var(--muted)"),justify="between",width="100%"),
                rx.grid(rx.foreach(S.my_orders,_history_card),class_name="history-grid",width="100%"),
                pagination(),spacing="5",width="100%"),
            rx.center(rx.vstack(
                rx.box(rx.icon("receipt-text",size=25),class_name="customer-empty-icon"),
                rx.heading("Your story starts with a bloom.",as_="h2",class_name="customer-empty-title"),
                rx.text("You haven't placed any orders yet. Your completed purchases will appear here.",class_name="customer-empty-copy"),
                rx.link("Find your first flowers",rx.icon("arrow-right",size=17),href="/shop",class_name="primary-link cart-action"),
                spacing="5",align="center"),class_name="history-empty",width="100%")),
        spacing="6",width="100%")
    return rx.box(header(),rx.box(feedback(),guard(content,"user"),class_name="page-content history-content"),
        receipt_dialog(),class_name="app-shell",on_mount=set_color_mode("light"),on_unmount=S.stop_on_leave)
