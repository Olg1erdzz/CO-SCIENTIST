"""Clean session payloads for the production research workspace."""

from __future__ import annotations

import json
from typing import Any

from ..models import CitedPaper
from ..storage import db as db_mod
from ..storage.repos import hypotheses as hyp_repo
from ..storage.repos import literature as lit_repo
from ..storage.repos import reviews as rev_repo
from ..storage.repos import sessions as sess_repo
from ..tools.literature import paper_from_citation
from .protocol import overview_markdown
from .sanitize import render_markdown

STAGE_ORDER = (
    ("planning", "Planning"),
    ("literature", "Literature"),
    ("hypotheses", "Hypotheses"),
    ("review", "Review"),
    ("ranking", "Ranking"),
    ("report", "Report"),
)

_AGENT_STAGE = {
    "supervisor": "planning",
    "generation": "literature",
    "reflection": "review",
    "experimentation": "review",
    "ranking": "ranking",
    "evolution": "hypotheses",
    "proximity": "ranking",
    "metareview": "report",
}


def _artifact_record(cfg: Any, hypothesis: Any) -> dict[str, Any]:
    if not hypothesis.artifact_path:
        return {}
    try:
        path = (cfg.data_dir / hypothesis.artifact_path).resolve()
        path.relative_to(cfg.data_dir.resolve())
        payload = json.loads(path.read_text(encoding="utf-8"))
        record = payload.get("record", payload)
        return record if isinstance(record, dict) else {}
    except (OSError, ValueError, json.JSONDecodeError, AttributeError):
        return {}


def _review_record(cfg: Any, review: Any) -> dict[str, Any]:
    if not review.artifact_path:
        return {}
    try:
        path = (cfg.data_dir / review.artifact_path).resolve()
        path.relative_to(cfg.data_dir.resolve())
        payload = json.loads(path.read_text(encoding="utf-8"))
        record = payload.get("record", payload)
        return record if isinstance(record, dict) else {}
    except (OSError, ValueError, json.JSONDecodeError, AttributeError):
        return {}


def _citations_for(cfg: Any, hypothesis: Any) -> list[dict[str, Any]]:
    papers = list(hypothesis.citations or [])
    if not papers:
        record = _artifact_record(cfg, hypothesis)
        papers = [
            CitedPaper(**paper)
            for paper in record.get("citations", [])
            if isinstance(paper, dict) and paper.get("url") and paper.get("title")
        ]
    out = []
    for paper in papers:
        item = paper_from_citation(paper.model_dump() if hasattr(paper, "model_dump") else paper)
        if item:
            out.append(item)
    return out


def _stage_state(session_status: str, tasks: list[dict[str, Any]], has_report: bool) -> list[dict[str, str]]:
    by_stage: dict[str, list[str]] = {key: [] for key, _ in STAGE_ORDER}
    for task in tasks:
        stage = _AGENT_STAGE.get(task["agent"], "hypotheses")
        by_stage[stage].append(task["status"])
    if has_report:
        by_stage["report"].append("done")

    stages: list[dict[str, str]] = []
    seen_active = False
    for key, label in STAGE_ORDER:
        statuses = by_stage[key]
        if session_status in {"failed", "aborted"} and any(s in {"failed", "dead"} for s in statuses):
            state = "error"
        elif any(s in {"in_progress", "leased", "pending"} for s in statuses):
            state = "active"
            seen_active = True
        elif (
            (statuses and all(s in {"done", "completed", "cancelled"} for s in statuses))
            or (key == "report" and has_report)
            or (session_status == "done" and (statuses or key in {"planning", "report"}))
        ):
            state = "done"
        elif not seen_active and session_status == "running" and not statuses:
            state = "pending"
        else:
            state = "pending"
        stages.append({"id": key, "label": label, "state": state})

    if session_status == "running" and not any(item["state"] == "active" for item in stages):
        for item in stages:
            if item["state"] == "pending":
                item["state"] = "active"
                break
    if session_status == "done":
        for item in stages:
            if item["state"] != "error":
                item["state"] = "done"
    return stages


