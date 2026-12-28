"""Normalize literature tool results into browseable paper records."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

LITERATURE_TOOLS = frozenset({
    "arxiv_search",
    "pubmed_search",
    "europe_pmc_search",
    "semantic_scholar_search",
    "web_search",
    "web_fetch",
})


def papers_from_tool_result(tool_name: str, content: Any) -> list[dict[str, Any]]:
    """Extract paper-like records from a tool payload."""
    if not isinstance(content, dict) or content.get("error"):
        return []
    papers: list[dict[str, Any]] = []
    if tool_name in {"arxiv_search", "pubmed_search", "europe_pmc_search", "semantic_scholar_search"}:
        for item in content.get("results") or []:
            paper = _from_search_hit(tool_name, item)
            if paper:
                papers.append(paper)
    elif tool_name == "web_search":
        for item in content.get("results") or []:
            paper = _from_web_hit(item)
            if paper:
                papers.append(paper)
    elif tool_name == "web_fetch":
        paper = _from_fetch(content)
        if paper:
            papers.append(paper)
    return papers


def paper_from_citation(citation: dict[str, Any], *, source: str = "citation") -> dict[str, Any] | None:
    url = _clean_url(citation.get("url") or citation.get("abs_url") or citation.get("pdf_url"))
    title = _clean_text(citation.get("title"))
    if not url or not title:
        return None
    return {
        "url": url,
        "title": title,
        "authors": _authors(citation.get("authors")),
        "year": _year(citation.get("year")),
        "venue": _clean_text(citation.get("venue") or citation.get("journal")),
        "source": source,
        "abstract": _clean_text(citation.get("excerpt") or citation.get("abstract") or citation.get("summary")),
        "doi": _clean_text(citation.get("doi")),
        "external_ids": _external_ids(citation, url),
    }


def _from_search_hit(tool_name: str, item: Any) -> dict[str, Any] | None:
    if not isinstance(item, dict):
        return None
    source: str
    venue: Any
    abstract: Any
    if tool_name == "arxiv_search":
        url = _clean_url(item.get("url") or item.get("abs_url") or item.get("pdf_url"))
        source = "arxiv"
        venue = "arXiv"
        abstract = item.get("summary")
    elif tool_name == "pubmed_search":
        url = _clean_url(item.get("url"))
        source = "pubmed"
        venue = item.get("journal")
        abstract = item.get("abstract")
    elif tool_name == "europe_pmc_search":
        url = _clean_url(item.get("url") or item.get("pubmed_url"))
        source = "europe_pmc"
        venue = item.get("journal")
        abstract = item.get("abstract")
    else:
        url = _clean_url(item.get("url") or item.get("openAccessPdf"))
        source = "semantic_scholar"
        venue = item.get("venue")
        abstract = item.get("abstract")
    title = _clean_text(item.get("title"))
    if not url or not title:
        return None
    return {
        "url": url,
        "title": title,
        "authors": _authors(item.get("authors")),
        "year": _year(item.get("year")),
        "venue": _clean_text(venue),
        "source": source,
        "abstract": _clean_text(abstract),
        "doi": _clean_text(item.get("doi")),
        "external_ids": _external_ids(item, url),
        "citation_count": item.get("citationCount") or item.get("citation_count"),
    }


def _from_web_hit(item: Any) -> dict[str, Any] | None:
    if not isinstance(item, dict):
        return None
    url = _clean_url(item.get("url"))
    title = _clean_text(item.get("title"))
    if not url or not title:
        return None
    return {
        "url": url,
        "title": title,
        "authors": "",
        "year": _year(item.get("published_at") or item.get("year")),
        "venue": _host(url),
        "source": "web",
        "abstract": _clean_text(item.get("snippet") or item.get("content")),
        "doi": None,
        "external_ids": _external_ids(item, url),
    }


def _from_fetch(content: dict[str, Any]) -> dict[str, Any] | None:
    url = _clean_url(content.get("url") or content.get("final_url"))
    title = _clean_text(content.get("title")) or _host(url or "")
    if not url:
        return None
    text = _clean_text(content.get("text") or content.get("excerpt") or content.get("content"))
    return {
        "url": url,
        "title": title or url,
        "authors": "",
        "year": None,
        "venue": _host(url),
        "source": "web",
        "abstract": (text or "")[:1200] or None,
        "doi": None,
        "external_ids": _external_ids(content, url),
    }


def _authors(value: Any) -> str:
    if isinstance(value, list):
        names = [_clean_text(item.get("name") if isinstance(item, dict) else item) for item in value]
        return ", ".join(name for name in names if name)
    return _clean_text(value) or ""


def _year(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if len(text) >= 4 and text[:4].isdigit():
        return text[:4]
    return text or None


def _clean_text(value: Any) -> str | None:
    if value is None:
        return None
    text = " ".join(str(value).split())
    return text or None


def _clean_url(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    url = value.strip()
    if url.startswith(("http://", "https://")):
        return url
    return None


def _host(url: str) -> str:
    try:
        return urlparse(url).netloc or url
    except ValueError:
        return url


def _external_ids(item: dict[str, Any], url: str) -> dict[str, str]:
    ids: dict[str, str] = {}
    for key in ("doi", "pmid", "arxiv_id", "paperId", "id"):
        value = item.get(key)
        if isinstance(value, str) and value.strip():
            ids[key] = value.strip()
    if "arxiv.org" in url and "arxiv_id" not in ids:
        ids["arxiv_id"] = url.rstrip("/").rsplit("/", 1)[-1]
    if "pubmed.ncbi.nlm.nih.gov" in url and "pmid" not in ids:
        ids["pmid"] = url.rstrip("/").rsplit("/", 1)[-1]
    return ids
