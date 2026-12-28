"""Request/session language for generated scientific text."""

from __future__ import annotations

from contextvars import ContextVar
from typing import Literal

Language = Literal["zh", "en"]

_language: ContextVar[Language] = ContextVar("research_language", default="zh")


def normalize_language(value: str | None) -> Language:
    if (value or "").strip().lower() in {"en", "en-us", "en-gb", "english"}:
        return "en"
    return "zh"


def set_language(value: str | None) -> Language:
    lang = normalize_language(value)
    _language.set(lang)
    return lang


def current_language() -> Language:
    return _language.get()


def language_instruction(lang: str | None = None) -> str:
    chosen = normalize_language(lang or current_language())
    if chosen == "zh":
        return (
            "Write all scientific prose in Simplified Chinese. Keep paper titles, "
            "author names, venue names, DOIs, arXiv IDs, and model identifiers in "
            "their original form."
        )
    return "Write all scientific prose in English."
