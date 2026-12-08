"""Tests for the AI provider adapter."""

import json

import pytest

from app.services.llm_provider import (
    AIProviderError,
    MockProvider,
    OpenAICompatibleProvider,
    build_scoring_prompt,
    call_with_retry,
    get_provider,
    parse_llm_json,
)


class _BadProvider:
    name = "bad"

    def generate(self, prompt, *, system=""):
        raise AIProviderError("boom")


def test_get_provider_mock():
    p = get_provider(name="deepseek")
    assert isinstance(p, MockProvider)


def test_mock_provider_output():
    p = MockProvider()
    raw = p.generate("prompt")
    payload = json.loads(raw)
    assert "total_score" in payload
    assert "dimensions" in payload


def test_parse_llm_json():
    assert parse_llm_json('{"total_score": 80, "comment": "ok"}') == {
        "total_score": 80,
        "comment": "ok",
    }
    fenced = '```json\n{"a": 1}\n```'
    assert parse_llm_json(fenced) == {"a": 1}
    prose = '结果如下 {"b": 2} 结束'
    assert parse_llm_json(prose) == {"b": 2}


def test_call_with_retry_success():
    text, retries = call_with_retry(MockProvider(), "hi")
    assert retries == 0
    assert "total_score" in text


def test_call_with_retry_failure():
    with pytest.raises(AIProviderError):
        call_with_retry(_BadProvider(), "hi")


class _FakeResponse:
    status_code = 200
    text = "ok"

    def json(self):
        return {"choices": [{"message": {"content": "hello"}}]}


class _FakeClient:
    def __init__(self, timeout):
        self.timeout = timeout

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def post(self, url, json, headers):
        return _FakeResponse()


def test_openai_compatible_success(monkeypatch):
    monkeypatch.setattr("app.services.llm_provider.httpx.Client", _FakeClient)
    provider = OpenAICompatibleProvider(
        name="deepseek", api_url="http://x", api_key="k", timeout=1, max_tokens=8
    )
    assert provider.generate("hi") == "hello"


class _BadResponse:
    status_code = 500
    text = "server error"


class _BadClient:
    def __init__(self, timeout):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def post(self, url, json, headers):
        return _BadResponse()


def test_openai_compatible_http_error(monkeypatch):
    monkeypatch.setattr("app.services.llm_provider.httpx.Client", _BadClient)
    provider = OpenAICompatibleProvider(
        name="deepseek", api_url="http://x", api_key="k", timeout=1, max_tokens=8
    )
    with pytest.raises(AIProviderError):
        provider.generate("hi")


def test_build_prompt():
    prompt = build_scoring_prompt(
        job_title="工程师", job_requirements="Python", job_description="后端",
        resume_info={"name": "张三", "skills": ["python"]},
        rule_name="测试规则", dimensions=[{"name": "技能", "weight": 100}],
        bonuses=[{"name": "加", "type": "bonus", "value": 5}],
    )
    assert "工程师" in prompt
    assert "JSON" in prompt
