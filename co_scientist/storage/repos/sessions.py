"""Session repository."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

import aiosqlite

from ...models import ResearchPlan, Session


def _now() -> str:
    return datetime.now(UTC).isoformat()


async def insert(conn: aiosqlite.Connection, s: Session) -> None:
    await conn.execute(
        """INSERT INTO sessions(
               id, created_at, updated_at, status, research_goal, research_plan,
               config_snapshot, budget_tokens, budget_usd, budget_used_tokens,
               budget_used_usd, wall_deadline, final_overview)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            s.id,
            s.created_at.isoformat(),
            s.updated_at.isoformat(),
            s.status,
            s.research_goal,
            s.research_plan.model_dump_json(),
            json.dumps(s.config_snapshot),
            s.budget_tokens,
            s.budget_usd,
            s.budget_used_tokens,
            s.budget_used_usd,
            s.wall_deadline.isoformat() if s.wall_deadline else None,
            s.final_overview,
        ),
    )
    await conn.commit()


async def fetch(conn: aiosqlite.Connection, session_id: str) -> Session | None:
    async with conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)) as cur:
        row = await cur.fetchone()
    if row is None:
        return None
    return _row_to_session(row)


async def set_status(conn: aiosqlite.Connection, session_id: str, status: str) -> None:
    await conn.execute(
        "UPDATE sessions SET status=?, updated_at=? WHERE id=?",
        (status, _now(), session_id),
    )
    await conn.commit()


async def add_usage(
    conn: aiosqlite.Connection, session_id: str, tokens: int, usd: float
) -> None:
    await conn.execute(
        """UPDATE sessions
              SET budget_used_tokens = budget_used_tokens + ?,
                  budget_used_usd    = budget_used_usd    + ?,
                  updated_at         = ?
            WHERE id = ?""",
        (tokens, usd, _now(), session_id),
    )
    await conn.commit()


async def set_final_overview(conn: aiosqlite.Connection, session_id: str, rel_path: str) -> None:
    await conn.execute(
        "UPDATE sessions SET final_overview=?, status='done', updated_at=? WHERE id=?",
        (rel_path, _now(), session_id),
    )
    await conn.commit()


def _row_to_session(row: aiosqlite.Row) -> Session:
    return Session(
        id=row["id"],
        created_at=datetime.fromisoformat(row["created_at"]),
        updated_at=datetime.fromisoformat(row["updated_at"]),
        status=row["status"],
        research_goal=row["research_goal"],
        research_plan=ResearchPlan.model_validate_json(row["research_plan"]),
        config_snapshot=json.loads(row["config_snapshot"]),
        # Existing sessions predate per-session modes. Infer legacy opt-in runs.
        workflow_mode=(
            "agent_rl" if json.loads(row["config_snapshot"]).get("agent_rl", {}).get("enabled")
            else "general"
        ),
        budget_tokens=row["budget_tokens"],
        budget_usd=row["budget_usd"],
        budget_used_tokens=row["budget_used_tokens"],
        budget_used_usd=row["budget_used_usd"],
        wall_deadline=datetime.fromisoformat(row["wall_deadline"]) if row["wall_deadline"] else None,
        final_overview=row["final_overview"],
    )


async def attach_owner(
    conn: aiosqlite.Connection,
    session_id: str,
    *,
    user_id: str,
    title: str,
    language: str,
    provider: str | None,
    model: str | None,
    literature_sources: list[str] | None,
) -> None:
    await conn.execute(
        """UPDATE sessions
              SET user_id=?, title=?, language=?, provider=?, model=?,
                  literature_sources=?, updated_at=?
            WHERE id=?""",
        (
            user_id,
            title,
            language,
            provider,
            model,
            json.dumps(literature_sources or []),
            _now(),
            session_id,
        ),
    )
    await conn.commit()


async def list_for_user(
    conn: aiosqlite.Connection,
    user_id: str,
    *,
    query: str | None = None,
    status: str | None = None,
    pinned: bool | None = None,
) -> list[dict[str, Any]]:
    sql = """SELECT s.id, s.status, s.research_goal, s.title, s.pinned, s.language,
                    s.stage, s.provider, s.model, s.created_at, s.updated_at,
                    s.budget_usd, s.budget_used_usd, s.final_overview,
                    (SELECT COUNT(*) FROM hypotheses WHERE session_id = s.id) AS n_hyps,
                    (SELECT MAX(elo) FROM hypotheses WHERE session_id = s.id) AS top_elo,
                    (SELECT COUNT(*) FROM papers WHERE session_id = s.id) AS n_papers
               FROM sessions s
              WHERE s.user_id=?"""
    args: list[Any] = [user_id]
    if status:
        sql += " AND s.status=?"
        args.append(status)
    if pinned is True:
        sql += " AND s.pinned=1"
    if query:
        sql += " AND (s.research_goal LIKE ? OR IFNULL(s.title,'') LIKE ?)"
        like = f"%{query}%"
        args.extend([like, like])
    sql += " ORDER BY s.pinned DESC, s.updated_at DESC LIMIT 200"
    async with conn.execute(sql, args) as cur:
        rows = await cur.fetchall()
    return [dict(r) for r in rows]


async def owned_by(conn: aiosqlite.Connection, session_id: str, user_id: str) -> bool:
    async with conn.execute(
        "SELECT 1 FROM sessions WHERE id=? AND user_id=?", (session_id, user_id)
    ) as cur:
        return await cur.fetchone() is not None


async def rename(conn: aiosqlite.Connection, session_id: str, title: str) -> None:
    await conn.execute(
        "UPDATE sessions SET title=?, updated_at=? WHERE id=?",
        (title, _now(), session_id),
    )
    await conn.commit()


async def set_pinned(conn: aiosqlite.Connection, session_id: str, pinned: bool) -> None:
    await conn.execute(
        "UPDATE sessions SET pinned=?, updated_at=? WHERE id=?",
        (1 if pinned else 0, _now(), session_id),
    )
    await conn.commit()


async def set_stage(conn: aiosqlite.Connection, session_id: str, stage: str) -> None:
    await conn.execute(
        "UPDATE sessions SET stage=?, updated_at=? WHERE id=?",
        (stage, _now(), session_id),
    )
    await conn.commit()


async def delete_session(conn: aiosqlite.Connection, session_id: str) -> None:
    await conn.execute("DELETE FROM sessions WHERE id=?", (session_id,))
    await conn.commit()
