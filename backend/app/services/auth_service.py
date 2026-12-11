import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.services.audit_service import write_audit as _write_audit

settings = get_settings()


class DuplicateEmailError(Exception):
    pass


class InvalidCredentialsError(Exception):
    pass


class RefreshTokenInvalidError(Exception):
    """Token not found at all, or found but expired with no live rotation cache: unknown/garbage/stale token."""


class RefreshTokenReuseError(Exception):
    """Token already consumed by a completed rotation, presented again outside the legitimate-concurrency window."""


def register_user(db: Session, email: str, password: str, name: str, role: str = "user") -> User:
    existing = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if existing is not None:
        raise DuplicateEmailError(email)
    user = User(email=email, password_hash=hash_password(password), name=name, role=role, status="active")
    db.add(user)
    db.flush()
    _write_audit(db, user.id, "user.register", "user", str(user.id), {})
    db.commit()
    db.refresh(user)
    return user


def authenticate_user(db: Session, email: str, password: str) -> User:
    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if user is None or not verify_password(password, user.password_hash):
        raise InvalidCredentialsError()
    if user.status != "active":
        raise InvalidCredentialsError()
    user.last_active_at = datetime.now(timezone.utc)
    db.commit()
    return user


def issue_new_token_family(db: Session, user: User) -> tuple[str, str]:
    """Used at login: starts a brand-new refresh-token family."""
    access_token = create_access_token(user.id, user.role)
    refresh_plain = generate_refresh_token()
    now = datetime.now(timezone.utc)
    row = RefreshToken(
        user_id=user.id,
        family_id=uuid.uuid4(),
        token_hash=hash_refresh_token(refresh_plain),
        created_at=now,
        expires_at=now + timedelta(days=settings.jwt_refresh_token_expire_days),
    )
    db.add(row)
    _write_audit(db, user.id, "auth.login", "user", str(user.id), {})
    db.commit()
    return access_token, refresh_plain


def rotate_refresh_token(db: Session, presented_token_plain: str) -> tuple[str, str, User]:
    """
    Implements the lock + idempotent-cache rotation design in
    docs/backend/06-security-design.md §6.4. Raises RefreshTokenInvalidError or
    RefreshTokenReuseError (after revoking the whole family) on the unsafe paths.
    """
    presented_hash = hash_refresh_token(presented_token_plain)

    row = db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == presented_hash).with_for_update()
    ).scalar_one_or_none()

    if row is None:
        raise RefreshTokenInvalidError("unknown token")

    now = datetime.now(timezone.utc)

    if row.expires_at < now:
        raise RefreshTokenInvalidError("expired token")

    if row.revoked_at is not None:
        cache_live = row.rotation_response_cache is not None and (
            row.rotation_response_expires_at is not None and row.rotation_response_expires_at > now
        )
        if cache_live:
            cached = row.rotation_response_cache
            return cached["access_token"], cached["refresh_token"], db.get(User, row.user_id)
        # Case 3: unambiguous reuse — revoke the entire family.
        _revoke_family(db, row.family_id, reason="refresh_token_reuse_detected")
        db.commit()
        raise RefreshTokenReuseError("token already rotated; family revoked")

    # Case 1: the winning request for this rotation event.
    user = db.get(User, row.user_id)
    if user is None or user.status != "active":
        raise RefreshTokenInvalidError("user not active")

    access_token = create_access_token(user.id, user.role)
    new_refresh_plain = generate_refresh_token()
    new_row = RefreshToken(
        user_id=user.id,
        family_id=row.family_id,
        token_hash=hash_refresh_token(new_refresh_plain),
        created_at=now,
        expires_at=now + timedelta(days=settings.jwt_refresh_token_expire_days),
    )
    db.add(new_row)
    db.flush()

    row.revoked_at = now
    row.replaced_by_id = new_row.id
    row.rotation_response_cache = {"access_token": access_token, "refresh_token": new_refresh_plain}
    row.rotation_response_expires_at = now + timedelta(seconds=settings.rotation_cache_seconds)

    db.commit()
    return access_token, new_refresh_plain, user


def _revoke_family(db: Session, family_id: uuid.UUID, reason: str) -> None:
    rows = db.execute(select(RefreshToken).where(RefreshToken.family_id == family_id)).scalars().all()
    now = datetime.now(timezone.utc)
    user_id = rows[0].user_id if rows else None
    for r in rows:
        if r.revoked_at is None:
            r.revoked_at = now
    if user_id is not None:
        _write_audit(db, user_id, "auth.family_revoked", "refresh_token_family", str(family_id), {"reason": reason})


def logout(db: Session, presented_token_plain: str) -> None:
    presented_hash = hash_refresh_token(presented_token_plain)
    row = db.execute(select(RefreshToken).where(RefreshToken.token_hash == presented_hash)).scalar_one_or_none()
    if row is not None:
        _revoke_family(db, row.family_id, reason="logout")
        db.commit()


def revoke_all_sessions_for_user(db: Session, user_id: uuid.UUID) -> None:
    families = db.execute(select(RefreshToken.family_id).where(RefreshToken.user_id == user_id)).scalars().all()
    for family_id in set(families):
        _revoke_family(db, family_id, reason="admin_forced_revoke")
    db.commit()
