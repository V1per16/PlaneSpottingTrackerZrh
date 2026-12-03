"""One run of the bot: fetch data, find interesting aircraft, alert, build website data.

Run locally:  python -m spotbot.main
Without CALLMEBOT_* environment variables, messages are only printed.
"""
from __future__ import annotations

import json
import shutil
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from . import config, logbook, notify, rules, state as st
from .sources import adsb, zrh

TZ = ZoneInfo("Europe/Zurich")
PUBLIC = config.ROOT / "public"
SITE = config.ROOT / "site"


def fmt_time(value: str) -> str:
    """Airport times may be ISO strings; show them as HH:MM (dd.mm. if not today)."""
    if not value:
        return ""
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=TZ)
        dt = dt.astimezone(TZ)
        today = datetime.now(TZ).date()
        return dt.strftime("%H:%M") if dt.date() == today else dt.strftime("%d.%m. %H:%M")
    except ValueError:
        return value


def live_line(ac: dict, reasons: list[str]) -> str:
    alt = "am Boden" if ac["on_ground"] else f"{ac['alt_ft']:,} ft".replace(",", "'") if ac["alt_ft"] else "Höhe ?"
    trend = ""
    if isinstance(ac["vrate"], (int, float)) and not ac["on_ground"]:
        trend = " ↓ sinkend" if ac["vrate"] < -300 else " ↑ steigend" if ac["vrate"] > 300 else ""
    ident = " · ".join(x for x in [ac["reg"], ac["callsign"], ac["operator"]] if x)
    kind = " ".join(x for x in [ac["type"], ac["desc"]] if x) or "Typ unbekannt"
    return (f"🔴 *{', '.join(reasons)}*\n{kind}\n{ident or ac['hex'].upper()}\n"
            f"{ac['dist_nm']} NM von ZRH, {alt}{trend}\nhttps://globe.adsb.lol/?icao={ac['hex']}")


def schedule_line(fl: dict, reasons: list[str]) -> str:
    what = "Ankunft" if fl["direction"] == "arr" else "Abflug" if fl["direction"] == "dep" else "Flug"
    when = fmt_time(fl["scheduled"])
    exp = fmt_time(fl["expected"])
    if exp and exp != when:
        when += f" (erwartet {exp})"
    place = (" aus " if fl["direction"] == "arr" else " nach ") + fl["place"] if fl["place"] else ""
    ident = " · ".join(x for x in [fl["flight"], fl["type"], fl["reg"], fl["airline"]] if x)
    return f"📅 *{', '.join(reasons)}*\n{what} {when}{place}\n{ident}"


