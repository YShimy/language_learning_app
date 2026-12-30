"""Users, passwords and login sessions.

A session is an opaque random token the app sends as ``Authorization: Bearer``.
The database holds only its SHA-256, so a leaked table is no set of keys. Not a
cookie: the web app and the API are on two different sites (two onrender.com
subdomains), where iPhones block cookies.
"""

import hashlib
import secrets
from datetime import datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import AppSettings, SiteSettings, User, UserSession
from app.passwords import hash_password, verify_password
from app.throttle import Throttle

TOKEN_PREFIX = "ds_"  # tells a session token from the shared keys (app/auth.py)
REMEMBERED = timedelta(days=90)  # each use starts the 90 days again
NOT_REMEMBERED = timedelta(hours=12)
MAX_USERS = 100  # sign-up is open; this bounds what a flood of accounts can cost

# Failed logins. Per username, because an address can be faked or shared; the
# price is that somebody can lock a name for a while, never read its data.
FAILED_BY_NAME = Throttle(10, 15 * 60)
FAILED_BY_ADDRESS = Throttle(30, 15 * 60)
# Behind a proxy an address has two parts and the second can be invented (see
# identity.client_address), so the first has a wider limit of its own.
FAILED_BY_EDGE = Throttle(200, 15 * 60)
# A class signing up together shares one address, so this is not tight.
SIGNUPS_BY_ADDRESS = Throttle(15, 60 * 60)
SIGNUPS = Throttle(40, 24 * 60 * 60)
THROTTLES = (FAILED_BY_NAME, FAILED_BY_ADDRESS, FAILED_BY_EDGE, SIGNUPS_BY_ADDRESS, SIGNUPS)


class AccountError(Exception):
    def __init__(self, status: int, detail: str, retry_after: int = 0) -> None:
        super().__init__(detail)
        self.status, self.detail, self.retry_after = status, detail, retry_after


def owner(db: Session) -> User:
    """The person this app was built for: the first admin. The Claude connector,
    the home-screen widget and the shared API_KEY all act for them."""
    return db.scalars(select(User).where(User.is_admin).order_by(User.id).limit(1)).one()


def owner_id(db: Session) -> int:
    return owner(db).id


def find_user(db: Session, username: str) -> User | None:
    return db.scalar(select(User).where(func.lower(User.username) == func.lower(username)))


# --- Sessions -----------------------------------------------------------------------


def _digest(token: str) -> str:
    # A fast hash is right here: the token is 256 random bits, not a guessable password.
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(db: Session, user: User, remember: bool, now: datetime) -> str:
    db.execute(delete(UserSession).where(UserSession.expires_at <= now))
    user.last_seen_at = now
    token = TOKEN_PREFIX + secrets.token_urlsafe(32)
    db.add(
        UserSession(
            token_hash=_digest(token),
            user_id=user.id,
            remember=remember,
            last_used_at=now,
            expires_at=now + (REMEMBERED if remember else NOT_REMEMBERED),
        )
    )
    db.commit()
    return token


def session_user(db: Session, token: str, now: datetime) -> User | None:
    """Whose session this is, or None if it is unknown or over."""
    session = db.get(UserSession, _digest(token))
    if session is None or session.expires_at <= now:
        return None
    user = db.get_one(User, session.user_id)
    # Hourly is precise enough for "last active", and saves a write per request.
    if now - session.last_used_at >= timedelta(hours=1):
        session.last_used_at = user.last_seen_at = now
        if session.remember:
            session.expires_at = now + REMEMBERED
        db.commit()
    return user


def end_session(db: Session, token: str) -> None:
    db.execute(delete(UserSession).where(UserSession.token_hash == _digest(token)))
    db.commit()


# --- Sign-up and login ----------------------------------------------------------------


def hold_off(*limits: tuple[Throttle, str]) -> None:
    wait = max(throttle.wait(key) for throttle, key in limits)
    if wait:
        minutes = -(-wait // 60)
        raise AccountError(
            429, f"Too many attempts. Try again in {minutes} minute{'s'[: minutes > 1]}.", wait
        )


def site_settings(db: Session) -> SiteSettings:
    return db.scalars(select(SiteSettings)).one()


def signup_blocked(db: Session) -> str | None:
    """Why nobody can sign up right now, or None if they can."""
    if owner(db).password_hash is None:
        # The owner picks their name first, so that no stranger can take it.
        return "Sign-up opens once the owner of this app has set up their own login."
    if not site_settings(db).signup_open:
        return "Sign-up is closed. Ask the person who runs this app."
    if (db.scalar(select(func.count()).select_from(User)) or 0) >= MAX_USERS:
        return "This app is full. Ask the person who runs it."
    return None


def sign_up(db: Session, username: str, password: str, timezone: str | None, address: str) -> User:
    if blocked := signup_blocked(db):
        raise AccountError(403, blocked)
    hold_off((SIGNUPS_BY_ADDRESS, address), (SIGNUPS, ""))
    if find_user(db, username) is not None:
        raise AccountError(409, "That username is taken. Pick another one.")
    user = User(username=username, password_hash=hash_password(password))
    db.add(user)
    try:
        db.flush()
    except IntegrityError:  # someone took it a moment ago
        db.rollback()
        raise AccountError(409, "That username is taken. Pick another one.") from None
    if timezone:
        db.add(AppSettings(user_id=user.id, timezone=timezone))
    db.commit()
    SIGNUPS_BY_ADDRESS.add(address)
    SIGNUPS.add("")
    return user


def log_in(db: Session, username: str, password: str, address: str) -> User:
    name = username.lower()
    edge = address.split(" ")[0]
    hold_off((FAILED_BY_NAME, name), (FAILED_BY_ADDRESS, address), (FAILED_BY_EDGE, edge))
    user = find_user(db, username)
    if not verify_password(password, user.password_hash if user else None) or user is None:
        FAILED_BY_NAME.add(name)
        FAILED_BY_ADDRESS.add(address)
        FAILED_BY_EDGE.add(edge)
        # The same answer for both, so it doesn't reveal who has an account.
        raise AccountError(401, "Wrong username or password.")
    FAILED_BY_NAME.clear(name)
    return user


def set_password(db: Session, user: User, password: str) -> None:
    """Change a password and end all the user's sessions: whoever knew the old
    password is out. The caller starts a new session for the user if needed."""
    user.password_hash = hash_password(password)
    db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    db.commit()


def claim(db: Session, username: str, password: str) -> User:
    """Set the owner's name and password. Only the holder of API_KEY gets here, so
    it is also how the owner gets back in after forgetting the password."""
    user = owner(db)
    taken = find_user(db, username)
    if taken is not None and taken.id != user.id:
        raise AccountError(409, "That username is taken. Pick another one.")
    user.username = username
    set_password(db, user, password)
    FAILED_BY_NAME.clear(username.lower())
    return user
