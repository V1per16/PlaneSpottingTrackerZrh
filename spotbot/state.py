"""Small JSON state kept in the repo: what was already alerted, which types are known."""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

from .config import ROOT

STATE_FILE = ROOT / "state" / "state.json"


def load(path: Path | None = None) -> dict:
    path = path or STATE_FILE
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {}


def save(state: dict, path: Path | None = None) -> None:
    path = path or STATE_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=1, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")


def prune(state: dict, now: datetime) -> None:
    """Forget alert keys after 3 days and keep the recent list to 48 h / 80 entries."""
    cutoff = (now - timedelta(days=3)).isoformat()
    state["alerts"] = {k: v for k, v in state.get("alerts", {}).items() if v >= cutoff}
    recent_cutoff = (now - timedelta(hours=48)).isoformat()
    state["recent"] = [r for r in state.get("recent", []) if r.get("time", "") >= recent_cutoff][-80:]
