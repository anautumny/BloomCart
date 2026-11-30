"""Public authentication screens built from Python Reflex components."""
import reflex as rx
from reflex.style import set_color_mode

from bloomcart.components import brand
from bloomcart.state import AppState as S
from bloomcart.settings import BACKEND
from bloomcart.google_auth import google_button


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


def login(admin_mode: bool = False) -> rx.Component:
    title = "Your inventory, in bloom." if admin_mode else "A little joy starts here."
    intro = ("Log in with your admin account to manage stock and incoming orders." if admin_mode
             else "Log in to explore the collection and create your cart.")
    demo_email = "admin@bloomcart.local" if admin_mode else "user@bloomcart.local"
    demo_password = "AdminBloom!2026" if admin_mode else "UserBloom!2026"
    panel = rx.box(
        rx.text("ADMIN LOGIN" if admin_mode else "WELCOME TO BLOOMCART", class_name="eyebrow"),
        rx.heading(title, as_="h1", size="7", margin_top="16px"),
        rx.text(intro, size="2", color='var(--muted)', line_height="1.8", margin_top="14px"),
        *([google_button("Continue with Google", S.signing_in | S.signing_up),
           rx.text("or use your password", class_name="auth-divider")] if BACKEND == "firebase" else []),
        rx.form(rx.vstack(
            rx.vstack(
                rx.el.label("Email or username", html_for="login-email"),
                rx.input(id="login-email", name="email", type="text", value=S.login_email,
                         on_change=S.set_login_email, auto_complete="username", required=True,
                         max_length=254, disabled=S.signing_in, width="100%"),
                spacing="2", width="100%", class_name="form-field"),
            rx.vstack(
                rx.el.label("Password", html_for="login-password"),
                _password_input("login-password", "password", S.signing_in),
                spacing="2", width="100%", class_name="form-field"),
            rx.cond(S.login_error != "", rx.text(S.login_error, role="alert", class_name="field-error")),
            rx.button(rx.cond(S.signing_in, "Logging in...", "Log in as admin" if admin_mode else "Log in"),
                      type="submit", disabled=S.signing_in, loading=S.signing_in, aria_busy=S.signing_in, width="100%", class_name="primary-button"),
            spacing="5", width="100%"), on_submit=S.login_admin if admin_mode else S.login,
            reset_on_submit=False, margin_top="28px"),
        *([] if admin_mode else [
            rx.text("New here? ", rx.link("Sign up", href="/signup", class_name="auth-text-link"),
                    size="2", color='var(--muted)', margin_top="24px")]),
        *([rx.el.details(
            rx.el.summary("Demo account"), rx.text("Email: " + demo_email, size="1"),
            rx.text("Password: " + demo_password, size="1"), class_name="demo-accounts")] if BACKEND == "sqlite" else []),
        class_name="login-panel")
    return _auth_shell(panel)


def admin_login() -> rx.Component:
    return login(admin_mode=True)


def _signup_field(label: str, key: str, control: rx.Component) -> rx.Component:
    return rx.vstack(
        rx.el.label(label, html_for="signup-" + key.replace("_", "-")), control,
        rx.cond(S.signup_errors.get(key, "") != "",
                rx.text(S.signup_errors.get(key, ""), role="alert", class_name="field-error")),
        spacing="2", width="100%", class_name="form-field")


