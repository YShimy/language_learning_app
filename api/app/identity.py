"""FastAPI dependencies that say who a request is from and what they may do.

app/auth.py has already refused anything without a known key or a session-shaped
token, and noted which kind it was. Here a session token is looked up."""

from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app import accounts, service
from app.auth import API, CONNECTOR, CRON, KIND, SESSION
from app.db import get_session
from app.models import User

DbSession = Annotated[Session, Depends(get_session)]
UNAUTHORIZED = HTTPException(
    401, "Your login has ended. Log in again.", {"WWW-Authenticate": 'Bearer realm="api"'}
)


def bearer_token(request: Request) -> str:
    return request.headers.get("authorization", "").removeprefix("Bearer ")


def current_user(request: Request, db: DbSession) -> User:
    kind = request.scope.get(KIND)
    if kind in (API, CONNECTOR):
        return accounts.owner(db)  # the shared keys are the owner's
    if kind == SESSION:
        user = accounts.session_user(db, bearer_token(request), service.now())
        if user is not None:
            return user
    raise UNAUTHORIZED


CurrentUser = Annotated[User, Depends(current_user)]


def current_user_id(user: CurrentUser) -> int:
    return user.id


def require_admin(user: CurrentUser) -> User:
    if not user.is_admin:
        raise HTTPException(403, "Only the owner of this app can do that.")
    return user


def not_the_connector(request: Request) -> None:
    """The connector acts for the owner, but a chat has no business managing accounts."""
    if request.scope.get(KIND) == CONNECTOR:
        raise HTTPException(403, "The connector can't manage accounts.")


def require_api_key(request: Request) -> None:
    """The owner's own key: a session, even the owner's, is not enough."""
    if request.scope.get(KIND) != API:
        raise HTTPException(403, "This needs the app's API key.")


def require_shared_key(request: Request) -> None:
    """For the scheduler: any configured key, never a user's session."""
    if request.scope.get(KIND) not in (API, CONNECTOR, CRON):
        raise HTTPException(403, "This needs a key.")


def client_address(request: Request) -> str:
    """The caller's address, for throttling. Render sits behind Cloudflare, which
    sets this header itself; X-Forwarded-For can start with whatever the caller sent.

    Through the Vercel copy of the web app that is Vercel's address, the same for
    many people, so the visitor's is added after a space. Anyone who calls the API
    directly can invent that second part: never rely on it alone."""
    direct = request.client.host if request.client else "?"
    edge = request.headers.get("cf-connecting-ip", direct)
    visitor = request.headers.get("x-vercel-forwarded-for", "").replace(" ", "")[:64]
    return f"{edge} {visitor}" if visitor else edge


Me = Annotated[int, Depends(current_user_id)]
Admin = Depends(require_admin)
Address = Annotated[str, Depends(client_address)]
