"""Experimentation agent: Agent-RL experiment design and real-result review."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import jsonschema

from .. import ids
from ..llm.routing import route
from ..llm.types import AgentCallSpec, CachedBlock, CallContext
from ..models import Task, TaskResult
from ..safety.quoting import quote_hypothesis
from ..storage.artifacts import write_json
from ..storage.repos import hypotheses as hyp_repo
from .base import BaseAgent
from .schemas import RECORD_EXPERIMENT_TOOL, RECORD_RESULT_ASSESSMENT_TOOL

GUIDANCE = """Design a minimal falsifiable Agent/LLM-RL experiment. Specify the single
intervention, matched baseline, fixed model/data/environment/rollout budget,
reward granularity, controls, at least three seeds where feasible, held-out
metrics, compute budget, and explicit support/refutation criteria. Include
reward-hacking and credit-assignment confounds. This is only a plan: never
claim an experiment was run or invent measurements.
"""


class ExperimentationAgent(BaseAgent):
    name = "experimentation"

    async def execute(self, task: Task) -> TaskResult:
        if not task.target_id:
            raise ValueError("Experimentation requires hypothesis target_id")
        h = await hyp_repo.fetch(self.deps.db, task.target_id)
        if h is None:
            raise RuntimeError(f"hypothesis {task.target_id} missing")
        if task.action == "DesignExperiment":
            schema, tool = RECORD_EXPERIMENT_TOOL, "record_experiment"
            guidance = GUIDANCE
            kind, artifact_type = "experiment_designed", "experiment"
        elif task.action == "ValidateResults":
            path = self._result_path(task.payload.get("result_path"))
            schema, tool = RECORD_RESULT_ASSESSMENT_TOOL, "record_result_assessment"
            guidance = (
                "Assess these real experimental observations against the hypothesis. "
                "Return supports, refutes, or inconclusive; report missing controls, seeds, "
                "and statistical limitations. Observations:\n" + path.read_text()
            )
            kind, artifact_type = "results_validated", "result_assessment"
        else:
            raise ValueError(f"unsupported action: {task.action}")
        record = await self._call(task, h.full_text, h.id, guidance, schema, tool)
        path = await write_json(
            self.deps.cfg, task.session_id, artifact_type, ids.task_id(),
            {"hypothesis_id": h.id, "record": record},
        )
        return TaskResult(kind=kind, hypothesis_ids=[h.id], extra={"artifact_path": str(path)})

    async def _call(
        self, task: Task, hypothesis: str, hid: str, guidance: str,
        schema: dict[str, Any], tool: str,
    ) -> dict[str, Any]:
        spec = AgentCallSpec(
            route=route(self.deps.cfg, "experimentation", None),
            system_blocks=[CachedBlock(self._system_prompt_header(), cache=True)],
            user_blocks=[CachedBlock(guidance + "\n" + quote_hypothesis(hypothesis, id_=hid), cache=False)],
            tools=[schema], tool_choice={"type": "tool", "name": tool}, max_output_tokens=4096,
        )
        response = await self.deps.llm.call(spec, CallContext(
            session_id=task.session_id, task_id=task.id,
            agent=self.name, action=task.action, mode="agent_rl",
        ))
        record = self._final_tool_use(response, tool)
        if record is None:
            raise RuntimeError(f"Experimentation did not call {tool}")
        jsonschema.Draft202012Validator(schema["input_schema"]).validate(record)
        return record

    @staticmethod
    def _result_path(value: Any) -> Path:
        if not value:
            raise ValueError("ValidateResults requires payload.result_path")
        path = Path(value).expanduser().resolve()
        if not path.is_file() or path.stat().st_size > 10_000_000:
            raise ValueError("result_path must be an existing JSON file smaller than 10 MB")
        try:
            json.loads(path.read_text())
        except json.JSONDecodeError as exc:
            raise ValueError("result_path must contain valid JSON") from exc
        return path
