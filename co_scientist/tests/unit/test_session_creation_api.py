"""Authenticated research-run creation contract."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from co_scientist.storage import db as db_mod
from co_scientist.storage.repos import sessions
from co_scientist.web.app import create_app


def _auth(client: TestClient) -> None:
    client.post("/api/auth/register", json={"email": "pi@lab.edu", "password": "correcthorse", "display_name": "PI"})
    client.put(
        "/api/settings",
        json={"provider": "openrouter", "model": "anthropic/claude-sonnet-4.6", "api_key": "sk-test-key"},
    )


def _payload() -> dict:
    return {
        "goal": "Improve credit assignment in multi-step tool-use agents",
        "preferences": "Prefer small reproducible held-out evaluations",
        "budget_usd": 12.5,
        "n_initial": 4,
        "wall_clock_seconds": 1800,
        "workflow_mode": "agent_rl",
        "language": "zh",
    }


def test_json_creation_preserves_every_field_and_starts_supervisor(tmp_cfg) -> None:
    run_session = AsyncMock(return_value="ses_prepared")
    with patch("co_scientist.agents.supervisor.Supervisor.run_session", run_session), TestClient(create_app(tmp_cfg)) as client:
        _auth(client)
        response = client.post("/api/runs", json=_payload())
        assert response.status_code == 201
        session_id = response.json()["session_id"]

    async def check() -> None:
        conn = await db_mod.connect(tmp_cfg)
        try:
            stored = await sessions.fetch(conn, session_id)
            assert stored is not None
            assert stored.research_goal == _payload()["goal"]
            assert stored.workflow_mode == "agent_rl"
            assert stored.budget_usd == 12.5
        finally:
            await conn.close()

    import asyncio
    asyncio.run(check())
    kwargs = run_session.await_args.kwargs
    assert kwargs["goal"] == _payload()["goal"]
    assert kwargs["n_initial"] == 4
    assert kwargs["workflow_mode"] == "agent_rl"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("goal", "   "),
        ("budget_usd", 0),
        ("n_initial", 0),
        ("n_initial", 11),
        ("wall_clock_seconds", 299),
        ("workflow_mode", "unknown"),
        ("language", "fr"),
    ],
)
def test_json_creation_returns_field_level_422(tmp_cfg, field: str, value: object) -> None:
    payload = _payload()
    payload[field] = value
    with TestClient(create_app(tmp_cfg)) as client:
        _auth(client)
        response = client.post("/api/runs", json=payload)
    assert response.status_code == 422


def test_json_creation_rejects_unknown_parameters(tmp_cfg) -> None:
    with TestClient(create_app(tmp_cfg)) as client:
        _auth(client)
        response = client.post("/api/runs", json={**_payload(), "invented": "nope"})
    assert response.status_code == 422


def test_unauthenticated_creation_is_rejected(tmp_cfg) -> None:
    with TestClient(create_app(tmp_cfg)) as client:
        response = client.post("/api/sessions", json={"goal": "A real research question"})
    assert response.status_code == 401
