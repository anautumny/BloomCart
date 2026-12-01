"""Consistent inline errors and accessible field associations."""
import reflex as rx


def error_props(errors, key, input_id):
    invalid = errors.get(key, "") != ""
    return {"aria_invalid": invalid,
        "aria_describedby": rx.cond(invalid, input_id + "-error", "")}


def field_error(errors, key, input_id):
    return rx.cond(errors.get(key, "") != "",
        rx.text(errors.get(key, ""), id=input_id + "-error", role="alert", class_name="field-error"))
