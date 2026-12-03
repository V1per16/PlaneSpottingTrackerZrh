"""Loads watchlist.yaml into a simple, normalised config object."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Config:
    airport_name: str = "Zürich (ZRH / LSZH)"
    lat: float = 47.4647
    lon: float = 8.5492
    query_radius_nm: float = 60
    alert_radius_nm: float = 40
    max_alt_ft: int = 15000
    military_any_alt: bool = False
    rare_types: set[str] = field(default_factory=set)
    callsign_prefixes: list[str] = field(default_factory=list)
    registrations: set[str] = field(default_factory=set)
    first_seen_active: bool = True
    learning_days: int = 7
    emergency_squawks: bool = True
    zrh_active: bool = True
    zrh_alert_noncommercial: bool = False
    rarity_active: bool = True
    rarity_window_days: int = 90
    rarity_max_days: int = 3


def _upper_list(values) -> list[str]:
    return [str(v).strip().upper() for v in (values or []) if str(v).strip()]


def load(path: Path | None = None) -> Config:
    path = path or ROOT / "watchlist.yaml"
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    ap = raw.get("flughafen") or {}
    live = raw.get("live") or {}
    first = raw.get("erstbesuch") or {}
    zrh = raw.get("flughafen_daten") or {}
    rare = raw.get("seltenheit") or {}
    return Config(
        airport_name=ap.get("name", Config.airport_name),
        lat=float(ap.get("lat", Config.lat)),
        lon=float(ap.get("lon", Config.lon)),
        query_radius_nm=float(live.get("abfrage_radius_nm", 60)),
        alert_radius_nm=float(live.get("alarm_radius_nm", 40)),
        max_alt_ft=int(live.get("max_hoehe_ft", 15000)),
        military_any_alt=bool(live.get("militaer_jede_hoehe", False)),
        rare_types=set(_upper_list(raw.get("seltene_typen"))),
        callsign_prefixes=_upper_list(raw.get("callsign_praefixe")),
        registrations={r.replace("-", "") for r in _upper_list(raw.get("kennzeichen"))},
        first_seen_active=bool(first.get("aktiv", True)),
        learning_days=int(first.get("lerntage", 7)),
        emergency_squawks=bool(raw.get("notfall_squawks", True)),
        zrh_active=bool(zrh.get("aktiv", True)),
        zrh_alert_noncommercial=bool(zrh.get("nichtlinien_melden", False)),
        rarity_active=bool(rare.get("aktiv", True)),
        rarity_window_days=int(rare.get("zeitraum_tage", 90)),
        rarity_max_days=int(rare.get("max_tage", 3)),
    )
