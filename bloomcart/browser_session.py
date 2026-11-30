"""HttpOnly browser sessions; only short-lived, single-use handoffs enter UI events."""
import asyncio
import json
import re
from collections import OrderedDict
from http.cookies import SimpleCookie, CookieError
from secrets import token_urlsafe
from threading import Lock
from time import monotonic
from urllib.parse import urlsplit

from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route

from bloomcart.settings import SESSION_SECONDS
from bloomcart.store import Unauthorized, StorageUnavailable

COOKIE_NAME = "bloomcart_session"
_TOKEN = re.compile(r"[A-Za-z0-9_-]{40,128}\Z")


def read_cookie(header: str) -> str:
    """Cookies come from the server's handshake headers, never router event data."""
    if not isinstance(header, str):
        return ""
    try:
        cookies = SimpleCookie()
        cookies.load(header)
        value = cookies[COOKIE_NAME].value if COOKIE_NAME in cookies else ""
        return value if _TOKEN.fullmatch(value) else ""
    except (CookieError, TypeError, ValueError):
        return ""


class Handoffs:
    """Bounded process-local bridge, with no additional Firestore writes."""
    def __init__(self, clock=monotonic):
        self.clock, self._entries, self._lock = clock, OrderedDict(), Lock()

    def issue(self, token: str, purpose: str) -> str:
        nonce = token_urlsafe(32)
        with self._lock:
            now = self.clock()
            self._entries = OrderedDict((k, v) for k, v in self._entries.items() if v[2] > now)
            while len(self._entries) >= 1024:
                self._entries.popitem(last=False)
            self._entries[nonce] = (token, purpose, now + 30)
        return nonce

    def consume(self, nonce, purpose: str) -> str:
        if not isinstance(nonce, str) or len(nonce) != 43:
            return ""
        with self._lock:
            item = self._entries.pop(nonce, None)
        if item and item[1] == purpose and item[2] > self.clock():
            return item[0]
        return ""


HANDOFFS = Handoffs()


def session_script(token: str, *, clear: bool = False) -> str:
    from reflex.config import get_config
    api = str(get_config().api_url).rstrip("/") + "/auth/session"
    nonce = HANDOFFS.issue(token, "clear" if clear else "set")
    return """(async () => {
      try {
        const response = await fetch(%s, {
          method: %s, credentials: "include", cache: "no-store",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({handoff: %s})
        });
        return response.ok;
      } catch (_) { return false; }
    })()""" % (json.dumps(api), json.dumps("DELETE" if clear else "POST"), json.dumps(nonce))


def session_api(get_store) -> Starlette:
    async def exchange(request):
        from reflex.config import get_config
        config = get_config()
        # Require an exact configured frontend origin, even when a nonce is valid.
        origins = set(config.cors_allowed_origins)
        if request.headers.get("origin", "") not in origins:
            return JSONResponse({"ok": False}, status_code=403)
        try:
            if int(request.headers.get("content-length", "0")) > 1024:
                raise ValueError
            body = await request.body()
            if len(body) > 1024:
                raise ValueError
            payload = json.loads(body)
            nonce = payload.get("handoff") if isinstance(payload, dict) else None
        except (ValueError, TypeError):
            return JSONResponse({"ok": False}, status_code=400)
        clear = request.method == "DELETE"
        token = HANDOFFS.consume(nonce, "clear" if clear else "set")
        if not token:
            return JSONResponse({"ok": False}, status_code=401)
        response = JSONResponse({"ok": True}, headers={"Cache-Control": "no-store"})
        secure = urlsplit(str(config.api_url)).scheme == "https"
        if clear:
            # Logout already revoked this session. An older tab must not clear
            # a different account's newer cookie.
            if read_cookie(request.headers.get("cookie", "")) == token:
                response.delete_cookie(COOKIE_NAME, path="/", secure=secure,
                                       httponly=True, samesite="lax")
        else:
            try:
                await asyncio.to_thread(get_store().whoami, token)
            except Unauthorized:
                return JSONResponse({"ok": False}, status_code=401)
            except StorageUnavailable:
                return JSONResponse({"ok": False}, status_code=503)
            response.set_cookie(COOKIE_NAME, token, max_age=SESSION_SECONDS, path="/",
                                secure=secure, httponly=True, samesite="lax")
        return response

    return Starlette(routes=[Route("/auth/session", exchange, methods=["POST", "DELETE"])])
