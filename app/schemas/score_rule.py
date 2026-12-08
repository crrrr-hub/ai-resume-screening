"""Score rule schemas."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.models import ScoreRuleType


class ScoreRuleCreate(BaseModel):
    """Payload for creating / updating a score rule."""

    name: str = Field(min_length=1, max_length=128)
    rule_type: str = ScoreRuleType.Custom.value
    dimensions: list[dict[str, Any]] = Field(default_factory=list)
    weights: dict[str, float] = Field(default_factory=dict)
    bonuses: list[dict[str, Any]] = Field(default_factory=list)

    @field_validator("rule_type")
    @classmethod
    def _type(cls, v: str) -> str:
        if v not in {t.value for t in ScoreRuleType}:
            raise ValueError("非法规则类型")
        return v
