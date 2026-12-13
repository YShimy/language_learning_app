"""Bearer API-key check as a pure ASGI middleware.

Why pure ASGI and not ``@app.middleware("http")``: Starlette's
BaseHTTPMiddleware wraps the response body, which can interfere with
streamed (SSE) responses that the MCP transport may send. A pure ASGI
middleware either rejects the request outright or passes it through
untouched.
"""

import json
import logging
import secrets
from typing import Iterable

from starlette.types import ASGIApp, Receive, Scope, Send

log = logging.getLogger("spike.auth")

MIN_KEY_LENGTH = 32


def load_api_key(raw: str | None, disabled: bool) -> str:
    """Validate the key at import time, so a bad config stops the process at boot.

    This can't live in the middleware's __init__: Starlette builds the
    middleware stack lazily on the first request, so an error there would
    only surface after the service already looked healthy.
    """
    if disabled:
        # Escape hatch for the spike only (see README, step 4).
        log.warning("AUTH DISABLED (CONNECTOR_AUTH_DISABLED=true). Do not leave this on.")
        return ""
    # Fail closed: refuse to start rather than serve an open endpoint.
    if not raw or len(raw) < MIN_KEY_LENGTH:
        raise RuntimeError(
            f"CONNECTOR_API_KEY is missing or shorter than {MIN_KEY_LENGTH} characters"
        )
    return raw


class BearerKeyMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        api_key: str,
        open_paths: Iterable[str] = (),
        open_prefixes: Iterable[str] = (),
        disabled: bool = False,
    ) -> None:
        self.app = app
        self.open_paths = frozenset(open_paths)
        self.open_prefixes = tuple(open_prefixes)
        self.disabled = disabled
        self.expected = f"Bearer {api_key}".encode()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        # Lifespan (and anything that isn't an HTTP request) passes straight through.
        if scope["type"] != "http" or self.disabled or self._is_open(scope["path"]):
            await self.app(scope, receive, send)
            return

        if self._authorized(scope):
            await self.app(scope, receive, send)
            return

        # Log that a request was refused, never what it sent.
        client = scope.get("client") or ("?", 0)
        log.info("401 %s %s from %s", scope["method"], scope["path"], client[0])
        await self._reject(send)

    def _is_open(self, path: str) -> bool:
        return path in self.open_paths or path.startswith(self.open_prefixes)

    def _authorized(self, scope: Scope) -> bool:
        presented = b""
        for name, value in scope["headers"]:
            if name == b"authorization":
                presented = value
                break
        # Constant-time comparison: the time taken doesn't reveal how many
        # leading characters of a guess were right.
        return secrets.compare_digest(presented, self.expected)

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
                    (b"www-authenticate", b'Bearer realm="mcp"'),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
