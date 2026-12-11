from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.deps import get_db, require_admin
from app.models.user import User
from app.schemas.user import PlatformUser
from app.schemas.user_admin import InviteUserRequest
from app.services import user_admin_service

router = APIRouter(prefix="/admin/users", tags=["admin-users"])


def _to_platform_user(u: User) -> PlatformUser:
    return PlatformUser(
        id=str(u.id), name=u.name, email=u.email, role=u.role, status=u.status, created_at=u.created_at
    )


@router.get("", response_model=list[PlatformUser])
def list_users(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    return [_to_platform_user(u) for u in user_admin_service.list_users(db)]


@router.post("/invite", response_model=PlatformUser, status_code=status.HTTP_201_CREATED)
def invite_user(
    body: InviteUserRequest, db: Session = Depends(get_db), admin: User = Depends(require_admin)
):
    try:
        user = user_admin_service.invite_user(db, admin.id, body.email, body.name)
    except user_admin_service.DuplicateEmailError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A user with this email already exists")
    return _to_platform_user(user)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_user(user_id: str, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    import uuid

    try:
        user_admin_service.deactivate_user(db, admin.id, uuid.UUID(user_id))
    except user_admin_service.NotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
