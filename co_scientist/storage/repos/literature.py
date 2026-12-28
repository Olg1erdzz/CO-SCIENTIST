"""Literature repository — papers retrieved during a research session."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

import aiosqlite


def paper_id(session_id: str, url: str) -> str:
    digest = hashlib.sha256(f"{session_id}|{url}".encode()).hexdigest()[:16]
    return f"lit_{digest}"


async def upsert(conn: aiosqlite.Connection, session_id: str, paper: dict[str, Any]) -> None:
    url = (paper.get("url") or "").strip()
    title = (paper.get("title") or "").strip()
    if not session_id or not url or not title:
        return
    now = datetime.now(UTC).isoformat()
    await conn.execute(
        """INSERT INTO literature(
               id, session_id, url, title, authors, year, venue, source,
               abstract, doi, external_ids, citation_count, retrieved_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(session_id, url) DO UPDATE SET
               title=excluded.title,
               authors=COALESCE(NULLIF(excluded.authors, ''), literature.authors),
               year=COALESCE(excluded.year, literature.year),
               venue=COALESCE(NULLIF(excluded.venue, ''), literature.venue),
               source=COALESCE(NULLIF(excluded.source, ''), literature.source),
               abstract=COALESCE(NULLIF(excluded.abstract, ''), literature.abstract),
               doi=COALESCE(excluded.doi, literature.doi),
               external_ids=COALESCE(excluded.external_ids, literature.external_ids),
               citation_count=COALESCE(excluded.citation_count, literature.citation_count)
        """,
        (
            paper_id(session_id, url),
            session_id,
            url,
            title[:500],
            paper.get("authors") or "",
            paper.get("year"),
            paper.get("venue"),
            paper.get("source"),
            paper.get("abstract"),
            paper.get("doi"),
            json.dumps(paper.get("external_ids") or {}, ensure_ascii=False),
            paper.get("citation_count"),
            now,
        ),
    )
    await conn.commit()


async def upsert_many(
    conn: aiosqlite.Connection, session_id: str, papers: list[dict[str, Any]]
) -> int:
    count = 0
    for paper in papers:
        before = conn.total_changes
        await upsert(conn, session_id, paper)
        if conn.total_changes > before:
            count += 1
    return count


async def list_for_session(
    conn: aiosqlite.Connection, session_id: str
) -> list[dict[str, Any]]:
    async with conn.execute(
        """SELECT id, session_id, url, title, authors, year, venue, source,
                  abstract, doi, external_ids, citation_count, retrieved_at
             FROM literature
            WHERE session_id=?
            ORDER BY retrieved_at DESC, title ASC""",
        (session_id,),
    ) as cur:
        rows = await cur.fetchall()
    out: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        try:
            item["external_ids"] = json.loads(item.get("external_ids") or "{}")
        except json.JSONDecodeError:
            item["external_ids"] = {}
        out.append(item)
    return out
