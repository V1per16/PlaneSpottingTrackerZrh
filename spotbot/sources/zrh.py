"""Arrival/departure list from the Zurich Airport website.

The airport has no public API. This module reads the JSON the website itself
uses. Its layout is not documented and can change, so parsing is defensive:
it looks for several possible field names and reports what it found, so the
bot keeps working (with live data only) if this source breaks.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import requests

CANDIDATE_URLS = [
    "https://dxp-fds.flughafen-zuerich.ch/flights",
]
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "de-CH,de;q=0.9,en;q=0.8",
    "Referer": "https://www.flughafen-zuerich.ch/",
}

KEYS = {
    "direction": ["flighttype", "direction", "arrdep", "movementtype"],
    "flight": ["flightcode", "displayflightnumber", "flightnumber", "flightno", "flight"],
    "airline": ["airlinename", "airline", "airlinecode", "carrier"],
    "type": ["aircrafttypeicao", "aircrafttype", "actype", "aircraft", "equipment"],
    "reg": ["registration", "aircraftregistration", "reg"],
    "scheduled": ["sdt", "scheduled", "scheduledtime", "std", "sta", "scheduleddatetime"],
    "expected": ["expected", "estimated", "estimatedtime", "eta", "etd"],
    "place": ["airportname", "destination", "origin", "city", "airport"],
    "commercial": ["iscommercial", "commercial"],
}


def _flatten(d, prefix="") -> dict:
    out = {}
    if isinstance(d, dict):
        for k, v in d.items():
            key = str(k).lower()
            if isinstance(v, dict):
                out.update(_flatten(v, key + "."))
            else:
                out.setdefault(key, v)          # top level wins
                out.setdefault(prefix + key, v)
    return out


def _pick(flat: dict, names: list[str]):
    for n in names:
        if n in flat and flat[n] not in (None, "", []):
            return flat[n]
        for k, v in flat.items():
            if k.endswith("." + n) and v not in (None, "", []):
                return v
    return None


def _records(payload) -> list[dict]:
    if isinstance(payload, list):
        return [r for r in payload if isinstance(r, dict)]
    if isinstance(payload, dict):
        for key in ("data", "flights", "items", "results"):
            if isinstance(payload.get(key), list):
                return [r for r in payload[key] if isinstance(r, dict)]
    return []


def parse(payload) -> list[dict]:
    flights = []
    for rec in _records(payload):
        flat = _flatten(rec)
        direction = str(_pick(flat, KEYS["direction"]) or "").upper()
        commercial = _pick(flat, KEYS["commercial"])
        flights.append({
            "direction": "arr" if direction.startswith("A") else "dep" if direction.startswith("D") else "?",
            "flight": str(_pick(flat, KEYS["flight"]) or "").strip().upper(),
            "airline": str(_pick(flat, KEYS["airline"]) or "").strip(),
            "type": str(_pick(flat, KEYS["type"]) or "").strip().upper(),
            "reg": str(_pick(flat, KEYS["reg"]) or "").strip().upper(),
            "scheduled": str(_pick(flat, KEYS["scheduled"]) or ""),
            "expected": str(_pick(flat, KEYS["expected"]) or ""),
            "place": str(_pick(flat, KEYS["place"]) or "").strip(),
            "commercial": None if commercial is None else bool(commercial),
        })
    return flights


def fetch(debug_path: Path | None = None, timeout: int = 25) -> tuple[list[dict], str]:
    """Returns (flights, status message). Never raises."""
    last_err = "keine URL versucht"
    for url in CANDIDATE_URLS:
        try:
            resp = requests.get(url, headers=HEADERS, timeout=timeout)
            if resp.status_code != 200:
                last_err = f"{url} antwortet mit HTTP {resp.status_code}"
                continue
            payload = resp.json()
        except (requests.RequestException, ValueError) as exc:
            last_err = f"{url}: {type(exc).__name__}"
            continue
        records = _records(payload)
        if debug_path is not None and records:
            # Small sample so the field names can be checked/adapted later
            debug_path.write_text(json.dumps({
                "url": url,
                "checked": datetime.utcnow().isoformat(timespec="seconds") + "Z",
                "count": len(records),
                "keys": sorted(_flatten(records[0]).keys()),
                "sample": records[:2],
            }, indent=2, ensure_ascii=False), encoding="utf-8")
        flights = parse(payload)
        if flights:
            with_type = sum(1 for f in flights if f["type"])
            return flights, f"ok – {len(flights)} Flüge, {with_type} mit Flugzeugtyp"
        last_err = f"{url}: Antwort enthält keine Flugliste"
    return [], f"nicht verfügbar ({last_err})"
