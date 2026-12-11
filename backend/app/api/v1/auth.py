from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.security import generate_csrf_token
from app.deps import get_current_user, get_db
from app.models.user import User
from app.schemas.user import AccessTokenResponse, AppUser, LoginRequest, LoginResponse, RegisterRequest
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])
settings = get_settings()

REFRESH_COOKIE_NAME = "refresh_token"
CSRF_COOKIE_NAME = "csrf_token"
CSRF_HEADER_NAME = "x-csrf-token"


def _secure_cookies() -> bool:
    return settings.environment != "development"


def _set_session_cookies(response: Response, refresh_token: str) -> None:
    response.set_cookie(
        REFRESH_COOKIE_NAME,
        refresh_token,
        httponly=True,
        secure=_secure_cookies(),
        samesite="lax",
        max_age=settings.jwt_refresh_token_expire_days * 24 * 3600,
        path="/api/v1/auth",
    )
    response.set_cookie(
        CSRF_COOKIE_NAME,
        generate_csrf_token(),
        httponly=False,
        secure=_secure_cookies(),
        samesite="lax",
        max_age=settings.jwt_refresh_token_expire_days * 24 * 3600,
        path="/",
    )


def _clear_session_cookies(response: Response) -> None:
    response.delete_cookie(REFRESH_COOKIE_NAME, path="/api/v1/auth")
    response.delete_cookie(CSRF_COOKIE_NAME, path="/")


def _to_app_user(user: User) -> AppUser:
    return AppUser(id=str(user.id), name=user.name, email=user.email, role=user.role)


def _require_csrf(request: Request) -> None:
    cookie_value = request.cookies.get(CSRF_COOKIE_NAME)
    header_value = request.headers.get(CSRF_HEADER_NAME)
    if not cookie_value or not header_value or cookie_value != header_value:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Missing or invalid CSRF token")


@router.post("/register", response_model=LoginResponse, status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, response: Response, db: Session = Depends(get_db)) -> LoginResponse:
    try:
        user = auth_service.register_user(db, body.email, body.password, body.name)
    except auth_service.DuplicateEmailError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")
    access_token, refresh_token = auth_service.issue_new_token_family(db, user)
    _set_session_cookies(response, refresh_token)
    return LoginResponse(access_token=access_token, user=_to_app_user(user))


@router.post("/login", response_model=LoginResponse)
def login(body: LoginRequest, response: Response, db: Session = Depends(get_db)) -> LoginResponse:
    try:
        user = auth_service.authenticate_user(db, body.email, body.password)
    except auth_service.InvalidCredentialsError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    access_token, refresh_token = auth_service.issue_new_token_family(db, user)
    _set_session_cookies(response, refresh_token)
    return LoginResponse(access_token=access_token, user=_to_app_user(user))


@router.post("/refresh", response_model=AccessTokenResponse)
def refresh(request: Request, response: Response, db: Session = Depends(get_db)) -> AccessTokenResponse:
    presented = request.cookies.get(REFRESH_COOKIE_NAME)
    if not presented:
        # No session to protect — report "unauthenticated", not a CSRF failure.
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="No refresh token presented")
    _require_csrf(request)
    try:
        access_token, new_refresh_token, _user = auth_service.rotate_refresh_token(db, presented)
    except (auth_service.RefreshTokenInvalidError, auth_service.RefreshTokenReuseError):
        _clear_session_cookies(response)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token invalid or reused")
    _set_session_cookies(response, new_refresh_token)
    return AccessTokenResponse(access_token=access_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response, db: Session = Depends(get_db)) -> None:
    presented = request.cookies.get(REFRESH_COOKIE_NAME)
    if presented:
        # Only need CSRF protection when there's an actual session cookie to ride on.
        _require_csrf(request)
        auth_service.logout(db, presented)
    _clear_session_cookies(response)


@router.get("/me", response_model=AppUser)
def me(user: User = Depends(get_current_user)) -> AppUser:
    return _to_app_user(user)
