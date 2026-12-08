"""Scoring engine: rule-based base scoring plus AI orchestration.

The engine always produces a deterministic rule-based base score first that acts
as a safety net. When AI scoring succeeds the AI result overrides it; on failure
the rule score is used and the record is marked as degraded / failed.

Rebalanced dimensions are designed to be role-agnostic:
  * 岗位需求覆盖度  - coverage of job-requirement keywords anywhere in the CV
  * 履职年限匹配度  - work-experience years (education years are NOT counted)
  * 学历匹配度      - education level vs requirement
  * 履历丰富度      - overall CV richness (jobs/projects/skills/achievements)
"""

from __future__ import annotations

import re
import time
from typing import Any

from app.config import settings
from app.models import AIStatus, ScoreMethod
from app.services.llm_provider import (
    AIProviderError,
    MockProvider,
    build_scoring_prompt,
    call_with_retry,
    get_provider,
    parse_llm_json,
)


DEGREE_LEVELS = {"博士": 100, "硕士": 85, "研究生": 85, "本科": 70, "学士": 70,
                 "大专": 45, "专科": 45, "高中": 25}

COMPANY_MARKERS = ("公司", "科技", "集团", "有限", "基金", "银行", "中心", "研究院")


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    """Clamp a value into [low, high]."""
    return max(low, min(high, value))


def extract_keywords(text: str, limit: int = 40) -> list[str]:
    """Extract a set of meaningful candidate keywords from job text."""
    lowered = text.lower()
    words = re.findall(r"[a-zA-Z][a-zA-Z0-9#+./\-]{1,20}|[\u4e00-\u9fa5]{2,6}", lowered)
    stop = {"以及", "要求", "负责", "熟练", "优先", "相关", "工作", "经验", "能力", "具备",
            "年以上", "熟悉", "掌握", "了解", "能够", "进行", "公司", "岗位", "以上",
            "精通", "具备", "良好"}
    candidates: list[str] = []
    for w in words:
        if w and w not in stop and w not in candidates:
            candidates.append(w)
    return candidates[:limit]


def _required_years(text: str) -> int:
    """Extract minimum required work years from job requirements."""
    m = re.search(r"(\d+)\s*年(?:以上)?(?:工作|相关|经验)?", text)
    return int(m.group(1)) if m else 0


def _candidate_years(text: str) -> float:
    """Legacy helper: estimate years by summing every year range in the text."""
    ranges = re.findall(r"(\d{4})[年./-]\d{1,2}月?\s*[-~—到至]\s*(\d{4})", text)
    total = 0.0
    for start, end in ranges:
        s, e = int(start), int(end)
        if e >= s:
            total += max(0, e - s)
    return total


def _work_years(resume: dict[str, Any]) -> float:
    """Count ONLY work-experience years, ignoring education ranges."""
    now_year = time.localtime().tm_year

    def _years(start: str, end: str) -> float:
        try:
            start_y = int(start)
        except (TypeError, ValueError):
            return 0.0
        if "至今" in end or "现在" in end:
            end_y = now_year
        else:
            try:
                end_y = int(end)
            except (TypeError, ValueError):
                return 0.0
        return max(0.0, float(end_y - start_y))

    experience = resume.get("experience") or []
    total = 0.0
    for entry in experience:
        time_str = entry.get("time", "") if isinstance(entry, dict) else str(entry)
        m = re.search(r"(\d{4})[年./-]\d{1,2}月?\s*[-~—到至]\s*(\d{4}|至今|现在|今)", time_str)
        if m:
            total += _years(m.group(1), m.group(2))
    if total == 0:
        # Fallback: scan only lines that look like a work-experience line.
        raw = resume.get("raw_text", "") or ""
        for line in raw.splitlines():
            if any(marker in line for marker in COMPANY_MARKERS):
                m = re.search(r"(\d{4})[年./-]\d{1,2}月?\s*[-~—到至]\s*(\d{4}|至今|现在|今)", line)
                if m:
                    total += _years(m.group(1), m.group(2))
    return total


def _education_score(text: str) -> float:
    """Score education level against the highest degree found in the resume."""
    found = 0
    for degree, level in DEGREE_LEVELS.items():
        if degree in text:
            found = max(found, level)
    return float(found)


