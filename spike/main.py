"""Spike 01: a minimal remote MCP server for the Claude custom-connector test.

It exposes one tool, ``ping``, behind a Bearer API key, and an open
``/healthz`` endpoint for Render's health check. See ../README.md.
"""

import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI
from mcp.server import MCPServer
from mcp.server.transport_security import TransportSecuritySettings

from starlette.types import ASGIApp, Receive, Scope, Send

from auth import BearerKeyMiddleware, load_api_key

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("spike")

BOOTED_AT = datetime.now(timezone.utc)

AUTH_DISABLED = os.environ.get("CONNECTOR_AUTH_DISABLED", "").lower() == "true"
API_KEY = load_api_key(os.environ.get("CONNECTOR_API_KEY"), AUTH_DISABLED)

# --- MCP server -------------------------------------------------------------

mcp = MCPServer("deutsch-spike")


@mcp.tool()
def ping() -> dict:
    """Health check. Returns when this server process started and the current time."""
    now = datetime.now(timezone.utc)
    return {
        "booted_at": BOOTED_AT.isoformat(),
        "now": now.isoformat(),
        "uptime_seconds": round((now - BOOTED_AT).total_seconds()),
    }


# Hostname clients use to reach us. Render also sets RENDER_EXTERNAL_HOSTNAME,
# which we fall back to so a forgotten PUBLIC_HOST doesn't break the deploy.
public_host = (
    os.environ.get("PUBLIC_HOST")
    or os.environ.get("RENDER_EXTERNAL_HOSTNAME")
    or "localhost"
)

mcp_app = mcp.streamable_http_app(
    streamable_http_path="/",
    # Stateless: no in-memory session between requests. Render free kills the
    # process after 15 idle minutes, so any session held in memory would vanish
    # and the client's next call would fail with "unknown session".
    stateless_http=True,
    host="0.0.0.0",
    # DNS-rebinding protection: only accept requests addressed to our own host.
    transport_security=TransportSecuritySettings(
        allowed_hosts=[public_host, f"{public_host}:*"],
        allowed_origins=[f"https://{public_host}"],
    ),
)

# --- FastAPI app --------------------------------------------------------------


@asynccontextmanager
async def lifespan(app: FastAPI):
    # A mounted sub-app's own lifespan never runs, so we start the MCP
    # session manager (its task group) from the parent app's lifespan.
    log.info("starting; public_host=%s", public_host)
    async with mcp.session_manager.run():
        yield


# No /docs or /openapi.json: nothing here is meant for browsing.
app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


app.mount("/mcp", mcp_app)


class McpPathAlias:
    """Serve ``/mcp`` exactly like ``/mcp/`` instead of redirecting.

    Starlette's Mount only matches ``/mcp/...``; a request to ``/mcp`` gets a
    307 redirect. Claude's connector client sends ``POST /mcp`` and does not
    follow that redirect, so the connection fails. Rewriting the path in place
    avoids the redirect entirely.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"] == "/mcp":
            scope = {**scope, "path": "/mcp/", "raw_path": b"/mcp/"}
        await self.app(scope, receive, send)


# Outermost layer: every request passes the key check before routing,
# before the MCP host check, before any MCP code runs.
app.add_middleware(
    BearerKeyMiddleware,
    api_key=API_KEY,
    open_paths={"/healthz"},
    # OAuth discovery probes (/.well-known/oauth-*) get a plain 404 instead of
    # 401, which tells clients "no OAuth here" rather than "go authenticate".
    open_prefixes=("/.well-known/",),
    disabled=AUTH_DISABLED,
)
# Added last, so it runs first: normalise the path before the auth check.
app.add_middleware(McpPathAlias)
