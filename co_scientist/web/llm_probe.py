"""Cheap provider connectivity checks that never echo API keys."""

from __future__ import annotations

from typing import Any

import httpx

from ..config import Config
from ..llm.provider import OPENAI_COMPAT_PRESETS
from .credentials import UserLLM, apply_user_llm, public_error, redact_secrets, sanitize_base_url


async def test_user_llm(cfg: Config, user: UserLLM) -> dict[str, Any]:
    effective = apply_user_llm(cfg, user)
    provider = (user.provider or effective.llm.provider or "openrouter").strip().lower()
    model = user.model or effective.models.generation
    try:
        if provider == "anthropic":
            await _probe_anthropic(effective)
        else:
            await _probe_openai_compat(effective, provider, model)
    except Exception as exc:
        return {"ok": False, "detail": _friendly_error(exc, user.api_key)}
    return {"ok": True, "detail": "Connected", "provider": provider, "model": model}


async def _probe_anthropic(cfg: Config) -> None:
    key = cfg.secrets.ANTHROPIC_API_KEY
    if not key:
        raise RuntimeError("API key required")
    async with httpx.AsyncClient(timeout=12.0) as client:
        response = await client.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": cfg.models.generation,
                "max_tokens": 1,
                "messages": [{"role": "user", "content": "ping"}],
            },
        )
    if response.status_code >= 400:
        raise RuntimeError(_safe_http_error(response, key))


async def _probe_openai_compat(cfg: Config, provider: str, model: str) -> None:
    if provider == "deepseek":
        base = cfg.llm.openai.base_url or "https://api.deepseek.com/v1"
        key = cfg.secrets.OPENAI_API_KEY
    elif provider in OPENAI_COMPAT_PRESETS:
        preset = OPENAI_COMPAT_PRESETS[provider]
        base = cfg.llm.openai.base_url or str(preset["base_url"])
        env_name = str(preset["api_key_env"])
        key = getattr(cfg.secrets, env_name, "") or cfg.secrets.OPENAI_API_KEY
    elif provider == "openai":
        base = cfg.llm.openai.base_url or "https://api.openai.com/v1"
        key = cfg.secrets.OPENAI_API_KEY
    else:
        base = cfg.llm.openai.base_url or ""
        key = cfg.secrets.OPENAI_API_KEY
        if not base:
            raise RuntimeError("Base URL required")
        if sanitize_base_url(base) is None:
            raise RuntimeError("Base URL must be a public HTTPS endpoint")
    if not key and provider not in {"ollama", "openai_compatible"}:
        raise RuntimeError("API key required")
    headers = {"Authorization": f"Bearer {key or 'compat-no-key'}"}
    async with httpx.AsyncClient(timeout=12.0, follow_redirects=False) as client:
        response = await client.get(f"{base.rstrip('/')}/models", headers=headers)
        if response.status_code < 400:
            return
        # Some compatible servers omit /models; fall back to a 1-token completion.
        completion = await client.post(
            f"{base.rstrip('/')}/chat/completions",
            headers={**headers, "content-type": "application/json"},
            json={
                "model": model or "gpt-4.1-mini",
                "max_tokens": 1,
                "messages": [{"role": "user", "content": "ping"}],
            },
        )
    if completion.status_code >= 400:
        raise RuntimeError(_safe_http_error(completion, key))


def _safe_http_error(response: httpx.Response, key: str | None) -> str:
    if response.status_code in {401, 403}:
        return "The API key was rejected."
    if response.status_code == 404:
        return "The model or endpoint was not found."
    detail = response.text[:180] if response.text else response.reason_phrase
    return redact_secrets(f"HTTP {response.status_code}: {detail}", key)


def _friendly_error(exc: Exception, api_key: str | None) -> str:
    text = public_error(exc, api_key)
    if text.startswith("RuntimeError: "):
        text = text[len("RuntimeError: "):]
    if "API key required" in text:
        return "Add an API key first."
    if "Base URL required" in text:
        return "Add a base URL for this provider."
    return text
