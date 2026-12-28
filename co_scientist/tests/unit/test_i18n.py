"""UI language defaults and research-output language handling."""

from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from co_scientist.agents.base import AgentDeps, BaseAgent
from co_scientist.language import language_instruction, normalize_language, session_language
from co_scientist.models import ResearchPlan, Session
from co_scientist.storage import db as db_mod
from co_scientist.storage.repos import sessions
from co_scientist.web.app import create_app

STATIC_JS = Path(__file__).parents[2] / "web" / "static" / "app.js"


def test_normalize_language_defaults_and_aliases() -> None:
    assert normalize_language(None) == "en"
    assert normalize_language("") == "en"
    assert normalize_language("zh") == "zh"
    assert normalize_language("zh-CN") == "zh"
    assert normalize_language("en") == "en"
    assert "Simplified Chinese" in language_instruction("zh")
    assert "English" in language_instruction("en")


def test_session_language_reads_snapshot() -> None:
    session = Session(
        id="ses_lang",
        created_at=__import__("datetime").datetime.now(__import__("datetime").UTC),
        updated_at=__import__("datetime").datetime.now(__import__("datetime").UTC),
        status="done",
        research_goal="goal",
        research_plan=ResearchPlan(objective="goal"),
        config_snapshot={"language": "zh"},
        budget_tokens=1,
        budget_usd=1,
    )
    assert session_language(session) == "zh"


def test_agent_header_includes_output_language(tmp_cfg) -> None:
    agent = BaseAgent(AgentDeps(cfg=tmp_cfg, db=None, llm=None, tools=None, language="zh"))
    assert "Simplified Chinese" in agent._system_prompt_header()


def test_frontend_defaults_to_chinese_and_persists_language() -> None:
    source = STATIC_JS.read_text(encoding="utf-8")
    assert 'localStorage.getItem(LANG_STORE) === "en" ? "en" : "zh"' in source
    assert "co-scientist-lang" in source
    assert "开始研究" in source
    assert "language: state.lang" in source


def test_session_create_stores_language_and_omission_stays_english(tmp_cfg) -> None:
    run_session = AsyncMock(return_value="ses_lang")
    with patch("co_scientist.agents.supervisor.Supervisor.run_session", run_session), TestClient(create_app(tmp_cfg)) as client:
        zh = client.post("/api/sessions", json={"goal": "研究问题", "language": "zh"})
        omitted = client.post("/api/sessions", json={"goal": "A research question"})
        bad = client.post("/api/sessions", json={"goal": "A research question", "language": "fr"})
    assert zh.status_code == 201
    assert omitted.status_code == 201
    assert bad.status_code == 422

    async def check() -> None:
        conn = await db_mod.connect(tmp_cfg)
        try:
            zh_session = await sessions.fetch(conn, zh.json()["session_id"])
            en_session = await sessions.fetch(conn, omitted.json()["session_id"])
            assert zh_session is not None and zh_session.config_snapshot["language"] == "zh"
            assert en_session is not None and en_session.config_snapshot["language"] == "en"
        finally:
            await conn.close()

    asyncio.run(check())
