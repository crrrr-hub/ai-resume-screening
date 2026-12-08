"""Job-related schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.models import JobStatus


class JobCreate(BaseModel):
    """Payload for creating a job."""

    title: str = Field(min_length=1, max_length=128)
    department: str = ""
    description: str = ""
    requirements: str = ""
    salary_range: str = ""
    publish_date: datetime | None = None
    deadline: datetime | None = None
    status: str = JobStatus.Open.value

    @field_validator("status")
    @classmethod
    def _status(cls, v: str) -> str:
        if v not in {s.value for s in JobStatus}:
            raise ValueError("非法岗位状态")
        return v


class JobUpdate(JobCreate):
    """Payload for updating a job."""
