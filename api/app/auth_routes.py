"""Sign-up, login and everything about one's own account."""

import re
import unicodedata
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import AfterValidator, BaseModel, Field

from app import accounts, service
from app.identity import Address, CurrentUser, DbSession, bearer_token, require_api_key
from app.models import User
from app.passwords import verify_password
from app.schemas import check_timezone

router = APIRouter(prefix="/api/auth")


def _username(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).strip()
    if not re.fullmatch(r"[\w.-]{3,24}", value):
        raise ValueError("use 3 to 24 letters, digits, dots, dashes or underscores")
    return value


Username = Annotated[str, Field(max_length=100), AfterValidator(_username)]
NewPassword = Annotated[str, Field(min_length=8, max_length=128)]


class LoginIn(BaseModel):
    # Not validated like a new one: a wrong name is a failed login, not an invalid request.
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=128)
    remember: bool = False


class SignupIn(BaseModel):
    username: Username
    password: NewPassword
    remember: bool = False
    timezone: Annotated[str, AfterValidator(check_timezone)] | None = Field(None, max_length=64)


class ClaimIn(BaseModel):
    username: Username
    password: NewPassword
    remember: bool = True


class PasswordIn(BaseModel):
    current: str = Field(min_length=1, max_length=128)
    new: NewPassword
    remember: bool = True


class DeleteIn(BaseModel):
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    username: str
    is_admin: bool
    needs_password: bool  # the owner hasn't set up their login yet


class LoggedIn(BaseModel):
    token: str
    user: UserOut


class AuthStatus(BaseModel):
    signup_open: bool
    signup_note: str | None  # why sign-up is closed


def _out(user: User) -> UserOut:
    needs_password = user.password_hash is None
    return UserOut(username=user.username, is_admin=user.is_admin, needs_password=needs_password)


def _logged_in(db: DbSession, user: User, remember: bool) -> LoggedIn:
    token = accounts.start_session(db, user, remember, service.now())
    return LoggedIn(token=token, user=_out(user))


@router.get("/status", response_model=AuthStatus)
def status(db: DbSession):
    note = accounts.signup_blocked(db)
    return AuthStatus(signup_open=note is None, signup_note=note)


@router.post("/signup", response_model=LoggedIn)
def signup(body: SignupIn, db: DbSession, address: Address):
    user = accounts.sign_up(db, body.username, body.password, body.timezone, address)
    return _logged_in(db, user, body.remember)


@router.post("/login", response_model=LoggedIn)
def login(body: LoginIn, db: DbSession, address: Address):
    user = accounts.log_in(db, body.username.strip(), body.password, address)
    return _logged_in(db, user, body.remember)


@router.post("/logout", status_code=204)
def logout(request: Request, db: DbSession, user: CurrentUser):
    accounts.end_session(db, bearer_token(request))


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser):
    return _out(user)


@router.post("/claim", response_model=LoggedIn, dependencies=[Depends(require_api_key)])
def claim(body: ClaimIn, db: DbSession):
    """The owner sets their name and password, once, from a phone that has the API key."""
    return _logged_in(db, accounts.claim(db, body.username, body.password), body.remember)


def _check_own_password(user: User, password: str) -> None:
    # Someone holding an unlocked phone could otherwise guess here without limit.
    accounts.hold_off((accounts.FAILED_BY_NAME, user.username.lower()))
    if not verify_password(password, user.password_hash):
        accounts.FAILED_BY_NAME.add(user.username.lower())
        raise accounts.AccountError(403, "That isn't your current password.")


@router.post("/password", response_model=LoggedIn)
def change_password(body: PasswordIn, db: DbSession, user: CurrentUser):
    """Logs every other device out, and this one in again with a new token."""
    _check_own_password(user, body.current)
    accounts.set_password(db, user, body.new)
    return _logged_in(db, user, body.remember)


@router.post("/delete-account", status_code=204)
def delete_account(body: DeleteIn, db: DbSession, user: CurrentUser):
    """Delete the account and everything personal in it, for good."""
    if user.is_admin:
        raise accounts.AccountError(403, "The owner's account can't be deleted here.")
    _check_own_password(user, body.password)
    db.delete(user)
    db.commit()
