from datetime import datetime
from typing import Literal

from pydantic import EmailStr, Field

from app.schemas.common import CamelModel

UserRole = Literal["admin", "user"]


class AppUser(CamelModel):
    id: str
    name: str
    email: str
    role: UserRole


class RegisterRequest(CamelModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=200)
    name: str = Field(min_length=1, max_length=255)


class LoginRequest(CamelModel):
    email: EmailStr
    password: str


class LoginResponse(CamelModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: AppUser


class AccessTokenResponse(CamelModel):
    access_token: str


class PlatformUser(CamelModel):
    id: str
    name: str
    email: str
    role: UserRole
    status: Literal["active", "invited", "deactivated"]
    created_at: datetime
