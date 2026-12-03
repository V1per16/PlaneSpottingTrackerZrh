"""Offline tests with fake data. Run: python -m pytest tests  (or: python tests/test_bot.py)"""
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from spotbot import config, main, rules, state as st  # noqa: E402
from spotbot.sources import adsb, zrh  # noqa: E402

AP = (47.4647, 8.5492)

RAW_ADSB = {"ac": [
    # An-124 on approach, 12 NM east, descending -> rare type
    {"hex": "508035", "flight": "ADB4061 ", "r": "UR-82007", "t": "A124", "desc": "ANTONOV An-124 Ruslan",
     "ownOp": "Antonov Airlines", "alt_baro": 6200, "baro_rate": -900, "gs": 180, "squawk": "4512",
     "lat": 47.47, "lon": 8.84, "dbFlags": 0},
    # Normal Swiss A320 -> nothing
    {"hex": "4b1806", "flight": "SWR12A", "r": "HB-JLT", "t": "A320", "alt_baro": 4000,
     "lat": 47.50, "lon": 8.60, "dbFlags": 0},
    # Military C-17 high overflight -> ignored (above max altitude)
    {"hex": "ae07e1", "flight": "RCH123", "r": "07-7182", "t": "C17", "alt_baro": 33000,
     "lat": 47.40, "lon": 8.50, "dbFlags": 1},
    # German AF A350 on ground at ZRH -> military + callsign
    {"hex": "3f4a7b", "flight": "GAF10", "r": "10+03", "t": "A359", "alt_baro": "ground",
     "lat": 47.458, "lon": 8.555, "dbFlags": 1},
    # Emergency far up -> still reported
    {"hex": "abc123", "flight": "DLH9X", "t": "A321", "alt_baro": 30000, "squawk": "7700",
     "lat": 47.6, "lon": 8.7, "dbFlags": 0},
    # Too far away (90 NM)
    {"hex": "fff000", "flight": "XXX1", "t": "B744", "alt_baro": 3000, "lat": 48.9, "lon": 8.5},
    # No position
    {"hex": "000001", "t": "B744"},
]}

RAW_ZRH = [
    {"flightType": "A", "flightcode": "CLX 793", "airlineName": "Cargolux", "aircraftType": "B748",
     "registration": "LX-VCF", "SDT": "2026-12-03T14:35:00+01:00", "airportName": "Luxembourg", "isCommercial": False},
    {"flightType": "D", "flightcode": "LX 18", "airlineName": "SWISS", "aircraftType": "B77W",
     "SDT": "2026-12-03T13:00:00+01:00", "airportName": "Newark", "isCommercial": True},
    {"flightType": "A", "masterflight": {"flightcode": "HBJFA", "registration": "HB-JFA"},
     "SDT": "2026-12-03T10:00:00+01:00", "isCommercial": False},
]


def cfg():
    return config.load()


def norm_all():
    return [a for a in (adsb.normalise(x, *AP) for x in RAW_ADSB["ac"]) if a]


def test_normalise_skips_missing_position_and_computes_distance():
    acs = norm_all()
    assert len(acs) == 6
    an124 = next(a for a in acs if a["type"] == "A124")
    assert 11 < an124["dist_nm"] < 14 and an124["callsign"] == "ADB4061"


def test_live_rules():
    c, acs = cfg(), {a["hex"]: a for a in norm_all()}
    known = {"A320", "A321", "A359"}
    assert rules.live_reasons(acs["508035"], c, known, learning=False) == ["Seltener Typ", "Erstbesuch (Typ noch nie gesehen)"]
    assert rules.live_reasons(acs["508035"], c, known, learning=True) == ["Seltener Typ"]
    assert rules.live_reasons(acs["4b1806"], c, known, learning=False) == []
    assert rules.live_reasons(acs["ae07e1"], c, known, learning=False) == []          # high overflight
    assert rules.live_reasons(acs["3f4a7b"], c, known, learning=False) == ["Militär", "Callsign GAF"]
    assert rules.live_reasons(acs["abc123"], c, known, learning=False) == ["Notfall (7700)"]
    assert rules.live_reasons(acs["fff000"], c, known, learning=False) == []          # outside radius


def test_zrh_parse_handles_nested_and_flat_fields():
    fl = zrh.parse(RAW_ZRH)
    assert fl[0] == {"direction": "arr", "flight": "CLX 793", "airline": "Cargolux", "type": "B748", "reg": "LX-VCF",
                     "scheduled": "2026-12-03T14:35:00+01:00", "expected": "", "place": "Luxembourg", "commercial": False}
    assert fl[2]["flight"] == "HBJFA" and fl[2]["reg"] == "HB-JFA"
    assert zrh.parse({"data": RAW_ZRH})[1]["direction"] == "dep"
    c = cfg()
    assert rules.schedule_reasons(fl[0], c, {"B77W"}, learning=True) == ["Seltener Typ"]
    assert rules.schedule_reasons(fl[1], c, {"B77W"}, learning=False) == []


def test_full_run(tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr(main, "PUBLIC", tmp_path / "public")
    monkeypatch.setattr(st, "STATE_FILE", tmp_path / "state.json")
    monkeypatch.setattr(main.adsb, "fetch", lambda *a, **k: norm_all())
    monkeypatch.setattr(main.zrh, "fetch", lambda **k: (zrh.parse(RAW_ZRH), "ok – 3 Flüge"))
    monkeypatch.setattr(main.notify, "send", lambda lines: sent.append(lines) or True)
    monkeypatch.setattr(main.notify, "is_configured", lambda: True)

    main.run()
    assert len(sent) == 1 and len(sent[0]) == 4          # B748 plan + An-124 + GAF + 7700
    data = json.loads((tmp_path / "public" / "data.json").read_text())
    assert data["learning_until"] and data["live"][0]["reasons"]
    assert len(data["recent"]) == 4 and (tmp_path / "public" / "index.html").exists()

    main.run()                                           # second run: nothing new
    assert len(sent) == 1

    # After learning: an unknown type appears -> "Erstbesuch"
    s = st.load(tmp_path / "state.json")
    s["first_run"] = (datetime.now(ZoneInfo("Europe/Zurich")) - timedelta(days=8)).isoformat()
    st.save(s, tmp_path / "state.json")
    RAW_ADSB["ac"].append({"hex": "4ca9cc", "flight": "XYZ1", "t": "BCS3", "alt_baro": 5000, "lat": 47.5, "lon": 8.6})
    try:
        main.run()
    finally:
        RAW_ADSB["ac"].pop()
    assert len(sent) == 2 and "Erstbesuch" in sent[1][0]


if __name__ == "__main__":
    import pytest
    raise SystemExit(pytest.main([__file__, "-q"]))
