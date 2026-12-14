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
from collections.abc import Iterable

from starlette.types import ASGIApp, Receive, Scope, Send

log = logging.getLogger("api.auth")


class BearerKeyMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        api_key: str,
        open_paths: Iterable[str] = (),
        open_prefixes: Iterable[str] = (),
    ) -> None:
        self.app = app
        self.open_paths = frozenset(open_paths)
        self.open_prefixes = tuple(open_prefixes)
        self.expected = f"Bearer {api_key}".encode()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        # Lifespan (and anything that isn't an HTTP request) passes straight through.
        if scope["type"] != "http" or self._is_open(scope["path"]):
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
                    (b"www-authenticate", b'Bearer realm="api"'),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
