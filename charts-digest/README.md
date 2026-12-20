> 🇩🇪 Deutsche Version. English: [README.en.md](README.en.md)

# charts-digest

Schickt einmal täglich eine **Pushover-Zusammenfassung** der Songs, die in den
letzten 24 h neu in die Library einsortiert wurden – gruppiert nach Quelle
(Aktuelle Charts, Schweizer Musik, FLASHBACK FM, Energy, manuell angefordert …).

Reiner Melde-/Report-Dienst der `charts-*`-Familie (wie
[`charts-watchdog`](../charts-watchdog) und [`charts-dashboard`](../charts-dashboard)) –
er fasst **keine** Audiodateien an und lädt nichts nach.

## Wie es funktioniert

```
charts-import  ──schreibt pro einsortiertem Song──►  .charts-imported-log.jsonl
                                                              │
charts-digest  ──liest Log, filtert auf 24 h, gruppiert──────┘
      │
      ▼
  Pushover: "🎉 N neue Songs in deiner Library" (nach Quelle)
```

1. `charts-import` schreibt bei **jedem** einsortierten Song eine Zeile ins
   Import-Log (`.charts-imported-log.jsonl` im State-Ordner):
   `{ts, source, artist, title}`; erfolgreiche YouTube-Imports erhalten zusätzlich
   `youtube_mode` (`manual` oder `automatic`).
2. `charts-digest` wartet bis zum Zielzeitpunkt (Default **09:00**), liest das
   Log, filtert auf das Rückblick-Fenster (Default **24 h** = Vortag) und
   gruppiert die Songs nach Quelle.
