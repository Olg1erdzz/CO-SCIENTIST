"""Per-session general and Agent-RL workflow selection."""

import pytest

from co_scientist.agents.supervisor import Supervisor
from co_scientist.storage.repos import sessions


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["general", "agent_rl"])
async def test_workflow_mode_is_saved_per_session(conn, tmp_cfg, mode):
    supervisor = Supervisor(tmp_cfg)
    session = await supervisor._create_session(
        conn, "Research question", None, 300, mode
    )
    stored = await sessions.fetch(conn, session.id)
    assert stored is not None
    assert stored.workflow_mode == mode
    assert stored.config_snapshot["agent_rl"]["enabled"] == (mode == "agent_rl")


@pytest.mark.asyncio
async def test_default_mode_is_general(conn, tmp_cfg):
    session = await Supervisor(tmp_cfg)._create_session(conn, "Question", None, 300)
    assert session.workflow_mode == "general"


@pytest.mark.asyncio
async def test_invalid_mode_is_rejected(conn, tmp_cfg):
    with pytest.raises(ValueError, match="workflow_mode"):
        await Supervisor(tmp_cfg)._create_session(conn, "Question", None, 300, "unknown")
