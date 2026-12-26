"""The admin screen: who uses the app, and helping them back in.

It shows activity, never what somebody learned or got wrong."""

import secrets
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select

from app import accounts, progress, service
from app.identity import DbSession, not_the_connector, require_admin
from app.models import UnitProgress, User

router = APIRouter(
    prefix="/api/admin", dependencies=[Depends(require_admin), Depends(not_the_connector)]
)

# No 0/O or 1/l/I: the admin reads the password out or sends it in a chat.
READABLE = "abcdefghjkmnpqrstuvwxyz23456789"


class UserRow(BaseModel):
    id: int
    username: str
    is_admin: bool
    created_at: datetime
    last_seen_at: datetime | None
    streak: int
    lessons: int


class AdminOverview(BaseModel):
    signup_open: bool
    max_users: int
    users: list[UserRow]


class SettingsIn(BaseModel):
    signup_open: bool


class TemporaryPassword(BaseModel):
    username: str
    password: str


@router.get("/users", response_model=AdminOverview)
def users(db: DbSession):
    lessons = dict(
        db.execute(select(UnitProgress.user_id, func.count()).group_by(UnitProgress.user_id)).all()
    )
    now = service.now()
    rows = [
        UserRow(
            id=u.id,
            username=u.username,
            is_admin=u.is_admin,
            created_at=u.created_at,
            last_seen_at=u.last_seen_at,
            streak=progress.snapshot(db, u.id, now)["streak"],
            lessons=lessons.get(u.id, 0),
        )
        for u in db.scalars(select(User).order_by(User.last_seen_at.desc().nulls_last(), User.id))
    ]
    return AdminOverview(
        signup_open=accounts.site_settings(db).signup_open,
        max_users=accounts.MAX_USERS,
        users=rows,
    )


@router.put("/settings", status_code=204)
def settings(body: SettingsIn, db: DbSession):
    accounts.site_settings(db).signup_open = body.signup_open
    db.commit()


def _other_user(db: DbSession, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "No such user")
    if user.is_admin:
        raise HTTPException(403, "Change your own account in Settings.")
    return user


@router.post("/users/{user_id}/reset-password", response_model=TemporaryPassword)
def reset_password(user_id: int, db: DbSession):
    """Give a user a new random password, shown once, and log them out everywhere."""
    user = _other_user(db, user_id)
    password = "-".join("".join(secrets.choice(READABLE) for _ in range(4)) for _ in range(3))
    accounts.set_password(db, user, password)
    accounts.FAILED_BY_NAME.clear(user.username.lower())
    return TemporaryPassword(username=user.username, password=password)


@router.delete("/users/{user_id}", status_code=204)
def delete_user(user_id: int, db: DbSession):
    """Delete a user and all their progress, for good."""
    db.delete(_other_user(db, user_id))
    db.commit()
