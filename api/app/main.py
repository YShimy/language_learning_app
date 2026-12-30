"""Deutsch app API: a shared German course with each user's own words, mistakes
and SM-2 reviews, plus the MCP endpoint that the owner's Claude connector calls."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker
from starlette.types import ASGIApp, Receive, Scope, Send

from app import connector, service
from app.accounts import TOKEN_PREFIX, AccountError, owner_id
from app.admin_routes import router as admin_router
from app.auth import API, CONNECTOR, CRON, BearerKeyMiddleware
from app.auth_routes import router as auth_router
from app.config import Settings, get_settings
from app.db import get_engine
from app.limits import BodyLimitMiddleware, NoStoreMiddleware
from app.routes import router, scheduler_router

WIDGET_CARDS = 30  # enough to flip through for a day; the widget reloads every few hours

OPEN_PATHS = {
    "/healthz",
    "/readyz",
    "/widget/cards",
    "/api/auth/status",
    "/api/auth/login",
    "/api/auth/signup",
}
MAX_BODY = 2_000_000  # bytes; a whole course import is well under this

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

    @app.exception_handler(AccountError)
    def account_error(_: Request, exc: AccountError):
        headers = {"Retry-After": str(exc.retry_after)} if exc.retry_after else None
        return JSONResponse({"detail": exc.detail}, exc.status, headers)

    app.include_router(auth_router)
    app.include_router(admin_router)
    app.include_router(scheduler_router)
    app.include_router(router)
    app.mount("/mcp", connector.build_app(settings.host))

    # Deny by default: everything but the probes, the widget and logging in needs
    # a key or a login. A router under /api must also depend on current_user.
    app.add_middleware(
        BearerKeyMiddleware,
        api_keys={API: settings.api_key, CONNECTOR: settings.connector_api_key},
        open_paths=OPEN_PATHS,
        # OAuth discovery probes get a plain 404 ("no OAuth here") instead of
        # a 401, which would tell Claude to start an OAuth flow.
        open_prefixes=("/.well-known/",),
        scoped_keys={("POST", "/api/push/send-reminders"): {CRON: settings.cron_api_key}},
        session_prefix=TOKEN_PREFIX,
    )
    app.add_middleware(BodyLimitMiddleware, max_bytes=MAX_BODY)
    # CORS outside auth, so browser preflights (which never carry the key)
    # are answered, and a 401 still has CORS headers the browser can read.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["authorization", "content-type"],
        # The app reads these on natural-voice clips (see app/tts.py).
        expose_headers=["Retry-After", "X-Tts-Rate-Applied", "X-Tts-Cached"],
        max_age=600,
    )
    app.add_middleware(NoStoreMiddleware)
    # Outermost: normalise /mcp before anything else sees the path.
    app.add_middleware(McpPathAlias)
    return app


# Settings load at import time, so a missing or short API_KEY stops the
# process before uvicorn accepts a connection (Starlette builds middleware
# lazily, so a check inside the middleware would only fire on first request).
app = create_app(get_settings())
