"""Deutsch app API: words, mistakes and SM-2 reviews for one user."""

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.auth import BearerKeyMiddleware
from app.config import Settings, get_settings
from app.db import get_engine
from app.routes import router

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")


def create_app(settings: Settings) -> FastAPI:
    app = FastAPI(title="Deutsch API", docs_url=None, redoc_url=None, openapi_url=None)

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
            logging.getLogger("api").exception("readiness check failed")
            return JSONResponse({"status": "db_unavailable"}, status_code=503)
        return {"status": "ok"}

    app.include_router(router)

    # Deny by default: everything except the probes needs the key.
    app.add_middleware(
        BearerKeyMiddleware, api_key=settings.api_key, open_paths={"/healthz", "/readyz"}
    )
    # Outermost, so CORS preflights (which never carry the key) are answered
    # here, and a 401 still gets CORS headers the browser can read.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["GET", "POST"],
        allow_headers=["authorization", "content-type"],
        max_age=600,
    )
    return app


# Settings load at import time, so a missing or short API_KEY stops the
# process before uvicorn accepts a connection (Starlette builds middleware
# lazily, so a check inside the middleware would only fire on first request).
app = create_app(get_settings())
