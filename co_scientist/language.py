"""Research-output language selection.

UI language is chosen in the browser. When a run starts, the selected code is
stored on the session and injected into agent prompts so hypotheses, reviews,
and reports are written in that language. Omitting the field keeps English.
"""

from __future__ import annotations

from typing import Any, Literal

Language = Literal["zh", "en"]

_INSTRUCTIONS = {
    "zh": (
        "Write all user-facing research outputs in Simplified Chinese, including "
        "the research plan, hypotheses, reviews, ranking rationales, and the final "
        "report. Keep paper titles, author names, URLs, DOIs, and technical "
        "identifiers in their original form."
    ),
    "en": (
        "Write all user-facing research outputs in English, including the research "
        "plan, hypotheses, reviews, ranking rationales, and the final report."
    ),
}


def normalize_language(value: Any) -> Language:
    text = str(value or "").strip().lower()
    if text in {"zh", "zh-cn", "zh_cn", "cn", "chinese"}:
        return "zh"
    return "en"


def language_instruction(value: Any) -> str:
    return _INSTRUCTIONS[normalize_language(value)]


def session_language(session: Any) -> Language:
    snapshot = getattr(session, "config_snapshot", None) or {}
    if isinstance(snapshot, dict):
        return normalize_language(snapshot.get("language"))
    return "en"
