from sqlalchemy import select

from app.models.user import User


def promote_to_admin(db_session, email: str) -> None:
    user = db_session.execute(select(User).where(User.email == email)).scalar_one()
    user.role = "admin"
    db_session.commit()
