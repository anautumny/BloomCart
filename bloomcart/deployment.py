"""Render deployment validation shared by build and runtime launchers."""
from urllib.parse import urlsplit


def https_origin(value):
    url = urlsplit(value)
    if (url.scheme != "https" or not url.hostname or url.username or url.password or
            url.path not in {"", "/"} or url.query or url.fragment or
            url.hostname in {"localhost", "127.0.0.1", "::1"}):
        raise ValueError("Set BLOOMCART_PUBLIC_URL or RENDER_EXTERNAL_URL to your public HTTPS origin.")
    return value.rstrip("/")


def render_environment(source, *, runtime=False):
    env = dict(source)
    origin = https_origin(env.get("BLOOMCART_PUBLIC_URL") or env.get("RENDER_EXTERNAL_URL", ""))
    for name in ("FIREBASE_PROJECT_ID", "FIREBASE_API_KEY"):
        if not env.get(name) or env[name].startswith("your-"):
            raise ValueError(f"Set {name} in the Render service environment.")
    env.update(BLOOMCART_BACKEND="firebase", BLOOMCART_PUBLIC_URL=origin,
        BLOOMCART_API_URL=origin, REFLEX_DEPLOY_URL=origin, REFLEX_USE_NPM="1",
        REFLEX_USE_GRANIAN="false", REFLEX_TELEMETRY_ENABLED="false")
    if runtime:
        if not env.get("GOOGLE_APPLICATION_CREDENTIALS"):
            raise ValueError("Upload the Firebase service-account file as a Render Secret File and set GOOGLE_APPLICATION_CREDENTIALS.")
        port = int(env.get("PORT", "10000"))
        if not 1 <= port <= 65535:
            raise ValueError("PORT must be a valid TCP port.")
        env.update(PORT=str(port), __REFLEX_SKIP_COMPILE="true", REFLEX_ENV_MODE="prod",
            __REFLEX_MOUNT_FRONTEND_COMPILED_APP="true", WEB_CONCURRENCY="1")
    else:
        env.update(CI="1", GOOGLE_APPLICATION_CREDENTIALS="")
    return env
