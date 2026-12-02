"""NBU endpoint/model settings sourced from pi, used by Co-Scientist itself.

pi is not involved in execution. Only its provider configuration is read.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from .config import Config


def load_nbu_config(path: Path | None = None) -> dict[str, Any]:
    config_path = path or Path(os.environ.get("PI_MODELS_CONFIG", Path.home() / ".pi/agent/models.json"))
    try:
        provider = json.loads(config_path.read_text())["providers"]["nbu"]
        key = next(provider[k] for k in ("apiKey", "api_key", "key", "token") if provider.get(k))
        return {"base_url": provider["baseUrl"], "api_key": key}
    except (OSError, KeyError, TypeError, json.JSONDecodeError, StopIteration) as exc:
        raise RuntimeError(f"Cannot load NBU provider configuration from {config_path}") from exc


def configure_nbu(cfg: Config, *, path: Path | None = None) -> Config:
    """Use pi's NBU endpoint configuration, without exposing its credential."""
    nbu = load_nbu_config(path)
    cfg = cfg.model_copy(deep=True)
    cfg.llm.provider = "openai_compatible"
    cfg.llm.openai.base_url = nbu["base_url"]
    cfg.secrets.OPENAI_API_KEY = os.environ.get("NBU_API_KEY") or nbu["api_key"]
    cfg.embeddings.provider = "hash"
    return cfg
