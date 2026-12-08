"""Unified adapter for AI model providers (deepseek / qwen / xiaomi / kimi).

All providers expose an OpenAI-compatible chat completion endpoint, so a single
HTTP client is used. Retries and fallback logic are implemented here; the scoring
service decides how to use the result (including rule-engine downgrade).
"""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any

import httpx

from app.config import settings

logger = logging.getLogger("llm_provider")


class AIProviderError(Exception):
    """Raised when an AI provider call fails after retries."""


MODEL_MAP: dict[str, str] = {
    "deepseek": "deepseek-chat",
    "qwen": "qwen-plus",
    "xiaomi": "MiMo",
    "kimi": "moonshot-v1-8k",
}


class BaseProvider:
    """Base interface for AI providers."""

    name = "base"

    def generate(self, prompt: str, *, system: str = "") -> str:
        """Return the model text response for a prompt."""
        raise NotImplementedError


class OpenAICompatibleProvider(BaseProvider):
    """Provider that talks to an OpenAI-compatible chat completions endpoint."""

    def __init__(
        self,
        *,
        name: str,
        api_url: str,
        api_key: str,
        timeout: int,
        max_tokens: int,
    ) -> None:
        self.name = name
        self.api_url = api_url
        self.api_key = api_key
        self.timeout = timeout
        self.max_tokens = max_tokens
        self.model = MODEL_MAP.get(name, name)

    def generate(self, prompt: str, *, system: str = "") -> str:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": 0.2,
            "max_tokens": self.max_tokens,
        }
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(self.api_url, json=payload, headers=headers)
            if resp.status_code >= 400:
                raise AIProviderError(f"HTTP {resp.status_code}: {resp.text[:200]}")
            data = resp.json()
        choices = data.get("choices") or []
        if not choices:
            raise AIProviderError("模型返回为空")
        return choices[0].get("message", {}).get("content", "").strip()


class MockProvider(BaseProvider):
    """Deterministic provider used when AI_MOCK=true or in tests.

    Produces a stable JSON score payload derived from the prompt so the rest of
    the pipeline can be exercised without network or API keys.
    """

    name = "mock"

    def generate(self, prompt: str, *, system: str = "") -> str:
        base = 60 + (len(prompt) % 31)  # deterministic 60..90
        payload = {
            "total_score": base,
            "dimensions": {
                "技能匹配度": round(base * 0.95, 1),
                "工作经验匹配度": round(base * 0.9, 1),
                "学历匹配度": 85.0,
                "关键词覆盖度": round(base * 0.88, 1),
            },
            "comment": "Mock 模式评分：根据岗位需求与简历信息的综合匹配结果。",
        }
        return json.dumps(payload, ensure_ascii=False)


def get_provider(*, name: str, api_url: str = "", api_key: str = "", timeout: int = 60,
                 max_tokens: int = 4096) -> BaseProvider:
    """Factory returning a concrete provider for a model name."""
    key = (name or "").lower()
    if settings.ai_mock:
        return MockProvider()
    if key in MODEL_MAP:
        url = api_url or getattr(settings, f"{key}_api_url", "")
        k = api_key or getattr(settings, f"{key}_api_key", "")
        if not k:
            logger.warning("AI_MOCK=false but no API key for %s, falling back to mock", key)
            return MockProvider()
        return OpenAICompatibleProvider(
            name=key,
            api_url=url,
            api_key=k,
            timeout=timeout or settings.ai_timeout_seconds,
            max_tokens=max_tokens or settings.ai_max_tokens,
        )
    return MockProvider()


def call_with_retry(provider: BaseProvider, prompt: str, *, system: str = "") -> tuple[str, int]:
    """Call provider.generate with retry logic.

    Args:
        provider: The AI provider instance.
        prompt: User prompt.
        system: Optional system prompt.

    Returns:
        (response_text, retries_used).

    Raises:
        AIProviderError: When all retries fail.
    """
    max_retries = settings.ai_max_retries
    interval = settings.ai_retry_interval_seconds
    last_error: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            return provider.generate(prompt, system=system), attempt
        except Exception as exc:  # noqa: BLE001 - network/provider errors vary
            last_error = exc
            logger.warning(
                "AI call attempt %d/%d failed for provider %s: %s",
                attempt + 1,
                max_retries + 1,
                provider.name,
                exc,
            )
            if attempt < max_retries:
                time.sleep(interval)
    logger.error("AI provider %s failed after %d retries", provider.name, max_retries)
    raise AIProviderError(str(last_error or "AI 调用失败"))


def parse_llm_json(raw: str) -> dict[str, Any]:
    """Parse a JSON response, tolerating markdown fences and prose."""
    text = raw.strip()
    # Strip markdown code fences.
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        text = fence.group(1)
    # Locate the first JSON object.
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end != -1:
        text = text[start : end + 1]
    return json.loads(text)


def build_scoring_prompt(*, job_title: str, job_requirements: str, job_description: str,
                         resume_info: dict[str, Any], rule_name: str,
                         dimensions: list[dict[str, Any]], bonuses: list[dict[str, Any]]) -> str:
    """Build the prompt sent to the AI model for scoring.

    Args:
        job_title: Job title.
        job_requirements: Requirements text.
        job_description: Description text.
        resume_info: Structured resume dict.
        rule_name: Scoring rule set name.
        dimensions: Dimension configs (name, weight, method).
        bonuses: Bonus/penalty rules.
    """
    dim_json = json.dumps(dimensions, ensure_ascii=False)
    bonus_json = json.dumps(bonuses, ensure_ascii=False)
    resume_json = json.dumps(
        {
            "name": resume_info.get("name"),
            "email": resume_info.get("email"),
            "phone": resume_info.get("phone"),
            "skills": resume_info.get("skills", []),
            "experience": resume_info.get("experience", []),
            "education": resume_info.get("education", []),
        },
        ensure_ascii=False,
    )
    return (
        f"你是一名资深的招聘专家。请根据以下岗位要求、评分规则和候选人简历，"
        f"对候选人进行百分制评分，并严格只返回 JSON。\n\n"
        f"【岗位名称】{job_title}\n"
        f"【岗位描述】{job_description}\n"
        f"【任职要求】{job_requirements}\n\n"
        f"【评分规则：{rule_name}】维度配置为：\n{dim_json}\n"
        f"加减分项：\n{bonus_json}\n\n"
        f"【候选人简历】\n{resume_json}\n\n"
        f"请返回如下 JSON 格式（不要额外解释）：\n"
        f'{{"total_score": 0-100之间的数字, "dimensions": {{各维度名称: 0-100分数}}, '
        f'"comment": "一段不超过200字的评价"}}'
    )
