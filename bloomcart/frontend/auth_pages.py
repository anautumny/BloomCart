"""Public authentication screens built from Python Reflex components."""
import reflex as rx
from reflex.style import set_color_mode

from bloomcart.frontend.components import brand
from bloomcart.backend.state import AppState as S
from bloomcart.frontend.validation import error_props, field_error


def _password_input(input_id: str, name: str, disabled, *, new_password: bool = False) -> rx.Component:
    visible = rx.client_state(False)
    field_name = name.replace("_", " ")
    return rx.input(
        rx.input.slot(
            rx.button(
                rx.cond(visible.value, rx.icon("eye-off", size=16), rx.icon("eye", size=16)),
                rx.cond(visible.value, "Hide", "Show"),
                type="button", on_click=visible.set(lambda shown: ~shown),
                aria_label=rx.cond(visible.value, "Hide " + field_name, "Show " + field_name),
                aria_controls=input_id, aria_pressed=visible.value, disabled=disabled,
                variant="ghost", class_name="password-toggle"),
            side="right", padding_left="0", padding_right="2px"),
        id=input_id, name=name, type=rx.cond(visible.value, "text", "password"),
        auto_complete="new-password" if new_password else "current-password",
        required=True, min_length=8 if new_password else None, max_length=256,
        on_change=S.clear_signup_error(name) if new_password else S.clear_login_error(name),
        **error_props(S.signup_errors if new_password else S.login_errors, name, input_id),
        disabled=disabled, width="100%", class_name="password-input")


def _auth_shell(panel: rx.Component) -> rx.Component:
    return rx.box(
        rx.box(rx.hstack(
            brand(),
            rx.link(rx.hstack(rx.icon("arrow-left", size=15), rx.text("Back to home"),
                             align="center", spacing="2"),
                    href="/", class_name="header-link"),
            justify="between", align="center", width="100%", wrap="wrap", spacing="4"),
            as_="header", class_name="login-header"),
        rx.grid(
            rx.box(rx.image(src="/home-garden.svg", alt="A decorative garden with peach and ivory flowers, green leaves and scattered binary marks.",
                            class_name="login-art"), class_name="login-visual"),
            panel, columns={"initial": "1", "md": "2"}, spacing="8", class_name="login-layout"),
        class_name="app-shell login-page",on_mount=set_color_mode("light"))


def login() -> rx.Component:
    panel = rx.box(
        rx.text("WELCOME TO BLOOMCART", class_name="eyebrow"),
        rx.heading("A little joy starts here.", as_="h1", size="7", margin_top="16px"),
        rx.text("Log in with your email or username and password.", size="2", color="var(--muted)", margin_top="14px"),
        rx.form(rx.vstack(
            rx.vstack(rx.el.label("Email or username", html_for="login-email"),
                rx.input(id="login-email", name="email", type="text", value=S.login_email,
                    on_change=S.set_login_email, auto_complete="username", required=True,
                    **error_props(S.login_errors, "email", "login-email"),
                    max_length=254, disabled=S.signing_in, width="100%"),
                field_error(S.login_errors, "email", "login-email"),
                spacing="2", width="100%", class_name="form-field"),
            rx.vstack(rx.el.label("Password", html_for="login-password"),
                _password_input("login-password", "password", S.signing_in),
                field_error(S.login_errors, "password", "login-password"),
                spacing="2", width="100%", class_name="form-field"),
            rx.cond(S.login_error != "", rx.text(S.login_error, role="alert", class_name="field-error")),
            rx.button(rx.cond(S.signing_in, "Logging in...", "Log in"), type="submit",
                loading=S.signing_in, disabled=S.signing_in, width="100%", class_name="primary-button"),
            spacing="5", width="100%"), on_submit=S.login, no_validate=True, reset_on_submit=False, margin_top="28px"),
        rx.text("New here? ", rx.link("Sign up", href="/signup", class_name="auth-text-link"),
            size="2", color="var(--muted)", margin_top="24px"), class_name="login-panel")
    return _auth_shell(panel)


def _signup_field(label: str, key: str, control: rx.Component) -> rx.Component:
    return rx.vstack(
        rx.el.label(label, html_for="signup-" + key.replace("_", "-")), control,
        field_error(S.signup_errors, key, "signup-" + key.replace("_", "-")),
        spacing="2", width="100%", class_name="form-field")


def signup() -> rx.Component:
    return _auth_shell(rx.box(
        rx.text("MAKE ROOM FOR A LITTLE JOY", class_name="eyebrow"),
        rx.heading("Your first bloom starts here.", as_="h1", size="7", margin_top="16px"),
        rx.text("Create an account to gather your favorite flowers.", size="2", color='var(--muted)',
                line_height="1.8", margin_top="14px"),
        rx.form(rx.vstack(
            _signup_field("Name", "name", rx.input(
                id="signup-name", name="name", value=S.signup_name, on_change=S.set_signup_name,
                **error_props(S.signup_errors, "name", "signup-name"),
                auto_complete="name", required=True, max_length=80, disabled=S.signing_up, width="100%")),
            _signup_field("Username", "username", rx.input(
                id="signup-username", name="username", value=S.signup_username,
                **error_props(S.signup_errors, "username", "signup-username"),
                on_change=S.set_signup_username, auto_complete="username", required=True,
                min_length=3, max_length=24, pattern="[A-Za-z0-9_]{3,24}",
                disabled=S.signing_up | S.signing_in, width="100%")),
            rx.text("3-24 letters, numbers or underscores. Usernames are not case-sensitive.", size="1", color="var(--muted)"),
            _signup_field("Email", "email", rx.input(
                id="signup-email", name="email", type="email", value=S.signup_email,
                **error_props(S.signup_errors, "email", "signup-email"),
                on_change=S.set_signup_email, auto_complete="email", required=True, max_length=254,
                disabled=S.signing_up, width="100%")),
            _signup_field("Password", "password", _password_input(
                "signup-password", "password", S.signing_up, new_password=True)),
            rx.text("Use at least 8 characters.", size="1", color='var(--muted)'),
            _signup_field("Confirm password", "password_confirmation", _password_input(
                "signup-password-confirmation", "password_confirmation", S.signing_up, new_password=True)),
            rx.cond(S.signup_error != "", rx.text(S.signup_error, role="alert", class_name="field-error")),
            rx.button(rx.cond(S.signing_up, "Creating your account...", "Sign up"), type="submit",
                      disabled=S.signing_up | S.signing_in, loading=S.signing_up, aria_busy=S.signing_up, width="100%", class_name="primary-button"),
            spacing="4", width="100%"), on_submit=S.register, no_validate=True, reset_on_submit=False, margin_top="28px"),
        rx.text("Already have an account? ", rx.link("Log in", href="/login", class_name="auth-text-link"),
                size="2", color='var(--muted)', margin_top="24px"),
        class_name="login-panel signup-panel"))
