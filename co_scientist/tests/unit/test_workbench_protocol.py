"""Protocol mapping and authenticated run snapshot/SSE integration tests."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from co_scientist import ids
from co_scientist.models import (
    CitedPaper,
    Hypothesis,
    ResearchPlan,
    Session,
    Task,
    TournamentMatch,
)
from co_scientist.orchestrator.events import GLOBAL_BUS, Event
from co_scientist.storage import db as db_mod
from co_scientist.storage.repos import events, hypotheses, sessions, tasks, tournaments
from co_scientist.web.app import create_app
from co_scientist.web.protocol import adapt_event, history_events, session_snapshot


def test_native_events_are_adapted_to_the_five_public_types() -> None:
    event = Event(name="task_started", session_id="ses_1", payload={"agent": "ranking", "action": "RunTournamentBatch"}, ts_ms=123)
    adapted = adapt_event(event)
    assert [item["event"] for item in adapted] == ["agent_status", "raw_log"]
    body = json.loads(adapted[0]["data"])
    assert body["v"] == 1
    assert body["type"] == "agent_status"
    created = adapt_event(Event(name="hypothesis_created", session_id="ses_1", payload={"hypothesis_ids": ["h1"]}))
    match = adapt_event(Event(name="tournament_match_complete", session_id="ses_1", payload={"match_id": "m1"}))
    review = adapt_event(Event(name="final_overview_generated", session_id="ses_1", payload={"overview_path": "final.md"}))
    assert created[0]["event"] == "hypothesis_created"
    assert match[0]["event"] == "matchup_result"
    assert review[0]["event"] == "meta_review_chunk"


def test_history_is_chronological_and_cursor_safe() -> None:
    rows = [
        {"id": 2, "event": "task_started", "session_id": "s", "payload": "{}", "ts": 1704153602000},
        {"id": 1, "event": "session_started", "session_id": "s", "payload": "{}", "ts": 1704153601000},
    ]
    all_events = history_events(rows)
    assert [item["id"].split(":", 1)[0] for item in all_events] == ["1", "2", "2"]
    assert history_events(rows, "1:0") == all_events[1:]
    assert history_events(rows, "2:1") == []


@pytest.mark.asyncio
async def test_real_workbench_snapshot_uses_persisted_artifacts(tmp_cfg) -> None:
    conn = await db_mod.connect(tmp_cfg)
    try:
        now = datetime.now(UTC)
        session = Session(
            id="ses_real", created_at=now, updated_at=now, status="running",
            research_goal="Evaluate agent credit assignment",
            research_plan=ResearchPlan(objective="Evaluate process rewards"),
            config_snapshot={}, budget_tokens=1000, budget_usd=1.0,
        )
        await sessions.insert(conn, session)
        await hypotheses.insert(conn, Hypothesis(
            id="hyp_a", session_id=session.id, created_at=now, created_by="generation",
            strategy="literature", title="Verifier-guided rollouts", summary="Use execution checks.",
            full_text="Reward verified actions.", citations=[CitedPaper(title="Source", url="https://arxiv.org/abs/2402.03300")],
            artifact_path="a.md", elo=1240, matches_played=1, state="in_tournament",
        ))
        artifact = tmp_cfg.data_dir / "a.md"
        artifact.write_text(json.dumps({"record": {"citations": [{
            "title": "Source", "url": "https://arxiv.org/abs/2402.03300",
        }]}}), encoding="utf-8")
        await tasks.enqueue(conn, Task(
            id=ids.task_id(), session_id=session.id, created_at=now, agent="ranking",
            action="RunTournamentBatch", idempotency_key="test:task",
        ))
        await tournaments.insert_match(conn, TournamentMatch(
            id="match_a", session_id=session.id, created_at=now, hyp_a="hyp_a", hyp_b="hyp_a",
            mode="pairwise", winner="a", elo_a_before=1200, elo_b_before=1200,
            elo_a_after=1240, elo_b_after=1160, rationale="Better evidence.",
        ))
        await events.emit(conn, session_id=session.id, task_id=None, agent="ranking", event="task_started", payload={"agent": "ranking"})
    finally:
        await conn.close()

    snapshot = await session_snapshot(tmp_cfg, "ses_real")
    assert snapshot is not None
    assert snapshot["hypotheses"][0]["elo"] == 1240
    assert await session_snapshot(tmp_cfg, "missing") is None


def test_authenticated_run_snapshot_and_unknown_sse_session(tmp_cfg) -> None:
    async def seed() -> None:
        conn = await db_mod.connect(tmp_cfg)
        try:
            now = datetime.now(UTC)
            await sessions.insert(conn, Session(
                id="ses_live", created_at=now, updated_at=now, status="running",
                research_goal="Real research", research_plan=ResearchPlan(objective="Real research"),
                config_snapshot={}, budget_tokens=1000, budget_usd=1,
            ))
        finally:
            await conn.close()

    asyncio.run(seed())
    with TestClient(create_app(tmp_cfg)) as client:
        client.post("/api/auth/register", json={"email": "live@lab.edu", "password": "correcthorse"})
        me = client.get("/api/auth/me").json()
        conn_user = me["id"]

        async def attach() -> None:
            conn = await db_mod.connect(tmp_cfg)
            try:
                await sessions.attach_owner(
                    conn, "ses_live", user_id=conn_user, title="Real research",
                    language="zh", provider="openrouter", model="x", literature_sources=[],
                )
            finally:
                await conn.close()

        asyncio.run(attach())
        assert client.get("/api/runs").json()["runs"][0]["id"] == "ses_live"
        assert client.get("/api/runs/ses_live").json()["title"] == "Real research"
        assert client.get("/api/runs/unknown").status_code == 404
        assert client.get("/api/runs/unknown/events").status_code == 404


@pytest.mark.asyncio
async def test_live_bus_adapter_emits_standard_event() -> None:
    received: list[dict] = []

    async def reader() -> None:
        async for event in GLOBAL_BUS.subscribe("ses_protocol"):
            received.extend(adapt_event(event))
            break

    reader_task = asyncio.create_task(reader())
    await asyncio.sleep(0.02)
    await GLOBAL_BUS.publish("ses_protocol", "hypothesis_created", {"hypothesis_ids": ["h1"]})
    await asyncio.wait_for(reader_task, timeout=1)
    assert received[0]["event"] == "hypothesis_created"
