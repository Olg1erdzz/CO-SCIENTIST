"""Real session-creation contract shared by the workbench and legacy form."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from co_scientist.storage import db as db_mod
from co_scientist.storage.repos import events, sessions
from co_scientist.web.app import create_app
from co_scientist.web.protocol import history_events


def _payload() -> dict:
    return {
        "goal": "Improve credit assignment in multi-step tool-use agents",
        "preferences": "Prefer small reproducible held-out evaluations",
        "budget_usd": 12.5,
        "n_initial": 4,
        "wall_clock_seconds": 1800,
        "workflow_mode": "agent_rl",
    }


def test_json_creation_preserves_every_field_and_starts_supervisor(tmp_cfg) -> None:
    run_session = AsyncMock(return_value="ses_prepared")
    with patch("co_scientist.agents.supervisor.Supervisor.run_session", run_session), TestClient(create_app(tmp_cfg)) as client:
        response = client.post("/api/sessions", json=_payload())
        assert response.status_code == 201
        body = response.json()
        assert body == {"session_id": body["session_id"], "status": "running"}
        session_id = body["session_id"]

    async def check() -> None:
        conn = await db_mod.connect(tmp_cfg)
        try:
            stored = await sessions.fetch(conn, session_id)
            assert stored is not None
            assert stored.research_goal == _payload()["goal"]
            assert stored.workflow_mode == "agent_rl"
            assert stored.budget_usd == 12.5
            assert stored.wall_deadline is not None
        finally:
            await conn.close()

    import asyncio
    asyncio.run(check())
    kwargs = run_session.await_args.kwargs
    assert kwargs["goal"] == _payload()["goal"]
    assert kwargs["preferences_text"] == _payload()["preferences"]
    assert kwargs["n_initial"] == 4
    assert kwargs["wall_clock_seconds"] == 1800
    assert kwargs["workflow_mode"] == "agent_rl"
    assert kwargs["session_id"] == session_id


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("goal", "   "),
        ("budget_usd", 0),
        ("n_initial", 0),
        ("n_initial", 11),
        ("wall_clock_seconds", 299),
        ("workflow_mode", "unknown"),
    ],
)
def test_json_creation_returns_field_level_422(tmp_cfg, field: str, value: object) -> None:
    payload = _payload()
    payload[field] = value
    with TestClient(create_app(tmp_cfg)) as client:
        response = client.post("/api/sessions", json=payload)
    assert response.status_code == 422
    errors = response.json()["detail"]
    assert any(error["loc"] == ["body", field] for error in errors), errors


def test_background_failure_is_persisted_and_visible(tmp_cfg) -> None:
    run_session = AsyncMock(side_effect=RuntimeError("diagnostic worker failure"))
    with (
        patch("co_scientist.agents.supervisor.Supervisor.run_session", run_session),
        TestClient(create_app(tmp_cfg)) as client,
    ):
        response = client.post("/api/sessions", json={"goal": "A real research question"})
        session_id = response.json()["session_id"]
        client.portal.call(
            lambda: __import__("asyncio").wait_for(client.app.state.background_runs[session_id], 2)
        )
        snapshot = client.get(f"/api/sessions/{session_id}/workbench").json()

    async def check_history() -> None:
        conn = await db_mod.connect(tmp_cfg)
        try:
            rows = await events.recent(conn, session_id, limit=20)
        finally:
            await conn.close()
        messages = history_events(rows)
        assert any(
            "Research failed: RuntimeError: diagnostic worker failure" in item["data"]
            for item in messages
        )

    import asyncio
    asyncio.run(check_history())
    assert snapshot["status"] == "failed"


def test_resume_restarts_an_interrupted_worker(tmp_cfg) -> None:
    import asyncio

    first_run = asyncio.Event()
    resumed_run = asyncio.Event()

    async def controlled_run(*args, **kwargs):
        if kwargs.get("resume_session_id"):
            await resumed_run.wait()
            return "ses_resume"
        await first_run.wait()
        return "ses_initial"

    run_session = AsyncMock(side_effect=controlled_run)
    with (
        patch("co_scientist.agents.supervisor.Supervisor.run_session", run_session),
        TestClient(create_app(tmp_cfg)) as client,
    ):
        created = client.post("/api/sessions", json={"goal": "A real research question"})
        session_id = created.json()["session_id"]
        client.portal.call(first_run.set)
        response = client.post(f"/api/sessions/{session_id}/resume")
        assert response.status_code == 200
        assert response.json() == {"ok": True, "worker_started": True}
        assert run_session.await_count == 2
        assert client.get(f"/api/sessions/{session_id}").json()["status"] == "running"
        client.portal.call(resumed_run.set)

    assert run_session.await_count == 2
    assert run_session.await_args.kwargs["resume_session_id"] == session_id


def test_resume_of_unknown_session_returns_404(tmp_cfg) -> None:
    with TestClient(create_app(tmp_cfg)) as client:
        response = client.post("/api/sessions/ses_missing/resume")
    assert response.status_code == 404


def test_json_creation_rejects_unknown_parameters(tmp_cfg) -> None:
    with TestClient(create_app(tmp_cfg)) as client:
        response = client.post("/api/sessions", json={**_payload(), "model": "invented-model"})
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "model"]


def test_json_omissions_use_real_post_defaults(tmp_cfg) -> None:
    run_session = AsyncMock(return_value="ses_default")
    with patch("co_scientist.agents.supervisor.Supervisor.run_session", run_session), TestClient(create_app(tmp_cfg)) as client:
        response = client.post("/api/sessions", json={"goal": "A real research question"})
    assert response.status_code == 201
    kwargs = run_session.await_args.kwargs
    assert kwargs["n_initial"] == 3
    assert kwargs["wall_clock_seconds"] == tmp_cfg.run.wall_clock_seconds
    assert kwargs["workflow_mode"] == "general"
    assert kwargs["preferences_text"] is None


def test_legacy_get_redirects_and_post_reuses_creation(tmp_cfg) -> None:
    run_session = AsyncMock(return_value="ses_legacy")
    with patch("co_scientist.agents.supervisor.Supervisor.run_session", run_session), TestClient(create_app(tmp_cfg)) as client:
        response = client.get("/sessions/new", follow_redirects=False)
        assert response.status_code == 303
        assert response.headers["location"] == "/?mode=live&new=1"
        response = client.post("/sessions/new", data=_payload(), follow_redirects=False)
        assert response.status_code == 303
        assert response.headers["location"].startswith("/?mode=live&session_id=")
    assert run_session.await_args.kwargs["n_initial"] == 4
