"""Database-backed snapshots and the versioned workbench SSE protocol.

The five public event types are agent_status, hypothesis_created,
matchup_result, meta_review_chunk and raw_log. Existing supervisor events stay
unchanged for CLI/API compatibility; this module translates them at the edge.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from ..models import CitedPaper
from ..orchestrator.events import Event
from ..storage import db as db_mod
from ..storage.repos import hypotheses as hyp_repo
from ..storage.repos import reviews as rev_repo
from ..storage.repos import sessions as sess_repo

PROTOCOL_VERSION = 1
STANDARD_EVENTS = (
    "agent_status", "hypothesis_created", "matchup_result", "meta_review_chunk", "raw_log",
)
_STATE_MAP = {
    "draft": "active", "reviewed": "active", "in_tournament": "active",
    "pinned": "active", "rejected": "pruned", "quarantined": "pruned", "retired": "pruned",
}


def _number(value: float | None, default: int = 0) -> int:
    return default if value is None else round(value * 100)


def _signed_delta(value: int) -> str:
    return f"{value:+d}"


def _artifact_citations(cfg: Any, hypothesis: Any) -> list[dict[str, Any]]:
    if not hypothesis.artifact_path:
        return []
    try:
        path = (cfg.data_dir / hypothesis.artifact_path).resolve()
        path.relative_to(cfg.data_dir.resolve())
        record = json.loads(path.read_text(encoding="utf-8")).get("record", {})
        return [citation for citation in record.get("citations", []) if citation.get("url")]
    except (OSError, ValueError, json.JSONDecodeError, AttributeError):
        return []


def _origin(hypothesis: Any) -> str:
    if hypothesis.created_by == "evolution":
        return "Crossover" if len(hypothesis.parent_ids) > 1 else "Mutated"
    return "Seed"


def _citation(paper: Any, index: int) -> dict[str, Any]:
    return {
        "id": f"R-{index:02d}", "title": paper.title, "authors": "External literature",
        "year": str(paper.year or "n.d."), "venue": "Source",
        "url": paper.url, "identifier": paper.doi or paper.url,
        "note": paper.excerpt or "Open the source to verify this citation.",
    }


async def session_snapshot(cfg: Any, session_id: str) -> dict[str, Any] | None:
    """Serialize persisted session artifacts without any demo fallbacks."""
    conn = await db_mod.connect(cfg)
    try:
        session = await sess_repo.fetch(conn, session_id)
        if session is None:
            return None
        hypotheses = await hyp_repo.list_for_session(conn, session_id)
        reviews = await rev_repo.list_for_session(conn, session_id)
        review_map: dict[str, list[Any]] = {}
        for review in reviews:
            review_map.setdefault(review.hypothesis_id, []).append(review)
        async with conn.execute(
            """SELECT * FROM tournament_matches WHERE session_id=?
               ORDER BY created_at ASC""", (session_id,),
        ) as cursor:
            matches = [dict(row) for row in await cursor.fetchall()]
        async with conn.execute(
            "SELECT agent, status, action FROM tasks WHERE session_id=?", (session_id,),
        ) as cursor:
            tasks = [dict(row) for row in await cursor.fetchall()]

        references: dict[str, dict[str, Any]] = {}
        items: list[dict[str, Any]] = []
        for hypothesis in sorted(hypotheses, key=lambda item: item.created_at):
            citation_ids: list[str] = []
            papers = hypothesis.citations or [
                CitedPaper(**paper) for paper in _artifact_citations(cfg, hypothesis)
            ]
            for paper in papers:
                key = paper.url
                reference_id = references.get(key, {}).get("id")
                if not reference_id:
                    reference_id = f"R-{len(references) + 1:02d}"
                    references[key] = _citation(paper, len(references) + 1)
                citation_ids.append(reference_id)
            item_matches = []
            for match in matches:
                if hypothesis.id not in (match["hyp_a"], match["hyp_b"]):
                    continue
                is_a = hypothesis.id == match["hyp_a"]
                won = match["winner"] == ("a" if is_a else "b")
                before = match["elo_a_before"] if is_a else match["elo_b_before"]
                after = match["elo_a_after"] if is_a else match["elo_b_after"]
                item_matches.append({
                    "id": match["id"],
                    "opponent": match["hyp_b"] if is_a else match["hyp_a"],
                    "outcome": "WIN" if won else "LOSS",
                    "delta": _signed_delta(round((after or before) - before)),
                    "rationale": match["rationale"] or "No ranking rationale recorded.",
                })
            review = review_map.get(hypothesis.id, [])
            primary = review[0] if review else None
            items.append({
                "id": hypothesis.id, "title": hypothesis.title,
                "summary": hypothesis.summary, "elo": round(hypothesis.elo or 1200),
                "wins": sum(match["outcome"] == "WIN" for match in item_matches),
                "losses": sum(match["outcome"] == "LOSS" for match in item_matches),
                "novelty": _number(primary.scores.novelty if primary else None),
                "feasibility": _number(primary.scores.feasibility if primary else None),
                "grounding": _number(primary.scores.correctness if primary else None),
                "state": _STATE_MAP[hypothesis.state], "origin": _origin(hypothesis),
                "parents": hypothesis.parent_ids,
                "mechanism": hypothesis.full_text or hypothesis.summary,
                "strengths": [f"Recorded review verdict: {item.verdict}." for item in review if item.verdict],
                "flaws": [item.body for item in review if item.verdict in {"disproved", "missing_piece"}],
                "experiment": "See the persisted reflection review and proposed research plan; no experiment result is implied.",
                "citations": citation_ids, "matchups": item_matches,
            })
        agents = []
        for name in ("generation", "reflection", "ranking", "evolution", "proximity", "metareview"):
            own = [task for task in tasks if task["agent"] == name]
            status = "running" if any(task["status"] == "in_progress" for task in own) else "idle"
            if own and all(task["status"] in {"completed", "failed", "cancelled"} for task in own):
                status = "complete"
            agents.append({"name": name, "status": status, "task_count": len(own)})
        return {
            "id": session.id, "short": f"SESSION {session.id[-8:].upper()}",
            "label": session.research_goal, "title": session.research_goal,
            "goal": session.research_plan.objective,
            "status": session.status, "mode": "live", "references": references,
            "hypotheses": items, "agents": agents,
            "report": session.final_overview,
            "weights": _mean_scores(items),
        }
    finally:
        await conn.close()


def _mean_scores(items: list[dict[str, Any]]) -> dict[str, float]:
    """Mean reflection scores per attribute across scored hypotheses (0..1).

    Live sessions have no configured metric weights, so the brief shows the
    observed score distribution instead of an invented constant. Unscored
    hypotheses are serialized as 0 and excluded.
    """
    means: dict[str, float] = {}
    for label, key in (("NOVELTY", "novelty"), ("GROUNDING", "grounding"), ("FEASIBILITY", "feasibility")):
        values = [item[key] for item in items if item[key]]
        means[label] = round(sum(values) / len(values) / 100, 2) if values else 0.0
    return means


def overview_markdown(cfg: Any, session: Any) -> str | None:
    """Resolve a persisted report while preventing data-dir path traversal."""
    if not session.final_overview:
        return None
    base = cfg.data_dir.resolve()
    try:
        path = (cfg.data_dir / session.final_overview).resolve()
        path.relative_to(base)
        if path.is_file():
            return path.read_text(encoding="utf-8")
    except (OSError, ValueError):
        return None
    return None


def _event_id(event: Event, sequence: int) -> str:
    return f"{event.ts_ms}:{sequence}"


def _envelope(event: Event, name: str, payload: dict[str, Any], sequence: int) -> dict[str, Any]:
    return {
        "id": _event_id(event, sequence), "event": name,
        "data": json.dumps({
            "v": PROTOCOL_VERSION, "type": name, "session_id": event.session_id,
            "ts": event.ts_ms, "payload": payload,
        }, ensure_ascii=False, default=str),
    }


def _log(event: Event, agent: str, message: str, sequence: int) -> dict[str, Any]:
    return _envelope(event, "raw_log", {"agent": agent, "message": message}, sequence)


def adapt_event(event: Event) -> list[dict[str, Any]]:
    """Translate native events; unknown event types remain inspectable as logs."""
    name, payload = event.name, event.payload
    if name in STANDARD_EVENTS:
        return [_envelope(event, name, payload, 0)]
    if name == "hypothesis_created":
        return [_envelope(event, name, {
            "hypothesis_ids": payload.get("hypothesis_ids", []), **payload,
        }, 0)]
    if name == "task_started":
        agent = payload.get("agent", "supervisor")
        return [
            _envelope(event, "agent_status", {"agent": agent, "status": "running", **payload}, 0),
            _log(event, agent, f"{payload.get('action', 'task')} started", 1),
        ]
    if name == "task_completed":
        agent = payload.get("agent", "supervisor")
        return [
            _envelope(event, "agent_status", {"agent": agent, "status": "complete", **payload}, 0),
            _log(event, agent, f"{payload.get('kind', 'task')} completed", 1),
        ]
    if name == "task_failed":
        return [_log(event, payload.get("agent", "supervisor"), f"Task failed: {payload.get('err', 'unknown error')}", 0)]
    if name == "tournament_match_complete":
        return [_envelope(event, "matchup_result", payload, 0), _log(event, "ranking", "Pairwise matchup committed", 1)]
    if name == "review_completed":
        return [_log(event, "reflection", "Reflection review persisted; refresh hypothesis evidence", 0)]
    if name == "final_overview_generated":
        return [
            _envelope(event, "meta_review_chunk", {"final": True, **payload}, 0),
            _log(event, "metareview", "Final research overview generated", 1),
        ]
    if name == "session_done":
        return [_envelope(event, "agent_status", {"agent": "supervisor", "status": "complete", **payload}, 0)]
    if name == "session_failed":
        message = payload.get("error", "Research execution failed")
        return [
            _envelope(event, "agent_status", {"agent": "supervisor", "status": "error", **payload}, 0),
            _log(event, "supervisor", f"Research failed: {message}", 1),
        ]
    return [_log(event, "supervisor", f"{name}: {json.dumps(payload, ensure_ascii=False, default=str)}", 0)]


def history_events(rows: list[dict[str, Any]], after: str | None = None) -> list[dict[str, Any]]:
    """Replay in chronological order with deterministic cursor filtering."""
    output = []
    for row in reversed(rows):
        try:
            timestamp = int(row["ts"]) if isinstance(row["ts"], int) else int(datetime.fromisoformat(row["ts"]).timestamp() * 1000)
        except (TypeError, ValueError):
            timestamp = 0
        raw_payload = row["payload"]
        payload = json.loads(raw_payload) if isinstance(raw_payload, str) else raw_payload
        event = Event(name=row["event"], session_id=row["session_id"], payload=payload, ts_ms=timestamp)
        for item in adapt_event(event):
            item["id"] = f"{row['id']}:{item['id'].split(':', 1)[1]}"
            output.append(item)
    if after:
        cursor = int(after.split(":", 1)[0])
        output = [item for item in output if int(item["id"].split(":", 1)[0]) > cursor]
    return output
