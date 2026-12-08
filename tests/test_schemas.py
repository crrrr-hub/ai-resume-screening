"""Tests for pydantic schemas."""

import pytest
from pydantic import ValidationError

from app.schemas.ai_model import AIModelCreate
from app.schemas.job import JobCreate
from app.schemas.resume import ResumeOut
from app.schemas.score import ScoreOut
from app.schemas.score_rule import ScoreRuleCreate
from app.schemas.user import UserCreate


def test_user_create_validators():
    with pytest.raises(ValidationError):
        UserCreate(username="abc", password="123456", role="root")
    with pytest.raises(ValidationError):
        UserCreate(username="abc", password="123456", status="bogus")
    user = UserCreate(username="abc", password="123456", role="admin")
    assert user.role == "admin"


def test_job_create_validator():
    with pytest.raises(ValidationError):
        JobCreate(title="x", status="nope")
    job = JobCreate(title="后端工程师")
    assert job.status == "open"


def test_ai_model_name_normalized():
    model = AIModelCreate(name="DeepSeek", display_name="DeepSeek", api_url="http://x")
    assert model.name == "deepseek"


def test_score_rule_validator():
    with pytest.raises(ValidationError):
        ScoreRuleCreate(name="x", rule_type="invalid")
    rule = ScoreRuleCreate(name="x")
    assert rule.rule_type == "custom"


def test_resume_and_score_out():
    resume = ResumeOut(
        id=1, file_name="r.docx", file_path="uploads/r.docx", name="张三",
        email="a@b.com", phone="13812345678", skills=["python"],
        experience=[], education=[], status="scored",
    )
    assert resume.skills == ["python"]
    score = ScoreOut(
        id=1, resume_id=1, job_id=1, total_score=88.0, dimension_scores={"技能": 90},
        comment="ok", model_name="mock", ai_status="success", error_msg="",
        elapsed_time=0.1, retry_count=0, is_manual=False,
    )
    assert score.total_score == 88.0