def _skill_matching(resume_skills: list[str], job_text: str) -> float:
    """Percentage of candidate skills that appear in the job text."""
    if not resume_skills:
        return 0.0
    job_lower = job_text.lower()
    matched = sum(1 for s in resume_skills if s.lower() in job_lower)
    return round(matched / len(resume_skills) * 100, 2)


def _keyword_coverage(job_text: str, resume_text: str) -> float:
    """Percentage of job keywords present in the resume text (legacy dim)."""
    keywords = extract_keywords(job_text)
    if not keywords:
        return 50.0
    resume_lower = resume_text.lower()
    matched = sum(1 for k in keywords if k in resume_lower)
    return round(matched / len(keywords) * 100, 2)


def _requirement_coverage(job: dict[str, Any], resume_text: str) -> float:
    """Coverage of the job-requirement keywords anywhere in the resume.

    Uses the job title plus requirements only (not the free-text description),
    so it stays fair across different roles (including non-technical ones).
    """
    requirement_text = f"{job.get('title', '')}\n{job.get('requirements', '')}"
    keywords = extract_keywords(requirement_text)
    if not keywords:
        return 50.0
    resume_lower = resume_text.lower()
    matched = sum(1 for k in keywords if k in resume_lower)
    return round(matched / len(keywords) * 100, 2)


def _resume_richness(resume: dict[str, Any]) -> float:
    """Overall CV richness (jobs, projects, skill breadth, achievements)."""
    skills = resume.get("skills") or []
    experience = resume.get("experience") or []
    education = resume.get("education") or []
    text = resume.get("raw_text", "") or ""
    score = 40.0
    score += min(len(experience), 5) * 10
    score += min(len(skills), 10) * 3
    score += 6 if "项目" in text else 0
    score += 4 if any(k in text for k in ("自我评价", "获奖", "证书", "荣获")) else 0
    score += min(len(education), 3) * 2
    return round(min(score, 100.0), 2)


def _experience_matching(job_text: str, resume: dict[str, Any]) -> float:
    """Compare work-experience years against the required years."""
    required = _required_years(job_text)
    candidate = _work_years(resume)
    if required <= 0:
        return 60.0
    ratio = candidate / required
    return round(min(ratio, 1.5) / 1.5 * 100, 2)


KNOWN_DIMENSIONS = {
    "技能匹配度", "工作经验匹配度", "学历匹配度", "关键词覆盖度",
    "岗位需求覆盖度", "履职年限匹配度", "履历丰富度",
}


def _apply_bonuses(score: float, bonuses: list[dict[str, Any]], text: str) -> tuple[float, list[str]]:
    """Apply bonus / penalty entries, returning (score, applied_notes)."""
    notes: list[str] = []
    for bonus in bonuses or []:
        value = float(bonus.get("value", 0))
        keywords = bonus.get("keywords") or []
        rule_type = bonus.get("type", "bonus")
        pattern = bonus.get("pattern") or ""
        hit = bool(pattern and re.search(pattern, text, re.I))
        if not hit and keywords:
            hit = any(str(k).lower() in text.lower() for k in keywords)
        if hit:
            score += value
            label = bonus.get("name", "加减分项")
            sign = "+" if value >= 0 else "-"
            notes.append(f"{label}：{sign}{abs(value)}分")
    return score, notes


def _default_dimension_weights() -> dict[str, float]:
    """Built-in dimension weights when no custom config is provided."""
    return {"岗位需求覆盖度": 30, "履职年限匹配度": 25, "学历匹配度": 20, "履历丰富度": 25}


def _default_weights(dimensions: list[dict[str, Any]]) -> dict[str, float]:
    """Derive weights from dimension configs (percent values)."""
    return {
        d.get("name"): float(d.get("weight", 0) or 0)
        for d in dimensions
        if d.get("name")
    }


