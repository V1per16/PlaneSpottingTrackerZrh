"""Decides which aircraft/flights are interesting and why."""
from __future__ import annotations

from .config import Config

EMERGENCY = {"7700": "Notfall (7700)", "7600": "Funkausfall (7600)", "7500": "Entführung (7500)"}


def _prefix_hit(callsign: str, prefixes: list[str]) -> str | None:
    for p in prefixes:
        if callsign.startswith(p):
            return p
    return None


def live_reasons(ac: dict, cfg: Config, known_types: set[str], learning: bool, rare_check=None) -> list[str]:
    """Reasons why a live aircraft is interesting. Empty list = not interesting."""
    if ac["dist_nm"] > cfg.alert_radius_nm:
        return []
    low = ac["on_ground"] or (isinstance(ac["alt_ft"], (int, float)) and ac["alt_ft"] <= cfg.max_alt_ft)
    reasons: list[str] = []

    if cfg.emergency_squawks and ac["squawk"] in EMERGENCY:
        reasons.append(EMERGENCY[ac["squawk"]])          # always, any altitude
    if ac["military"] and (low or cfg.military_any_alt):
        reasons.append("Militär")
    if not low:
        return reasons

    if ac["reg"] and ac["reg"].replace("-", "") in cfg.registrations:
        reasons.append("Watchlist-Kennzeichen")
    if ac["type"] and ac["type"] in cfg.rare_types:
        reasons.append("Seltener Typ")
    hit = _prefix_hit(ac["callsign"], cfg.callsign_prefixes)
    if hit:
        reasons.append(f"Callsign {hit}")
    if cfg.first_seen_active and not learning and ac["type"] and ac["type"] not in known_types:
        reasons.append("Erstbesuch (Typ noch nie gesehen)")
    elif rare_check and not learning and ac["type"] and "Seltener Typ" not in reasons:
        label = rare_check(ac["type"])
        if label:
            reasons.append(label)
    return reasons


def schedule_reasons(fl: dict, cfg: Config, known_types: set[str], learning: bool) -> list[str]:
    reasons: list[str] = []
    if fl["reg"] and fl["reg"].replace("-", "") in cfg.registrations:
        reasons.append("Watchlist-Kennzeichen")
    if fl["type"] and fl["type"] in cfg.rare_types:
        reasons.append("Seltener Typ")
    hit = _prefix_hit(fl["flight"].replace(" ", ""), cfg.callsign_prefixes)
    if hit:
        reasons.append(f"Flugnummer {hit}")
    if cfg.first_seen_active and not learning and fl["type"] and fl["type"] not in known_types:
        reasons.append("Erstbesuch (Typ noch nie gesehen)")
    if cfg.zrh_alert_noncommercial and fl["commercial"] is False:
        reasons.append("Nicht-Linienflug")
    return reasons
