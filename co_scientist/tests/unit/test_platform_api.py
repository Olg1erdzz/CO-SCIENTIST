"""BYOK, literature, and workspace API checks."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from co_scientist.models import Hypothesis, ResearchPlan, Session
from co_scientist.storage import db as db_mod
from co_scientist.storage.repos import hypotheses, literature, sessions
from co_scientist.tools.literature import papers_from_tool_result
from co_scientist.web.app import create_app
from co_scientist.web.credentials import (
    apply_user_llm,
    parse_user_llm,
    redact_secrets,
    sanitize_base_url,
)


def test_arxiv_results_normalize_to_papers() -> None:
    papers = papers_from_tool_result("arxiv_search", {
        "results": [{
            "title": "A paper",
            "summary": "Abstract text",
            "authors": ["Ada Lovelace"],
            "year": "2024",
            "abs_url": "https://arxiv.org/abs/1234.5678",
            "url": "https://arxiv.org/abs/1234.5678",
        }]
    })
    assert papers[0]["source"] == "arxiv"
    assert papers[0]["url"].startswith("https://arxiv.org/")
    assert papers[0]["authors"] == "Ada Lovelace"


def test_redact_secrets_strips_keys() -> None:
    sample = "sk-" + "abcdefghijklmnopqrstuvwxyz"
    text = redact_secrets(f"failed with {sample}", sample)
    assert sample not in text
    assert "[redacted]" in text


def test_custom_base_url_is_ignored_without_a_user_key(tmp_cfg) -> None:
    from co_scientist.web.credentials import UserLLM

    tmp_cfg.secrets.OPENROUTER_API_KEY = "test-server-key"
    cfg = apply_user_llm(tmp_cfg, UserLLM(
        provider="openrouter",
        base_url="https://example.com/v1",
    ))
    assert cfg.llm.openai.base_url in {None, ""}
    assert cfg.secrets.OPENROUTER_API_KEY == "test-server-key"


def test_private_and_http_base_urls_are_rejected() -> None:
    assert sanitize_base_url("http://example.com/v1") is None
    assert sanitize_base_url("https://127.0.0.1/v1") is None
    assert sanitize_base_url("https://localhost/v1") is None
    assert sanitize_base_url("https://example.com/v1") == "https://example.com/v1"


def test_user_key_overrides_provider_and_model(tmp_cfg) -> None:
    from co_scientist.web.credentials import UserLLM

    cfg = apply_user_llm(tmp_cfg, UserLLM(
        provider="openai", model="gpt-4.1", api_key="test-user-key",
    ))
    assert cfg.llm.provider == "openai"
    assert cfg.models.generation == "gpt-4.1"
    assert cfg.secrets.OPENAI_API_KEY == "test-user-key"
    assert tmp_cfg.secrets.OPENAI_API_KEY != "test-user-key"


def test_llm_catalog_never_returns_secrets(tmp_cfg) -> None:
    tmp_cfg.secrets.OPENROUTER_API_KEY = "test-secret-value"
    with TestClient(create_app(tmp_cfg)) as client:
        body = client.get("/api/llm").json()
    dumped = str(body)
    assert "test-secret-value" not in dumped
    assert body["server_ready"] is True
    assert any(provider["id"] == "openrouter" for provider in body["providers"])


def test_session_create_requires_key_when_server_has_none(tmp_cfg) -> None:
    tmp_cfg.secrets.OPENROUTER_API_KEY = ""
    tmp_cfg.secrets.OPENAI_API_KEY = ""
    with TestClient(create_app(tmp_cfg)) as client:
        response = client.post("/api/sessions", json={"goal": "A real research question"})
    assert response.status_code == 401
    assert "API key" in response.json()["detail"]


def test_session_create_accepts_user_key_header(tmp_cfg) -> None:
    tmp_cfg.secrets.OPENROUTER_API_KEY = ""
    run_session = AsyncMock(return_value="ses_byok")
    with patch("co_scientist.agents.supervisor.Supervisor.run_session", run_session), TestClient(create_app(tmp_cfg)) as client:
        response = client.post(
            "/api/sessions",
            json={"goal": "A real research question"},
            headers={
                "X-CoScientist-Provider": "openai",
                "X-CoScientist-Model": "gpt-4.1",
                "X-CoScientist-Api-Key": "test-user-header-key",
            },
        )
    assert response.status_code == 201
    assert "test-user-header-key" not in response.text


def test_workspace_and_literature_endpoints(tmp_cfg) -> None:
    async def seed() -> None:
        conn = await db_mod.connect(tmp_cfg)
        try:
            now = datetime.now(UTC)
            await sessions.insert(conn, Session(
                id="ses_lit", created_at=now, updated_at=now, status="done",
                research_goal="How do process rewards help tool-use agents?",
                research_plan=ResearchPlan(objective="How do process rewards help tool-use agents?"),
                config_snapshot={"llm": {"provider": "openrouter"}, "models": {"generation": "anthropic/claude-sonnet-4.6"}},
                budget_tokens=1000, budget_usd=1,
            ))
            await hypotheses.insert(conn, Hypothesis(
                id="hyp_1", session_id="ses_lit", created_at=now, created_by="generation",
                strategy="literature", title="Process rewards improve credit assignment",
                summary="Dense process rewards stabilize long-horizon tool use.",
                full_text="Dense process rewards stabilize long-horizon tool use.",
                artifact_path="artifacts/ses_lit/hypotheses/hyp_1.json",
                elo=1280, state="in_tournament",
            ))
            await literature.upsert(conn, "ses_lit", {
                "url": "https://arxiv.org/abs/2401.00001",
                "title": "Process Reward Models",
                "authors": "A. Researcher",
                "year": "2024",
                "venue": "arXiv",
                "source": "arxiv",
                "abstract": "We study process rewards.",
            })
        finally:
            await conn.close()

    asyncio.run(seed())
    with TestClient(create_app(tmp_cfg)) as client:
        workspace = client.get("/api/sessions/ses_lit/workspace").json()
        literature_body = client.get("/api/sessions/ses_lit/literature?q=reward").json()
        page = client.get("/s/ses_lit")
        lit_page = client.get("/s/ses_lit/literature")

    assert workspace["goal"].startswith("How do process rewards")
    assert workspace["hypotheses"][0]["title"].startswith("Process rewards")
    assert workspace["literature_count"] >= 1
    assert literature_body["papers"][0]["title"] == "Process Reward Models"
    assert page.status_code == 200
    assert lit_page.status_code == 200
    assert "sk-" not in str(workspace)


def test_custom_base_url_without_user_key_is_rejected(tmp_cfg) -> None:
    tmp_cfg.secrets.OPENROUTER_API_KEY = "test-server-key"
    with TestClient(create_app(tmp_cfg)) as client:
        response = client.post(
            "/api/llm/test",
            headers={
                "X-CoScientist-Provider": "openrouter",
                "X-CoScientist-Base-Url": "https://example.com/v1",
            },
        )
    assert response.status_code == 400
    assert "test-server-key" not in response.text


def test_feedback_cannot_pin_a_hypothesis_from_another_session(tmp_cfg) -> None:
    async def seed() -> None:
        from datetime import UTC, datetime

        from co_scientist.models import Hypothesis, ResearchPlan, Session
        from co_scientist.storage.repos import hypotheses, sessions

        conn = await db_mod.connect(tmp_cfg)
        try:
            now = datetime.now(UTC)
            for sid in ("ses_a", "ses_b"):
                await sessions.insert(conn, Session(
                    id=sid, created_at=now, updated_at=now, status="done",
                    research_goal="goal", research_plan=ResearchPlan(objective="goal"),
                    config_snapshot={}, budget_tokens=1, budget_usd=1,
                ))
            await hypotheses.insert(conn, Hypothesis(
                id="hyp_b", session_id="ses_b", created_at=now, created_by="generation",
                strategy="literature", title="Other session", summary="Other",
                full_text="Other", artifact_path="artifacts/ses_b/hypotheses/hyp_b.json",
            ))
        finally:
            await conn.close()

    asyncio.run(seed())
    with TestClient(create_app(tmp_cfg)) as client:
        response = client.post(
            "/api/sessions/ses_a/feedback",
            data={"text": "pin this", "kind": "pin", "target_id": "hyp_b"},
        )
    assert response.status_code == 404

    async def check() -> None:
        from co_scientist.storage.repos import hypotheses

        conn = await db_mod.connect(tmp_cfg)
        try:
            hyp = await hypotheses.fetch(conn, "hyp_b")
            assert hyp is not None
            assert hyp.state == "draft"
        finally:
            await conn.close()

    asyncio.run(check())


def test_parse_user_llm_reads_headers() -> None:
    class Dummy:
        def __init__(self) -> None:
            self.headers = {
                "x-coscientist-provider": "gemini",
                "x-coscientist-model": "gemini-2.5-flash",
                "x-coscientist-api-key": "abc",
                "x-coscientist-base-url": "https://example.com/v1",
            }

    user = parse_user_llm(Dummy())  # type: ignore[arg-type]
    assert user.provider == "gemini"
    assert user.model == "gemini-2.5-flash"
    assert user.api_key == "abc"
    assert user.base_url == "https://example.com/v1"
