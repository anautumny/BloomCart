"""Admin controls for flower stems, wrappers and ribbon inventory."""
import reflex as rx
from bloomcart.domain.art_catalog import FLOWERS
from bloomcart.domain.inventory import ComponentField
from bloomcart.backend.state import AppState as S
from bloomcart.frontend.confirmations import confirm_action, logout_button
from bloomcart.frontend.validation import error_props, field_error


def _stock_field(field: rx.Var[ComponentField]) -> rx.Component:
    return rx.vstack(
        rx.el.label(field["name"],html_for="component-"+field["key"]),
        rx.input(rx.input.slot(rx.text(field["unit"],class_name="form-help"),side="right"),
            id="component-"+field["key"],name=field["key"],value=field["value"],
            on_change=lambda value:S.set_component_quantity(field["key"],value),type="number",
            **error_props(S.component_errors, field["key"], "component-"+field["key"]),
            min="0",max="100000",step="1",required=True,disabled=S.component_saving,width="100%"),
        field_error(S.component_errors, field["key"], "component-"+field["key"]),
        spacing="2",align="stretch",class_name="form-field component-field",key=field["key"])


def component_inventory() -> rx.Component:
    return rx.vstack(
        rx.hstack(
            rx.vstack(rx.heading("Supply quantities",as_="h2",class_name="section-title"),
                rx.text("Update the quantities you have on hand.",class_name="section-description"),
                spacing="2",align="start"),
            rx.badge(rx.cond(S.component_tracking,"Tracking enabled","Setup needed"),
                class_name=rx.cond(S.component_tracking,"stock-badge status-healthy","stock-badge status-low")),
            justify="between",align="center",spacing="4",wrap="wrap",width="100%",class_name="section-heading"),
        rx.form(
            rx.vstack(
                rx.hstack(
                    rx.hstack(*[rx.el.button(label,type="button",on_click=S.set_component_group(key),
                        aria_pressed=S.component_group==key,disabled=S.component_saving)
                        for key,label in (("flowers","Flower stems"),("wraps","Wrapping"),("ribbons","Ribbons"))],
                        spacing="1",align="center",class_name="inventory-tabs",role="group",aria_label="Customization stock group"),
                    rx.cond(S.component_group=="flowers",rx.hstack(
                        rx.el.label("Flower design",html_for="component-flower",class_name="form-help"),
                        rx.select.root(rx.select.trigger(id="component-flower",min_width="150px"),
                            rx.select.content(*[rx.select.item(value["name"],value=key) for key,value in FLOWERS.items()]),
                            value=S.component_flower,on_change=S.set_component_flower,disabled=S.component_saving),
                        spacing="3",align="center",wrap="wrap")),
                    justify="between",align="center",spacing="4",wrap="wrap",width="100%"),
                rx.grid(rx.foreach(S.component_fields,_stock_field),columns={"initial":"1","sm":"2"},
                    spacing="0",width="100%",class_name="component-grid"),
                rx.el.details(rx.el.summary("How supply quantities are counted"),
                    rx.text("A single uses 1 flower stem, a bouquet 7, and a gift set 5. Each arrangement also uses 1 wrapper and 1 ribbon piece. Supplies are shared across products."),class_name="admin-stock-help"),
                rx.hstack(rx.switch(id="component-tracking",name="component_tracking",checked=S.component_tracking_edit,
                        on_change=S.set_component_tracking_edit,disabled=S.component_saving),
                    rx.vstack(rx.el.label("Enforce customization stock at checkout",html_for="component-tracking"),
                        rx.text("Enter and save your real quantities for every group first. Once enabled, missing or zero quantities are unavailable.",class_name="form-help"),
                        spacing="1",align="start"),align="start",spacing="3",width="100%",class_name="component-tracking-setting"),
                rx.cond(S.component_error!="",rx.callout(S.component_error,color_scheme="red",role="alert",width="100%")),
                spacing="5",width="100%",align="stretch",class_name="component-body"),
            rx.hstack(
                rx.text(rx.cond(S.component_dirty,"You have unsaved changes.","Quantities are saved in your store inventory."),class_name="form-help"),
                rx.hstack(rx.cond(S.component_dirty,
                    confirm_action(rx.button("Discard edits",type="button",variant="outline",disabled=S.component_saving | S.loading),
                        "Discard stock edits?", "Your unsaved quantities and tracking changes will be replaced with the saved inventory.",
                        S.reload_component_stock, confirm_label="Discard edits", cancel_label="Keep editing", destructive=True),
                    rx.button("Reload quantities",type="button",on_click=S.reload_component_stock,
                        variant="outline",disabled=S.component_saving | S.loading,loading=S.loading)),
                    rx.button(rx.cond(S.component_saving,"Saving...","Save stock"),type="submit",
                        disabled=S.component_saving | S.loading | ~S.component_dirty,loading=S.component_saving,
                        aria_busy=S.component_saving,class_name="primary-button"),spacing="3"),
                justify="between",align="center",spacing="4",wrap="wrap",class_name="component-footer"),
            on_submit=S.save_component_stock,no_validate=True,reset_on_submit=False,width="100%"),
        spacing="0",width="100%",class_name="component-section",id="customization-stock")


def admin_header() -> rx.Component:
    return rx.box(
        rx.hstack(
            rx.link("BloomCart",href="/admin",class_name="admin-brand"),
            rx.hstack(rx.text("Admin",class_name="admin-account-name"),
                logout_button(admin=True),spacing="4",align="center"),
            justify="between",align="center",width="100%",class_name="admin-header-inner"),
        as_="header",class_name="admin-header")


def admin_sidebar() -> rx.Component:
    return rx.box(
        rx.hstack(rx.cond(~S.admin_sidebar_minimized,rx.text("WORKSPACE",class_name="sidebar-label")),
            rx.el.button(rx.cond(S.admin_sidebar_minimized,"Expand","Minimize"),type="button",
                on_click=S.toggle_admin_sidebar,aria_expanded=~S.admin_sidebar_minimized,
                aria_controls="admin-navigation",class_name="sidebar-toggle"),
            justify="between",align="center",width="100%",class_name="sidebar-heading"),
        rx.el.nav(*[
            rx.el.button(rx.text(label,class_name="sidebar-link-label"),
                rx.cond(~S.admin_sidebar_minimized,rx.text(description,class_name="sidebar-link-description")),
                type="button",on_click=S.set_admin_section(key),aria_current=rx.cond(S.admin_section==key,"page","false"),
                class_name=rx.cond(S.admin_section==key,"sidebar-link selected","sidebar-link"))
            for key,label,description in (("products","Products","Catalog & availability"),
                                           ("supplies","Supplies","Colors, wraps & ribbons"),
                                           ("orders","Orders","Customer purchases"))],
            id="admin-navigation",aria_label="Admin navigation",class_name="sidebar-navigation"),
        as_="aside",class_name="admin-sidebar")