def run() -> int:
    cfg = config.load()
    (config.ROOT / "state").mkdir(exist_ok=True)
    state = st.load()
    now = datetime.now(TZ)
    now_iso = now.isoformat(timespec="seconds")
    today = now.date().isoformat()

    state.setdefault("first_run", now_iso)
    state.setdefault("types_seen", {})
    state.setdefault("alerts", {})
    state.setdefault("recent", [])
    state["heartbeat"] = now.strftime("%Y-%m")  # monthly change keeps the scheduled workflow alive
    st.prune(state, now)

    first_run = datetime.fromisoformat(state["first_run"])
    learning = now - first_run < timedelta(days=cfg.learning_days)
    known = set(state["types_seen"])
    status = {}

    # ── Logbook & rarity: "rare" = seen on at most N days in the last X days.
    # While there is less history than X days, the limit is scaled down (min. 1 day).
    lb = logbook.load(today)
    window = cfg.rarity_window_days
    hist = min(logbook.history_days(lb, today), window)
    rare_limit = max(1, round(cfg.rarity_max_days * hist / window))

    # Only judge rarity once the logbook itself has a week of history
    # (protects against a flood of alerts if the logbook is ever reset).
    rarity_ready = cfg.rarity_active and logbook.history_days(lb, today) >= cfg.learning_days

    def rare_check(t: str):
        if not rarity_ready:
            return None
        n = logbook.type_days(lb, t)
        return f"Selten (an {n} von {hist} Tagen)" if n <= rare_limit else None

    # ── Live data ────────────────────────────────────────────────
    live_now, new_live = [], []
    try:
        aircraft = adsb.fetch(cfg.lat, cfg.lon, cfg.query_radius_nm)
        source = getattr(adsb, "LAST_SOURCE", "") or "adsb.lol"
        backup = f" (Backup, weil {', '.join(adsb.LAST_ERRORS)})" if getattr(adsb, "LAST_ERRORS", None) else ""
        status["adsb"] = f"ok – {len(aircraft)} Flugzeuge im Umkreis von {int(cfg.query_radius_nm)} NM über {source}{backup}"
    except Exception as exc:  # network/API problems must not stop the run
        aircraft = []
        status["adsb"] = f"Fehler: {exc}" if str(exc) else f"Fehler: {type(exc).__name__}"
    for ac in aircraft:
        low = ac["on_ground"] or (isinstance(ac["alt_ft"], (int, float)) and ac["alt_ft"] <= cfg.max_alt_ft)
        if ac["dist_nm"] <= cfg.alert_radius_nm and low:
            logbook.record(lb, ac, today)   # count today before judging rarity
        reasons = rules.live_reasons(ac, cfg, known, learning, rare_check)
        if ac["dist_nm"] <= cfg.alert_radius_nm and (low or reasons):
            live_now.append({**ac, "reasons": reasons})
        if reasons:
            key = f"live:{ac['hex']}:{today}"
            if key not in state["alerts"]:
                new_live.append((key, ac, reasons))
    live_now.sort(key=lambda a: (not a["reasons"], a["dist_nm"]))

    # ── Airport timetable ────────────────────────────────────────
    schedule_hits, new_sched, flights = [], [], []
    if cfg.zrh_active:
        flights, status["zrh"] = zrh.fetch(debug_path=config.ROOT / "state" / "zrh_debug.json")
        for fl in flights:
            reasons = rules.schedule_reasons(fl, cfg, known, learning)
            if reasons or fl["commercial"] is False:
                schedule_hits.append({**fl, "reasons": reasons,
                                      "scheduled_fmt": fmt_time(fl["scheduled"]),
                                      "expected_fmt": fmt_time(fl["expected"])})
            if reasons:
                key = f"zrh:{fl['direction']}:{fl['flight']}:{(fl['scheduled'] or today)[:10]}"
                if key not in state["alerts"]:
                    new_sched.append((key, fl, reasons))
    else:
        status["zrh"] = "deaktiviert"

    # ── Learn types (after deciding, so a new type is reported once) ──
    for t in [a["type"] for a in aircraft] + [f["type"] for f in flights]:
        if t and t not in state["types_seen"]:
            state["types_seen"][t] = today

    # ── Alerts ───────────────────────────────────────────────────
    lines = [schedule_line(fl, r) for _, fl, r in new_sched] + [live_line(ac, r) for _, ac, r in new_live]
    configured = notify.is_configured()
    sent_ok = notify.send(lines) if lines else True
    if sent_ok or not configured:
        for key, *_ in new_sched + new_live:
            state["alerts"][key] = now_iso
        for _, fl, r in new_sched:
            state["recent"].append({"time": now_iso, "source": "Flugplan", "reasons": r,
                                    "title": " · ".join(x for x in [fl["flight"], fl["type"], fl["reg"]] if x),
                                    "detail": schedule_line(fl, r).split("\n", 2)[1]})
        for _, ac, r in new_live:
            state["recent"].append({"time": now_iso, "source": "Live", "reasons": r,
                                    "title": " · ".join(x for x in [ac["type"], ac["reg"], ac["callsign"]] if x) or ac["hex"],
                                    "detail": " – ".join(x for x in [ac["desc"] or ac["operator"],
                                                                     f"{ac['dist_nm']} NM von ZRH"] if x),
                                    "link": f"https://globe.adsb.lol/?icao={ac['hex']}"})
    if lines:
        status["whatsapp"] = ("gesendet" if sent_ok else "Fehler beim Senden") if configured else "nicht eingerichtet"

    st.save(state)
    logbook.prune(lb, today, window)
    logbook.save(lb)

    # ── Website data ─────────────────────────────────────────────
    PUBLIC.mkdir(exist_ok=True)
    for f in SITE.iterdir():
        if f.is_file():
            shutil.copy(f, PUBLIC / f.name)
    learning_until = (first_run + timedelta(days=cfg.learning_days)).date().isoformat()
    data = {
        "generated": now_iso,
        "airport": {"name": cfg.airport_name, "lat": cfg.lat, "lon": cfg.lon},
        "status": status,
        "learning_until": learning_until if learning else None,
        "live": live_now[:60],
        "schedule": sorted(schedule_hits, key=lambda f: f["scheduled"])[:150],
        "recent": list(reversed(state["recent"])),
        "rules": {
            "alert_radius_nm": cfg.alert_radius_nm,
            "query_radius_nm": cfg.query_radius_nm,
            "max_alt_ft": cfg.max_alt_ft,
            "military_any_alt": cfg.military_any_alt,
            "rare_types": sorted(cfg.rare_types),
            "callsign_prefixes": cfg.callsign_prefixes,
            "registrations": sorted(cfg.registrations),
            "emergency_squawks": cfg.emergency_squawks,
            "known_types": sorted(state["types_seen"]) if cfg.first_seen_active and not learning else None,
            "rarity": {"active": rarity_ready and not learning, "window": window, "history": hist,
                       "limit": rare_limit, "max_days": cfg.rarity_max_days},
        },
    }
    (PUBLIC / "data.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    shutil.copy(logbook.FILE, PUBLIC / "logbook.json")

    print(f"[{now_iso}] adsb: {status.get('adsb')} | zrh: {status.get('zrh')} | "
          f"neue Alarme: {len(lines)} | Lernphase: {'ja' if learning else 'nein'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
