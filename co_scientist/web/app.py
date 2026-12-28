"""FastAPI product server: auth, per-user history, research runs, and the SPA."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging as stdlib_logging
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

import httpx
from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sse_starlette.sse import EventSourceResponse

from .. import ids
from ..auth.passwords import hash_password, verify_password
from ..auth.secrets import decrypt_secret, encrypt_secret, key_hint
from ..auth.tokens import new_token
from ..config import Config, load_config
from ..i18n import normalize_language
from ..literature import persist_citations
from ..logging import get_logger
from ..orchestrator.events import GLOBAL_BUS
from ..runtime import DEFAULT_MODELS, PROVIDERS, apply_user_llm, validate_base_url
from ..storage import db as db_mod
from ..storage.repos import events as events_repo
from ..storage.repos import papers as papers_repo
from ..storage.repos import sessions as sess_repo
from ..storage.repos import users as users_repo
from .protocol import adapt_event, history_events
from .workspace import workspace_snapshot

COOKIE = "cosci_session"
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
HERE = Path(__file__).parent
SPA_DIR = HERE / "spa"
log = get_logger("web")


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(max_length=200)
    password: str = Field(min_length=8, max_length=200)
    display_name: str = Field(default="", max_length=80)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        email = value.strip().lower()
        if not EMAIL_RE.match(email):
            raise ValueError("invalid email")
        return email

    @field_validator("display_name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        return value.strip()


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str
    password: str

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class SettingsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: str
    model: str = Field(min_length=1, max_length=200)
    api_key: str | None = Field(default=None, max_length=400)
    base_url: str | None = Field(default=None, max_length=400)

    @field_validator("provider")
    @classmethod
    def known_provider(cls, value: str) -> str:
        name = value.strip().lower()
        if name not in PROVIDERS:
            raise ValueError("unknown provider")
        return name

    @field_validator("model")
    @classmethod
    def strip_model(cls, value: str) -> str:
        return value.strip()


class NewRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    goal: str = Field(max_length=20000)
    preferences: str = Field(default="", max_length=20000)
    language: Literal["zh", "en"] = "zh"
    depth: Literal["brief", "standard", "deep"] = "standard"
    sources: list[str] = Field(default_factory=lambda: ["arxiv", "semantic_scholar", "pubmed", "europe_pmc", "openalex"])
    n_initial: int | None = Field(default=None, ge=1, le=10)
    budget_usd: float | None = Field(default=None, ge=1)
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


class RenameRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=300)

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        title = value.strip()
        if not title:
            raise ValueError("title required")
        return title


class PinRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pinned: bool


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
    app.state.background_runs = {}

    def _cookie_kwargs() -> dict[str, Any]:
        return {
            "httponly": True,
            "samesite": "lax",
            "secure": False,
            "path": "/",
            "max_age": 60 * 60 * 24 * 30,
        }

    async def current_user(request: Request) -> dict[str, Any]:
        token = request.cookies.get(COOKIE)
        if not token:
            raise HTTPException(status_code=401, detail="authentication required")
        conn = await db_mod.connect(cfg)
        try:
            row = await users_repo.fetch_user_by_token(conn, token)
        finally:
            await conn.close()
        if row is None:
            raise HTTPException(status_code=401, detail="authentication required")
        return {"id": row["id"], "email": row["email"], "display_name": row["display_name"]}

    async def require_run(user_id: str, session_id: str) -> None:
        conn = await db_mod.connect(cfg)
        try:
            if not await sess_repo.owned_by(conn, session_id, user_id):
                raise HTTPException(status_code=404, detail="run not found")
        finally:
            await conn.close()

    async def user_runtime(user_id: str) -> tuple[Config, dict[str, Any]]:
        conn = await db_mod.connect(cfg)
        try:
            settings = await users_repo.fetch_settings(conn, user_id)
        finally:
            await conn.close()
        if settings is None:
            raise HTTPException(status_code=400, detail="model settings missing")
        key = None
        if settings["api_key_encrypted"]:
            key = decrypt_secret(cfg.data_dir, settings["api_key_encrypted"])
        public = {
            "provider": settings["provider"],
            "model": settings["model"],
            "base_url": settings["base_url"],
            "has_key": bool(key),
            "key_hint": key_hint(key) if key else None,
        }
        runtime = apply_user_llm(
            cfg,
            provider=settings["provider"],
            model=settings["model"],
            api_key=key,
            base_url=settings["base_url"],
        )
        return runtime, public

    def _start_background_run(session_id: str, coro_factory) -> str:
        existing = app.state.background_runs.get(session_id)
        if existing is not None and not existing.done():
            return session_id
        task = asyncio.create_task(coro_factory())
        app.state.background_runs[session_id] = task
        task.add_done_callback(lambda _: app.state.background_runs.pop(session_id, None))
        return session_id

    async def _launch_run(user: dict[str, Any], payload: NewRunRequest) -> str:
        from ..agents.supervisor import Supervisor

        runtime, public = await user_runtime(user["id"])
        if not public["has_key"] and public["provider"] != "openai_compatible":
            raise HTTPException(status_code=400, detail="api key required")
        n_initial = payload.n_initial or {"brief": 2, "standard": 3, "deep": 5}[payload.depth]
        wall_clock = payload.wall_clock_seconds or {"brief": 900, "standard": 1800, "deep": 3600}[payload.depth]
        budget = payload.budget_usd if payload.budget_usd is not None else runtime.run.budget_usd
        runtime.run.budget_usd = budget
        runtime.run.wall_clock_seconds = wall_clock
        language = normalize_language(payload.language)
        sup = Supervisor(runtime)
        conn = await db_mod.connect(runtime)
        try:
            prepared = await sup._create_session(
                conn, payload.goal, payload.preferences or None, wall_clock, payload.workflow_mode,
            )
            snapshot = dict(prepared.config_snapshot)
            snapshot["ui_language"] = language
            snapshot["literature_sources"] = payload.sources
            await conn.execute(
                "UPDATE sessions SET config_snapshot=? WHERE id=?",
                (json.dumps(snapshot), prepared.id),
            )
            await conn.commit()
            await sess_repo.attach_owner(
                conn,
                prepared.id,
                user_id=user["id"],
                title=payload.goal[:180],
                language=language,
                provider=public["provider"],
                model=public["model"],
                literature_sources=payload.sources,
            )
        finally:
            await conn.close()

        async def _run() -> None:
            try:
                await sup.run_session(
                    goal=payload.goal,
                    preferences_text=payload.preferences or None,
                    n_initial=n_initial,
                    wall_clock_seconds=wall_clock,
                    workflow_mode=payload.workflow_mode,
                    session_id=prepared.id,
                )
                done = await db_mod.connect(runtime)
                try:
                    snap = await workspace_snapshot(runtime, prepared.id)
                    if snap:
                        citations: list[dict[str, Any]] = []
                        for hyp in snap["hypotheses"]:
                            citations.extend(hyp.get("citations") or [])
                        await persist_citations(done, prepared.id, citations)
                        await sess_repo.set_stage(done, prepared.id, snap["stage"])
                finally:
                    await done.close()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log.exception("background_run_failed", session_id=prepared.id)
                error_conn = await db_mod.connect(runtime)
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

    @app.post("/api/auth/register")
    async def register(payload: RegisterRequest, response: Response) -> dict[str, Any]:
        conn = await db_mod.connect(cfg)
        try:
            if await users_repo.fetch_user_by_email(conn, payload.email):
                raise HTTPException(status_code=409, detail="email already registered")
            uid = ids.user_id()
            name = payload.display_name or payload.email.split("@", 1)[0]
            await users_repo.insert_user(
                conn,
                user_id=uid,
                email=payload.email,
                password_hash=hash_password(payload.password),
                display_name=name,
            )
            token = new_token()
            await users_repo.insert_auth_session(
                conn, session_id=ids.auth_session_id(), user_id=uid, token=token
            )
        finally:
            await conn.close()
        response.set_cookie(COOKIE, token, **_cookie_kwargs())
        return {"id": uid, "email": payload.email, "display_name": name}

    @app.post("/api/auth/login")
    async def login(payload: LoginRequest, response: Response) -> dict[str, Any]:
        conn = await db_mod.connect(cfg)
        try:
            row = await users_repo.fetch_user_by_email(conn, payload.email)
            if row is None or not verify_password(payload.password, row["password_hash"]):
                raise HTTPException(status_code=401, detail="invalid credentials")
            token = new_token()
            await users_repo.insert_auth_session(
                conn, session_id=ids.auth_session_id(), user_id=row["id"], token=token
            )
            user = {"id": row["id"], "email": row["email"], "display_name": row["display_name"]}
        finally:
            await conn.close()
        response.set_cookie(COOKIE, token, **_cookie_kwargs())
        return user

    @app.post("/api/auth/logout")
    async def logout(request: Request, response: Response) -> dict[str, bool]:
        token = request.cookies.get(COOKIE)
        if token:
            conn = await db_mod.connect(cfg)
            try:
                await users_repo.delete_auth_session(conn, token)
            finally:
                await conn.close()
        response.delete_cookie(COOKIE, path="/")
        return {"ok": True}

    @app.get("/api/auth/me")
    async def me(request: Request) -> dict[str, Any]:
        return await current_user(request)

    @app.get("/api/settings")
    async def get_settings(request: Request) -> dict[str, Any]:
        user = await current_user(request)
        _, public = await user_runtime(user["id"])
        public["providers"] = list(PROVIDERS)
        public["default_models"] = DEFAULT_MODELS
        return public

    @app.put("/api/settings")
    async def put_settings(payload: SettingsRequest, request: Request) -> dict[str, Any]:
        user = await current_user(request)
        base_url = None
        if payload.base_url:
            try:
                base_url = validate_base_url(payload.base_url)
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
        encrypted = None
        keep = payload.api_key is None or payload.api_key.strip() == ""
        if payload.api_key and payload.api_key.strip():
            encrypted = encrypt_secret(cfg.data_dir, payload.api_key.strip())
        conn = await db_mod.connect(cfg)
        try:
            await users_repo.upsert_settings(
                conn,
                user_id=user["id"],
                provider=payload.provider,
                model=payload.model,
                api_key_encrypted=encrypted,
                base_url=base_url,
                keep_existing_key=keep,
            )
        finally:
            await conn.close()
        _, public = await user_runtime(user["id"])
        return public

    @app.post("/api/settings/clear-key")
    async def clear_key(request: Request) -> dict[str, Any]:
        user = await current_user(request)
        conn = await db_mod.connect(cfg)
        try:
            await users_repo.clear_api_key(conn, user["id"])
        finally:
            await conn.close()
        _, public = await user_runtime(user["id"])
        return public

    @app.post("/api/settings/test")
    async def test_settings(request: Request) -> dict[str, Any]:
        user = await current_user(request)
        runtime, public = await user_runtime(user["id"])
        if not public["has_key"]:
            raise HTTPException(status_code=400, detail="api key required")
        ok, detail = await _probe_provider(runtime, public)
        if not ok:
            raise HTTPException(status_code=400, detail=detail)
        return {"ok": True}

    @app.get("/api/runs")
    async def list_runs(
        request: Request,
        q: str | None = Query(default=None),
        status: str | None = Query(default=None),
        pinned: bool | None = Query(default=None),
    ) -> dict[str, Any]:
        user = await current_user(request)
        conn = await db_mod.connect(cfg)
        try:
            runs = await sess_repo.list_for_user(
                conn, user["id"], query=q, status=status, pinned=pinned
            )
        finally:
            await conn.close()
        return {"runs": runs}

    @app.post("/api/runs", status_code=201)
    @app.post("/api/sessions", status_code=201)
    async def create_run(payload: NewRunRequest, request: Request) -> JSONResponse:
        user = await current_user(request)
        session_id = await _launch_run(user, payload)
        return JSONResponse({"id": session_id, "session_id": session_id, "status": "running"}, status_code=201)

    @app.get("/api/runs/{session_id}")
    async def get_run(session_id: str, request: Request) -> dict[str, Any]:
        user = await current_user(request)
        await require_run(user["id"], session_id)
        snapshot = await workspace_snapshot(cfg, session_id)
        if snapshot is None:
            raise HTTPException(status_code=404, detail="run not found")
        return snapshot

    @app.patch("/api/runs/{session_id}")
    async def rename_run(session_id: str, payload: RenameRequest, request: Request) -> dict[str, Any]:
        user = await current_user(request)
        await require_run(user["id"], session_id)
        conn = await db_mod.connect(cfg)
        try:
            await sess_repo.rename(conn, session_id, payload.title)
        finally:
            await conn.close()
        return {"ok": True, "title": payload.title}

    @app.post("/api/runs/{session_id}/pin")
    async def pin_run(session_id: str, payload: PinRequest, request: Request) -> dict[str, Any]:
        user = await current_user(request)
        await require_run(user["id"], session_id)
        conn = await db_mod.connect(cfg)
        try:
            await sess_repo.set_pinned(conn, session_id, payload.pinned)
        finally:
            await conn.close()
        return {"ok": True, "pinned": payload.pinned}

    @app.delete("/api/runs/{session_id}")
    async def delete_run(session_id: str, request: Request) -> dict[str, bool]:
        user = await current_user(request)
        await require_run(user["id"], session_id)
        task = app.state.background_runs.get(session_id)
        if task is not None:
            task.cancel()
        conn = await db_mod.connect(cfg)
        try:
            await sess_repo.delete_session(conn, session_id)
        finally:
            await conn.close()
        return {"ok": True}

    @app.get("/api/runs/{session_id}/papers")
    async def list_papers(
        session_id: str,
        request: Request,
        q: str | None = Query(default=None),
        source: str | None = Query(default=None),
        sort: str = Query(default="relevance"),
    ) -> dict[str, Any]:
        user = await current_user(request)
        await require_run(user["id"], session_id)
        conn = await db_mod.connect(cfg)
        try:
            papers = await papers_repo.list_for_session(
                conn, session_id, query=q, source=source, sort=sort
            )
        finally:
            await conn.close()
        return {"papers": papers}

    @app.get("/api/runs/{session_id}/export")
    async def export_run(
        session_id: str,
        request: Request,
        format: Literal["markdown", "json", "bibtex"] = Query(default="markdown"),
    ) -> Response:
        user = await current_user(request)
        await require_run(user["id"], session_id)
        snapshot = await workspace_snapshot(cfg, session_id)
        if snapshot is None:
            raise HTTPException(status_code=404, detail="run not found")
        if format == "json":
            body = json.dumps(snapshot, ensure_ascii=False, indent=2)
            return Response(
                body,
                media_type="application/json; charset=utf-8",
                headers={"Content-Disposition": f'attachment; filename="{session_id}.json"'},
            )
        if format == "bibtex":
            body = "\n\n".join(papers_repo.to_bibtex(p) for p in snapshot["papers"])
            return PlainTextResponse(
                body or "% no papers\n",
                media_type="application/x-bibtex; charset=utf-8",
                headers={"Content-Disposition": f'attachment; filename="{session_id}.bib"'},
            )
        markdown = snapshot.get("report_markdown") or _markdown_export(snapshot)
        return PlainTextResponse(
            markdown,
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{session_id}.md"'},
        )

    @app.get("/api/runs/{session_id}/events")
    @app.get("/api/sessions/{session_id}/events")
    async def api_events(session_id: str, request: Request) -> EventSourceResponse:
        user = await current_user(request)
        await require_run(user["id"], session_id)
        conn = await db_mod.connect(cfg)
        try:
            history = await events_repo.recent(conn, session_id, limit=100)
        finally:
            await conn.close()

        async def _stream() -> AsyncIterator[dict[str, Any]]:
            for event in history_events(history, None):
                yield event
            async with contextlib.aclosing(GLOBAL_BUS.subscribe(session_id)) as gen:  # type: ignore[type-var]
                async for native in gen:
                    for event in adapt_event(native):
                        yield event

        return EventSourceResponse(_stream(), ping=15)

    @app.get("/api/sessions/{session_id}")
    async def legacy_session(session_id: str, request: Request) -> dict[str, Any]:
        return await get_run(session_id, request)

    @app.get("/api/sessions")
    async def legacy_sessions(request: Request) -> dict[str, Any]:
        payload = await list_runs(request)
        return {"sessions": payload["runs"]}

    @app.get("/healthz")
    async def health() -> JSONResponse:
        return JSONResponse({"ok": True})

    if (SPA_DIR / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=SPA_DIR / "assets"), name="assets")
    if (SPA_DIR / "fonts").is_dir():
        app.mount("/fonts", StaticFiles(directory=SPA_DIR / "fonts"), name="fonts")

    @app.get("/{full_path:path}")
    async def spa(full_path: str) -> Response:
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="not found")
        index = SPA_DIR / "index.html"
        if index.is_file():
            return FileResponse(index)
        return HTMLResponse("<!doctype html><title>Co-Scientist</title><p>Frontend build missing.</p>", status_code=503)

    stdlib_logging.getLogger("uvicorn.access").setLevel(stdlib_logging.WARNING)
    return app


def _markdown_export(snapshot: dict[str, Any]) -> str:
    lines = [f"# {snapshot['title']}", "", snapshot["goal"], ""]
    for hyp in snapshot["hypotheses"]:
        lines.extend(
            [
                f"## {hyp['rank']}. {hyp['title']}",
                "",
                hyp["statement"],
                "",
                hyp.get("mechanism") or "",
                "",
            ]
        )
    return "\n".join(lines).strip() + "\n"


async def _probe_provider(cfg: Config, public: dict[str, Any]) -> tuple[bool, str]:
    provider = public["provider"]
    key = None
    if provider == "anthropic":
        key = cfg.secrets.ANTHROPIC_API_KEY
        url = "https://api.anthropic.com/v1/models"
        headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
    elif provider == "gemini":
        key = cfg.secrets.GEMINI_API_KEY
        url = "https://generativelanguage.googleapis.com/v1beta/openai/models"
        headers = {"Authorization": f"Bearer {key}"}
    elif provider == "deepseek":
        key = cfg.secrets.DEEPSEEK_API_KEY
        url = "https://api.deepseek.com/models"
        headers = {"Authorization": f"Bearer {key}"}
    elif provider == "openrouter":
        key = cfg.secrets.OPENROUTER_API_KEY
        url = "https://openrouter.ai/api/v1/models"
        headers = {"Authorization": f"Bearer {key}"}
    else:
        key = cfg.secrets.OPENAI_API_KEY
        base = (cfg.llm.openai.base_url or "https://api.openai.com/v1").rstrip("/")
        url = f"{base}/models"
        headers = {"Authorization": f"Bearer {key}"}
    try:
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
            response = await client.get(url, headers=headers)
        if response.status_code >= 400:
            return False, "provider rejected the key"
        return True, "ok"
    except httpx.HTTPError:
        return False, "provider unreachable"
