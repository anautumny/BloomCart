"""Consistent confirmations for consequential actions, without extra database work."""
import reflex as rx


def confirm_action(trigger: rx.Component, title, description, action, *,
                   confirm_label="Confirm", cancel_label="Cancel", destructive=False) -> rx.Component:
    return rx.alert_dialog.root(
        rx.alert_dialog.trigger(trigger),
        confirmation_content(title, description, action, confirm_label=confirm_label,
                             cancel_label=cancel_label, destructive=destructive))


def confirmation_content(title, description, action, *, confirm_label="Confirm",
                         cancel_label="Cancel", destructive=False) -> rx.Component:
    return rx.alert_dialog.content(
            rx.alert_dialog.title(title, class_name="confirmation-title"),
            rx.alert_dialog.description(description, class_name="confirmation-description"),
            rx.hstack(
                rx.alert_dialog.cancel(rx.button(cancel_label, type="button", variant="outline")),
                rx.alert_dialog.action(rx.button(confirm_label, type="button", on_click=action,
                    class_name="confirmation-danger" if destructive else "primary-button")),
                justify="end", spacing="3", wrap="wrap", class_name="confirmation-actions"),
            max_width="440px", class_name="confirmation-dialog")


def logout_button(*, admin=False) -> rx.Component:
    from bloomcart.backend.state import AppState as S
    from bloomcart.backend.gift_state import GiftState as G
    return confirm_action(
        rx.button(rx.cond(S.signing_out, "Logging out...", "Log out"), type="button",
            disabled=S.signing_out | S.form_saving | S.component_saving | S.checking_out | S.adding_arrangement | S.buying_now | G.saving,
            loading=S.signing_out, aria_busy=S.signing_out,
            variant="outline" if admin else "ghost", class_name="admin-logout" if admin else "logout"),
        "Log out of BloomCart?",
        "Your cart and orders will stay saved. Save any unfinished edits before leaving.",
        S.logout, confirm_label="Log out", cancel_label="Stay signed in")
