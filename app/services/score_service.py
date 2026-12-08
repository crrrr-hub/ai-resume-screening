"""High-level scoring orchestration between DB entities and the scoring engine."""

from __future__ import annotations

from typing import Any

from sqlmodel import Session, select

from app.models import (
    AIStatus,
    AIModel,
    Job,
    Resume,
    ResumeStatus,
    Score,
    ScoreRule,
    ScoreRuleType,
)
from app.utils.security import decrypt_secret
from app.services.scoring import compute_base_score, run_ai_scoring


DEFAULT_PREBUILT_DIMENSIONS = [
    {"name": "岗位需求覆盖度", "weight": 30, "method": "keyword"},
    {"name": "履职年限匹配度", "weight": 25, "method": "keyword"},
    {"name": "学历匹配度", "weight": 20, "method": "keyword"},
    {"name": "履历丰富度", "weight": 25, "method": "keyword"},
]
DEFAULT_PREBUILT_WEIGHTS = {d["name"]: d["weight"] for d in DEFAULT_PREBUILT_DIMENSIONS}
_PREBUILT_DIM_NAMES = {d["name"] for d in DEFAULT_PREBUILT_DIMENSIONS}


def get_active_rule(db: Session) -> ScoreRule | None:
    """Return the first active score rule, ordered by id.

    Raises:
        None: If no active rule exists in the database.
    """
    return db.exec(
        select(ScoreRule).where(ScoreRule.is_active == True).order_by(ScoreRule.id)  # noqa: E712
    ).first()


def get_default_model(db: Session) -> AIModel | None:
    """Return the active default AI model, if any."""
    return db.exec(
        select(AIModel).where(AIModel.is_active == True).order_by(AIModel.sort_order, AIModel.id)  # noqa: E712
    ).first()


def ensure_default_rule(db: Session) -> ScoreRule:
    """Create the built-in prebuilt rule when none exists."""
    rule = get_active_rule(db)
    if rule:
        # Lightweight migration: refresh the prebuilt rule to the current
        # default dimensions (keeps version history for rollback).
        if rule.rule_type == ScoreRuleType.Prebuilt.value:
            current_names = {d.get("name") for d in (rule.dimensions or [])}
            if current_names != _PREBUILT_DIM_NAMES:
                history = list(rule.history or [])
                history.append({
                    "version": rule.version,
                    "dimensions": rule.dimensions or [],
                    "weights": rule.weights or {},
                    "bonuses": rule.bonuses or [],
                    "name": rule.name,
                })
                rule.dimensions = DEFAULT_PREBUILT_DIMENSIONS
                rule.weights = DEFAULT_PREBUILT_WEIGHTS
                rule.version = (rule.version or 1) + 1
                rule.history = history
                db.add(rule)
                db.commit()
        return rule
    rule = ScoreRule(
        name="预置评分规则",
        rule_type=ScoreRuleType.Prebuilt.value,
        dimensions=DEFAULT_PREBUILT_DIMENSIONS,
        weights=DEFAULT_PREBUILT_WEIGHTS,
        bonuses=[],
        version=1,
        is_active=True,
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return rule


def _rule_dict(rule: ScoreRule | dict) -> dict[str, Any]:
    """Convert a ScoreRule entity (or dict) into the shape the engine expects."""
    if isinstance(rule, dict):
        return rule
    return {
        "name": rule.name,
        "dimensions": rule.dimensions or [],
        "weights": rule.weights or {},
        "bonuses": rule.bonuses or [],
    }


def _job_dict(job: Job | dict) -> dict[str, Any]:
    if isinstance(job, dict):
        return job
    return {
        "id": job.id,
        "title": job.title,
        "description": job.description,
        "requirements": job.requirements,
    }


def _resume_dict(resume: Resume) -> dict[str, Any]:
    return {
        "id": resume.id,
        "name": resume.name,
        "email": resume.email,
        "phone": resume.phone,
        "skills": resume.skills or [],
        "experience": resume.experience or [],
        "education": resume.education or [],
        "raw_text": resume.raw_text or "",
    }


def _model_dict(model: AIModel | None) -> dict[str, Any] | None:
    if not model:
        return None
    return {
        "name": model.name,
        "api_url": model.api_url,
        "api_key": decrypt_secret(model.api_key) if model.api_key else "",
        "timeout": model.timeout,
        "max_tokens": model.max_tokens,
    }


def store_base_score(db: Session, resume: Resume, job: Job, rule: ScoreRule,
                     model: AIModel | None, *, is_manual: bool = False) -> Score:
    """Compute and persist a score result.

    Args:
        db: Database session.
        resume: Resume entity.
        job: Job entity to score against.
        rule: Active score rule.
        model: Active AI model (may be None to use mock).
        is_manual: Whether triggered manually (rescoring).

    Returns:
        The persisted Score entity.
    """
    result = run_ai_scoring(
        job=_job_dict(job),
        resume=_resume_dict(resume),
        rule=_rule_dict(rule),
        model=_model_dict(model),
    )
    score = Score(
        resume_id=resume.id,
        job_id=job.id,
        total_score=float(result["total_score"]),
        dimension_scores=result["dimension_scores"],
        comment=result["comment"],
        model_name=result["model_name"],
        ai_status=result["ai_status"],
        error_msg=result["error_msg"],
        elapsed_time=float(result["elapsed_time"]),
        retry_count=int(result["retry_count"]),
        is_manual=is_manual,
    )
    db.add(score)
    resume.status = (
        ResumeStatus.Scored.value
        if result["ai_status"] == AIStatus.Success.value
        else ResumeStatus.Failed.value
    )
    db.add(resume)
    db.commit()
    db.refresh(score)
    return score


def rule_engine_preview(job: Job | dict, resume: Resume, rule: ScoreRule | dict) -> dict[str, Any]:
    """Compute a preview of the rule-engine score without persisting."""
    return compute_base_score(job=_job_dict(job), resume=_resume_dict(resume), rule=_rule_dict(rule))

def screening_label(score: float) -> str:
    """Map a score to an interview recommendation label."""
    if score >= 80:
        return "强烈推荐"
    if score >= 70:
        return "推荐"
    if score >= 60:
        return "可考虑"
    if score >= 50:
        return "待定"
    return "暂不推荐"


def screen_candidates(db: Session, job: Job, rule: ScoreRule) -> list[dict[str, Any]]:
    """Score every resume against a job and return a ranked shortlist.

    Args:
        db: Database session.
        job: The target job to screen against.
        rule: The active score rule.

    Returns:
        A list of dicts sorted by score descending, each containing the resume
        id/name/contact, counts, score, dimension scores and a recommendation.
    """
    results: list[dict[str, Any]] = []
    for r in db.exec(select(Resume).order_by(Resume.id)).all():
        base = compute_base_score(job=_job_dict(job), resume=_resume_dict(r), rule=_rule_dict(rule))
        results.append(
            {
                "id": r.id,
                "name": r.name,
                "email": r.email,
                "phone": r.phone,
                "skills": len(r.skills or []),
                "experience": len(r.experience or []),
                "education": len(r.education or []),
                "score": base["total_score"],
                "dims": base["dimension_scores"],
                "label": screening_label(base["total_score"]),
            }
        )
    results.sort(key=lambda x: x["score"], reverse=True)
    return results

