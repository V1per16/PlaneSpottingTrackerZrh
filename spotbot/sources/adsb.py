"""Live aircraft around the airport from adsb.lol (free, unfiltered, no key)."""
from __future__ import annotations

import math

import requests

API = "https://api.adsb.lol/v2/point/{lat}/{lon}/{radius}"
HEADERS = {"User-Agent": "zrh-spotbot (private spotting alert bot)"}


def distance_nm(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r_nm = 3440.065
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r_nm * math.asin(math.sqrt(a))


def normalise(ac: dict, ap_lat: float, ap_lon: float) -> dict | None:
    """Turn one raw adsb.lol record into the fields the bot uses."""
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


def fetch(lat: float, lon: float, radius_nm: float, timeout: int = 20) -> list[dict]:
    url = API.format(lat=lat, lon=lon, radius=int(radius_nm))
    resp = requests.get(url, headers=HEADERS, timeout=timeout)
    resp.raise_for_status()
    data = resp.json()
    out = []
    for ac in data.get("ac") or data.get("aircraft") or []:
        n = normalise(ac, lat, lon)
        if n and n["hex"]:
            out.append(n)
    return out
