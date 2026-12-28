"""Semantic Scholar Graph API search. Optional API key raises rate limits."""

from __future__ import annotations

import os
import time
from typing import Any

import httpx

from ...config import Config
from ..base import ToolCtx, ToolResult

S2_URL = "https://api.semanticscholar.org/graph/v1/paper/search"
_FIELDS = "title,abstract,year,venue,citationCount,authors,externalIds,url"


class SemanticScholarSearchTool:
    name = "semantic_scholar_search"
    description = (
        "Search Semantic Scholar across disciplines. Returns title, authors, year, venue, "
        "citationCount, abstract, doi, url."
    )
    input_schema: dict[str, Any] = {
        "type": "object",
        "properties": {
            "query": {"type": "string"},
            "max_results": {"type": "integer", "minimum": 1, "maximum": 20, "default": 8},
        },
        "required": ["query"],
    }

    def __init__(self, cfg: Config) -> None:
        self._cfg = cfg

    async def call(self, args: dict[str, Any], ctx: ToolCtx) -> ToolResult:
        t0 = time.monotonic()
        query = (args.get("query") or "").strip()
        n = int(args.get("max_results") or 8)
        if not query:
            return ToolResult(is_error=True, error_message="empty query")
        headers = {}
        key = self._cfg.secrets.SEMANTIC_SCHOLAR_API_KEY or os.environ.get("SEMANTIC_SCHOLAR_API_KEY")
        if key:
            headers["x-api-key"] = key
        try:
            async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
                response = await client.get(
                    S2_URL,
                    params={"query": query, "limit": n, "fields": _FIELDS},
                    headers=headers,
                )
                if response.status_code == 429:
                    return ToolResult(is_error=True, error_message="semantic scholar rate limited")
                response.raise_for_status()
                payload = response.json()
        except httpx.HTTPError as exc:
            return ToolResult(is_error=True, error_message=f"semantic scholar failed: {exc}")

        results = []
        for item in payload.get("data") or []:
            ext = item.get("externalIds") or {}
            authors = [a.get("name") for a in (item.get("authors") or []) if a.get("name")]
            url = item.get("url") or (
                f"https://doi.org/{ext['DOI']}" if ext.get("DOI") else ""
            )
            results.append(
                {
                    "title": item.get("title") or "",
                    "abstract": item.get("abstract") or "",
                    "authors": authors,
                    "year": item.get("year"),
                    "venue": item.get("venue") or "",
                    "citation_count": item.get("citationCount"),
                    "doi": ext.get("DOI"),
                    "arxiv_id": ext.get("ArXiv"),
                    "pmid": ext.get("PubMed"),
                    "url": url,
                }
            )
        content = {"query": query, "n": len(results), "results": results}
        return ToolResult(
            content=content,
            duration_ms=int((time.monotonic() - t0) * 1000),
            result_bytes=len(str(content)),
        )
