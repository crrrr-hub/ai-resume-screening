"""SQLModel ORM models for the resume screening system."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Optional

from sqlalchemy import JSON, Column, DateTime, Integer, String, Text, func
from sqlmodel import Field, SQLModel


class Role(str, Enum):
    """Three-level RBAC roles."""

    SuperAdmin = "superadmin"
    Admin = "admin"
    Viewer = "viewer"


class UserStatus(str, Enum):
    """Account status."""

    Active = "active"
    Disabled = "disabled"


class JobStatus(str, Enum):
    """Job posting status."""

    Open = "open"
    Closed = "closed"


class ResumeStatus(str, Enum):
    """Resume processing status."""

    Uploaded = "uploaded"
    Parsed = "parsed"
    Scored = "scored"
    Failed = "failed"


class ScoreRuleType(str, Enum):
    """Type of score rule."""

    Prebuilt = "prebuilt"
    Custom = "custom"


class ScoreMethod(str, Enum):
    """Scoring method for a single dimension."""

    Keyword = "keyword"
    Regex = "regex"
    AI = "ai"


class AIStatus(str, Enum):
    """AI scoring call status."""

    Success = "success"
    Failed = "failed"
    Degraded = "degraded"


class User(SQLModel, table=True):
    """Backend administrator account."""

    __tablename__ = "users"

    id: Optional[int] = Field(default=None, primary_key=True)
    username: str = Field(index=True, unique=True, max_length=64)
    password_hash: str = Field(max_length=255)
    real_name: str = Field(default="", max_length=64)
    role: str = Field(default=Role.Viewer.value, max_length=20, index=True)
    department: str = Field(default="", max_length=64)
    status: str = Field(default=UserStatus.Active.value, max_length=20, index=True)
    last_login: Optional[datetime] = Field(default=None)
    login_fail_count: int = Field(default=0)
    locked_until: Optional[datetime] = Field(default=None)
    created_at: Optional[datetime] = Field(
        default_factory=datetime.now, sa_column=Column(DateTime, server_default=func.now())
    )


class Job(SQLModel, table=True):
    """Recruitment job posting."""

    __tablename__ = "jobs"

    id: Optional[int] = Field(default=None, primary_key=True)
    title: str = Field(index=True, max_length=128)
    department: str = Field(default="", max_length=64)
    description: str = Field(default="", sa_column=Column(Text))
    requirements: str = Field(default="", sa_column=Column(Text))
    salary_range: str = Field(default="", max_length=64)
    publish_date: Optional[datetime] = Field(default=None)
    deadline: Optional[datetime] = Field(default=None)
    status: str = Field(default=JobStatus.Open.value, max_length=20, index=True)
    created_at: Optional[datetime] = Field(
        default_factory=datetime.now, sa_column=Column(DateTime, server_default=func.now())
    )


class Resume(SQLModel, table=True):
    """Parsed resume document with structured information."""

    __tablename__ = "resumes"

    id: Optional[int] = Field(default=None, primary_key=True)
    file_name: str = Field(max_length=255)
    file_path: str = Field(max_length=512)
    name: str = Field(default="未知", max_length=128, index=True)
    email: str = Field(default="", max_length=128)
    phone: str = Field(default="", max_length=32)
    skills: Optional[list] = Field(default_factory=list, sa_column=Column(JSON))
    experience: Optional[list] = Field(default_factory=list, sa_column=Column(JSON))
    education: Optional[list] = Field(default_factory=list, sa_column=Column(JSON))
    raw_text: str = Field(default="", sa_column=Column(Text))
    upload_time: Optional[datetime] = Field(
        default_factory=datetime.now, sa_column=Column(DateTime, index=True, server_default=func.now())
    )
    status: str = Field(default=ResumeStatus.Uploaded.value, max_length=20, index=True)


class ScoreRule(SQLModel, table=True):
    """Scoring rule set (prebuilt or custom) stored as structured JSON."""

    __tablename__ = "score_rules"

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(max_length=128)
    rule_type: str = Field(default=ScoreRuleType.Custom.value, max_length=20)
    dimensions: Optional[list] = Field(default_factory=list, sa_column=Column(JSON))
    weights: Optional[dict] = Field(default_factory=dict, sa_column=Column(JSON))
    bonuses: Optional[list] = Field(default_factory=list, sa_column=Column(JSON))
    version: int = Field(default=1)
    history: Optional[list] = Field(default_factory=list, sa_column=Column(JSON))
    created_by: Optional[int] = Field(default=None, index=True)
    is_active: bool = Field(default=True)
    created_at: Optional[datetime] = Field(
        default_factory=datetime.now, sa_column=Column(DateTime, server_default=func.now())
    )


class Score(SQLModel, table=True):
    """AI score result for a resume against a job."""

    __tablename__ = "scores"

    id: Optional[int] = Field(default=None, primary_key=True)
    resume_id: int = Field(foreign_key="resumes.id", index=True)
    job_id: int = Field(foreign_key="jobs.id", index=True)
    total_score: float = Field(default=0.0, index=True)
    dimension_scores: Optional[dict] = Field(default_factory=dict, sa_column=Column(JSON))
    comment: str = Field(default="", sa_column=Column(Text))
    model_name: str = Field(default="", max_length=64)
    ai_status: str = Field(default=AIStatus.Success.value, max_length=20)
    error_msg: str = Field(default="", max_length=255)
    elapsed_time: float = Field(default=0.0)
    retry_count: int = Field(default=0)
    is_manual: bool = Field(default=False)
    created_at: Optional[datetime] = Field(
        default_factory=datetime.now, sa_column=Column(DateTime, index=True, server_default=func.now())
    )


class AIModel(SQLModel, table=True):
    """Configuration entry for an AI model provider."""

    __tablename__ = "ai_models"

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True, max_length=64)
    display_name: str = Field(max_length=128)
    api_url: str = Field(max_length=255)
    api_key: str = Field(default="", max_length=512)
    timeout: int = Field(default=60)
    max_tokens: int = Field(default=4096)
    is_active: bool = Field(default=True)
    sort_order: int = Field(default=0)
    created_at: Optional[datetime] = Field(
        default_factory=datetime.now, sa_column=Column(DateTime, server_default=func.now())
    )


class OperationLog(SQLModel, table=True):
    """Audit / operation log entry."""

    __tablename__ = "operation_logs"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: Optional[int] = Field(default=None, index=True)
    username: str = Field(default="", max_length=64)
    action: str = Field(default="", index=True, max_length=64)
    target_id: Optional[int] = Field(default=None)
    detail: Optional[dict] = Field(default_factory=dict, sa_column=Column(JSON))
    ip: str = Field(default="", max_length=64)
    created_at: Optional[datetime] = Field(
        default_factory=datetime.now, sa_column=Column(DateTime, index=True, server_default=func.now())
    )


class SystemSetting(SQLModel, table=True):
    """Key-value runtime configuration store."""

    __tablename__ = "system_settings"

    key: str = Field(primary_key=True, max_length=64)
    value: str = Field(default="", max_length=255)
    updated_at: Optional[datetime] = Field(
        default_factory=datetime.now, sa_column=Column(DateTime, server_default=func.now())
    )


def json_dict(value: Any) -> dict:
    """Coerce a value into a dict, tolerating None / invalid JSON."""
    return value if isinstance(value, dict) else {}