def _score_default_dimension(
    name: str, job_text: str, resume_text: str, resume: dict[str, Any], job: dict[str, Any]
) -> tuple[float, str]:
    """Score a known built-in dimension."""
    if name == "技能匹配度":
        return _skill_matching(resume.get("skills", []), job_text), ""
    if name == "工作经验匹配度":
        return _experience_matching(job_text, resume), ""
    if name == "学历匹配度":
        return _education_score(resume_text), ""
    if name == "关键词覆盖度":
        return _keyword_coverage(job_text, resume_text), ""
    if name == "岗位需求覆盖度":
        return _requirement_coverage(job, resume_text), ""
    if name == "履职年限匹配度":
        return _experience_matching(job_text, resume), ""
    if name == "履历丰富度":
        return _resume_richness(resume), ""
    return 50.0, ""


def _keyword_coverage_from_dim(dim: dict[str, Any], resume_text: str) -> float:
    keywords = dim.get("keywords") or dim.get("pattern")
    if not keywords:
        return 50.0
    if isinstance(keywords, str):
        keywords = [keywords]
    matched = sum(1 for k in keywords if str(k).lower() in resume_text.lower())
    return round(matched / len(keywords) * 100, 2)


def _score_dimension(
    dim: dict[str, Any], job_text: str, resume_text: str, resume: dict[str, Any],
    job: dict[str, Any],
) -> tuple[float, str]:
    """Score a single configured dimension based on its method."""
    name = dim.get("name", "")
    method = dim.get("method", ScoreMethod.Keyword.value)

    if name in KNOWN_DIMENSIONS:
        return _score_default_dimension(name, job_text, resume_text, resume, job)[0], ""

    if method == ScoreMethod.Regex.value:
        pattern = dim.get("pattern") or dim.get("keywords")
        if isinstance(pattern, list):
            pattern = "|".join(str(p) for p in pattern)
        hit = bool(pattern and re.search(str(pattern), resume_text, re.I))
        return (100.0 if hit else 0.0), ""

    if method == ScoreMethod.AI.value:
        return _keyword_coverage_from_dim(dim, resume_text), ""

    return _keyword_coverage_from_dim(dim, resume_text), ""


def compute_base_score(
    *, job: dict[str, Any], resume: dict[str, Any], rule: dict[str, Any]
) -> dict[str, Any]:
    """Compute the rule-engine base score.

    Args:
        job: Job dict (title, description, requirements).
        resume: Resume dict (skills, experience, education, raw text if present).
        rule: Score rule config (dimensions, weights, bonuses).

    Returns:
        dict with total_score, dimension_scores, comment, applied_notes.
    """
    job_text = f"{job.get('title', '')}\n{job.get('description', '')}\n{job.get('requirements', '')}"
    resume_text = resume.get("raw_text", "")
    if not resume_text:
        resume_text = " ".join(
            [str(s) for s in resume.get("skills", [])]
            + [str(e) for e in resume.get("experience", [])]
            + [str(e) for e in resume.get("education", [])]
        )

    dim_scores: dict[str, float] = {}
    total = 0.0
    dimensions = rule.get("dimensions") or []
    if dimensions:
        for dim in dimensions:
            name = dim.get("name", "未命名")
            weight = float(dim.get("weight", 0) or 0)
            scale = 1.0 if weight <= 1 else weight / 100.0
            dim_score, _ = _score_dimension(dim, job_text, resume_text, resume, job)
            dim_scores[name] = dim_score
            total += dim_score * scale
        effective_weight = sum(float(d.get("weight", 0) or 0) for d in dimensions)
        if effective_weight and effective_weight != 100.0:
            total = total * (100.0 / effective_weight)
    else:
        defaults = _default_dimension_weights()
        for name, weight in defaults.items():
            dim_score = _score_default_dimension(name, job_text, resume_text, resume, job)
            dim_scores[name] = dim_score
            total += dim_score * (weight / 100.0)

    total, notes = _apply_bonuses(total, rule.get("bonuses") or [], resume_text)
    total = round(_clamp(total), 2)
    comment = _build_comment(total, dim_scores, notes)
    return {
        "total_score": total,
        "dimension_scores": {k: round(v, 2) for k, v in dim_scores.items()},
        "comment": comment,
        "applied_notes": notes,
    }


