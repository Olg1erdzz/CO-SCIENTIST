"""Render serializable demo snapshots for the Phase 2 local view controller."""

from __future__ import annotations

import json
from typing import Any

from .demo_data import REFERENCES


def workbench_payload(snapshots: list[dict[str, Any]]) -> str:
    """Keep citation metadata with each domain, without duplicating hypotheses."""
    payload = {
        snapshot["id"]: {
            **snapshot,
            "references": {
                reference["id"]: reference for reference in REFERENCES[snapshot["id"]]
            },
        }
        for snapshot in snapshots
    }
    return json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c")
