from datetime import datetime
from typing import Optional
from pydantic import BaseModel, EmailStr, Field, field_validator

from backend.app.utils.security import is_safe_media_or_link_url


class UserProfileResponse(BaseModel):
    id: int
    full_name: str
    email: EmailStr
    role: str
    is_verified: bool
    headline: Optional[str] = None
    bio: Optional[str] = None
    avatar_url: Optional[str] = None
    expertise: Optional[str] = None
    created_at: datetime


class UserProfileUpdate(BaseModel):
    # Role is intentionally omitted to prevent privilege escalation.
    full_name: str = Field(..., min_length=2, max_length=120)
    headline: Optional[str] = Field(None, max_length=180)
    bio: Optional[str] = Field(None, max_length=2000)
    expertise: Optional[str] = Field(None, max_length=255)
    avatar_url: Optional[str] = Field(None, max_length=512)

    @field_validator("avatar_url")
    @classmethod
    def check_avatar(cls, v: Optional[str]) -> Optional[str]:
        if v and not is_safe_media_or_link_url(v):
            raise ValueError("Avatar URL must use http(s) or a valid local upload path.")
        return v


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        if not any(c.isalpha() for c in v) or not any(c.isdigit() for c in v):
            raise ValueError("Password must include at least one letter and one number.")
        return v
