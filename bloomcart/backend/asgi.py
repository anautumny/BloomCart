"""Production factory for the pinned Reflex version, serving the exported frontend."""


def create_app():
    from reflex.config import get_config
    get_config()  # Load rxconfig before registering application State classes.
    from bloomcart.bloomcart import app
    return app()
