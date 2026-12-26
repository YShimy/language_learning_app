"""Who the data belongs to."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User


def owner_id(db: Session) -> int:
    """The person this app was built for: the first admin. The Claude connector,
    the home-screen widget and the shared API_KEY all act for them."""
    return db.scalars(select(User.id).where(User.is_admin).order_by(User.id).limit(1)).one()
