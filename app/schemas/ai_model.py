"""AI model configuration schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class AIModelCreate(BaseModel):
    """Payload for creating / updating an AI model."""

    name: str = Field(min_length=1, max_length=64)
    display_name: str = Field(min_length=1, max_length=128)
    api_url: str = Field(min_length=1, max_length=255)
    api_key: str = ""
    timeout: int = Field(default=60, ge=1, le=600)
    max_tokens: int = Field(default=4096, ge=1, le=64000)
    is_active: bool = True
    sort_order: int = 0

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        return v.strip().lower()
