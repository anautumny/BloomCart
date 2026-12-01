"""BloomCart runs beside other projects without sharing ports or data."""
import os
import reflex as rx
from bloomcart.config.settings import PUBLIC_APP_URL

# Use Reflex's supported Python ASGI server on Windows.
os.environ.setdefault('REFLEX_USE_GRANIAN', 'false')

config = rx.Config(
    app_name="bloomcart", frontend_port=3001, backend_port=8001,
    backend_host=os.environ.get("BLOOMCART_BACKEND_HOST", "127.0.0.1"),
    api_url=os.environ.get("BLOOMCART_API_URL", "http://localhost:8001"),
    deploy_url=PUBLIC_APP_URL or None,
    cors_allowed_origins=list(dict.fromkeys(["http://localhost:3001"] + ([PUBLIC_APP_URL] if PUBLIC_APP_URL else []))), db_url=None,
    state_manager_mode="memory", show_built_with_reflex=False, default_color_mode="light",
    plugins=[rx.plugins.RadixThemesPlugin(theme=rx.theme(appearance="light", accent_color="grass", gray_color="sand", radius="medium"))],
    disable_plugins=[rx.plugins.SitemapPlugin],
)
