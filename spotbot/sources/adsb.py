"""Live aircraft around the airport.

Three free community networks with the same data format (readsb "v2" API).
They are tried in order; the first one that answers is used:
  1. adsb.lol        – unfiltered, no key
  2. airplanes.live  – unfiltered, no key, non-commercial use, max 1 request/s
  3. adsb.fi         – open data API, max 1 request/s
"""
from __future__ import annotations

import math

import requests

SOURCES = [
    ("adsb.lol", "https://api.adsb.lol/v2/point/{lat}/{lon}/{radius}"),
    ("airplanes.live", "https://api.airplanes.live/v2/point/{lat}/{lon}/{radius}"),
    ("adsb.fi", "https://opendata.adsb.fi/api/v2/lat/{lat}/lon/{lon}/dist/{radius}"),
]
HEADERS = {"User-Agent": "zrh-spotbot (private spotting alert bot)"}

LAST_SOURCE = ""      # name of the source used in the last successful fetch
LAST_ERRORS: list[str] = []


def distance_nm(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r_nm = 3440.065
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r_nm * math.asin(math.sqrt(a))


def normalise(ac: dict, ap_lat: float, ap_lon: float) -> dict | None:
    """Turn one raw record into the fields the bot uses."""
    lat, lon = ac.get("lat"), ac.get("lon")
    if lat is None or lon is None:
        lastpos = ac.get("lastPosition") or {}
        lat, lon = lastpos.get("lat"), lastpos.get("lon")
    if lat is None or lon is None:
        return None
    alt = ac.get("alt_baro")
    on_ground = alt == "ground"
    alt_ft = 0 if on_ground else (alt if isinstance(alt, (int, float)) else ac.get("alt_geom"))
    rate = ac.get("baro_rate", ac.get("geom_rate"))
    return {
        "hex": str(ac.get("hex", "")).lower().lstrip("~"),
        "callsign": str(ac.get("flight") or "").strip().upper(),
        "reg": str(ac.get("r") or "").strip().upper(),
        "type": str(ac.get("t") or "").strip().upper(),
        "desc": str(ac.get("desc") or "").strip(),
        "operator": str(ac.get("ownOp") or "").strip(),
        "alt_ft": alt_ft,
        "on_ground": on_ground,
        "vrate": rate,
        "speed_kt": ac.get("gs"),
        "squawk": str(ac.get("squawk") or ""),
        "military": bool((ac.get("dbFlags") or 0) & 1),
        "lat": lat,
        "lon": lon,
        "dist_nm": round(distance_nm(ap_lat, ap_lon, lat, lon), 1),
    }


def _parse(data: dict, lat: float, lon: float) -> list[dict]:
    out = []
    for ac in data.get("ac") or data.get("aircraft") or []:
        n = normalise(ac, lat, lon)
        if n and n["hex"]:
            out.append(n)
    return out


def fetch(lat: float, lon: float, radius_nm: float, timeout: int = 15) -> list[dict]:
    """Tries each source in turn. Raises only if all of them fail."""
    global LAST_SOURCE, LAST_ERRORS
    LAST_SOURCE, LAST_ERRORS = "", []
    for name, template in SOURCES:
        url = template.format(lat=lat, lon=lon, radius=int(min(radius_nm, 250)))
        try:
            resp = requests.get(url, headers=HEADERS, timeout=timeout)
            resp.raise_for_status()
            data = resp.json()
            if not isinstance(data, dict) or not any(k in data for k in ("ac", "aircraft")):
                raise ValueError("unerwartete Antwort")
            LAST_SOURCE = name
            return _parse(data, lat, lon)
        except (requests.RequestException, ValueError) as exc:
            LAST_ERRORS.append(f"{name}: {type(exc).__name__}")
            print(f"[adsb] {name} fehlgeschlagen ({type(exc).__name__}), versuche nächste Quelle")
    raise RuntimeError("alle Quellen fehlgeschlagen – " + ", ".join(LAST_ERRORS))
