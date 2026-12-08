"""Resume-related schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ResumeOut(BaseModel):
    """Public representation of a parsed resume."""

    id: int
    file_name: str
    file_path: str
    name: str
    email: str
    phone: str
    skills: list[Any] = Field(default_factory=list)
    experience: list[Any] = Field(default_factory=list)
    education: list[Any] = Field(default_factory=list)
    upload_time: datetime | None = None
    status: str
