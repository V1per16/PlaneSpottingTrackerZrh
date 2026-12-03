"""Sends alerts. WhatsApp via CallMeBot (free, personal use, only to yourself).

To add another channel later (e.g. a WhatsApp status via a second number),
add a new function here and call it from send().
"""
from __future__ import annotations

import os
import time

import requests

CALLMEBOT_URL = "https://api.callmebot.com/whatsapp.php"
MAX_LEN = 900  # keep messages short; long texts are split


def _chunks(lines: list[str]) -> list[str]:
    chunks, cur = [], ""
    for line in lines:
        if cur and len(cur) + len(line) + 2 > MAX_LEN:
            chunks.append(cur)
            cur = ""
        cur = f"{cur}\n\n{line}" if cur else line
    if cur:
        chunks.append(cur)
    return chunks


def is_configured() -> bool:
    return bool(os.environ.get("CALLMEBOT_PHONE", "").strip() and os.environ.get("CALLMEBOT_APIKEY", "").strip())


def whatsapp_callmebot(text: str) -> bool:
    phone = os.environ.get("CALLMEBOT_PHONE", "").strip()
    key = os.environ.get("CALLMEBOT_APIKEY", "").strip()
    if not phone or not key:
        print("[notify] CALLMEBOT_PHONE/CALLMEBOT_APIKEY fehlen – Nachricht nur ausgegeben:\n" + text)
        return False
    try:
        r = requests.get(CALLMEBOT_URL, params={"phone": phone, "text": text, "apikey": key}, timeout=30)
        ok = r.status_code == 200 and "error" not in r.text.lower()[:300]
        if not ok:
            print(f"[notify] CallMeBot Fehler HTTP {r.status_code}: {r.text[:200]}")
        return ok
    except requests.RequestException as exc:
        print(f"[notify] CallMeBot nicht erreichbar: {exc}")
        return False


def send(lines: list[str], header: str = "✈️ *ZRH Spotbot*") -> bool:
    if not lines:
        return True
    ok = True
    for i, chunk in enumerate(_chunks(lines)):
        if i:
            time.sleep(4)  # CallMeBot doesn't like bursts
        ok = whatsapp_callmebot(f"{header}\n\n{chunk}") and ok
    return ok
