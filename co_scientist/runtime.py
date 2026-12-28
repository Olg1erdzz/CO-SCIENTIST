"""Per-user LLM runtime overlay. Server boots with zero LLM keys."""

from __future__ import annotations

import ipaddress
from urllib.parse import urlparse

from .config import Config, ModelsCfg

PROVIDERS = (
    "openrouter",
    "openai",
    "anthropic",
    "gemini",
    "deepseek",
    "openai_compatible",
)

DEFAULT_MODELS = {
    "openrouter": "anthropic/claude-sonnet-4.6",
    "openai": "gpt-4.1",
    "anthropic": "claude-sonnet-4-6",
    "gemini": "gemini-2.5-pro",
    "deepseek": "deepseek-chat",
    "openai_compatible": "gpt-4.1",
}

PROVIDER_KEY_ATTR = {
    "openrouter": "OPENROUTER_API_KEY",
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "deepseek": "DEEPSEEK_API_KEY",
    "openai_compatible": "OPENAI_API_KEY",
}


def validate_base_url(url: str | None) -> str | None:
    if not url:
        return None
    parsed = urlparse(url.strip())
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("base_url must be an https URL")
    host = parsed.hostname.lower()
    if host in {"localhost", "127.0.0.1", "::1"} or host.endswith(".local"):
        raise ValueError("base_url host is not allowed")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return url.strip().rstrip("/")
    if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
        raise ValueError("base_url host is not allowed")
    return url.strip().rstrip("/")


def apply_user_llm(
    cfg: Config,
    *,
    provider: str,
    model: str,
    api_key: str | None,
    base_url: str | None,
) -> Config:
    overlay = cfg.model_copy(deep=True)
    name = provider if provider in PROVIDERS else "openrouter"
    overlay.llm.provider = name
    chosen = (model or DEFAULT_MODELS[name]).strip()
    for field in ModelsCfg.model_fields:
        setattr(overlay.models, field, chosen)
    if base_url:
        overlay.llm.openai.base_url = validate_base_url(base_url)
    elif name == "openai_compatible":
        overlay.llm.openai.base_url = overlay.llm.openai.base_url
    if api_key:
        attr = PROVIDER_KEY_ATTR[name]
        setattr(overlay.secrets, attr, api_key)
        if name != "openai":
            # Keep the OpenAI-compat client from preferring a stray server OPENAI key.
            overlay.secrets.OPENAI_API_KEY = api_key if name != "anthropic" else overlay.secrets.OPENAI_API_KEY
        if name == "anthropic":
            overlay.secrets.ANTHROPIC_API_KEY = api_key
    return overlay
