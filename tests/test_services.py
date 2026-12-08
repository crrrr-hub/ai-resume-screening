"""Additional service-layer tests."""

from datetime import datetime

from app.models import Resume, ResumeStatus
from app.services.score_service import (
    ensure_default_rule,
    get_active_rule,
    rule_engine_preview,
)


def test_ensure_default_rule_creates(db):
    rule = ensure_default_rule(db)
    assert rule.rule_type == "prebuilt"
    assert get_active_rule(db) is not None
    # Calling again returns the same rule rather than duplicating.
    assert ensure_default_rule(db).id == rule.id


def test_rule_engine_preview(db):
    rule = ensure_default_rule(db)
    resume = Resume(
        file_name="r.docx", file_path="uploads/r.docx", name="张三",
        email="a@b.com", phone="13812345678",
        skills=["python"], experience=[], education=[],
        raw_text="Python FastAPI MySQL 2020-06 - 2023-05 腾讯 本科",
        status=ResumeStatus.Parsed.value, upload_time=datetime.now(),
    )
    db.add(resume)
    db.commit()
    db.refresh(resume)
    job = {"title": "工程师", "requirements": "Python MySQL", "description": "后端"}
    result = rule_engine_preview(job, resume, rule)
    assert "total_score" in result
    assert result["total_score"] >= 0
