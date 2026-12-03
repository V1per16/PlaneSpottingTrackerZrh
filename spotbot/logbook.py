"""Logbook of every aircraft seen around ZRH (low / on the ground, inside the alert radius).

Stored in logbook/logbook.json. The workflow keeps this file on its own branch
("logbook"), overwritten each run, so it does not fill the main history with commits.

  types:    per ICAO type the days it was seen (last N days) + all-time day count
  aircraft: per registration (or #hex if none) first/last day, number of days, details
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

from .config import ROOT

FILE = ROOT / "logbook" / "logbook.json"


def load(today: str, path: Path | None = None) -> dict:
    path = path or FILE
    if path.exists():
        try:
            lb = json.loads(path.read_text(encoding="utf-8"))
            lb.setdefault("types", {})
            lb.setdefault("aircraft", {})
            lb.setdefault("started", today)
            return lb
        except json.JSONDecodeError:
            pass
    return {"version": 1, "started": today, "types": {}, "aircraft": {}}


def save(lb: dict, path: Path | None = None) -> None:
    path = path or FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(lb, ensure_ascii=False, separators=(",", ":"), sort_keys=True), encoding="utf-8")


def key_for(ac: dict) -> str | None:
    if ac.get("reg"):
        return ac["reg"]
    if ac.get("type") and ac.get("hex"):
        return "#" + ac["hex"]
    return None  # neither registration nor type: nothing useful to log


def record(lb: dict, ac: dict, today: str) -> None:
    t = ac.get("type")
    if t:
        entry = lb["types"].setdefault(t, {"first": today, "days": [], "total": 0})
        if today not in entry["days"]:
            entry["days"].append(today)
            entry["total"] = entry.get("total", 0) + 1
        if ac.get("desc") and not entry.get("desc"):
            entry["desc"] = ac["desc"]
    key = key_for(ac)
    if not key:
        return
    e = lb["aircraft"].get(key)
    if e is None:
        e = lb["aircraft"][key] = {"first": today, "last": today, "days": 1}
    elif e.get("last") != today:
        e["days"] = e.get("days", 0) + 1
        e["last"] = today
    for src, dst in (("type", "type"), ("desc", "desc"), ("operator", "op"), ("hex", "hex"), ("callsign", "cs")):
        if ac.get(src):
            e[dst] = ac[src]


def prune(lb: dict, today: str, window_days: int) -> None:
    cutoff = (date.fromisoformat(today) - timedelta(days=window_days - 1)).isoformat()
    for entry in lb["types"].values():
        entry["days"] = [d for d in entry["days"] if d >= cutoff]


def type_days(lb: dict, t: str) -> int:
    return len(lb["types"].get(t, {}).get("days", []))


def history_days(lb: dict, today: str) -> int:
    return (date.fromisoformat(today) - date.fromisoformat(lb["started"])).days + 1
