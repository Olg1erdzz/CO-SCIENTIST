"""Integrity checks for Phase 2's explicit static research snapshots."""

import json

import pytest

from co_scientist.web.demo_data import SNAPSHOTS, demo_snapshots, get_snapshot
from co_scientist.web.serialization import workbench_payload


@pytest.mark.parametrize("domain", ["agent_rl", "recsys", "embodied"])
def test_each_domain_has_complete_linked_research_data(domain: str) -> None:
    snapshot = get_snapshot(domain)
    hypotheses = snapshot["hypotheses"]

    assert len(hypotheses) == 6
    assert {item["id"] for item in hypotheses} == {f"H-{index:02d}" for index in range(1, 7)}
    assert {item["state"] for item in hypotheses} == {"active", "evolved", "pruned"}
    assert next(item for item in hypotheses if item["id"] == "H-04")["parents"] == ["H-02", "H-05"]
    assert any(item["origin"] == "Mutated" for item in hypotheses)
    assert any(item["state"] == "pruned" for item in hypotheses)

    payload = workbench_payload(demo_snapshots())
    references = json.loads(payload)[domain]["references"]
    for item in hypotheses:
        assert item["mechanism"]
        assert len(item["strengths"]) >= 1
        assert len(item["flaws"]) >= 2
        assert item["experiment"]
        assert len(item["matchups"]) == 2
        assert item["citations"]
        for reference_id in item["citations"]:
            reference = references[reference_id]
            assert reference["url"].startswith("https://arxiv.org/abs/")
            assert reference["note"]
        for match in item["matchups"]:
            assert any(opponent["id"] == match["opponent"] for opponent in hypotheses)


def test_snapshots_are_independent_and_contain_all_domains() -> None:
    snapshots = demo_snapshots()
    assert [snapshot["id"] for snapshot in snapshots] == ["agent_rl", "recsys", "embodied"]
    first = get_snapshot()
    first["hypotheses"][0]["title"] = "changed"
    assert get_snapshot()["hypotheses"][0]["title"] != "changed"


def test_snapshot_ratings_and_win_records_are_well_formed() -> None:
    for snapshot in SNAPSHOTS.values():
        for item in snapshot["hypotheses"]:
            assert 0 < item["elo"] < 3000
            assert item["wins"] >= 0 and item["losses"] >= 0
            assert 0 <= item["novelty"] <= 100
            assert 0 <= item["feasibility"] <= 100
