"""User-related schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.models import Role, UserStatus


class UserCreate(BaseModel):
    """Payload for creating a user."""

    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=6, max_length=72)
    real_name: str = Field(default="", max_length=64)
    role: str = Field(default=Role.Viewer.value)
    department: str = Field(default="", max_length=64)
    status: str = Field(default=UserStatus.Active.value)

    @field_validator("role")
    @classmethod
    def _role(cls, v: str) -> str:
        if v not in {r.value for r in Role}:
            raise ValueError("非法角色")
        return v

    @field_validator("status")
    @classmethod
    def _status(cls, v: str) -> str:
        if v not in {s.value for s in UserStatus}:
            raise ValueError("非法状态")
        return v


class UserUpdate(BaseModel):
    """Payload for updating a user (password optional)."""

    real_name: str = ""
    role: str = Role.Viewer.value
    department: str = ""
    status: str = UserStatus.Active.value
    password: str | None = Field(default=None, max_length=72)


class UserOut(BaseModel):
    """Public representation of a user."""

    id: int
    username: str
    real_name: str
    role: str
    department: str
    status: str
    last_login: datetime | None = None
    created_at: datetime | None = None
