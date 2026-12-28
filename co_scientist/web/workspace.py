"""Product workspace snapshot assembled from persisted research artifacts."""

from __future__ import annotations

import json
from typing import Any

from ..config import Config
from ..models import CitedPaper, Review
from ..storage import db as db_mod
from ..storage.repos import hypotheses as hyp_repo
from ..storage.repos import papers as papers_repo
from ..storage.repos import reviews as rev_repo
from ..storage.repos import sessions as sess_repo
from .protocol import overview_markdown
from .sanitize import render_markdown

STAGES = ("planning", "literature", "hypotheses", "review", "ranking", "report")


def infer_stage(session: Any, *, n_papers: int, n_hyps: int, n_reviews: int, n_matches: int) -> str:
    if session.final_overview or session.status == "done":
        return "report"
    stored = None
    try:
        stored = session.config_snapshot.get("stage")
    except Exception:
        stored = None
    if n_matches:
        return "ranking"
    if n_reviews:
        return "review"
    if n_hyps:
        return "hypotheses"
    if n_papers:
        return "literature"
    return stored or "planning"


def _score(value: float | None) -> int:
    if value is None:
        return 0
    if value <= 1:
        return round(value * 100)
    return round(value)


def _split_sections(full_text: str, summary: str) -> dict[str, str]:
    text = full_text or summary or ""
    sections = {"statement": summary or "", "mechanism": "", "experiment": "", "novelty": ""}
    current = "mechanism"
    buckets: dict[str, list[str]] = {"mechanism": [], "experiment": [], "novelty": [], "statement": []}
    for line in text.splitlines():
        heading = line.strip().lower()
        if heading.startswith("# ") and not sections["statement"]:
            continue
        if "hypothesis" in heading and heading.startswith("**"):
            sections["statement"] = line.split(".**", 1)[-1].strip() or sections["statement"]
            continue
        if heading.startswith("## mechanism") or heading.startswith("## 机制"):
            current = "mechanism"
            continue
        if heading.startswith("## anticipated") or heading.startswith("## experiment") or heading.startswith("## 实验"):
            current = "experiment"
            continue
        if heading.startswith("## novelty") or heading.startswith("## 新颖"):
            current = "novelty"
            continue
        if heading.startswith("## citation") or heading.startswith("## 文献"):
            current = "citations"
            continue
        if current in buckets:
            buckets[current].append(line)
    for key in ("mechanism", "experiment", "novelty"):
        joined = "\n".join(buckets[key]).strip()
        if joined:
            sections[key] = joined
    if not sections["mechanism"]:
        sections["mechanism"] = text
    if not sections["experiment"]:
        sections["experiment"] = sections["novelty"] or summary
    return sections


async def workspace_snapshot(cfg: Config, session_id: str) -> dict[str, Any] | None:
    conn = await db_mod.connect(cfg)
    try:
        session = await sess_repo.fetch(conn, session_id)
        if session is None:
            return None
        hypotheses = await hyp_repo.list_for_session(conn, session_id)
        reviews = await rev_repo.list_for_session(conn, session_id)
        papers = await papers_repo.list_for_session(conn, session_id)
        review_map: dict[str, list[Review]] = {}
        for review in reviews:
            review_map.setdefault(review.hypothesis_id, []).append(review)
        async with conn.execute(
            "SELECT COUNT(*) AS n FROM tournament_matches WHERE session_id=?", (session_id,)
        ) as cur:
            match_row = await cur.fetchone()
            n_matches = int(match_row["n"] if match_row else 0)
        async with conn.execute("SELECT * FROM sessions WHERE id=?", (session_id,)) as cur:
            raw = await cur.fetchone()
        paper_by_url = {p["url"]: p for p in papers}
        ranked = sorted(hypotheses, key=lambda h: (-(h.elo or 0), h.created_at))
        items = []
        for index, hypothesis in enumerate(ranked, start=1):
            citations = []
            artifact_citations = _artifact_citations(cfg, hypothesis)
            for paper in artifact_citations:
                stored = paper_by_url.get(paper.url)
                citations.append(
                    {
                        "id": stored["id"] if stored else paper.url,
                        "title": paper.title or (stored["title"] if stored else paper.url),
                        "url": paper.url,
                        "year": paper.year or (stored["year"] if stored else None),
                    }
                )
            hyp_reviews = review_map.get(hypothesis.id, [])
            primary = hyp_reviews[0] if hyp_reviews else None
            sections = _split_sections(hypothesis.full_text, hypothesis.summary)
            items.append(
                {
                    "id": hypothesis.id,
                    "rank": index,
                    "title": hypothesis.title,
                    "statement": sections["statement"] or hypothesis.summary,
                    "summary": hypothesis.summary,
                    "elo": round(hypothesis.elo or 1200),
                    "novelty": _score(primary.scores.novelty if primary else None),
                    "feasibility": _score(primary.scores.feasibility if primary else None),
                    "grounding": _score(primary.scores.correctness if primary else None),
                    "mechanism": sections["mechanism"],
                    "experiment": sections["experiment"],
                    "review": primary.body if primary else "",
                    "review_html": render_markdown(primary.body) if primary else "",
                    "verdict": primary.verdict if primary else None,
                    "citations": citations,
                    "full_text": hypothesis.full_text,
                    "full_html": render_markdown(hypothesis.full_text or hypothesis.summary),
                    "state": hypothesis.state,
                    "matches_played": hypothesis.matches_played,
                }
            )
        report_md = overview_markdown(cfg, session)
        n_papers = len(papers)
        stage = infer_stage(
            session,
            n_papers=n_papers,
            n_hyps=len(items),
            n_reviews=len(reviews),
            n_matches=n_matches,
        )
        title = None
        language = "zh"
        pinned = False
        provider = None
        model = None
        if raw is not None:
            keys = raw.keys()
            title = raw["title"] if "title" in keys else None
            language = raw["language"] if "language" in keys and raw["language"] else "zh"
            pinned = bool(raw["pinned"]) if "pinned" in keys else False
            provider = raw["provider"] if "provider" in keys else None
            model = raw["model"] if "model" in keys else None
        return {
            "id": session.id,
            "title": title or session.research_goal,
            "goal": session.research_goal,
            "objective": session.research_plan.objective,
            "status": session.status,
            "stage": stage,
            "language": language,
            "pinned": pinned,
            "provider": provider,
            "model": model,
            "created_at": session.created_at.isoformat(),
            "updated_at": session.updated_at.isoformat(),
            "n_papers": n_papers,
            "n_hypotheses": len(items),
            "top_elo": items[0]["elo"] if items else None,
            "hypotheses": items,
            "papers": papers,
            "report_markdown": report_md,
            "report_html": render_markdown(report_md) if report_md else "",
        }
    finally:
        await conn.close()


def _artifact_citations(cfg: Config, hypothesis: Any) -> list[CitedPaper]:
    if hypothesis.citations:
        return list(hypothesis.citations)
    if not hypothesis.artifact_path:
        return []
    try:
        path = (cfg.data_dir / hypothesis.artifact_path).resolve()
        path.relative_to(cfg.data_dir.resolve())
        record = json.loads(path.read_text(encoding="utf-8")).get("record", {})
        papers = []
        for citation in record.get("citations", []):
            if citation.get("url"):
                papers.append(
                    CitedPaper(
                        title=citation.get("title") or citation["url"],
                        url=citation["url"],
                        excerpt=citation.get("excerpt"),
                        doi=citation.get("doi"),
                        year=citation.get("year"),
                    )
                )
        return papers
    except (OSError, ValueError, json.JSONDecodeError, AttributeError):
        return []
