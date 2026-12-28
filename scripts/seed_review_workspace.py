"""Seed a review account with completed academic runs and real literature."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime

from co_scientist import ids
from co_scientist.auth.passwords import hash_password
from co_scientist.config import load_config
from co_scientist.literature import harvest_literature
from co_scientist.models import Hypothesis, ResearchPlan, Review, ReviewScores, Session
from co_scientist.storage import db as db_mod
from co_scientist.storage.artifacts import write_json, write_text
from co_scientist.storage.repos import hypotheses as hyp_repo
from co_scientist.storage.repos import papers as papers_repo
from co_scientist.storage.repos import reviews as rev_repo
from co_scientist.storage.repos import sessions as sess_repo
from co_scientist.storage.repos import users as users_repo

EMAIL = "scholar@lab.edu"
PASSWORD = "research-workbench"


ZH_HYPS = [
    {
        "title": "过程奖励应在工具返回后立即结算",
        "statement": "长程工具调用智能体的信用分配，应在每次工具返回后用可验证的中间状态结算，而不是只在终局成功时回传奖励。",
        "mechanism": "若奖励仅依赖最终任务成功，中间错误会被后续偶然成功掩盖。对每次检索、计算或代码执行给出可核对的过程分数，可以把梯度分配到真正改变信念状态的步骤。",
        "experiment": "在同一工具预算下比较终局奖励与逐步可验证奖励；主指标为未见任务成功率与错误步骤定位准确率，至少三个随机种子。",
        "review": "该假设可检验，且与过程监督文献一致。需要排除更强基座模型本身带来的增益。",
        "elo": 1286,
        "novelty": 0.78,
        "feasibility": 0.84,
        "grounding": 0.81,
    },
    {
        "title": "失败轨迹课程比成功示范更能校准价值函数",
        "statement": "用经过验证的失败轨迹做课程学习，比只模仿成功示范更能降低价值函数对捷径特征的依赖。",
        "mechanism": "成功示范往往混入环境偶然性。失败轨迹暴露了无效工具选择与错误中间状态，迫使排序器学习哪些步骤真正导致失败。",
        "experiment": "固定模型与工具集，比较成功示范、失败课程与混合课程；报告校准误差与分布外任务表现。",
        "review": "机制清楚，但失败标签必须来自可执行检查，否则会引入标注噪声。",
        "elo": 1241,
        "novelty": 0.73,
        "feasibility": 0.8,
        "grounding": 0.76,
    },
    {
        "title": "检索证据应进入成对辩论而非只进入生成提示",
        "statement": "文献证据若只用于生成假设、不进入 Elo 成对比较，排序会被文风而非证据质量主导。",
        "mechanism": "成对评审若看不到引用片段，模型更容易奖励流畅陈述。把同一组可核对摘录同时提供给双方，能把比较锚定在证据上。",
        "experiment": "同一假设池分别在有/无证据条件下进行锦标赛，比较排名相关与人工评审一致性。",
        "review": "实验设计干净。需控制摘录长度，避免评审只比较引用数量。",
        "elo": 1198,
        "novelty": 0.7,
        "feasibility": 0.77,
        "grounding": 0.74,
    },
]

EN_HYPS = [
    {
        "title": "Chromatin accessibility gates base-editor off-target risk",
        "statement": "The off-target spectrum of cytosine and adenine base editors is gated by chromatin accessibility at candidate genomic sites, not by sequence motif alone.",
        "mechanism": "Cas binding is constrained by nucleosome occupancy. Sequence-similar sites in closed chromatin remain inaccessible, so accessibility-aware models should outperform motif-only predictors.",
        "experiment": "Train matched predictors with and without ATAC-seq features on published GUIDE-seq / CHANGE-seq maps; evaluate AUPRC on held-out cell types.",
        "review": "A clear, falsifiable claim. Cell-type transfer is the critical test; motif leakage must be controlled.",
        "elo": 1312,
        "novelty": 0.82,
        "feasibility": 0.79,
        "grounding": 0.85,
    },
    {
        "title": "Editor expression timing changes the accessible target set",
        "statement": "Transient versus constitutive base-editor expression changes which off-target sites are reachable because chromatin state is cell-cycle dependent.",
        "mechanism": "Replication and transcription remodel local accessibility. A short editing window samples a different accessible genome than prolonged expression.",
        "experiment": "Deliver the same editor by RNP versus integrating vector, then compare off-target profiles in synchronized cells.",
        "review": "Interesting temporal hypothesis. Delivery chemistry is a confounder and needs matched controls.",
        "elo": 1234,
        "novelty": 0.8,
        "feasibility": 0.68,
        "grounding": 0.72,
    },
    {
        "title": "Mismatch tolerance is locus-specific after chromatin correction",
        "statement": "After conditioning on accessibility, residual off-target activity is explained by position-specific mismatch tolerance rather than a global edit threshold.",
        "mechanism": "R-loop stability varies with mismatch position. Accessibility determines whether binding occurs; local thermodynamics then determine whether editing proceeds.",
        "experiment": "Fit a hierarchical model with accessibility first and positional mismatch features second; test whether the second stage still improves prediction.",
        "review": "The two-stage framing is useful. Needs a pre-registered feature split to avoid overfitting.",
        "elo": 1188,
        "novelty": 0.69,
        "feasibility": 0.74,
        "grounding": 0.77,
    },
]


async def _ensure_user(conn) -> str:
    row = await users_repo.fetch_user_by_email(conn, EMAIL)
    if row:
        return row["id"]
    uid = ids.user_id()
    await users_repo.insert_user(
        conn,
        user_id=uid,
        email=EMAIL,
        password_hash=hash_password(PASSWORD),
        display_name="Scholar",
    )
    return uid


async def _seed_run(
    cfg, conn, user_id: str, *, goal: str, language: str, hyps: list[dict], title: str, literature_query: str
) -> str:
    now = datetime.now(UTC)
    session = Session(
        id=ids.session_id(),
        created_at=now,
        updated_at=now,
        status="done",
        research_goal=goal,
        research_plan=ResearchPlan(objective=goal),
        config_snapshot={"ui_language": language},
        budget_tokens=1000,
        budget_usd=5,
    )
    await sess_repo.insert(conn, session)
    await sess_repo.attach_owner(
        conn,
        session.id,
        user_id=user_id,
        title=title,
        language=language,
        provider="openrouter",
        model="anthropic/claude-sonnet-4.6",
        literature_sources=["arxiv", "pubmed", "europe_pmc", "openalex", "semantic_scholar"],
    )
    await harvest_literature(cfg, conn, session_id=session.id, query=literature_query, per_source=5)
    papers = await papers_repo.list_for_session(conn, session.id)
    for index, item in enumerate(hyps):
        cited = papers[index : index + 3] or papers[:2]
        citations = [{"title": p["title"], "url": p["url"], "year": p["year"], "excerpt": (p.get("abstract") or "")[:240]} for p in cited]
        hid = ids.hypothesis_id(session.id, "generation/literature", item["statement"])
        full_text = (
            f"# {item['title']}\n\n**Hypothesis.** {item['statement']}\n\n"
            f"## Mechanism\n{item['mechanism']}\n\n## Anticipated outcomes\n{item['experiment']}\n"
        )
        artifact = await write_json(cfg, session.id, "hypotheses", hid, {"record": {"citations": citations, "statement": item["statement"]}})
        await hyp_repo.insert(
            conn,
            Hypothesis(
                id=hid,
                session_id=session.id,
                created_at=now,
                created_by="generation",
                strategy="literature",
                title=item["title"],
                summary=item["statement"],
                full_text=full_text,
                artifact_path=artifact,
                elo=item["elo"],
                matches_played=4,
                state="in_tournament",
            ),
        )
        review_id = ids.review_id(hid, "full", 0)
        review_path = await write_text(cfg, session.id, "reviews", review_id, ".md", item["review"])
        await rev_repo.insert(
            conn,
            Review(
                id=review_id,
                hypothesis_id=hid,
                session_id=session.id,
                created_at=now,
                kind="full",
                verdict="neutral",
                scores=ReviewScores(
                    novelty=item["novelty"],
                    correctness=item["grounding"],
                    testability=item["feasibility"],
                    feasibility=item["feasibility"],
                ),
                body=item["review"],
                artifact_path=review_path,
            ),
        )
    report = _report(goal, language, hyps, papers)
    rel = await write_text(cfg, session.id, "final", "overview", ".md", report)
    await sess_repo.set_final_overview(conn, session.id, rel)
    await sess_repo.set_stage(conn, session.id, "report")
    return session.id


def _report(goal: str, language: str, hyps: list[dict], papers: list[dict]) -> str:
    if language == "zh":
        lines = [f"# {goal}", "", "## 结论", "", hyps[0]["statement"], "", "## 排序假设", ""]
        for i, hyp in enumerate(hyps, 1):
            lines += [f"### {i}. {hyp['title']}", "", hyp["mechanism"], ""]
        lines += ["## 文献", ""]
        for paper in papers[:8]:
            lines.append(f"- {paper['title']} ({paper.get('year') or 'n.d.'})")
        return "\n".join(lines)
    lines = [f"# {goal}", "", "## Findings", "", hyps[0]["statement"], "", "## Ranked hypotheses", ""]
    for i, hyp in enumerate(hyps, 1):
        lines += [f"### {i}. {hyp['title']}", "", hyp["mechanism"], ""]
    lines += ["## Literature", ""]
    for paper in papers[:8]:
        lines.append(f"- {paper['title']} ({paper.get('year') or 'n.d.'})")
    return "\n".join(lines)


async def main() -> None:
    cfg = load_config()
    await db_mod.init_db(cfg)
    conn = await db_mod.connect(cfg)
    try:
        user_id = await _ensure_user(conn)
        existing = await sess_repo.list_for_user(conn, user_id)
        for row in existing:
            await sess_repo.delete_session(conn, row["id"])
        zh = await _seed_run(
            cfg, conn, user_id,
            goal="过程奖励模型如何改进长程工具调用智能体的信用分配？",
            language="zh",
            hyps=ZH_HYPS,
            title="过程奖励与工具调用信用分配",
            literature_query="process reward models step-by-step verification tool-using language agents",
        )
        en = await _seed_run(
            cfg, conn, user_id,
            goal="Can chromatin accessibility predict the off-target spectrum of base editors?",
            language="en",
            hyps=EN_HYPS,
            title="Chromatin accessibility and base-editor off-targets",
            literature_query="chromatin accessibility base editor off-target CRISPR",
        )
        print(json.dumps({"user": EMAIL, "password": PASSWORD, "runs": [zh, en]}, ensure_ascii=False))
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
