"""The front door: refuse every request without a key, as a pure ASGI middleware.

It knows the shared keys (the owner's API_KEY, the Claude connector's, the
scheduler's), so each can be rotated alone. A user's session token only has its
shape checked here, and only for /api: looking it up needs the database, which
app/identity.py does. Which kind of credential it was is noted in the scope.

Why pure ASGI and not ``@app.middleware("http")``: Starlette's
BaseHTTPMiddleware wraps the response body, which can interfere with
streamed (SSE) responses that the MCP transport may send. A pure ASGI
middleware either rejects the request outright or passes it through
untouched.
"""

import json
import logging
import secrets
from collections.abc import Iterable, Mapping

from starlette.types import ASGIApp, Receive, Scope, Send

log = logging.getLogger("api.auth")

KIND = "deutsch.auth"  # scope key; its value is one of:
API, CONNECTOR, CRON, SESSION = "api", "connector", "cron", "session"


class BearerKeyMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        api_keys: Mapping[str, str | None],
        open_paths: Iterable[str] = (),
        open_prefixes: Iterable[str] = (),
        scoped_keys: Mapping[tuple[str, str], Mapping[str, str | None]] | None = None,
        session_prefix: str | None = None,
    ) -> None:
        self.app = app
        self.open_paths = frozenset(open_paths)
        self.open_prefixes = tuple(open_prefixes)
        self.expected = self._encode(api_keys)
        self.session = f"Bearer {session_prefix}".encode() if session_prefix else None
        # (method, path) -> keys that work for that one endpoint and nothing else.
        # Lets a third-party scheduler hold a key that can only trigger its job.
        self.scoped = {route: self._encode(keys) for route, keys in (scoped_keys or {}).items()}

    @staticmethod
    def _encode(keys: Mapping[str, str | None]) -> list[tuple[str, bytes]]:
        return [(kind, f"Bearer {k}".encode()) for kind, k in keys.items() if k]

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        # Lifespan (and anything that isn't an HTTP request) passes straight through.
        if scope["type"] != "http" or self._is_open(scope["path"]):
            await self.app(scope, receive, send)
            return

        if kind := self._identify(scope):
            await self.app({**scope, KIND: kind}, receive, send)
            return

        # Log that a request was refused, never what it sent.
        client = scope.get("client") or ("?", 0)
        log.info("401 %s %s from %s", scope["method"], scope["path"], client[0])
        await self._reject(send)

    def _is_open(self, path: str) -> bool:
        return path in self.open_paths or path.startswith(self.open_prefixes)

    def _identify(self, scope: Scope) -> str | None:
        presented = b""
        for name, value in scope["headers"]:
            if name == b"authorization":
                presented = value
                break
        # Constant-time comparison: the time taken doesn't reveal how many
        # leading characters of a guess were right.
        # Check every key, without stopping early, so the time taken doesn't
        # reveal which key (if any) was close.
        allowed = self.expected + self.scoped.get((scope["method"], scope["path"]), [])
        matches = [kind for kind, k in allowed if secrets.compare_digest(presented, k)]
        if matches:
            return matches[0]
        # Never for /mcp: that is the owner's connector.
        if self.session and presented.startswith(self.session):
            return SESSION if scope["path"].startswith("/api/") else None
        return None

    @staticmethod
    async def _reject(send: Send) -> None:
        body = json.dumps({"error": "unauthorized"}).encode()
        await send(
            {
                "type": "http.response.start",
                "status": 401,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                    (b"www-authenticate", b'Bearer realm="api"'),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