def _build_comment(total: float, dims: dict[str, float], notes: list[str]) -> str:
    """Compose a human-readable rule-engine comment."""
    if total >= 80:
        level = "优秀"
    elif total >= 65:
        level = "良好"
    elif total >= 50:
        level = "合格"
    else:
        level = "待定"
    parts = [f"规则引擎评分 {total:.1f} 分，综合评估为「{level}」。"]
    if dims:
        parts.append("维度得分：" + "，".join(f"{k} {v:.1f}" for k, v in dims.items()))
    if notes:
        parts.append("；".join(notes))
    return " ".join(parts)


def run_ai_scoring(*, job: dict[str, Any], resume: dict[str, Any], rule: dict[str, Any],
                   model: dict[str, Any] | None) -> dict[str, Any]:
    """Run AI scoring with retry and fallback.

    Args:
        job: Job dict.
        resume: Resume dict (must include raw_text).
        rule: Score rule config.
        model: Optional AI model config dict. When None or mock, mock is used.

    Returns:
        dict containing total_score, dimension_scores, comment, model_name,
        ai_status, error_msg, elapsed_time, retry_count.
    """
    started = time.time()
    base = compute_base_score(job=job, resume=resume, rule=rule)
    elapsed = round(time.time() - started, 3)
    if model:
        model_name = (model or {}).get("name", "rule_engine") or "rule_engine"
    else:
        model_name = "mock" if settings.ai_mock else "rule_engine"

    result: dict[str, Any] = {
        "total_score": base["total_score"],
        "dimension_scores": base["dimension_scores"],
        "comment": base["comment"],
        "model_name": model_name,
        "ai_status": AIStatus.Success.value,
        "error_msg": "",
        "elapsed_time": elapsed,
        "retry_count": 0,
    }

    dimensions = rule.get("dimensions") or []
    bonuses = rule.get("bonuses") or []
    prompt = build_scoring_prompt(
        job_title=job.get("title", ""),
        job_requirements=job.get("requirements", ""),
        job_description=job.get("description", ""),
        resume_info=resume,
        rule_name=rule.get("name", "自定义规则"),
        dimensions=dimensions,
        bonuses=bonuses,
    )

    try:
        provider = get_provider(
            name=model_name,
            api_url=(model or {}).get("api_url", ""),
            api_key=(model or {}).get("api_key", ""),
            timeout=(model or {}).get("timeout") or 0,
            max_tokens=(model or {}).get("max_tokens") or 0,
        )
        # In Mock mode (no real model/key), the deterministic rule-engine base
        # score is used so that a perfectly matched resume can score 100.
        if isinstance(provider, MockProvider):
            result.update(
                {
                    "total_score": base["total_score"],
                    "dimension_scores": base["dimension_scores"],
                    "comment": base["comment"],
                    "model_name": "mock",
                    "ai_status": AIStatus.Success.value,
                    "error_msg": "",
                    "elapsed_time": round(time.time() - started, 3),
                    "retry_count": 0,
                }
            )
            return result
        raw, retries = call_with_retry(provider, prompt)
        parsed = parse_llm_json(raw)
        result["total_score"] = round(float(parsed.get("total_score", base["total_score"])), 2)
        result["dimension_scores"] = parsed.get("dimensions") or base["dimension_scores"]
        result["comment"] = parsed.get("comment", base["comment"])
        result["model_name"] = model_name
        result["retry_count"] = retries
        result["elapsed_time"] = round(time.time() - started, 3)
    except (AIProviderError, ValueError, KeyError, TypeError) as exc:
        total = base["total_score"]
        result.update(
            {
                "total_score": total,
                "dimension_scores": base["dimension_scores"],
                "comment": "AI 评分暂不可用，当前显示规则引擎保底分。",
                "ai_status": AIStatus.Failed.value,
                "error_msg": str(exc)[:200],
                "model_name": model_name,
                "retry_count": settings_retries(),
                "elapsed_time": round(time.time() - started, 3),
            }
        )
    return result


def settings_retries() -> int:
    """Read the configured max retries for failed-call reporting."""
    return settings.ai_max_retries


def score_resume_for_job(*, resume: dict[str, Any], job: dict[str, Any],
                         rule: dict[str, Any], model: dict[str, Any] | None = None) -> dict[str, Any]:
    """Top-level entry point for scoring a resume against a job."""
    return run_ai_scoring(job=job, resume=resume, rule=rule, model=model)
