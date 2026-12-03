# ✈️ ZRH Spotbot

Meldet dir seltene und spezielle Flugzeuge am Flughafen Zürich per WhatsApp und zeigt alles auf einer eigenen Website.

- **Läuft alle ~10 Minuten gratis auf GitHub**, kein eigener Server und kein PC, der anbleiben muss
- **Datenquellen:** live über [adsb.lol](https://adsb.lol) (ungefiltert, Militär inklusive) und den Ankunfts- und Abflugsplan vom Flughafen Zürich (wenn erreichbar)
- **Alarme für:** seltene Typen, Staats- und Luftwaffen-Callsigns, Militär, Kennzeichen auf deiner Watchlist, Notfall-Squawks und Erstbesuche (Typen, die der Bot noch nie gesehen hat)
- **Website** mit den Tabs Live, Flugplan und Alarme. Mit «Aktualisieren» holt die Seite die Live-Daten direkt neu, wenn der Browser das zulässt.

Jedes Flugzeug wird höchstens **einmal pro Tag** gemeldet.

---

## Einrichten (einmalig, ca. 10 Minuten)

### 1. Repo auf GitHub erstellen
1. Auf github.com: **New repository**, Name z.B. `zrh-spotbot`, **Public** wählen, nichts anhaken, **Create**.
2. Den Projektordner hochladen, z.B. im Terminal:
   ```bash
   cd zrh-spotbot
   git init -b main
   git add .
   git commit -m "ZRH Spotbot"
   git remote add origin https://github.com/DEINNAME/zrh-spotbot.git
   git push -u origin main
   ```
   (Mit GitHub Desktop geht es auch: «Add existing repository», dann «Publish».)

   Der erste automatische Lauf direkt nach dem Hochladen schlägt fehl, weil Website und Secrets noch nicht eingerichtet sind. Das ist normal.

### 2. WhatsApp-Key von CallMeBot holen
1. Auf [callmebot.com → WhatsApp API](https://www.callmebot.com/blog/free-api-whatsapp-messages/) die **aktuelle Bot-Nummer** nachschauen und als Kontakt speichern.
2. Dem Kontakt per WhatsApp schreiben: `I allow callmebot to send me messages`
3. Du bekommst eine Antwort mit deinem **API-Key**. (Wenn nach 2 Minuten nichts kommt, morgen nochmals versuchen.)

CallMeBot ist gratis, aber nur für den privaten Gebrauch, und schickt nur an deine eigene Nummer.

### 3. Key und Nummer als Secrets eintragen
Im Repo: **Settings → Secrets and variables → Actions → New repository secret**

| Name | Wert |
|---|---|
| `CALLMEBOT_PHONE` | deine Nummer mit Ländervorwahl, z.B. `+41791234567` |
| `CALLMEBOT_APIKEY` | der Key von CallMeBot |

Secrets sind auch in einem öffentlichen Repo für niemanden sichtbar.

### 4. Website einschalten
**Settings → Pages → Build and deployment → Source: «GitHub Actions»**

### 5. Starten
**Actions → ZRH Spotbot → Run workflow**. Nach etwa einer Minute ist der Lauf grün, und die Website ist erreichbar unter:
`https://DEINNAME.github.io/zrh-spotbot/`

Tipp: Die Seite im Handy-Browser öffnen und **«Zum Startbildschirm hinzufügen»** wählen, dann hast du sie wie eine App.

Ab jetzt läuft der Bot von selbst etwa alle 10 Minuten.

---

## Watchlist anpassen
Alles steht in **`watchlist.yaml`**: seltene Typen, Callsigns, Kennzeichen, Radius und Höhe. Du kannst die Datei direkt auf GitHub bearbeiten (Stift-Symbol, dann «Commit changes»). Danach läuft der Bot sofort mit den neuen Einstellungen.

**Lernphase:** In den ersten 7 Tagen merkt sich der Bot still, welche Typen in Zürich normal sind. Erst danach meldet er «Erstbesuche». Die anderen Alarme laufen von Anfang an.

## Wenn etwas nicht geht
- **Unten auf der Website** steht für jede Quelle, ob sie geht (grüner oder roter Punkt).
- **«Flughafen ZRH: nicht verfügbar»**: Die Flughafen-Website hat keine offizielle Schnittstelle, und ihr Format kann sich ändern. Die Live-Alarme über adsb.lol laufen trotzdem weiter. Wenn der Abruf klappt, das Format aber nicht passt, steht in `state/zrh_debug.json`, welche Felder geliefert werden. Damit lässt sich `spotbot/sources/zrh.py` anpassen.
- **Kein WhatsApp:** Im Log unter Actions → letzter Lauf → «Bot ausführen» nachschauen. Meistens ist die Nummer oder der Key falsch eingetragen.
- **Fehler beim Speichern des Zustands:** Unter Settings → Actions → General → Workflow permissions **«Read and write permissions»** einstellen.

## Lokal testen
```bash
pip install -r requirements.txt pytest
python -m pytest tests        # Tests mit Beispieldaten, ohne Internet
python -m spotbot.main        # echter Lauf; ohne CALLMEBOT_* werden Nachrichten nur ausgegeben
```

## Aufbau
```
watchlist.yaml            Einstellungen und Watchlist
spotbot/main.py           ein Durchlauf: Daten holen, prüfen, melden, Website-Daten schreiben
spotbot/rules.py          was als interessant gilt
spotbot/sources/adsb.py   Live-Daten (adsb.lol)
spotbot/sources/zrh.py    Flugplan vom Flughafen Zürich
spotbot/notify.py         WhatsApp (CallMeBot), hier kommen später weitere Kanäle dazu
site/index.html           die Website
state/state.json          Gedächtnis des Bots (gemeldete Flugzeuge, bekannte Typen)
.github/workflows/        der Zeitplan für GitHub Actions
```

Live-Daten: © adsb.lol-Mitwirkende, Lizenz ODbL.
