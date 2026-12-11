"""
User administration (Phase 2.5). Invite/deactivate only — matching exactly what the existing
Users & Access screen's UI offers (an email-only invite form and a remove button); no role-change
endpoint is built since no UI element asks for one yet, consistent with not inventing UI-less
functionality.
"""

import secrets
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.user import User
from app.services.audit_service import write_audit


class DuplicateEmailError(Exception):
    pass


class NotFoundError(Exception):
    pass


def list_users(db: Session) -> list[User]:
    return list(db.execute(select(User).order_by(User.created_at.asc())).scalars().all())


def invite_user(db: Session, actor_id: uuid.UUID, email: str, name: str) -> User:
    existing = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if existing is not None:
        raise DuplicateEmailError(email)

    # No invite-acceptance / set-password flow exists yet (no such screen in the frontend), so an
    # invited user cannot log in yet regardless of password. A random, never-revealed hash is used
    # rather than a guessable or empty one, so this isn't a dormant login hole once that flow is
    # eventually built — it would require resetting this value through a real "accept invite" step.
    placeholder_password_hash = hash_password(secrets.token_urlsafe(32))
    user = User(
        id=uuid.uuid4(),
        email=email,
        password_hash=placeholder_password_hash,
        name=name,
        role="user",
        status="invited",
        created_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.flush()
    write_audit(db, actor_id, "user.invited", "user", str(user.id), {"email": email})
    db.commit()
    db.refresh(user)
    return user


def deactivate_user(db: Session, actor_id: uuid.UUID, user_id: uuid.UUID) -> None:
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError(user_id)
    before_status = user.status
    user.status = "deactivated"
    write_audit(
        db,
        actor_id,
        "user.deactivated",
        "user",
        str(user.id),
        {"before_status": before_status, "after_status": "deactivated"},
    )
    db.commit()
