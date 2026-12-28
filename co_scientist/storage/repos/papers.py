"""Literature corpus persisted per research session."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

import aiosqlite

from ... import ids


def _now() -> str:
    return datetime.now(UTC).isoformat()


async def upsert_paper(conn: aiosqlite.Connection, session_id: str, paper: dict[str, Any]) -> str:
    url = (paper.get("url") or "").strip()
    if not url:
        raise ValueError("paper url required")
    async with conn.execute(
        "SELECT id FROM papers WHERE session_id=? AND url=?", (session_id, url)
    ) as cur:
        existing = await cur.fetchone()
    authors = paper.get("authors") or []
    if isinstance(authors, str):
        authors_json = authors
    else:
        authors_json = json.dumps(list(authors), ensure_ascii=False)
    if existing:
        await conn.execute(
            """UPDATE papers SET source=?, title=?, authors=?, year=?, venue=?,
                      citation_count=?, abstract=?, doi=?, arxiv_id=?, pmid=?,
                      relevance_note=COALESCE(?, relevance_note)
                WHERE id=?""",
            (
                paper.get("source") or "unknown",
                paper.get("title") or url,
                authors_json,
                paper.get("year"),
                paper.get("venue"),
                paper.get("citation_count"),
                paper.get("abstract"),
                paper.get("doi"),
                paper.get("arxiv_id"),
                paper.get("pmid"),
                paper.get("relevance_note"),
                existing["id"],
            ),
        )
        await conn.commit()
        return existing["id"]
    pid = ids.paper_id()
    await conn.execute(
        """INSERT INTO papers(
               id, session_id, source, title, authors, year, venue, citation_count,
               abstract, url, doi, arxiv_id, pmid, relevance_note, created_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            pid,
            session_id,
            paper.get("source") or "unknown",
            paper.get("title") or url,
            authors_json,
            paper.get("year"),
            paper.get("venue"),
            paper.get("citation_count"),
            paper.get("abstract"),
            url,
            paper.get("doi"),
            paper.get("arxiv_id"),
            paper.get("pmid"),
            paper.get("relevance_note"),
            _now(),
        ),
    )
    await conn.commit()
    return pid


async def list_for_session(
    conn: aiosqlite.Connection,
    session_id: str,
    *,
    query: str | None = None,
    source: str | None = None,
    sort: str = "relevance",
) -> list[dict[str, Any]]:
    sql = "SELECT * FROM papers WHERE session_id=?"
    args: list[Any] = [session_id]
    if source:
        sql += " AND source=?"
        args.append(source)
    if query:
        sql += " AND (title LIKE ? OR abstract LIKE ? OR authors LIKE ? OR venue LIKE ?)"
        like = f"%{query}%"
        args.extend([like, like, like, like])
    if sort == "year":
        sql += " ORDER BY year DESC NULLS LAST, title"
    elif sort == "citations":
        sql += " ORDER BY citation_count DESC NULLS LAST, title"
    else:
        sql += " ORDER BY created_at ASC, title"
    async with conn.execute(sql, args) as cur:
        rows = await cur.fetchall()
    return [_row_to_paper(r) for r in rows]


async def count_for_session(conn: aiosqlite.Connection, session_id: str) -> int:
    async with conn.execute("SELECT COUNT(*) AS n FROM papers WHERE session_id=?", (session_id,)) as cur:
        row = await cur.fetchone()
    return int(row["n"] if row else 0)


def _row_to_paper(row: aiosqlite.Row) -> dict[str, Any]:
    try:
        authors = json.loads(row["authors"] or "[]")
    except json.JSONDecodeError:
        authors = [row["authors"]] if row["authors"] else []
    if isinstance(authors, str):
        authors = [authors]
    return {
        "id": row["id"],
        "session_id": row["session_id"],
        "source": row["source"],
        "title": row["title"],
        "authors": authors,
        "year": row["year"],
        "venue": row["venue"],
        "citation_count": row["citation_count"],
        "abstract": row["abstract"],
        "url": row["url"],
        "doi": row["doi"],
        "arxiv_id": row["arxiv_id"],
        "pmid": row["pmid"],
        "relevance_note": row["relevance_note"],
    }


def to_bibtex(paper: dict[str, Any]) -> str:
    key_src = paper.get("arxiv_id") or paper.get("doi") or paper.get("pmid") or paper["id"]
    key = "".join(ch if ch.isalnum() else "" for ch in str(key_src))[:40] or "paper"
    authors = " and ".join(paper.get("authors") or ["Unknown"])
    year = paper.get("year") or "n.d."
    fields = [
        f"  title = {{{paper.get('title') or ''}}}",
        f"  author = {{{authors}}}",
        f"  year = {{{year}}}",
    ]
    if paper.get("venue"):
        fields.append(f"  journal = {{{paper['venue']}}}")
    if paper.get("doi"):
        fields.append(f"  doi = {{{paper['doi']}}}")
    if paper.get("url"):
        fields.append(f"  url = {{{paper['url']}}}")
    return "@article{" + key + ",\n" + ",\n".join(fields) + "\n}"