def signup() -> rx.Component:
    return _auth_shell(rx.box(
        rx.text("MAKE ROOM FOR A LITTLE JOY", class_name="eyebrow"),
        rx.heading("Your first bloom starts here.", as_="h1", size="7", margin_top="16px"),
        rx.text("Create an account to gather your favorite flowers.", size="2", color='var(--muted)',
                line_height="1.8", margin_top="14px"),
        *([rx.text("Email signup requires confirmation through a link sent to your inbox.",
                   size="1", color="var(--muted)", margin_top="10px")] if BACKEND == "firebase" else []),
        *([google_button("Sign up with Google", S.signing_in | S.signing_up),
           rx.text("or sign up with email", class_name="auth-divider")] if BACKEND == "firebase" else []),
        rx.form(rx.vstack(
            _signup_field("Name", "name", rx.input(
                id="signup-name", name="name", value=S.signup_name, on_change=S.set_signup_name,
                auto_complete="name", required=True, max_length=80, disabled=S.signing_up, width="100%")),
            _signup_field("Username", "username", rx.input(
                id="signup-username", name="username", value=S.signup_username,
                on_change=S.set_signup_username, auto_complete="username", required=True,
                min_length=3, max_length=24, pattern="[A-Za-z0-9_]{3,24}",
                disabled=S.signing_up | S.signing_in, width="100%")),
            rx.text("3-24 letters, numbers or underscores. Usernames are not case-sensitive.", size="1", color="var(--muted)"),
            _signup_field("Email", "email", rx.input(
                id="signup-email", name="email", type="email", value=S.signup_email,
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
            spacing="4", width="100%"), on_submit=S.register, reset_on_submit=False, margin_top="28px"),
        rx.text("Already have an account? ", rx.link("Log in", href="/login", class_name="auth-text-link"),
                size="2", color='var(--muted)', margin_top="24px"),
        class_name="login-panel signup-panel"))


def _google_setup_field(label, key, control):
    return rx.vstack(
        rx.el.label(label, html_for="google-" + key.replace("_", "-")), control,
        rx.cond(S.google_setup_errors.get(key, "") != "",
                rx.text(S.google_setup_errors.get(key, ""), role="alert", class_name="field-error")),
        spacing="2", width="100%", class_name="form-field")


def account_setup():
    return _auth_shell(rx.box(
        rx.text("ONE LAST STEP", class_name="eyebrow"),
        rx.heading("Make yourself at home.", as_="h1", size="7", margin_top="16px"),
        rx.text("Connected with Google as ", S.google_setup_email, size="2", margin_top="14px", overflow_wrap="anywhere"),
        rx.text(rx.cond(S.google_password_required,
            "Choose a username and create a BloomCart password. You can then log in with Google, email or username.",
            "Choose a username to finish setup. Your existing password stays the same."),
            size="2", color="var(--muted)", line_height="1.8", margin_top="14px"),
        rx.form(rx.vstack(
            _google_setup_field("Username", "username", rx.input(
                id="google-username", name="username", value=S.google_setup_username,
                on_change=S.set_google_setup_username, auto_complete="username", required=True,
                min_length=3, max_length=24, pattern="[A-Za-z0-9_]{3,24}",
                disabled=S.completing_google, width="100%")),
            rx.text("3-24 letters, numbers or underscores. Usernames are not case-sensitive.", size="1", color="var(--muted)"),
            rx.cond(S.google_password_required, rx.vstack(
                _google_setup_field("Create password", "password", _password_input(
                    "google-password", "password", S.completing_google, new_password=True)),
                rx.text("Use at least 8 characters. Choose a password for BloomCart; don't enter your Google password.",
                    size="1", color="var(--muted)"),
                _google_setup_field("Confirm password", "password_confirmation", _password_input(
                    "google-password-confirmation", "password_confirmation", S.completing_google,
                    new_password=True)), spacing="4", width="100%")),
            rx.cond(S.google_setup_error != "", rx.text(S.google_setup_error, role="alert", class_name="field-error")),
            rx.button(rx.cond(S.completing_google, "Finishing setup...", "Finish setup"), type="submit",
                disabled=S.completing_google, loading=S.completing_google, aria_busy=S.completing_google, width="100%", class_name="primary-button"),
            rx.button("Cancel", type="button", on_click=S.cancel_google_setup,
                disabled=S.completing_google, variant="ghost", width="100%"),
            spacing="4", width="100%"), on_submit=S.complete_google_setup, reset_on_submit=False, margin_top="28px"),
        class_name="login-panel signup-panel"))


def verify_email():
    return _auth_shell(rx.box(
        rx.text("CONFIRM YOUR EMAIL", class_name="eyebrow"),
        rx.heading("Check your inbox.", as_="h1", size="7", margin_top="16px"),
        rx.text(S.verification_email, size="2", margin_top="14px", overflow_wrap="anywhere"),
        rx.text(rx.cond(S.verification_sent,
            "We've sent a confirmation link to this address. Open it, then return here to continue.",
            "Confirm this email address before continuing. If you don't have a verification email, use Resend below."),
            size="2", color="var(--muted)", line_height="1.8", margin_top="14px"),
        rx.text("Check your spam folder too. You can also return to login after confirming your email.",
            size="1", color="var(--muted)", margin_top="14px"),
        rx.vstack(
            rx.cond(S.verification_error != "", rx.text(S.verification_error, role="alert", class_name="field-error")),
            rx.cond(S.verification_notice != "", rx.text(S.verification_notice, role="status", size="2")),
            rx.button(rx.cond(S.checking_verification, "Checking...", "I've confirmed my email"), type="button",
                on_click=S.check_email_verification, disabled=S.checking_verification | S.resending_verification,
                loading=S.checking_verification, aria_busy=S.checking_verification,
                width="100%", class_name="primary-button"),
            rx.button(rx.cond(S.resending_verification, "Sending...", "Resend verification email"), type="button",
                on_click=S.resend_verification_email, disabled=S.checking_verification | S.resending_verification,
                loading=S.resending_verification, aria_busy=S.resending_verification,
                width="100%", variant="outline"),
            rx.button("Back to login", type="button", on_click=S.cancel_email_verification,
                disabled=S.checking_verification | S.resending_verification, width="100%", variant="ghost"),
            spacing="4", width="100%", margin_top="28px"),
        class_name="login-panel signup-panel"))
