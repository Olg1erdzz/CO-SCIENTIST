"""OpenAlex works search. No API key required."""

from __future__ import annotations

import time
from typing import Any

import httpx

from ..base import ToolCtx, ToolResult

OPENALEX_URL = "https://api.openalex.org/works"


class OpenAlexSearchTool:
    name = "openalex_search"
    description = (
        "Search OpenAlex scholarly works. Returns title, authors, year, venue, citation count, "
        "doi, and landing page URL."
    )
    input_schema: dict[str, Any] = {
        "type": "object",
        "properties": {
            "query": {"type": "string"},
            "max_results": {"type": "integer", "minimum": 1, "maximum": 25, "default": 8},
        },
        "required": ["query"],
    }

    async def call(self, args: dict[str, Any], ctx: ToolCtx) -> ToolResult:
        t0 = time.monotonic()
        query = (args.get("query") or "").strip()
        n = int(args.get("max_results") or 8)
        if not query:
            return ToolResult(is_error=True, error_message="empty query")
        try:
            async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
                response = await client.get(
                    OPENALEX_URL,
                    params={"search": query, "per_page": n},
                    headers={"User-Agent": "co-scientist/0.1 (academic research platform)"},
                )
                response.raise_for_status()
                payload = response.json()
        except httpx.HTTPError as exc:
            return ToolResult(is_error=True, error_message=f"openalex failed: {exc}")

        results = []
        for item in payload.get("results") or []:
            authors = [
                ((a.get("author") or {}).get("display_name") or "")
                for a in (item.get("authorships") or [])
            ]
            venue = ((item.get("primary_location") or {}).get("source") or {}).get("display_name")
            doi = (item.get("doi") or "").replace("https://doi.org/", "") or None
            url = item.get("doi") or item.get("id") or ""
            abstract = _invert_abstract(item.get("abstract_inverted_index"))
            results.append(
                {
                    "title": item.get("display_name") or item.get("title") or "",
                    "abstract": abstract,
                    "authors": [a for a in authors if a],
                    "year": item.get("publication_year"),
                    "venue": venue or "",
                    "citation_count": item.get("cited_by_count"),
                    "doi": doi,
                    "url": url,
                }
            )
        content = {"query": query, "n": len(results), "results": results}
        return ToolResult(
            content=content,
            duration_ms=int((time.monotonic() - t0) * 1000),
            result_bytes=len(str(content)),
        )


def _invert_abstract(index: dict[str, list[int]] | None) -> str:
    if not index:
        return ""
    positions: list[tuple[int, str]] = []
    for word, locs in index.items():
        for loc in locs:
            positions.append((loc, word))
    positions.sort()
    return " ".join(word for _, word in positions)
