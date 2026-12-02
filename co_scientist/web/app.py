"""FastAPI web UI for the co-scientist.

One process per host: launching `co-scientist serve` runs both the API + UI
and the worker pool — the queue is DB-backed so CLI `co-scientist run` in a
separate terminal feeds tasks to whatever Supervisor is currently active.

The UI is server-side Jinja2 + htmx for partial updates + SSE for live events.
No JS build step. Pico.css for default styling.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging as stdlib_logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from fastapi import BackgroundTasks, FastAPI, Form, Header, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sse_starlette.sse import EventSourceResponse

from .. import ids
from ..config import Config, load_config
from ..logging import get_logger
from ..models import SystemFeedback
from ..orchestrator.events import GLOBAL_BUS
from ..storage import db as db_mod
from ..storage.repos import events as events_repo
from ..storage.repos import feedback as fb_repo
from ..storage.repos import hypotheses as hyp_repo
from ..storage.repos import reviews as rev_repo
from ..storage.repos import sessions as sess_repo
from ..storage.repos import transcripts as tx_repo
from .demo_data import demo_snapshots, get_snapshot
from .protocol import adapt_event, history_events, overview_markdown, session_snapshot
from .sanitize import render_markdown
from .serialization import workbench_payload as serialize_workbench


class NewSessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    goal: str = Field(max_length=20000)
    preferences: str = Field(default="", max_length=20000)
    budget_usd: float | None = Field(default=None, ge=1)
    n_initial: int = Field(default=3, ge=1, le=10)
    wall_clock_seconds: int | None = Field(default=None, ge=300)
    workflow_mode: Literal["general", "agent_rl"] = "general"

    @field_validator("goal", "preferences")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()

    @field_validator("goal")
    @classmethod
    def goal_not_blank(cls, value: str) -> str:
        if not value:
            raise ValueError("Research goal must not be blank")
        return value


log = get_logger("web")
HERE = Path(__file__).parent
TEMPLATES = Jinja2Templates(directory=HERE / "templates")


def create_app(cfg: Config | None = None) -> FastAPI:
    cfg = cfg or load_config()
    @asynccontextmanager
    async def lifespan(_: FastAPI):
        await db_mod.init_db(cfg)
        yield
        tasks = list(app.state.background_runs.values())
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    app = FastAPI(title="AI Co-Scientist", lifespan=lifespan)
    app.state.cfg = cfg
    app.state.background_runs: dict[str, asyncio.Task] = {}

    # Static
    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")

    # ----------------------------- pages ----------------------------- #

    @app.get("/", response_class=HTMLResponse)
    async def index(request: Request) -> HTMLResponse:
        return TEMPLATES.TemplateResponse(
            request,
            "workbench.html",
            {
                "snapshots": demo_snapshots(),
                "initial_snapshot": get_snapshot(),
                "workbench_payload": serialize_workbench(demo_snapshots()),
                "new_session_defaults": {
                    "budget_usd": cfg.run.budget_usd, "n_initial": 2,
                    "wall_clock_seconds": 1800,
                },
            },
        )

    @app.get("/sessions/new", include_in_schema=False)
    async def new_session_form() -> RedirectResponse:
        return RedirectResponse(url="/?mode=live&new=1", status_code=303)

    async def _launch_session(payload: NewSessionRequest) -> str:
        from ..agents.supervisor import Supervisor

        sup_cfg = cfg.model_copy(deep=True)
        budget_usd = payload.budget_usd if payload.budget_usd is not None else cfg.run.budget_usd
        wall_clock = payload.wall_clock_seconds if payload.wall_clock_seconds is not None else cfg.run.wall_clock_seconds
        sup_cfg.run.budget_usd = budget_usd
        sup_cfg.run.wall_clock_seconds = wall_clock
        sup = Supervisor(sup_cfg)
        conn = await db_mod.connect(sup_cfg)
        try:
            prepared = await sup._create_session(
                conn, payload.goal, payload.preferences or None, wall_clock, payload.workflow_mode,
            )
        finally:
            await conn.close()

        async def _run() -> None:
            try:
                await sup.run_session(
                    goal=payload.goal, preferences_text=payload.preferences or None,
                    n_initial=payload.n_initial, wall_clock_seconds=wall_clock,
                    workflow_mode=payload.workflow_mode, session_id=prepared.id,
                )
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log.exception("background_run_failed", session_id=prepared.id)
                # Persist the terminal state instead of leaving the UI stuck at running.
                error_conn = await db_mod.connect(sup_cfg)
                try:
                    await sess_repo.set_status(error_conn, prepared.id, "failed")
                    await events_repo.emit(
                        error_conn,
                        session_id=prepared.id,
                        task_id=None,
                        agent="supervisor",
                        event="session_failed",
                        payload={"error": f"{type(exc).__name__}: {exc}"[:2000]},
                    )
                    await GLOBAL_BUS.publish(
                        prepared.id,
                        "session_failed",
                        {"error": f"{type(exc).__name__}: {exc}"[:2000]},
                    )
                finally:
                    await error_conn.close()

        return _start_background_run(prepared.id, _run)

    def _start_background_run(session_id: str, coro_factory) -> str:
        existing = app.state.background_runs.get(session_id)
        if existing is not None and not existing.done():
            return session_id
        task = asyncio.create_task(coro_factory())
        app.state.background_runs[session_id] = task
        task.add_done_callback(lambda _: app.state.background_runs.pop(session_id, None))
        return session_id

    @app.post("/api/sessions", status_code=201)
    async def api_create_session(payload: NewSessionRequest) -> JSONResponse:
        session_id = await _launch_session(payload)
        return JSONResponse({"session_id": session_id, "status": "running"}, status_code=201)

    @app.post("/sessions/new")
    async def create_session(
        request: Request,
        background_tasks: BackgroundTasks,
        goal: str = Form(...),
        preferences: str = Form(""),
        budget_usd: float = Form(cfg.run.budget_usd),
        n_initial: int = Form(3),
        wall_clock_seconds: int = Form(cfg.run.wall_clock_seconds),
        workflow_mode: str = Form("general"),
    ) -> RedirectResponse:
        payload = NewSessionRequest(
            goal=goal, preferences=preferences, budget_usd=budget_usd,
            n_initial=n_initial, wall_clock_seconds=wall_clock_seconds,
            workflow_mode=workflow_mode,
        )
        session_id = await _launch_session(payload)
        return RedirectResponse(url=f"/?mode=live&session_id={session_id}", status_code=303)

    @app.get("/sessions/{session_id}", response_class=HTMLResponse)
    async def session_detail(request: Request, session_id: str) -> HTMLResponse:
        conn = await db_mod.connect(cfg)
        try:
            session = await sess_repo.fetch(conn, session_id)
            if session is None:
                raise HTTPException(status_code=404, detail="session not found")
            hyps = await hyp_repo.list_for_session(conn, session_id)
            recent_matches = await _recent_matches(conn, session_id, limit=20)
            usage = await tx_repo.usage_summary(conn, session_id)
            return TEMPLATES.TemplateResponse(
                request,
                "session_detail.html",
                {
                    "session": session,
                    "hypotheses": sorted(hyps, key=lambda h: -(h.elo or 0)),
                    "recent_matches": recent_matches,
                    "usage": usage,
                    "experiments": _artifact_records(cfg, session_id, "experiment"),
                    "assessments": _artifact_records(cfg, session_id, "result_assessment"),
                },
            )
        finally:
            await conn.close()

    @app.get("/sessions/{session_id}/hypotheses/{hid}", response_class=HTMLResponse)
    async def hypothesis_detail(request: Request, session_id: str, hid: str) -> HTMLResponse:
        conn = await db_mod.connect(cfg)
        try:
            h = await hyp_repo.fetch(conn, hid)
            session = await sess_repo.fetch(conn, session_id)
            if h is None or session is None:
                raise HTTPException(status_code=404, detail="not found")
            reviews = await rev_repo.list_for_hypothesis(conn, hid)
            return TEMPLATES.TemplateResponse(
                request,
                "hypothesis_detail.html",
                {
                    "session": session,
                    "h": h,
                    "reviews": reviews,
                    "full_text_html": render_markdown(h.full_text or ""),
                },
            )
        finally:
            await conn.close()

    @app.get("/sessions/{session_id}/overview", response_class=HTMLResponse)
    async def session_overview(request: Request, session_id: str) -> HTMLResponse:
        conn = await db_mod.connect(cfg)
        try:
            session = await sess_repo.fetch(conn, session_id)
            if session is None or not session.final_overview:
                raise HTTPException(
                    status_code=404, detail="no final overview yet for this session"
                )
            # `final_overview` is written by the supervisor under
            # `data_dir/artifacts/...` but is stored as a string in the DB.
            # Resolve and confirm the path is still inside `data_dir` so a
            # tampered row can't read arbitrary files.
            base = cfg.data_dir.resolve()
            try:
                path = (cfg.data_dir / session.final_overview).resolve()
                path.relative_to(base)
            except (ValueError, OSError) as e:
                log.error("overview_path_escape", session=session_id, err=str(e))
                raise HTTPException(status_code=404, detail="overview unavailable") from e
            if not path.is_file():
                raise HTTPException(status_code=404, detail="overview missing on disk")
            overview_md = path.read_text(encoding="utf-8")
            return TEMPLATES.TemplateResponse(
                request,
                "overview.html",
                {
                    "session": session,
                    "overview_html": render_markdown(overview_md),
                    "overview_md": overview_md,
                },
            )
        finally:
            await conn.close()

    # ----------------------------- API + SSE ----------------------------- #

    @app.get("/api/sessions/{session_id}/metrics")
    async def api_metrics(session_id: str) -> JSONResponse:
        from ..obs.metrics import session_metrics_cached, to_dict

        conn = await db_mod.connect(cfg)
        try:
            m = await session_metrics_cached(conn, session_id)
            return JSONResponse(to_dict(m))
        finally:
            await conn.close()

    @app.get("/api/sessions/{session_id}")
    async def api_session(session_id: str) -> JSONResponse:
        conn = await db_mod.connect(cfg)
        try:
            s = await sess_repo.fetch(conn, session_id)
            if s is None:
                raise HTTPException(status_code=404)
            return JSONResponse(s.model_dump(mode="json"))
        finally:
            await conn.close()

    @app.get("/api/sessions")
    async def api_sessions() -> JSONResponse:
        return JSONResponse({"sessions": await _list_sessions(cfg)})

    @app.get("/api/sessions/{session_id}/workbench")
    async def api_workbench(session_id: str) -> JSONResponse:
        snapshot = await session_snapshot(cfg, session_id)
        if snapshot is None:
            raise HTTPException(status_code=404, detail="session not found")
        return JSONResponse(snapshot)

    @app.get("/api/sessions/{session_id}/report.md")
    async def api_report(session_id: str) -> PlainTextResponse:
        conn = await db_mod.connect(cfg)
        try:
            session = await sess_repo.fetch(conn, session_id)
            if session is None:
                raise HTTPException(status_code=404, detail="session not found")
            markdown = overview_markdown(cfg, session)
            if markdown is None:
                raise HTTPException(status_code=404, detail="final report unavailable")
            return PlainTextResponse(
                markdown, media_type="text/markdown; charset=utf-8",
                headers={"Content-Disposition": f'attachment; filename="co-scientist-{session_id}.md"'},
            )
        finally:
            await conn.close()

    @app.get("/api/sessions/{session_id}/events")
    async def api_events(
        session_id: str, after: str | None = Query(default=None),
        last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    ) -> EventSourceResponse:
        cursor = after or last_event_id
        conn = await db_mod.connect(cfg)
        try:
            if await sess_repo.fetch(conn, session_id) is None:
                raise HTTPException(status_code=404, detail="session not found")
            history = await events_repo.recent(conn, session_id, limit=100)
        finally:
            await conn.close()

        async def _stream() -> AsyncIterator[dict[str, Any]]:
            for event in history_events(history, cursor):
                yield event
            async with contextlib.aclosing(GLOBAL_BUS.subscribe(session_id)) as gen:
                async for native in gen:
                    for event in adapt_event(native):
                        yield event

        return EventSourceResponse(_stream(), ping=15)

    @app.post("/api/sessions/{session_id}/pause")
    async def api_pause(session_id: str) -> JSONResponse:
        conn = await db_mod.connect(cfg)
        try:
            await sess_repo.set_status(conn, session_id, "paused")
            await GLOBAL_BUS.publish(session_id, "session_paused", {})
            return JSONResponse({"ok": True})
        finally:
            await conn.close()

    @app.post("/api/sessions/{session_id}/resume")
    async def api_resume(session_id: str) -> JSONResponse:
        from ..agents.supervisor import Supervisor

        conn = await db_mod.connect(cfg)
        try:
            session = await sess_repo.fetch(conn, session_id)
            if session is None:
                raise HTTPException(status_code=404, detail="session not found")
            await sess_repo.set_status(conn, session_id, "running")
        finally:
            await conn.close()

        async def _resume() -> None:
            try:
                await Supervisor(cfg).run_session("", resume_session_id=session_id)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log.exception("background_resume_failed", session_id=session_id)
                error_conn = await db_mod.connect(cfg)
                try:
                    await sess_repo.set_status(error_conn, session_id, "failed")
                    error = f"{type(exc).__name__}: {exc}"[:2000]
                    await events_repo.emit(
                        error_conn, session_id=session_id, task_id=None,
                        agent="supervisor", event="session_failed", payload={"error": error},
                    )
                    await GLOBAL_BUS.publish(session_id, "session_failed", {"error": error})
                finally:
                    await error_conn.close()

        existing = app.state.background_runs.get(session_id)
        started = existing is None or existing.done()
        _start_background_run(session_id, _resume)
        await GLOBAL_BUS.publish(session_id, "session_resumed", {})
        return JSONResponse({"ok": True, "worker_started": started})

    @app.post("/api/sessions/{session_id}/abort")
    async def api_abort(session_id: str) -> JSONResponse:
        conn = await db_mod.connect(cfg)
        try:
            await sess_repo.set_status(conn, session_id, "aborted")
            await GLOBAL_BUS.publish(session_id, "session_aborted", {})
            return JSONResponse({"ok": True})
        finally:
            await conn.close()

    @app.post("/api/sessions/{session_id}/feedback")
    async def api_feedback(
        session_id: str,
        text: str = Form(...),
        kind: str = Form("directive"),
        target_id: str = Form(""),
    ) -> JSONResponse:
        conn = await db_mod.connect(cfg)
        try:
            fb = SystemFeedback(
                id=ids.feedback_id(), session_id=session_id,
                created_at=datetime.now(UTC),
                source="human", kind=kind,
                target_id=target_id or None, text=text, active=True,
            )
            await fb_repo.insert(conn, fb)
            if kind == "pin" and target_id:
                await hyp_repo.set_state(conn, target_id, "pinned")
            elif kind == "rejection" and target_id:
                await hyp_repo.set_state(conn, target_id, "rejected")
            await GLOBAL_BUS.publish(session_id, "human_feedback", {
                "kind": kind, "target_id": target_id or None, "text": text[:200],
            })
            return JSONResponse({"ok": True, "feedback_id": fb.id})
        finally:
            await conn.close()

    @app.get("/healthz")
    async def health() -> JSONResponse:
        return JSONResponse({"ok": True})

    # quiet uvicorn access spam during streaming
    stdlib_logging.getLogger("uvicorn.access").setLevel(stdlib_logging.WARNING)
    return app


# ----------------------------- helpers ----------------------------- #


def _artifact_records(cfg: Config, session_id: str, kind: str) -> list[dict[str, Any]]:
    """Read experiment artifacts for display; these are plans, not results."""
    root = cfg.session_artifact_dir(session_id) / kind
    records = []
    for path in sorted(root.glob("*.json"), reverse=True) if root.is_dir() else []:
        try:
            records.append(json.loads(path.read_text()))
        except (OSError, json.JSONDecodeError):
            continue
    return records


async def _list_sessions(cfg: Config) -> list[dict[str, Any]]:
    conn = await db_mod.connect(cfg)
    try:
        async with conn.execute(
            """SELECT id, status, research_goal, created_at, updated_at,
                      budget_usd, budget_used_usd,
                      (SELECT COUNT(*) FROM hypotheses WHERE session_id = s.id) AS n_hyps,
                      (SELECT MAX(elo) FROM hypotheses WHERE session_id = s.id) AS top_elo
                 FROM sessions s
                 ORDER BY updated_at DESC LIMIT 50""",
        ) as cur:
            rows = await cur.fetchall()
    finally:
        await conn.close()
    return [dict(r) for r in rows]


async def _recent_matches(conn, session_id: str, *, limit: int) -> list[dict[str, Any]]:
    async with conn.execute(
        """SELECT id, hyp_a, hyp_b, mode, winner, elo_a_after, elo_b_after, created_at
              FROM tournament_matches
             WHERE session_id=?
             ORDER BY created_at DESC LIMIT ?""",
        (session_id, limit),
    ) as cur:
        rows = await cur.fetchall()
    return [dict(r) for r in rows]