async def workspace_snapshot(cfg: Any, session_id: str) -> dict[str, Any] | None:
    conn = await db_mod.connect(cfg)
    try:
        session = await sess_repo.fetch(conn, session_id)
        if session is None:
            return None
        hypotheses = await hyp_repo.list_for_session(conn, session_id)
        reviews = await rev_repo.list_for_session(conn, session_id)
        literature = await lit_repo.list_for_session(conn, session_id)
        async with conn.execute(
            "SELECT agent, status, action FROM tasks WHERE session_id=?",
            (session_id,),
        ) as cursor:
            tasks = [dict(row) for row in await cursor.fetchall()]
        async with conn.execute(
            """SELECT hyp_a, hyp_b, winner, rationale, elo_a_after, elo_b_after
                 FROM tournament_matches WHERE session_id=?
                 ORDER BY created_at ASC""",
            (session_id,),
        ) as cursor:
            matches = [dict(row) for row in await cursor.fetchall()]
        async with conn.execute(
            """SELECT payload FROM events
                WHERE session_id=? AND event='session_failed'
                ORDER BY id DESC LIMIT 1""",
            (session_id,),
        ) as cursor:
            fail_row = await cursor.fetchone()
    finally:
        await conn.close()

    review_map: dict[str, list[Any]] = {}
    for review in reviews:
        review_map.setdefault(review.hypothesis_id, []).append(review)

    cited_urls: dict[str, list[str]] = {}
    items: list[dict[str, Any]] = []
    for hypothesis in hypotheses:
        citations = _citations_for(cfg, hypothesis)
        for paper in citations:
            cited_urls.setdefault(paper["url"], []).append(hypothesis.id)
        hyp_reviews = review_map.get(hypothesis.id, [])
        primary = hyp_reviews[0] if hyp_reviews else None
        review_body = primary.body if primary else ""
        if primary and not review_body:
            review_body = str(_review_record(cfg, primary).get("body") or "")
        hyp_matches = []
        for match in matches:
            if hypothesis.id not in (match["hyp_a"], match["hyp_b"]):
                continue
            opponent = match["hyp_b"] if hypothesis.id == match["hyp_a"] else match["hyp_a"]
            won = match["winner"] == ("a" if hypothesis.id == match["hyp_a"] else "b")
            hyp_matches.append({
                "opponent": opponent,
                "outcome": "win" if won else "loss",
                "rationale": match["rationale"] or "",
            })
        items.append({
            "id": hypothesis.id,
            "title": hypothesis.title,
            "summary": hypothesis.summary,
            "body_html": render_markdown(hypothesis.full_text or hypothesis.summary),
            "elo": round(hypothesis.elo or 1200),
            "state": hypothesis.state,
            "origin": hypothesis.created_by,
            "parents": hypothesis.parent_ids,
            "scores": {
                "novelty": primary.scores.novelty if primary else None,
                "correctness": primary.scores.correctness if primary else None,
                "testability": primary.scores.testability if primary else None,
                "feasibility": primary.scores.feasibility if primary else None,
            },
            "verdict": primary.verdict if primary else None,
            "review_html": render_markdown(review_body) if review_body else "",
            "citations": citations,
            "matches": hyp_matches,
        })
    items.sort(key=lambda item: int(item["elo"]), reverse=True)

    papers = {paper["url"]: paper for paper in literature}
    for hypothesis in hypotheses:
        for paper in _citations_for(cfg, hypothesis):
            papers.setdefault(paper["url"], {**paper, "id": paper["url"]})
    literature_out = []
    for paper in papers.values():
        literature_out.append({
            **paper,
            "cited_by": cited_urls.get(paper["url"], []),
        })
    literature_out.sort(key=lambda paper: (paper.get("year") or "", paper.get("title") or ""), reverse=True)

    report_md = overview_markdown(cfg, session)
    error = None
    if fail_row is not None:
        try:
            payload = json.loads(fail_row["payload"]) if isinstance(fail_row["payload"], str) else fail_row["payload"]
            error = (payload or {}).get("error")
        except (TypeError, json.JSONDecodeError):
            error = None

    snap = session.config_snapshot or {}
    llm = snap.get("llm") or {}
    models = snap.get("models") or {}
    return {
        "id": session.id,
        "goal": session.research_goal,
        "objective": session.research_plan.objective,
        "status": session.status,
        "workflow_mode": session.workflow_mode,
        "created_at": session.created_at.isoformat(),
        "updated_at": session.updated_at.isoformat(),
        "budget_usd": session.budget_usd,
        "budget_used_usd": session.budget_used_usd,
        "provider": llm.get("provider"),
        "model": models.get("generation") or models.get("parse_goal"),
        "stages": _stage_state(session.status, tasks, bool(report_md)),
        "hypotheses": items,
        "literature": literature_out,
        "literature_count": len(literature_out),
        "report_md": report_md,
        "report_html": render_markdown(report_md) if report_md else "",
        "error": error,
        "hypothesis_count": len(items),
    }


async def literature_payload(cfg: Any, session_id: str, query: str = "", source: str = "") -> dict[str, Any] | None:
    snapshot = await workspace_snapshot(cfg, session_id)
    if snapshot is None:
        return None
    papers = snapshot["literature"]
    q = query.strip().lower()
    src = source.strip().lower()
    if q:
        papers = [
            paper for paper in papers
            if q in (paper.get("title") or "").lower()
            or q in (paper.get("authors") or "").lower()
            or q in (paper.get("abstract") or "").lower()
            or q in (paper.get("venue") or "").lower()
        ]
    if src:
        papers = [paper for paper in papers if (paper.get("source") or "").lower() == src]
    return {"session_id": session_id, "papers": papers, "total": len(snapshot["literature"])}
