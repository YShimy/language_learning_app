"""Deutsch app API: words, mistakes and SM-2 reviews for one user, plus the
MCP endpoint that the Claude connector calls."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker
from starlette.types import ASGIApp, Receive, Scope, Send

from app import connector, service
from app.accounts import owner_id
from app.auth import BearerKeyMiddleware
from app.config import Settings, get_settings
from app.db import get_engine
from app.routes import router

WIDGET_CARDS = 30  # enough to flip through for a day; the widget reloads every few hours

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("api")


class McpPathAlias:
    """Serve ``/mcp`` exactly like ``/mcp/`` instead of redirecting.

    Starlette's Mount only matches ``/mcp/...``, so ``/mcp`` would get a 307.
    Claude's connector client posts to ``/mcp`` and doesn't follow redirects
    (spike/README.md, Incident 1).
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"] == "/mcp":
            scope = {**scope, "path": "/mcp/", "raw_path": b"/mcp/"}
        await self.app(scope, receive, send)


def create_app(settings: Settings) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # A mounted sub-app's lifespan never runs, so start the MCP session
        # manager (its task group) here.
        log.info("starting; public_host=%s", settings.host)
        async with connector.mcp.session_manager.run():
            yield

    app = FastAPI(
        title="Deutsch API", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None
    )

    @app.get("/healthz")
    def healthz():
        """Liveness: the process is up. No DB call, so a sleeping database
        doesn't make the host restart a healthy container."""
        return {"status": "ok"}

    @app.get("/readyz")
    def readyz():
        """Readiness: the database answers."""
        try:
            with get_engine().connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception:
            log.exception("readiness check failed")
            return JSONResponse({"status": "db_unavailable"}, status_code=503)
        return {"status": "ok"}

    @app.get("/widget/cards")
    def widget_cards():
        """Flashcards for the iPhone widget, which cannot hold an API key, so
        this is open. Vocabulary only (word, article, plural, type, translation,
        example): no schedule, progress or mistakes. Always the owner's words."""
        with sessionmaker(bind=get_engine())() as db:
            return service.widget_cards(db, owner_id(db), WIDGET_CARDS)

    app.include_router(router)
    app.mount("/mcp", connector.build_app(settings.host))

    # Deny by default: everything except the probes needs a key.
    app.add_middleware(
        BearerKeyMiddleware,
        api_keys=[settings.api_key, settings.connector_api_key or ""],
        open_paths={"/healthz", "/readyz", "/widget/cards"},
        # OAuth discovery probes get a plain 404 ("no OAuth here") instead of
        # a 401, which would tell Claude to start an OAuth flow.
        open_prefixes=("/.well-known/",),
        scoped_keys={("POST", "/api/push/send-reminders"): [settings.cron_api_key or ""]},
    )
    # CORS outside auth, so browser preflights (which never carry the key)
    # are answered, and a 401 still has CORS headers the browser can read.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["GET", "POST", "PUT"],
        allow_headers=["authorization", "content-type"],
        # The app reads these on natural-voice clips (see app/tts.py).
        expose_headers=["X-Tts-Rate-Applied", "X-Tts-Cached"],
        max_age=600,
    )
    # Outermost: normalise /mcp before anything else sees the path.
    app.add_middleware(McpPathAlias)
    return app


# Settings load at import time, so a missing or short API_KEY stops the
# process before uvicorn accepts a connection (Starlette builds middleware
# lazily, so a check inside the middleware would only fire on first request).
app = create_app(get_settings())
