"""Semantic Scholar Graph API search.

No API key is required for modest request rates. Returns title, authors, year,
venue, abstract, citation count, DOI, and paper URL.
"""

from __future__ import annotations

import time
from typing import Any

import httpx

from ..base import ToolCtx, ToolResult

S2_URL = "https://api.semanticscholar.org/graph/v1/paper/search"
FIELDS = "title,abstract,year,venue,authors,citationCount,externalIds,url,openAccessPdf"


class SemanticScholarSearchTool:
    name = "semantic_scholar_search"
    description = (
        "Search Semantic Scholar across many scientific fields. Returns title, authors, "
        "year, venue, abstract, citationCount, doi, and url. Use for broad scholarly recall "
        "when PubMed or arXiv alone is too narrow."
    )
    input_schema: dict[str, Any] = {
        "type": "object",
        "properties": {
            "query": {"type": "string"},
            "max_results": {"type": "integer", "minimum": 1, "maximum": 20, "default": 8},
        },
        "required": ["query"],
    }

    async def call(self, args: dict[str, Any], ctx: ToolCtx) -> ToolResult:
        t0 = time.monotonic()
        query = str(args.get("query") or "").strip()
        n = int(args.get("max_results") or 8)
        if not query:
            return ToolResult(is_error=True, error_message="empty query")
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.get(
                    S2_URL,
                    params={"query": query, "limit": n, "fields": FIELDS},
                    headers={"User-Agent": "co-scientist/0.1 (research literature search)"},
                )
                response.raise_for_status()
                payload = response.json()
        except httpx.HTTPError as exc:
            return ToolResult(is_error=True, error_message=f"semantic scholar failed: {exc}")

        results = []
        for hit in payload.get("data") or []:
            if not isinstance(hit, dict):
                continue
            external = hit.get("externalIds") or {}
            doi = external.get("DOI") if isinstance(external, dict) else None
            pdf = hit.get("openAccessPdf") or {}
            url = hit.get("url") or (pdf.get("url") if isinstance(pdf, dict) else None)
            if not url and hit.get("paperId"):
                url = f"https://www.semanticscholar.org/paper/{hit['paperId']}"
            authors = [
                author.get("name")
                for author in (hit.get("authors") or [])
                if isinstance(author, dict) and author.get("name")
            ]
            results.append({
                "paperId": hit.get("paperId"),
                "title": hit.get("title"),
                "abstract": hit.get("abstract") or "",
                "authors": authors,
                "year": hit.get("year"),
                "venue": hit.get("venue"),
                "citationCount": hit.get("citationCount"),
                "doi": doi,
                "url": url,
            })
        body = {"query": query, "n": len(results), "results": results}
        return ToolResult(
            content=body,
            duration_ms=int((time.monotonic() - t0) * 1000),
            result_bytes=len(str(body)),
        )
