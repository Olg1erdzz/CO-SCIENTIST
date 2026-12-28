"""Harvest scholarly records into the per-session literature corpus."""

from __future__ import annotations

import asyncio
from typing import Any

import aiosqlite

from .config import Config
from .storage.repos import papers as papers_repo
from .tools.base import ToolCtx
from .tools.builtins.arxiv import ArxivSearchTool
from .tools.builtins.europe_pmc import EuropePMCSearchTool
from .tools.builtins.openalex import OpenAlexSearchTool
from .tools.builtins.pubmed import PubmedSearchTool
from .tools.builtins.semantic_scholar import SemanticScholarSearchTool

DEFAULT_SOURCES = ("arxiv", "semantic_scholar", "pubmed", "europe_pmc", "openalex")


def _year(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(str(value)[:4])
    except ValueError:
        return None


def _authors(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(v) for v in value if v]
    if isinstance(value, str) and value.strip():
        return [part.strip() for part in value.split(",") if part.strip()]
    return []


async def harvest_literature(
    cfg: Config,
    conn: aiosqlite.Connection,
    *,
    session_id: str,
    query: str,
    sources: list[str] | None = None,
    per_source: int = 6,
) -> int:
    chosen = [s for s in (sources or list(DEFAULT_SOURCES)) if s in DEFAULT_SOURCES]
    if not chosen:
        chosen = list(DEFAULT_SOURCES)
    ctx = ToolCtx(cfg=cfg, db=conn, session_id=session_id)
    stored = 0
    for source in chosen:
        records = await _search(cfg, ctx, source, query, per_source)
        if not records:
            await asyncio.sleep(1.2)
            records = await _search(cfg, ctx, source, query, per_source)
        for record in records:
            if not record.get("url"):
                continue
            await papers_repo.upsert_paper(conn, session_id, record)
            stored += 1
    return stored


async def persist_citations(
    conn: aiosqlite.Connection, session_id: str, citations: list[dict[str, Any]]
) -> None:
    for citation in citations:
        url = (citation.get("url") or "").strip()
        if not url:
            continue
        await papers_repo.upsert_paper(
            conn,
            session_id,
            {
                "source": citation.get("source") or _source_from_url(url),
                "title": citation.get("title") or url,
                "authors": citation.get("authors") or [],
                "year": _year(citation.get("year")),
                "venue": citation.get("venue"),
                "abstract": citation.get("excerpt") or citation.get("abstract"),
                "url": url,
                "doi": citation.get("doi"),
                "relevance_note": citation.get("excerpt"),
            },
        )


async def _search(
    cfg: Config, ctx: ToolCtx, source: str, query: str, n: int
) -> list[dict[str, Any]]:
    if source == "arxiv":
        result = await ArxivSearchTool().call({"query": query, "max_results": n}, ctx)
        return [_from_arxiv(r) for r in _rows(result)]
    if source == "pubmed":
        result = await PubmedSearchTool(cfg).call({"query": query, "max_results": n}, ctx)
        return [_from_pubmed(r) for r in _rows(result)]
    if source == "europe_pmc":
        result = await EuropePMCSearchTool().call({"query": query, "max_results": n}, ctx)
        return [_from_epmc(r) for r in _rows(result)]
    if source == "semantic_scholar":
        result = await SemanticScholarSearchTool(cfg).call({"query": query, "max_results": n}, ctx)
        return [_from_s2(r) for r in _rows(result)]
    if source == "openalex":
        result = await OpenAlexSearchTool().call({"query": query, "max_results": n}, ctx)
        return [_from_openalex(r) for r in _rows(result)]
    return []


def _rows(result: Any) -> list[dict[str, Any]]:
    if getattr(result, "is_error", False):
        return []
    content = getattr(result, "content", None) or {}
    rows = content.get("results") or content.get("papers") or []
    return [r for r in rows if isinstance(r, dict)]


def _from_arxiv(row: dict[str, Any]) -> dict[str, Any]:
    url = row.get("abs_url") or row.get("url") or ""
    if url.startswith("http://"):
        url = "https://" + url[len("http://") :]
    return {
        "source": "arxiv",
        "title": (row.get("title") or "").replace("\n", " ").strip(),
        "authors": _authors(row.get("authors")),
        "year": _year(row.get("year")),
        "venue": "arXiv",
        "abstract": (row.get("summary") or "").replace("\n", " ").strip(),
        "url": url,
        "arxiv_id": row.get("arxiv_id"),
        "doi": row.get("doi"),
    }


def _from_pubmed(row: dict[str, Any]) -> dict[str, Any]:
    pmid = str(row.get("pmid") or "")
    return {
        "source": "pubmed",
        "title": row.get("title") or "",
        "authors": _authors(row.get("authors")),
        "year": _year(row.get("year")),
        "venue": row.get("journal") or "PubMed",
        "abstract": row.get("abstract") or "",
        "url": row.get("url") or (f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/" if pmid else ""),
        "doi": row.get("doi"),
        "pmid": pmid or None,
    }


def _from_epmc(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "source": "europe_pmc",
        "title": row.get("title") or "",
        "authors": _authors(row.get("authors")),
        "year": _year(row.get("year")),
        "venue": row.get("journal") or "Europe PMC",
        "abstract": row.get("abstract") or "",
        "url": row.get("url") or "",
        "doi": row.get("doi"),
        "pmid": str(row.get("pmid") or row.get("id") or "") or None,
    }


def _from_s2(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "source": "semantic_scholar",
        "title": row.get("title") or "",
        "authors": _authors(row.get("authors")),
        "year": _year(row.get("year")),
        "venue": row.get("venue") or "Semantic Scholar",
        "citation_count": row.get("citation_count"),
        "abstract": row.get("abstract") or "",
        "url": row.get("url") or "",
        "doi": row.get("doi"),
        "arxiv_id": row.get("arxiv_id"),
        "pmid": row.get("pmid"),
    }


def _from_openalex(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "source": "openalex",
        "title": row.get("title") or "",
        "authors": _authors(row.get("authors")),
        "year": _year(row.get("year")),
        "venue": row.get("venue") or "OpenAlex",
        "citation_count": row.get("citation_count"),
        "abstract": row.get("abstract") or "",
        "url": row.get("url") or "",
        "doi": row.get("doi"),
    }


def _source_from_url(url: str) -> str:
    lowered = url.lower()
    if "arxiv.org" in lowered:
        return "arxiv"
    if "pubmed" in lowered or "ncbi.nlm.nih.gov" in lowered:
        return "pubmed"
    if "europepmc" in lowered:
        return "europe_pmc"
    if "semanticscholar" in lowered:
        return "semantic_scholar"
    if "openalex" in lowered:
        return "openalex"
    return "citation"
