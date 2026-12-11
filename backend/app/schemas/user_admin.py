from pydantic import EmailStr, Field

from app.schemas.common import CamelModel


class InviteUserRequest(CamelModel):
    email: EmailStr
    name: str = Field(min_length=1, max_length=255)
