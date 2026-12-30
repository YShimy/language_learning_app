"""Refuse oversized request bodies before they are read into memory, and keep
answers out of caches."""

import json
from contextlib import suppress

from starlette.types import ASGIApp, Message, Receive, Scope, Send


class NoStoreMiddleware:
    """Nothing between the server and the phone may keep an answer. The web app is
    also served through a CDN that proxies the API, and answers are personal."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async def marked(message: Message) -> None:
            if message["type"] == "http.response.start":
                kept = [h for h in message.get("headers", []) if h[0].lower() != b"cache-control"]
                message["headers"] = [*kept, (b"cache-control", b"private, no-store")]
            await send(message)

        await self.app(scope, receive, marked if scope["type"] == "http" else send)


class BodyTooLarge(Exception):
    pass


class BodyLimitMiddleware:
    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self.app, self.max_bytes = app, max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        declared = dict(scope["headers"]).get(b"content-length", b"0")
        if not declared.isdigit() or int(declared) > self.max_bytes:
            await self._refuse(send)
            return

        seen, started = 0, False

        async def counted() -> Message:
            # A chunked body declares no length, so count what really arrives.
            nonlocal seen
            message = await receive()
            seen += len(message.get("body", b""))
            if seen > self.max_bytes:
                raise BodyTooLarge
            return message

        async def tracked(message: Message) -> None:
            nonlocal started
            if seen > self.max_bytes and not started:
                return  # FastAPI turned BodyTooLarge into its own 400; say 413 below
            started = True
            await send(message)

        with suppress(BodyTooLarge):
            await self.app(scope, counted, tracked)
        if seen > self.max_bytes and not started:
            await self._refuse(send)

    @staticmethod
    async def _refuse(send: Send) -> None:
        body = json.dumps({"detail": "That is too much at once."}).encode()
        headers = [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode()),
        ]
        await send({"type": "http.response.start", "status": 413, "headers": headers})
        await send({"type": "http.response.body", "body": body})
