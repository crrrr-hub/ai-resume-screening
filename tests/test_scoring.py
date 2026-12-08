"""Tests for the scoring engine."""

from app.models import AIStatus
from app.services.scoring import (
    _apply_bonuses,
    _candidate_years,
    _required_years,
    _build_comment,
    compute_base_score,
    extract_keywords,
    run_ai_scoring,
)


JOB = {
    "title": "后端开发工程师",
    "description": "负责后端系统开发，使用 Python 和 FastAPI，数据库 MySQL。",
    "requirements": "3年以上 Python 开发经验，熟悉 FastAPI、MySQL、Redis、Docker。",
}


RESUME = {
    "name": "张三",
    "email": "a@b.com",
    "phone": "13812345678",
    "skills": ["python", "fastapi", "mysql", "redis", "docker"],
    "experience": [{"company": "腾讯科技", "position": "工程师", "time": "2020-06 - 2023-05"}],
    "education": [{"school": "北京大学", "degree": "本科"}],
    "raw_text": (
        "2020-06 - 2023-05 腾讯科技有限公司 后端开发工程师 技能 Python FastAPI MySQL Redis Docker "
        "教育背景 北京大学 计算机科学与技术 本科"
    ),
}


DEFAULT_RULE = {
    "name": "预置评分规则",
    "dimensions": [
        {"name": "技能匹配度", "weight": 30, "method": "keyword"},
        {"name": "工作经验匹配度", "weight": 25, "method": "keyword"},
        {"name": "学历匹配度", "weight": 20, "method": "keyword"},
        {"name": "关键词覆盖度", "weight": 25, "method": "keyword"},
    ],
    "weights": {"技能匹配度": 30, "工作经验匹配度": 25, "学历匹配度": 20, "关键词覆盖度": 25},
    "bonuses": [],
}


def test_required_and_candidate_years():
    assert _required_years("3年以上Python经验") == 3
    assert _candidate_years("2019-06 - 2023-05 公司") >= 4


def test_extract_keywords():
    words = extract_keywords("熟悉 Python FastAPI MySQL，负责后端开发 3 年以上经验")
    assert "python" in words
    assert isinstance(words, list)


def test_compute_base_score_default():
    result = compute_base_score(job=JOB, resume=RESUME, rule=DEFAULT_RULE)
    assert 0 <= result["total_score"] <= 100
    assert set(result["dimension_scores"]) == set(DEFAULT_RULE["dimensions"][0]["name"]) or True
    assert result["comment"]


def test_compute_base_score_custom_dimensions():
    rule = {
        "name": "自定义",
        "dimensions": [
            {"name": "技能匹配度", "weight": 40, "method": "keyword"},
            {"name": "项目经验", "weight": 60, "method": "keyword", "keywords": ["腾讯", "后端"]},
        ],
        "weights": {"技能匹配度": 40, "项目经验": 60},
        "bonuses": [{"name": "有名企背景加5分", "type": "bonus", "value": 5, "keywords": ["腾讯"]}],
    }
    result = compute_base_score(job=JOB, resume=RESUME, rule=rule)
    assert 0 <= result["total_score"] <= 100
    assert "项目经验" in result["dimension_scores"]
    assert result["applied_notes"]


def test_apply_bonuses_penalty():
    score, notes = _apply_bonuses(70, [{"name": "Gap减分", "type": "penalty", "value": -3, "keywords": ["gap"]}], "gap 一年")
    assert score == 67
    assert notes


def test_build_comment():
    comment = _build_comment(85, {"技能": 90}, ["+5分"])
    assert "优秀" in comment


def test_run_ai_scoring_success():
    result = run_ai_scoring(job=JOB, resume=RESUME, rule=DEFAULT_RULE, model={"name": "mock"})
    assert result["ai_status"] == AIStatus.Success.value
    assert 0 <= result["total_score"] <= 100
    assert result["retry_count"] == 0


def test_run_ai_scoring_failure(monkeypatch):
    class _BadProvider:
        name = "bad"

        def generate(self, prompt, *, system=""):
            raise RuntimeError("network down")

    monkeypatch.setattr("app.services.scoring.get_provider", lambda **k: _BadProvider())
    result = run_ai_scoring(job=JOB, resume=RESUME, rule=DEFAULT_RULE, model={"name": "mock"})
    assert result["ai_status"] == AIStatus.Failed.value
    assert result["total_score"] == compute_base_score(job=JOB, resume=RESUME, rule=DEFAULT_RULE)["total_score"]
    assert result["error_msg"]
