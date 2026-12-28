"""Bring-your-own LLM credentials for the web UI.

Keys arrive on request headers, live in process memory for the session, and
are never written to SQLite, artifacts, logs, or API responses.
"""

from __future__ import annotations

import ipaddress
import re
import socket
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

from fastapi import Request

from ..config import Config, has_llm_key
from ..llm.provider import KNOWN_PROVIDERS

HEADER_PROVIDER = "x-coscientist-provider"
HEADER_MODEL = "x-coscientist-model"
HEADER_KEY = "x-coscientist-api-key"
HEADER_BASE_URL = "x-coscientist-base-url"

WEB_PROVIDERS = (
    "openrouter",
    "openai",
    "anthropic",
    "gemini",
    "deepseek",
    "openai_compatible",
)

PROVIDER_LABELS = {
    "openrouter": "OpenRouter",
    "openai": "OpenAI",
    "anthropic": "Anthropic",
    "gemini": "Google Gemini",
    "deepseek": "DeepSeek",
    "openai_compatible": "OpenAI-compatible",
}

SUGGESTED_MODELS = {
    "openrouter": [
        "anthropic/claude-sonnet-4.6",
        "anthropic/claude-opus-4.7",
        "openai/gpt-5",
        "google/gemini-3-pro",
        "deepseek/deepseek-chat",
    ],
    "openai": ["gpt-5", "gpt-4.1", "gpt-4.1-mini", "o4-mini"],
    "anthropic": ["claude-sonnet-4-6", "claude-opus-4-7", "claude-haiku-4-5-20251001"],
    "gemini": ["gemini-3-pro", "gemini-3-flash", "gemini-2.5-pro", "gemini-2.5-flash"],
    "deepseek": ["deepseek-chat", "deepseek-reasoner"],
    "openai_compatible": [],
}

DEFAULT_MODELS = {
    "openrouter": "anthropic/claude-sonnet-4.6",
    "openai": "gpt-4.1",
    "anthropic": "claude-sonnet-4-6",
    "gemini": "gemini-2.5-flash",
    "deepseek": "deepseek-chat",
    "openai_compatible": "",
}

_SECRET_ATTR = {
    "openrouter": "OPENROUTER_API_KEY",
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "google": "GEMINI_API_KEY",
    "deepseek": "OPENAI_API_KEY",
    "openai_compatible": "OPENAI_API_KEY",
}

_KEY_RE = re.compile(
    r"(sk-[A-Za-z0-9_\-]{8,}|Bearer\s+[A-Za-z0-9._\-]+|api[_-]?key[=:]\s*\S+)",
    re.IGNORECASE,
)


@dataclass
class UserLLM:
    provider: str | None = None
    model: str | None = None
    api_key: str | None = None
    base_url: str | None = None

    @property
    def has_key(self) -> bool:
        return bool(self.api_key)

    def public_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "model": self.model,
            "base_url": self.base_url,
            "has_key": self.has_key,
        }


_BLOCKED_NETWORKS = tuple(
    ipaddress.ip_network(item)
    for item in (
        "0.0.0.0/8",
        "10.0.0.0/8",
        "100.64.0.0/10",
        "127.0.0.0/8",
        "169.254.0.0/16",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "::1/128",
        "fc00::/7",
        "fe80::/10",
    )
)


def host_is_private(host: str) -> bool:
    """True when a hostname resolves to a loopback, link-local, or private address."""
    lowered = host.strip(".").lower()
    if lowered in {"localhost", "metadata.google.internal"} or lowered.endswith(".localhost"):
        return True
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return True
    for info in infos:
        addr = info[4][0]
        try:
            ip = ipaddress.ip_address(addr.split("%")[0])
        except ValueError:
            continue
        if ip.is_multicast or any(ip in network for network in _BLOCKED_NETWORKS):
            return True
    return False


def sanitize_base_url(url: str | None) -> str | None:
    """Accept only public HTTPS endpoints. Reject credentials, private hosts, and junk."""
    if not url:
        return None
    parsed = urlparse(url.strip())
    if parsed.scheme != "https" or not parsed.hostname:
        return None
    if parsed.username or parsed.password:
        return None
    if host_is_private(parsed.hostname):
        return None
    return url.strip().rstrip("/")


