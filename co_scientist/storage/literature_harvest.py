"""Persist papers surfaced by literature tools."""

from __future__ import annotations

from typing import Any

from ..config import Config
from ..tools.literature import paper_from_citation, papers_from_tool_result
from . import db as db_mod
from .repos import literature as lit_repo


async def harvest_tool_result(
    cfg: Config, session_id: str | None, tool_name: str, content: Any
) -> None:
    if not session_id:
        return
    papers = papers_from_tool_result(tool_name, content)
    if not papers:
        return
    try:
        conn = await db_mod.connect(cfg)
        try:
            await lit_repo.upsert_many(conn, session_id, papers)
        finally:
            await conn.close()
    except Exception:
        return


async def harvest_citations(
    cfg: Config, session_id: str, citations: list[dict[str, Any]]
) -> None:
    papers = []
    for citation in citations:
        if isinstance(citation, dict):
            paper = paper_from_citation(citation)
            if paper:
                papers.append(paper)
    if not papers:
        return
    try:
        conn = await db_mod.connect(cfg)
        try:
            await lit_repo.upsert_many(conn, session_id, papers)
        finally:
            await conn.close()
    except Exception:
        return