3. Es sendet eine formatierte Pushover-Meldung mit Emoji je Quelle. Gab es
   nichts Neues, bleibt es standardmäßig still (kein „0 Songs"-Spam).
4. Danach wird das Log kompakt neu geschrieben (Einträge älter als
   `LOG_RETENTION_DAYS` werden verworfen), damit es nicht unbegrenzt wächst.

**Vertrauenswürdige Datengrundlage:** Der Dienst rät **nicht** über
Datei-Zeitstempel (mtime) oder Titel – er nutzt ausschließlich das, was
`charts-import` beim Import tatsächlich protokolliert hat (korrekte Quelle,
kanonischer Name). Ein nachträgliches Retaggen/Cover-Nachrüsten verfälscht die
Zusammenfassung also nicht.

## Manuell auslösen (jederzeit)

Unabhängig vom täglichen Zeitplan lässt sich die Zusammenfassung sofort
anstoßen (sendet auch bei 0 neuen Songs eine ehrliche Rückmeldung):

```bash
docker exec charts-digest python -m app.main --now
```

## Aufbau der Pushover-Meldung

Sobald im Rückblick-Fenster zugeordnete YouTube-Imports vorkommen, stehen vor
den Songdetails zwei zusätzliche Summen: **YouTube manuell: N** und
**YouTube automatisch: N** (auch der jeweils andere Modus mit `0`).
Gezählt werden erfolgreiche Imports, keine Downloads, Versuche oder
Quarantänedateien. Wie bisher werden Künstler/Titel innerhalb jeder
Herkunftsgruppe einmal gezählt; die Modussummen addieren diese Gruppenzahlen.
Bestehende Herkunftsgruppen und deren Zählweise bleiben erhalten.
Beide Summen bleiben bei gekürzten Songdetails sichtbar.

Der Modus stammt aus dem Manifest und wird von der aktualisierten
`charts-import`-Version protokolliert. Alte Einträge mit genau `source=youtube`
zählen weiterhin als manuell. Bei älteren kombinierten Quellen ohne Modusfeld
wird **kein** automatischer Modus nachträglich geraten: Playlist-/Kanalnamen
können selbst `+youtube` enthalten. Daher für vollständige zukünftige Summen
**Import und Digest** aktualisieren; Download und Songrequest bleiben unverändert.
Bestehende Protokolle werden nicht umgeschrieben. Ungültige Modusfelder erzeugen
eine Warnung und werden nicht in den Modussummen gezählt.

Download, Import und Tagesbericht verwenden dieselben lesbaren Herkunftslabels,
etwa **FLASHBACK FM + Weihnachten-Pop**. Das bedeutet: derselbe Song wurde von
beiden Listen angefordert, nicht dass die Playlists vereinigt wurden. Energy-
Kanalnamen werden aus den mitgeführten Labels übernommen; ein Song aus mehreren
Kanälen erscheint einmal mit allen Namen. Alte Einträge ohne Kanalherkunft
bleiben **Energy**. Die Kopfzeile zählt **Herkunftsgruppen**, nicht unabhängige
Anbieter; kombinierte Quellen sind eine eigene Gruppe. Gespeicherte Quellen
werden nicht umgeschrieben, fertige Playlist-Mitgliedschaft wird nicht behauptet.
Energy und der Kanalname werden mit einem Punkt getrennt, z. B. **Energy · Energy 10s**.

Eine Quellenübersicht ist durch eine Leerzeile von Zeitraum und Anzahl getrennt.

Die Szenennamen aus dem Importprotokoll bleiben erhalten, etwa
**🎸 Mundart-Pop**. Ein Song für mehrere Szenen erscheint einmal unter
der kombinierten Herkunft. Sonderzeichen in diesen Namen werden für HTML
maskiert. Bereits vorhandene alte Protokolle werden nicht umgeschrieben.
Auch frühere `Mundart:`-Quellen werden mit Gitarre und ohne festen Prefix
angezeigt. Einfache alte `Mundart:`- und neue `Playlist:`-Quellen mit
demselben Szenennamen werden für den Bericht zusammengefasst und gemeinsame
Songs innerhalb dieser Gruppe einmal gezählt. Kombinierte Quellen bleiben
eigenständige Gruppen; das Importprotokoll wird dafür nicht geändert.
Der alte technische Quellenname `.charts-scene-missing` erhält die
lesbare Bezeichnung **🎸 Szenen-Tophits**, ohne eine unbekannte Zuordnung
nachträglich zu erfinden. Die Hauptquelle `mundart` behält ihre Schweizer Flagge.

Die ersten Zeilen der Meldung sind eine **Übersicht** mit jeder Quelle und ihrer Song-Anzahl, größte zuerst, eine Quelle pro Zeile (z. B. `⚡ Energy · 59`, `🙋 Manuell angefordert · 12`, `📤 Manuell hochgeladen · 8`; keine Trennlinie, vor dem ersten Quellen-Block steht eine Leerzeile). Layout der Übersicht (in allen Diensten gleich): bei einem Eintrag entfällt sie (der Block darunter trägt die Zahlen), bei zwei Einträgen steht sie in einer Zeile mit ` · `, ab drei Einträgen eine Zeile pro Eintrag. So geht keine Quelle verloren, auch wenn die Detailliste darunter gekürzt wird. Gruppen, die nicht mehr passen, stehen in der Schlusszeile „… und N weitere“ statt stillschweigend zu fehlen. `DIGEST_MAX_PER_SOURCE` behält seine Bedeutung (Limit pro Quelle mit eigenem Hinweis). Der Text hält immer Pushovers 1024-Zeichen-Limit ein (so gemessen, wie Pushover ihn erhält, HTML-escaped). Ist die Liste zu lang, wird nur zwischen ganzen Einträgen gekürzt und mit genau einer Zeile „… und N weitere“ abgeschlossen; Kopfzeile und Übersichtszeile werden nie abgeschnitten.

Wenn viele lange Herkunftsnamen die vollständige Übersicht über 360 Zeichen bringen, zeigt die kompakte Digest-Übersicht weiterhin **eine Quelle pro Zeile** (Emoji und Anzahl). Sie wird nicht zu einer einzigen, auf dem Handy umbrochenen Zeile zusammengedrängt.

## Konfiguration (zentrale `.env`)

| Variable | Default | Bedeutung |
|----------|---------|-----------|
| `DIGEST_HOUR` | `9` | Uhrzeit (Stunde, lokale Zeit) der täglichen Meldung. |
| `DIGEST_MINUTE` | `0` | Minute der täglichen Meldung. |
| `DIGEST_WINDOW_HOURS` | `24` | Rückblick-Fenster in Stunden (24 = seit gestern zur selben Zeit). |
| `DIGEST_MAX_PER_SOURCE` | `100` | Sicherheitsnetz je Quelle; der echte Deckel ist Pushovers 1024-Zeichen-Limit (lange Titel werden am Ende gekürzt). Rest als „… und N weitere“. |
| `DIGEST_NOTIFY_WHEN_EMPTY` | `0` | Auch bei 0 neuen Songs eine Meldung senden (`1`) oder still bleiben (`0`). |
| `DIGEST_LOG_RETENTION_DAYS` | `7` | Import-Log-Einträge älter als so viele Tage werden beim Lauf verworfen. |
| `DIGEST_RUN_ON_START` | `0` | Beim Container-Start sofort eine Zusammenfassung senden (nur zum Testen). |
| `PUSHOVER_TOKEN` / `PUSHOVER_USER` | – | Pushover-Zugang (ohne bleibt der Dienst still, nur Log). |
| `PUSHOVER_DEVICE_DIGEST` | – | Zielgeräte in der zentralen `.env`, kommagetrennt. Leer = keine Meldung. Kein globaler Rückfall; Gerätevalidierung muss erfolgreich sein. |
| `PUSHOVER_SOUND` | `magic` | Benachrichtigungston für die Tages-Zusammenfassung. Gültige Pushover-Töne: `pushover, magic, cosmic, intermission, bike, bugle, cashregister, classical, falling, gamelan, incoming, mechanical, pianobar, siren, spacealarm, tugboat, alien, climb, persistent, echo, updown, none` (= still), `vibrate`. Leer = Account-Default. Über `PUSHOVER_SOUND_DIGEST` in der `compose.yml` überschreibbar. |

> **Pushover einrichten (optional).** Benachrichtigungen sind komplett optional –
> ohne `PUSHOVER_TOKEN`/`PUSHOVER_USER` bleibt der Dienst still (nur Log). Du
> brauchst **zwei** Werte aus deinem Pushover-Account
> ([pushover.net](https://pushover.net)):
> 1. `PUSHOVER_USER` – dein persönlicher **User-Key** (nach dem Login oben im
>    Dashboard sichtbar).
> 2. `PUSHOVER_TOKEN` – das **API-Token einer eigenen Application**, die du
>    einmalig unter „Create an Application/API Token" anlegst.
>
> Der **Absendername** der Nachricht ist der **Name dieser Application** –
> änderbar nur im Pushover-Web (Application bearbeiten), nicht über eine Variable
> hier. Benennst du die App um, kommen neue Nachrichten unter dem neuen Namen.
> **Tipp:** Nenne die Application beim Anlegen `charts-stack`.

## Container

| Container | Zweck |
|-----------|-------|
| `charts-digest` | Scheduler-Loop: wartet bis zur Zielzeit, sendet die Zusammenfassung. Kein Webserver. |

Nutzt dieselben kopierten Bausteine wie die Schwester-Dienste
(`notify.py`/`status.py`) – keine Laufzeit-Abhängigkeit.

## Daten & Pfade

| Host-Pfad | Zweck |
|-----------|-------|
| `charts-stack/state` | Import-Log (`.charts-imported-log.jsonl`) + Status (`.charts-status/`) |

Es wird **kein** Music-Ordner gemountet – der Dienst liest nur das Log.

## Betrieb

```bash
docker compose up -d --build charts-digest   # bauen + starten
docker logs -f charts-digest                  # Scheduler/Läufe beobachten
docker exec charts-digest python -m app.main --now   # sofort senden
```

Der Dienst erscheint auf dem **charts-dashboard** in der Überwachungs-Zone
(Status, letzter Lauf, nächster geplanter Lauf, kumulierte Zusammenfassungen).

Ein fehlgeschlagener Tageslauf verbraucht den Tages-Slot **nicht**: Das
Einmal-pro-Tag-Gate wird nur bei echtem Erfolg gestempelt. Ein gescheiterter
Lauf (z. B. ein Pushover-/Netzfehler) wird beim nächsten Poll am selben Tag
erneut versucht, statt still bis morgen verloren zu gehen. Bei einem
fehlgeschlagenen Lauf kommt zudem eine Pushover-Meldung — der Watchdog sieht nur
den Container-Zustand, nicht einen fehlgeschlagenen Lauf in einem weiterhin
laufenden Container.

## Rechtlicher Hinweis

Reiner Benachrichtigungsdienst – lädt oder verändert keine Inhalte. Siehe die
Haupt-[README](../README.md) für den rechtlichen Rahmen des gesamten Stacks.