def parse_user_llm(request: Request) -> UserLLM:
    headers = request.headers
    provider = (headers.get(HEADER_PROVIDER) or "").strip().lower() or None
    if provider == "google":
        provider = "gemini"
    model = (headers.get(HEADER_MODEL) or "").strip() or None
    api_key = (headers.get(HEADER_KEY) or "").strip() or None
    if not api_key:
        auth = (headers.get("authorization") or "").strip()
        if auth.lower().startswith("bearer "):
            api_key = auth[7:].strip() or None
    raw_base_url = (headers.get(HEADER_BASE_URL) or "").strip() or None
    base_url = sanitize_base_url(raw_base_url) if raw_base_url else None
    if provider and provider not in WEB_PROVIDERS and provider not in KNOWN_PROVIDERS:
        provider = None
    return UserLLM(provider=provider, model=model, api_key=api_key, base_url=base_url)


def merge_user_llm(primary: UserLLM, fallback: UserLLM | None) -> UserLLM:
    if fallback is None:
        return primary
    return UserLLM(
        provider=primary.provider or fallback.provider,
        model=primary.model or fallback.model,
        api_key=primary.api_key or fallback.api_key,
        base_url=primary.base_url or fallback.base_url,
    )


def apply_user_llm(cfg: Config, user: UserLLM) -> Config:
    """Return a config copy with the user's provider, model, and key applied."""
    next_cfg = cfg.model_copy(deep=True)
    provider = (user.provider or next_cfg.llm.provider or "openrouter").strip().lower()
    if provider == "google":
        provider = "gemini"
    # A custom endpoint is honored only when the caller brought their own key.
    # Otherwise a server-side key would be sent to an arbitrary host.
    custom_base = sanitize_base_url(user.base_url) if user.api_key else None
    if provider == "deepseek":
        next_cfg.llm.provider = "openai_compatible"
        next_cfg.llm.openai.base_url = custom_base or "https://api.deepseek.com/v1"
    else:
        next_cfg.llm.provider = provider
        if custom_base:
            next_cfg.llm.openai.base_url = custom_base
        else:
            next_cfg.llm.openai.base_url = None

    if user.model:
        for field in type(next_cfg.models).model_fields:
            setattr(next_cfg.models, field, user.model)

    if user.api_key:
        secrets = next_cfg.secrets.model_copy()
        attr = _SECRET_ATTR.get(provider, "OPENAI_API_KEY")
        setattr(secrets, attr, user.api_key)
        if attr != "OPENAI_API_KEY" and provider != "anthropic":
            # OpenAI-compat clients honor OPENAI_API_KEY first; keep the user
            # key on that field so a leftover server OPENAI_API_KEY cannot win.
            secrets.OPENAI_API_KEY = user.api_key
        if provider == "anthropic":
            secrets.ANTHROPIC_API_KEY = user.api_key
        next_cfg.secrets = secrets
    return next_cfg


def llm_ready(cfg: Config, user: UserLLM | None = None) -> bool:
    effective = apply_user_llm(cfg, user) if user and (user.provider or user.api_key or user.model) else cfg
    provider = (effective.llm.provider or "").strip().lower()
    if provider in {"ollama", "claude_cli", "codex_cli"}:
        return True
    if user and user.api_key:
        return True
    return has_llm_key(effective)


def catalog(cfg: Config) -> dict[str, Any]:
    providers = []
    for name in WEB_PROVIDERS:
        probe = cfg.model_copy(deep=True)
        if name == "deepseek":
            probe.llm.provider = "openai_compatible"
        else:
            probe.llm.provider = name
        providers.append({
            "id": name,
            "label": PROVIDER_LABELS[name],
            "models": SUGGESTED_MODELS[name],
            "default_model": DEFAULT_MODELS[name],
            "needs_base_url": name == "openai_compatible",
            "server_key": has_llm_key(probe) if name != "deepseek" else bool(cfg.secrets.OPENAI_API_KEY),
        })
    return {
        "providers": providers,
        "default_provider": cfg.llm.provider if cfg.llm.provider in WEB_PROVIDERS else "openrouter",
        "server_ready": has_llm_key(cfg),
    }


def redact_secrets(text: str, extra: str | None = None) -> str:
    redacted = _KEY_RE.sub("[redacted]", text)
    if extra:
        redacted = redacted.replace(extra, "[redacted]")
    return redacted


def public_error(exc: Exception, api_key: str | None = None) -> str:
    return redact_secrets(f"{type(exc).__name__}: {exc}", api_key)[:500]
