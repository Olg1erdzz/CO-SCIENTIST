"""FastAPI application for the AI Co-Scientist research platform.

One process serves the UI, JSON API, SSE progress stream, and the Supervisor
worker pool. User-supplied API keys stay in request headers and process memory.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging as stdlib_logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, Form, Header, HTTPException, Query, Request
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
from ..storage.repos import sessions as sess_repo
from .credentials import (
    UserLLM,
    apply_user_llm,
    catalog,
    llm_ready,
    merge_user_llm,
    parse_user_llm,
    public_error,
    redact_secrets,
    sanitize_base_url,
)
from .llm_probe import test_user_llm
from .protocol import adapt_event, history_events, overview_markdown, session_snapshot
from .workspace import literature_payload, workspace_snapshot


class NewSessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    goal: str = Field(max_length=20000)
    preferences: str = Field(default="", max_length=20000)
    budget_usd: float | None = Field(default=None, ge=1)
    n_initial: int = Field(default=3, ge=1, le=10)
    wall_clock_seconds: int | None = Field(default=None, ge=300)
    workflow_mode: Literal["general", "agent_rl"] = "general"
    language: Literal["zh", "en"] | None = None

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
        app.state.session_llm.clear()

    app = FastAPI(title="AI Co-Scientist", lifespan=lifespan)
    app.state.cfg = cfg
    app.state.background_runs: dict[str, asyncio.Task] = {}
    app.state.session_llm: dict[str, UserLLM] = {}

    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")

    def _spa(request: Request) -> HTMLResponse:
        return TEMPLATES.TemplateResponse(
            request,
            "app.html",
            {
                "defaults": {
                    "budget_usd": cfg.run.budget_usd,
                    "n_initial": 3,
                    "wall_clock_seconds": min(cfg.run.wall_clock_seconds, 1800),
                }
            },
        )

    @app.get("/", response_class=HTMLResponse)
    async def index(request: Request) -> HTMLResponse:
        return _spa(request)

    @app.get("/history", response_class=HTMLResponse)
    async def history_page(request: Request) -> HTMLResponse:
        return _spa(request)

    @app.get("/settings", response_class=HTMLResponse)
    async def settings_page(request: Request) -> HTMLResponse:
        return _spa(request)

    @app.get("/s/{session_id}", response_class=HTMLResponse)
    async def session_page(request: Request, session_id: str) -> HTMLResponse:
        return _spa(request)

    @app.get("/s/{session_id}/literature", response_class=HTMLResponse)
    async def session_literature_page(request: Request, session_id: str) -> HTMLResponse:
        return _spa(request)

    @app.get("/sessions/new", include_in_schema=False)
    async def new_session_form() -> RedirectResponse:
        return RedirectResponse(url="/", status_code=303)

    def _reject_unsafe_base_url(request: Request, user: UserLLM) -> None:
        raw_base = (request.headers.get("x-coscientist-base-url") or "").strip()
        if not raw_base:
            return
        if sanitize_base_url(raw_base) is None:
            raise HTTPException(status_code=400, detail="Base URL must be a public HTTPS endpoint")
        if not user.api_key:
            raise HTTPException(status_code=400, detail="A custom base URL requires your own API key")

    def _session_cfg(session_id: str | None, user: UserLLM) -> Config:
        stored = app.state.session_llm.get(session_id) if session_id else None
        merged = merge_user_llm(user, stored)
        if merged.provider or merged.model or merged.api_key or merged.base_url:
            return apply_user_llm(cfg, merged)
        return cfg

    async def _launch_session(payload: NewSessionRequest, user: UserLLM) -> str:
        from ..agents.supervisor import Supervisor

        if not llm_ready(cfg, user):
            raise HTTPException(status_code=401, detail="Add an API key in Settings")

        sup_cfg = apply_user_llm(cfg, user) if (user.provider or user.model or user.api_key or user.base_url) else cfg.model_copy(deep=True)
        budget_usd = payload.budget_usd if payload.budget_usd is not None else cfg.run.budget_usd
        wall_clock = payload.wall_clock_seconds if payload.wall_clock_seconds is not None else cfg.run.wall_clock_seconds
        sup_cfg.run.budget_usd = budget_usd
        sup_cfg.run.wall_clock_seconds = wall_clock
        sup = Supervisor(sup_cfg)
        conn = await db_mod.connect(sup_cfg)
        try:
            prepared = await sup._create_session(
                conn, payload.goal, payload.preferences or None, wall_clock, payload.workflow_mode,
                language=payload.language,
            )
        finally:
            await conn.close()

        app.state.session_llm[prepared.id] = UserLLM(
            provider=user.provider or sup_cfg.llm.provider,
            model=user.model or sup_cfg.models.generation,
            api_key=user.api_key,
            base_url=user.base_url,
        )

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
                error_conn = await db_mod.connect(sup_cfg)
                try:
                    await sess_repo.set_status(error_conn, prepared.id, "failed")
                    error = redact_secrets(public_error(exc, user.api_key))
                    await events_repo.emit(
                        error_conn,
                        session_id=prepared.id,
                        task_id=None,
                        agent="supervisor",
                        event="session_failed",
                        payload={"error": error},
                    )
                    await GLOBAL_BUS.publish(prepared.id, "session_failed", {"error": error})
                finally:
                    await error_conn.close()

        _start_background_run(prepared.id, _run)
        return prepared.id

    def _start_background_run(session_id: str, coro_factory) -> str:
        existing = app.state.background_runs.get(session_id)
        if existing is not None and not existing.done():
            return session_id
        task = asyncio.create_task(coro_factory())
        app.state.background_runs[session_id] = task
        task.add_done_callback(lambda _: app.state.background_runs.pop(session_id, None))
        return session_id

    @app.post("/api/sessions", status_code=201)
    async def api_create_session(request: Request, payload: NewSessionRequest) -> JSONResponse:
        user = parse_user_llm(request)
        _reject_unsafe_base_url(request, user)
        session_id = await _launch_session(payload, user)
        return JSONResponse({"session_id": session_id, "status": "running"}, status_code=201)

    @app.post("/sessions/new")
    async def create_session(
        request: Request,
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
        user = parse_user_llm(request)
        _reject_unsafe_base_url(request, user)
        session_id = await _launch_session(payload, user)
        return RedirectResponse(url=f"/s/{session_id}", status_code=303)

    @app.get("/sessions/{session_id}", include_in_schema=False)
    async def legacy_session(session_id: str) -> RedirectResponse:
        return RedirectResponse(url=f"/s/{session_id}", status_code=303)

    @app.get("/sessions/{session_id}/hypotheses/{hid}", include_in_schema=False)
    async def legacy_hypothesis(session_id: str, hid: str) -> RedirectResponse:
        return RedirectResponse(url=f"/s/{session_id}?h={hid}", status_code=303)

    @app.get("/sessions/{session_id}/overview", include_in_schema=False)
    async def legacy_overview(session_id: str) -> RedirectResponse:
        return RedirectResponse(url=f"/s/{session_id}?view=report", status_code=303)

    @app.get("/api/llm")
    async def api_llm() -> JSONResponse:
        return JSONResponse(catalog(cfg))

    @app.post("/api/llm/test")
    async def api_llm_test(request: Request) -> JSONResponse:
        user = parse_user_llm(request)
        _reject_unsafe_base_url(request, user)
        if not user.api_key and not llm_ready(cfg, user):
            raise HTTPException(status_code=401, detail="Add an API key in Settings")
        result = await test_user_llm(cfg, user)
        return JSONResponse(result, status_code=200 if result.get("ok") else 400)

    @app.get("/api/sessions")
    async def api_sessions() -> JSONResponse:
        return JSONResponse({"sessions": await _list_sessions(cfg)})

    @app.get("/api/sessions/{session_id}")
    async def api_session(session_id: str) -> JSONResponse:
        conn = await db_mod.connect(cfg)
        try:
            session = await sess_repo.fetch(conn, session_id)
            if session is None:
                raise HTTPException(status_code=404)
            payload = session.model_dump(mode="json")
            payload.pop("config_snapshot", None)
            return JSONResponse(payload)
        finally:
            await conn.close()

    @app.get("/api/sessions/{session_id}/workspace")
    async def api_workspace(session_id: str) -> JSONResponse:
        snapshot = await workspace_snapshot(cfg, session_id)
        if snapshot is None:
            raise HTTPException(status_code=404, detail="session not found")
        return JSONResponse(snapshot)

    @app.get("/api/sessions/{session_id}/workbench")
    async def api_workbench(session_id: str) -> JSONResponse:
        snapshot = await session_snapshot(cfg, session_id)
        if snapshot is None:
            raise HTTPException(status_code=404, detail="session not found")
        return JSONResponse(snapshot)

    @app.get("/api/sessions/{session_id}/literature")
    async def api_literature(
        session_id: str,
        q: str = Query(default=""),
        source: str = Query(default=""),
    ) -> JSONResponse:
        payload = await literature_payload(cfg, session_id, q, source)
        if payload is None:
            raise HTTPException(status_code=404, detail="session not found")
        return JSONResponse(payload)

    @app.get("/api/sessions/{session_id}/metrics")
    async def api_metrics(session_id: str) -> JSONResponse:
        from ..obs.metrics import session_metrics_cached, to_dict

        conn = await db_mod.connect(cfg)
        try:
            metrics = await session_metrics_cached(conn, session_id)
            return JSONResponse(to_dict(metrics))
        finally:
            await conn.close()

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

    @app.get("/api/sessions/{session_id}/export.json")
    async def api_export_json(session_id: str) -> JSONResponse:
        snapshot = await workspace_snapshot(cfg, session_id)
        if snapshot is None:
            raise HTTPException(status_code=404, detail="session not found")
        snapshot.pop("report_html", None)
        for hypothesis in snapshot.get("hypotheses", []):
            hypothesis.pop("body_html", None)
            hypothesis.pop("review_html", None)
        return JSONResponse(
            snapshot,
            headers={"Content-Disposition": f'attachment; filename="co-scientist-{session_id}.json"'},
        )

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
            if await sess_repo.fetch(conn, session_id) is None:
                raise HTTPException(status_code=404, detail="session not found")
            await sess_repo.set_status(conn, session_id, "paused")
            await GLOBAL_BUS.publish(session_id, "session_paused", {})
            return JSONResponse({"ok": True})
        finally:
            await conn.close()

    @app.post("/api/sessions/{session_id}/resume")
    async def api_resume(request: Request, session_id: str) -> JSONResponse:
        from ..agents.supervisor import Supervisor

        user = parse_user_llm(request)
        _reject_unsafe_base_url(request, user)
        if user.api_key or user.provider or user.model or user.base_url:
            stored = app.state.session_llm.get(session_id) or UserLLM()
            app.state.session_llm[session_id] = merge_user_llm(user, stored)

        conn = await db_mod.connect(cfg)
        try:
            session = await sess_repo.fetch(conn, session_id)
            if session is None:
                raise HTTPException(status_code=404, detail="session not found")
            await sess_repo.set_status(conn, session_id, "running")
        finally:
            await conn.close()

        run_cfg = _session_cfg(session_id, user)

        async def _resume() -> None:
            try:
                await Supervisor(run_cfg).run_session("", resume_session_id=session_id)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log.exception("background_resume_failed", session_id=session_id)
                error_conn = await db_mod.connect(cfg)
                try:
                    await sess_repo.set_status(error_conn, session_id, "failed")
                    error = redact_secrets(public_error(exc, user.api_key))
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
            if await sess_repo.fetch(conn, session_id) is None:
                raise HTTPException(status_code=404, detail="session not found")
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
            if await sess_repo.fetch(conn, session_id) is None:
                raise HTTPException(status_code=404, detail="session not found")
            if target_id:
                hypothesis = await hyp_repo.fetch(conn, target_id)
                if hypothesis is None or hypothesis.session_id != session_id:
                    raise HTTPException(status_code=404, detail="hypothesis not found")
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

    stdlib_logging.getLogger("uvicorn.access").setLevel(stdlib_logging.WARNING)
    return app


async def _list_sessions(cfg: Config) -> list[dict[str, Any]]:
    conn = await db_mod.connect(cfg)
    try:
        async with conn.execute(
            """SELECT id, status, research_goal, created_at, updated_at,
                      budget_usd, budget_used_usd,
                      (SELECT COUNT(*) FROM hypotheses WHERE session_id = s.id) AS n_hyps,
                      (SELECT COUNT(*) FROM literature WHERE session_id = s.id) AS n_papers,
                      (SELECT MAX(elo) FROM hypotheses WHERE session_id = s.id) AS top_elo
                 FROM sessions s
                 ORDER BY updated_at DESC LIMIT 50""",
        ) as cur:
            rows = await cur.fetchall()
    finally:
        await conn.close()
    return [dict(r) for r in rows]
