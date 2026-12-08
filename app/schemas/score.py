"""Score-related schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ScoreOut(BaseModel):
    """Public representation of a score result."""

    id: int
    resume_id: int
    job_id: int
    total_score: float
    dimension_scores: dict[str, Any] = Field(default_factory=dict)
    comment: str
    model_name: str
    ai_status: str
    error_msg: str
    elapsed_time: float
    retry_count: int
    is_manual: bool
    created_at: datetime | None = None
