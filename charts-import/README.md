> 🇩🇪 Deutsche Version. English: [README.en.md](README.en.md)

# charts-import

Der globale Benachrichtigungsmodus in charts-config kann Import-Sammel- und
Fehlermeldungen stummschalten; persönliche Songrequest-Meldungen bleiben
unabhängig. Siehe [Pushover im Stack](../README.md#pushover-getrennte-empfänger--separate-recipients).

Erfolgreiche YouTube-Imports erhalten im Import-Log zusätzlich
`youtube_mode=manual` oder `youtube_mode=automatic`. Die Zuordnung verwendet
die Manifestquellen und die vom automatischen Fallback gespeicherte Video-ID,
nicht den Dateinamen oder die Audiobitrate. Das bestehende `source`-Feld samt
Playlist-Herkunft bleibt unverändert. Der Tages-Digest zeigt daraus getrennte
Summen; fehlgeschlagene oder quarantänisierte Dateien erhalten keinen
erfolgreichen Import-Eintrag. Das manuelle `accept_anyway=True` und alle
Qualitätsprüfungen bleiben unverändert.

Nach einem erfolgreichen Import stösst charts-import den Hitparaden-Abgleich
auch dann an, wenn Künstler und Titel nach Normalisierung mit einem Eintrag im
gespeicherten Hitparaden-Cache übereinstimmen – unabhängig von der Importquelle,
also auch bei manuell angeforderten YouTube-Songs. Die bisherige Erkennung
über die Quelle `hitparade` bleibt bestehen. Fehlt der Cache, ist kein
Cache-Abgleich möglich; andere Schreibweisen als diese Normalisierung werden
nicht zuverlässig erkannt. Der Abgleich läuft im Hitparaden-Dienst und kann
bei einer grossen Library mehrere Minuten dauern.

Die Duplikatprüfung unterscheidet in Klammern benannte Remixe vom Original
und von anderen Remixen. Andere Schreibweisen sind nicht zuverlässig abgedeckt;
die separat konfigurierten Quarantänefilter bleiben unverändert.

Sortiert die von **slskd** heruntergeladenen Chart-Songs automatisch in die
**Navidrome-Library** ein und räumt den Download-Ordner nach einer gewissen
Zeit wieder auf.

Das Schwester-Projekt zu [`charts-sync`](../charts-sync): Während `charts-sync`
die fehlenden Chart-Songs ermittelt (`missing.txt`) und die Playlist pflegt,
kümmert sich `charts-import` um die Dateien, die anschliessend per slskd
geladen wurden. `charts-sync` fasst bewusst **keine** Audiodateien an, deshalb
ist das Einsortieren + Aufräumen ein eigener, unabhängiger Dienst.

---

## Charts-Automatisierung – Gesamtübersicht

`charts-import` ist Teil einer Kette aus drei Diensten, die zusammen den
Chart-Workflow vollständig automatisieren. Jeder läuft als eigener Container
mit eigenem Intervall; Compose nutzt eine gemeinsame `.env`. Die Kopplung
erfolgt über den Projekt-State und die Musik- und Download-Ordner.
Ergänzt wird die Familie durch [`charts-songrequest`](../charts-songrequest),
eine optionale Web-UI zum **manuellen** Anfordern einzelner Songs. Deren
Downloads holt `charts-import` über das Manifest automatisch in die Library
(Label `manuell`).

Schwester-Projekte: [`charts-sync`](../charts-sync) · [`charts-download`](../charts-download) · [`charts-songrequest`](../charts-songrequest)

### Flow mit Default-Zeiten

```
┌─────────────────────────────────────────────────────────────────────┐
│                    Charts-Automatisierung                          │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  ① charts-sync                              (alle 12 Stunden)      │
│     │  Holt aktuelle Deezer-Charts (API)                           │
│     │  Gleicht ab gegen /volume2/music/Music (Library)             │
│     │  Schreibt charts.m3u / mundart.m3u                          │
│     │  Schreibt missing*.txt (fehlende Songs je Playlist)          │
│     │  Pushover: missing-Liste aufs Handy                          │
│     ▼                                                               │
│  ② charts-download                          (alle 60 Minuten)      │
│     │  Liest missing.txt                                           │
│     │  Prueft fehlgeschlagene Downloads → raeumt auf, gibt frei    │
│     │  Sucht pro Song via slskd-API (max. 10/Lauf)                 │
│     │  Waehlt bestes MP3 >= 256 kbps (Singles vor Compilations)    │
│     │  Stoesst Download in slskd an                                │
│     ▼                                                               │
│  slskd                                      (laeuft dauerhaft)     │
│     │  Laedt die Songs von anderen Soulseek-Nutzern               │
│     │  Songs landen in /volume2/music/Charts/                      │
│     │  Teilt ~500 Chart-Downloads + ~400 SeedShare-Songs           │
│     ▼                                                               │
│  ③ charts-import                            (alle 30 Minuten)      │
│     │  Scannt /volume2/music/Charts/ nach fertigen Downloads       │
│     │  Wartet MIN_AGE_SECONDS (120s) ab (keine halben Dateien)     │
│     │  Liest Tags → kopiert nach Music/<Artist>/<Album>/<Track>    │
│     │  Raeumt auf: KEEP_LATEST=500 (neueste behalten, Rest weg)   │
│     │  Pushover: importierte Songs melden (mit Playlist-Herkunft)  │
│     ▼                                                               │
│  Navidrome                                  (scannt periodisch)    │
│     │  Sieht die neuen Songs beim naechsten Scan                   │
│     ▼                                                               │
│  ① charts-sync (Resync-Trigger, ~1 Min)                            │
│     charts-import meldet "neue Songs da" → charts-sync laeuft       │
│     sofort → Song faellt aus missing.txt, kommt in die Playlist    │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

Neue **Chart-Einträge** erkennt charts-sync über sein reguläres Intervall
(alle 12 h). **Nachgeladene Songs** landen dagegen fast sofort in der Playlist:
charts-import setzt nach dem Einsortieren ein Signal, das charts-sync innerhalb
von ~1 Minute zu einem Lauf veranlasst (Resync-Trigger).

### Dienste im Überblick

| Dienst | Aufgabe | Intervall | Schlüssel-Einstellungen |
|--------|---------|-----------|------------------------|
| **charts-sync** | Findet Lücken, schreibt Playlist + missing.txt, meldet aufs Handy | 12 h | `SYNC_INTERVAL_HOURS`, `MATCH_THRESHOLD`, `NOTIFY_MISSING_LIMIT` |
| **charts-download** | Lädt fehlende Songs via slskd-API, Retry bei Fehlschlägen | 60 min | `MAX_PER_RUN=10`, `MIN_BITRATE=256`, `DRY_RUN`, `SLSKD_API_KEY` |
| **charts-import** | Sortiert Downloads in Library ein, hält Share stabil | 30 min | `KEEP_LATEST=500`, `COPY_MODE=1`, `MIN_AGE_SECONDS=120` |

### Verzeichnisse auf dem NAS

| Pfad | Zweck |
|------|-------|
| `/volume2/music/Charts/` | slskd-Downloads |
| `charts-stack/state/` | Fehllisten und gemeinsame Betriebsdaten |
| `/volume2/music/Music/` | Navidrome-Library (Ziel des Imports) |
| `/volume2/music/SeedShare/` | Dauerhafter Seed-Ordner (Leecher-Schutz) |
| `/path/to/charts-stack/` | Stack-Projektordner (eine `compose.yml` + eine zentrale `.env` für alle Dienste) |

---

## Inhaltsverzeichnis

- [Überblick](#überblick)
- [Gesamt-Workflow](#gesamt-workflow)
- [Funktionsweise](#funktionsweise)
- [Projektstruktur](#projektstruktur)
- [Architektur & Module](#architektur--module)
- [Installation auf dem Synology NAS](#installation-auf-dem-synology-nas)
- [Konfiguration (`.env`)](#konfiguration-env)
- [Verzeichnis-Layout](#verzeichnis-layout)
- [Kopieren vs. Verschieben & Aufräumen](#kopieren-vs-verschieben--aufräumen)
- [Betrieb & Wartung](#betrieb--wartung)
- [Troubleshooting](#troubleshooting)
- [Ausbaupfad: Automatisierte Suche mit Soularr](#ausbaupfad-automatisierte-suche-mit-soularr)
- [FAQ](#faq)

---

## Überblick

| Eigenschaft            | Wert |
|------------------------|------|
| Quelle                 | slskd-Download-Ordner (`/volume2/music/Charts`) |
| Ziel                   | Navidrome-Library (`/volume2/music/Music/<Artist>/<Album>/<Track>`) |
| Basis-Image            | `python:3.12-slim` |
| Abhängigkeiten         | `httpx`, `mutagen` |
| Betriebsmodus          | Endlosschleife mit konfigurierbarem Intervall (Minuten) |
| Import-Modus           | Kopieren (Standard, Original bleibt zum Seeden) oder Verschieben |
| Aufräumen              | Anzahl-basiert (`KEEP_LATEST`: die N neuesten behalten, Standard 500; `all` = nie löschen) oder alter-basiert (`RETENTION_DAYS`) |
| Läuft als              | `youruser:users` (PUID 1027 / PGID 100), wie Navidrome |
| Benachrichtigungen     | Pushover (optional, wenn Songs importiert wurden) |

---

## Gesamt-Workflow

`charts-import` ist ein Baustein einer Kette aus mehreren Diensten:

```
Deezer-Charts
     │
     ▼
charts-sync ───► missing.txt        (welche Chart-Songs fehlen in der Library)
     │           charts-stack/state/missing.txt
     ▼
slskd ─────────► lädt fehlende Songs nach /volume2/music/Charts/
     │
     ▼
charts-import ─► kopiert nach /volume2/music/Music/<Artist>/<Album>/<Track>
     │           und hält den Charts-Ordner auf KEEP_LATEST Dateien
     ▼
Navidrome ─────► sieht die neuen Songs beim nächsten Scan
     │
     ▼
charts-sync ───► matcht sie beim nächsten Lauf in die Playlist
```

So schliesst sich der Kreis: Ein Song, der heute in der `missing.txt` steht,
wird via slskd geladen, von `charts-import` einsortiert und landet beim
nächsten `charts-sync`-Lauf automatisch in der Charts-Playlist.

---

## Funktionsweise

Ein Lauf besteht aus zwei Schritten:

1. **Import** (`importer.py`)
   - `DOWNLOADS_DIR` rekursiv nach Audiodateien scannen.
   - Nur **stabile** Dateien nehmen (seit `MIN_AGE_SECONDS` nicht mehr
     verändert), damit keine halbfertigen Downloads einsortiert werden.
   - **Manifest-Pflicht (`REQUIRE_MANIFEST=1`, Default):** Nur Dateien mit
     einem Eintrag im charts-download-Manifest werden importiert – also nur
     Songs, die charts-download **gezielt** geladen hat. Der Downloads-Ordner
     enthält oft ganze Sampler-/Album-Ordner, die beim Song-Download von
     Soulseek mitkamen; ohne diese Sperre würde daraus wahllos importiert (z. B.
     Compilation-Versionen), und zwar bei **jedem** Lauf erneut, solange die
     Quelldateien im geteilten Ordner liegen. Mit `REQUIRE_MANIFEST=0` wird
     alles importiert, was zuordenbar ist (z. B. für manuell abgelegte Dateien).
   - Aus den Tags den Zielpfad `Music/<Artist>/<Album>/<Track>.<ext>` bilden.
   - Datei **kopieren** (`COPY_MODE=1`) oder **verschieben** (`COPY_MODE=0`).
   - **Duplikat-Schutz (Ordner-lokal):** Liegt im Ziel-Album-Ordner bereits
     eine Datei mit demselben Track-Namen (unabhängig von Dateiname,
     `(n)`-Suffix und Endung), wird übersprungen. So entstehen keine
     `(2)/(3)`-Duplikate, auch wenn derselbe Song von mehreren Anbietern mit
     unterschiedlichen Dateinamen geladen wurde. Der Lauf ist dadurch
     **idempotent**.
   - **Duplikat-Schutz (albumübergreifend):** Zusätzlich wird geprüft, ob
     derselbe Song bereits in einem **anderen** Album-Ordner desselben
     Künstlers liegt. Das deckt den häufigen Fall ab, dass eine andere Quelle
     (z. B. Lidarr) den Song schon als Album-Track führt (`Into You (2016)/
     Ariana Grande - Into You - 01 - Into You.mp3`), während charts-download ihn
     als Single laden würde (`Into You/Into You.mp3`). Ohne diese Prüfung
     entstünden zwei Album-Ordner (Dublette) für denselben Song. Verglichen wird
     über den normalisierten **Songtitel**, damit die abweichende Datei-/Album-
     Benennung keine Rolle spielt.
     Ohne `replace` wird nach der bestehenden Ausschussprüfung übersprungen,
     ohne zusätzlich beide Dateien für einen Upgrade-Vergleich zu dekodieren.
     Dauer-/Upsampling-Prüfungen bleiben aktiv, soweit konfiguriert.
   - **Qualitäts-Upgrade (`replace`):** Trägt der Manifest-Eintrag
     `"replace": true` (von `charts-songrequest` bei „bessere Version laden"
     gesetzt) **und** ist die neue Datei qualitativ besser als die vorhandene, wird
     die vorhandene **ersetzt** statt übersprungen: die alte Version wandert in
     einen Papierkorb (`MUSIC_DIR/.charts-trash/<YYYYMMDD>/`, reversibel), die
     neue landet an derselben Stelle (keine Dublette). Ist die neue **nicht**
     besser, bleibt alles wie es ist (kein sinnloser Tausch). Die gemessene
     Frequenzgrenze entscheidet vor der angegebenen Bitrate; ist sie nicht
     messbar, wird die Bitrate verglichen. Scheitert das Verschieben in den
     Papierkorb, wird der Fehler protokolliert und das Upgrade abgebrochen:
     Original und Download bleiben erhalten. Der Papierkorb
     wird automatisch geleert (Einträge älter als `TRASH_RETENTION_DAYS`, Standard
     30 Tage) – kein manuelles Aufräumen nötig.

   - **Türsteher:** bevor eine Datei einsortiert wird, prüft charts-import, ob
     sie brauchbar ist. Abgelehnt wird bei einem Ausschluss-Keyword im Namen
     (Lyrics/Remix/Live/Acapella …) oder wenn kein brauchbarer Artist
     ermittelbar ist (`Unknown Artist`). Abgelehnte Dateien werden nach
     `_rejected` verschoben (Quarantäne, nicht gelöscht) und der Song im
     charts-download-State freigegeben, damit er neu (möglichst besser) geladen
     wird. So landet kein Müll in der Library, egal woher die Datei kommt.
     Abschaltbar über `REJECT_ENABLED=0`.
   - **Cover einbetten:** für einsortierte Songs (Manifest-Treffer) wird das
     passende Cover über die konfigurierten Quellen (iTunes→Deezer) gesucht und
     direkt in die MP3 eingebettet (als ID3-Tag, **keine** separate `cover.jpg`). Bei
     `OVERWRITE_COVER=1` wird ein bereits vorhandenes Cover ersetzt (wichtig bei
     Songs aus Compilations, die das Sampler-Cover mitbringen). Das Cover wird
     außerdem **quadratisch** gemacht (mittig zugeschnitten), damit es beim
     Abspielen nicht verzerrt aussieht. Abschaltbar über `EMBED_COVERS=0`.

2. **Cleanup** (`cleanup.py`)
   - Standard: die neuesten `KEEP_LATEST` Downloads behalten, den Rest löschen.
   - Alternativ (`KEEP_LATEST=0`): Downloads älter als `RETENTION_DAYS` löschen.
   - Nur erkannte Audiodateien zählen; versteckte Dateien und Ordner sowie
     andere Dateitypen bleiben unangetastet. `_rejected` hat eine eigene
     Aufbewahrungsregel.
   - Quarantäne-Audiodateien mit eindeutigem Künstler-/Titel-Treffer und
     nachweislich guter Library-Version werden in den Papierkorb verschoben.
     Dafür müssen Künstlerordner und Titel eindeutig sein; berücksichtigt werden
     MP3 ab `MIN_BITRATE` sowie FLAC, ALAC und PCM-WAV. Bei aktivierter
     Upsamplingprüfung muss das MP3-Ergebnis messbar und unauffällig sein.
     Fehlende Metadaten, mehrere Treffer oder nicht prüfbare Qualität führen
     nicht zum vorzeitigen Verschieben.
   - Übrige Quarantäne-Audiodateien kommen nach
     `REJECTED_RETENTION_DAYS` (Standard 90) ebenfalls in den Papierkorb.
     `0` schaltet nur diese Altersregel ab. Das Alter wird in
     `state/.charts-quarantine-index.json` ab erstmaliger Erfassung verfolgt,
     nicht anhand alter Datei-mtime; bestehende Dateien erhalten bei Einführung
     daher die volle Frist. Geänderte Dateien beginnen erneut. Bei defektem
     oder nicht schreibbarem Index wird die Quarantänebereinigung ausgesetzt.
     Andere Dateitypen und Unterordner werden nicht automatisch bereinigt.
   - Für diese Quarantäne-Dateien läuft die Papierkorbfrist ab dem Verschieben;
     danach werden sie gemäss `TRASH_RETENTION_DAYS` endgültig gelöscht.
     Sie erscheinen im Config-Papierkorb, können aber dort nicht automatisch
     wiederhergestellt werden; eine Rückholung erfolgt manuell aus dem
     Quarantäne-Unterordner des Papierkorbs.
     Die bestehende mtime-Regel für den Upgrade-Papierkorb bleibt unverändert.
   - Danach leere, nicht versteckte Unterordner entfernen.

Ist die **Lidarr-Integration** konfiguriert (`LIDARR_URL` + `LIDARR_API_KEY`),
werden die neu importierten Künstler anschließend in Lidarr auf *unmonitored*
gesetzt (bzw. direkt unmonitored neu angelegt). So kennt und taggt Lidarr die
Chart-Singles, lädt aber **nicht** deren kompletten Katalog herunter. Damit
kann Lidarrs normales Monitoring für echte Alben/Compilations aktiviert bleiben.
Am besten in Lidarr zusätzlich „Watch Root Folders for file changes" abschalten,
sonst grabbt Lidarr evtl. schon, bevor charts-import reagieren kann. Fehler der
Lidarr-Anbindung werden nur geloggt und beeinträchtigen den Import nicht.

Die Artist-Liste wird einmal pro Import-Batch geladen. Neue Künstler werden
nur bei exaktem normalisiertem Namenstreffer angelegt, niemals anhand des ersten
beliebigen Lookup-Treffers. Eine bereits vorhandene `foreignArtistId` wird
wiederverwendet statt doppelt angelegt. Gemeinsame Credits werden nicht blind an
`&`/`feat.` zerlegt; ohne sicheren Treffer wird mit Loghinweis übersprungen.
Resync-Signale werden **vor** optionalen Push-/Lidarr-Aufrufen gesetzt, damit
deren Timeouts die Playlist-Aktualisierung nicht zurückhalten. Die Zeit für
den eigentlichen Import und Cleanup bleibt davon unberührt.

Da der eine `Music`-Ordner die Single Source of Truth fürs Matching ist und
Lidarr die Chart-Singles nicht verwaltet, erscheinen diese Chart-Songs in Lidarr
als „Unmapped Files". Das ist gewollt und harmlos – Lidarr listet sie nur.

> **⚠️ Wichtig, wenn Lidarr denselben `Music`-Root teilt – Lidarrs Umbenennen
> AUSSCHALTEN.** charts-import legt eine Single als
> `Music/<Künstler>/<Titel>/<Titel>.mp3` ab. Ist in Lidarr **Settings → Media
> Management → Rename Tracks** AN, benennt ein Lidarr-Scan denselben Track in
> einen eigenen `<Album> (Jahr)/<NN - Titel>`-Albumordner um und lässt den
> ursprünglichen charts-import-Ordner stehen – es entstehen **zwei Ordner für
> einen Song**. „Unmonitored" verhindert das NICHT (Monitoring steuert nur das
> *Herunterladen*, nicht Lidarrs Dateiverwaltung). Gegen doppelte
> `(Jahr)`-Ordner: in Lidarr **Rename Tracks → AUS** und **Rescan Artist Folder
> after Refresh → Never/Manual** setzen („Show Advanced" aktivieren, um sie zu
> sehen), oder Lidarr einen eigenen Root-Ordner getrennt vom `Music`-Ordner des
> charts-stacks geben. Mit ausgeschaltetem Umbenennen kennt und taggt Lidarr die
> Songs weiterhin, hört nur auf, die Ordner umzubauen.

Wurden neue Songs importiert, folgt optional eine **Pushover-Meldung** (mit der
Liste der einsortierten Titel sowie einer Aufschlüsselung nach Playlist, z. B.
„3 aus charts, 2 aus mundart" – abgeleitet aus dem Manifest) und ein
**Resync-Signal** an `charts-sync`
(`.resync-requested` im State-Ordner). Dieses Signal veranlasst `charts-sync`,
die Playlist innerhalb ~1 Minute zu aktualisieren, statt aufs reguläre
12h-Intervall zu warten.

Zusätzlich zur Sammelmeldung sendet charts-import für jeden **manuell über
charts-songrequest angeforderten** Song eine eigene Verfügbarkeits-Meldung
(„🎵 Dein Song ist da!") an **das Gerät des anfordernden Benutzers**. Das
Zielgerät steht als `notify_device` im Manifest-Eintrag (von charts-songrequest
aus `USER_PUSHOVER_DEVICES` gesetzt). Fehlt das Feld (normale Chart-Downloads,
oder User ohne hinterlegtes Gerät), gibt es keine solche Einzelmeldung – sie
wird nie an alle Geräte gesendet.

Danach wartet der Dienst `INTERVAL_MINUTES` Minuten und wiederholt den Lauf.

---

## Projektstruktur

```
charts-import/
├── app/
│   ├── __init__.py       # Paket-Marker
│   ├── config.py         # Konfiguration aus Umgebungsvariablen
│   ├── tags.py           # Manifest + Tag-Lesung/-Schreiben + Zielpfad-Bildung
│   ├── importer.py       # Scan + Kopieren/Verschieben + Türsteher
│   ├── cover.py          # Cover suchen (iTunes→Deezer), einbetten, quadratisch
│   ├── replaygain.py     # Lautstärke messen (ffmpeg) + ReplayGain-Tag schreiben
│   ├── cleanup.py        # Aufräumen (KEEP_LATEST oder RETENTION_DAYS)
│   ├── lidarr.py         # Chart-Künstler in Lidarr auf unmonitored halten
│   ├── backfill_covers.py    # Einmal-Skript: Cover nachrüsten / --fix-broken
│   ├── backfill_replaygain.py# Einmal-Skript: ReplayGain nachrüsten
│   ├── backfill_metadata.py  # Gemeinsamer Kern: Fehlende-Felder-Entscheidung + Schreiben (Jahr/Album/Track)
│   ├── notify.py         # Optionale Pushover-Benachrichtigung
│   ├── notify_budget.py  # 1024-Zeichen-Budget + Übersichtszeile (geteilte Kopie)
│   └── main.py           # Scheduler-Loop, verbindet alle Module
├── scripts/
│   ├── cleanup_flashback_legacy.py  # Einmal-Skript: alte flashback-Altlasten entfernen
│   ├── backfill_metadata.py         # Einmal-Skript: konservativer Metadaten-Fill (nur Manifest-Songs)
│   ├── fix_youtube_years.py         # Einmal-Skript: Jahr historischer YouTube-Songs korrigieren
│   └── strip_provenance_tags.py     # Einmal-Skript: Herkunfts-/Encoder-Tags aus Chart-Songs entfernen
├── Dockerfile            # python:3.12-slim + ffmpeg, startet app.main
├── compose.yml           # Service-Definition für das NAS
├── requirements.txt      # httpx, mutagen, Pillow
├── .env.example          # Vorlage für die Konfiguration
├── .gitignore
└── README.md             # diese Datei
```

---

## Architektur & Module

### `config.py`

Liest alle Einstellungen aus Umgebungsvariablen (Pfade, Import-Modus,
Aufbewahrungsdauer, Intervall, Pushover). Enthält die Liste der als Musik
erkannten Dateiendungen (`AUDIO_EXTENSIONS`), identisch zu `charts-sync`.

### `tags.py`

Ermittelt Künstler/Album/Titel in dieser Reihenfolge:

1. **Manifest von charts-download** (`MANIFEST_FILE`) – bevorzugt. Enthält die
   echten Chart-Metadaten (Künstler/Titel). Bei einem Treffer werden diese
   Werte verwendet **und** per `mutagen` in die Datei-Tags geschrieben
   (`artist`, `albumartist`, `title`, `album`), damit Navidrome und `charts-sync`
   korrekte Werte sehen. Das Album wird dabei auf den Titel gesetzt (Chart-Songs
   sind Singles), sodass nichts unter „Unknown Album" landet.
   **Jahr-Tagging + Jahr-Nachlauf für ALLE Quellen:** `charts-import` sorgt
   dafür, dass **jeder** importierte Song ein Jahr-Tag bekommt, damit die
   Dekaden-Smart-Playlists in Navidrome Songs aus allen Quellen zeigen (nicht
   nur `charts-energy`/`charts-flashback`). Beim Import wird ein **kostenloses**
   Jahr gesetzt: der Hinweis aus der Jahr-Map `.charts-flashback-years.json` (im
   State-Ordner, von `charts-flashback` **und** `charts-energy` library-mode
   geschrieben; Key = lowercase `artist|title`, `_hint_year`) oder – falls der
   Song bereits in einem Lidarr-`(JJJJ)`-Albumordner liegt – dessen Ordnerjahr.
   Das eingebettete Datum einer frisch geladenen Download-Datei wird **nie**
   vertraut (oft das Upload-/Encode-Jahr, nicht das Release-Jahr). Songs ohne
   freies Jahr werden **pending** in der Jahr-Map markiert. Der periodische
   Backfill (zusammen mit dem Cover/ReplayGain-Nachlauf) löst die pending-Songs
   über die Zeit gegen **MusicBrainz** auf – ratenbegrenzt, pro Lauf gedeckelt,
   mtime-erhaltend: er korrigiert die **charts-energy library-mode
   Dekaden-Mittelwerte** zum echten Jahr und füllt die `sync`/`hitparade`-Songs.
   `charts-energy`/`charts-flashback` lösen ihr Jahr weiterhin selbst vor
   (`charts-energy` mit Dekaden-Mittelwert-Fallback, `charts-flashback` mit
   Titel-Suffix-/MB-Jahr). Knöpfe: `YEAR_BACKFILL_ENABLED`,
   `YEAR_BACKFILL_LIMIT`, `YEAR_BACKFILL_MAX_TRIES` (siehe `.env.example`). Das
   Jahr steht so **nur** im Tag, **nie** im Datei-/Ordnernamen; vorhandene gute
   Jahre werden nie durch eine Vermutung überschrieben.

   Temporäre MusicBrainz-Fehler (etwa HTTP 503) werden als Warnung protokolliert
   und im Fehlerzähler des Jahr-Nachlaufs berücksichtigt. Die Pending-Markierung
   bleibt erhalten; es wird weder ein Fehlversuch hochgezählt noch ein Miss gecacht.

   **Import-Zeit-Metadaten-Resolver (einheitliches sauberes Tagging aus jeder
   Quelle):** zusätzlich zur Freies-Jahr-Reihenfolge läuft zum Import ein
   Resolver pro Song (`app/resolve.py`), der das Release-**Jahr**, ein echtes
   **(Nicht-Kompilations-)Album**, das Albumjahr und eine **Tracknummer**
   auflöst — **Deezer zuerst, MusicBrainz als Fallback**, beide fail-open (ein
   Lookup wirft nie in den Import). Weil jede Quelle (charts-download, Request,
   Upload, YouTube und Upgrade-Ersetzungen) durch denselben Import-Block läuft,
   ist das Tagging konstruktionsbedingt einheitlich — dieselben sauberen
   Jahr/Album/Track-Werte, egal woher die Datei kommt. Kompilations-/
   Sampler-Albumtitel werden über eine titelsichere Heuristik
   (`is_compilation_title`) abgelehnt, sodass eine Single ihr echtes Album oder
   den Songtitel behält, nie einen „Bravo Hits"-Sampler-Namen. Wenn keine
   gültige Tracknummer aufgelöst wird, erhält die Single die Tracknummer `1`.
   Bei einem **Upgrade** (eine bessere Datei ersetzt eine vorhandene) werden
   Jahr, Album und Tracknummer der alten Datei **vor** dem Verschieben in den
   Papierkorb erfasst und als „nie schlechter"-Boden genutzt — eine vorhandene
   Tracknummer bleibt erhalten, wenn der frische Lookup keine liefert. Der Resolver
   *löscht* nur ein veraltetes eingebettetes Datum, übernimmt es nie. Alle
   Schreibvorgänge halten die mtime stabil (Navidromes „date added" bleibt).
   Knöpfe: `IMPORT_RESOLVE_ENABLED` (Hauptschalter, Standard an),
   `IMPORT_DEEZER_RESOLVE_LIMIT` (Deezer-Live-Lookup-Deckel pro Lauf, Standard
   150), `IMPORT_MB_RESOLVE_LIMIT` (MusicBrainz-Live-Lookup-Deckel pro Lauf,
   Standard 25); `MB_ENABLED=0` schaltet den MusicBrainz-Fallback ab. Cache-Hits
   zählen nie gegen die Deckel (Ergebnisse werden unter einem `meta|`-Key
   gecacht).

   **Konservativer Metadaten-Nachlauf für Manifest-Songs (Jahr/Album/Track):**
   der Import-Zeit-Resolver läuft nur auf Songs, die *durch* die Pipeline
   kommen. Eine Datei, die bereits in guter Qualität in der Library liegt (z. B.
   eine 320-kbps-Single **ohne** Jahr), fasst er nie wieder an. Der
   Metadaten-Nachlauf schließt diese Lücke: er läuft — wie der Import selbst
   (`REQUIRE_MANIFEST`-Prinzip) — **nur über die Manifest-Songs** (die der Stack
   selbst geladen/importiert hat), **nicht** über deine hand-kuratierte Sammlung
   oder Kompilationen,    und füllt **nur die FEHLENDEN** Felder — Release-**Jahr**
   / echtes **Album** / **Tracknummer** — über denselben Resolver
   (`app/backfill_metadata.py`). Eine fehlende Tracknummer wird als `1`
   eingetragen, auch wenn der Resolver keine Nummer liefert; bereits positive
   Tracknummern bleiben erhalten. Ein schon als erledigt gespeicherter
   Manifest-Song ohne Tracknummer wird ebenfalls ohne erneute Metadatensuche
   korrigiert. Dateien, die **nicht** im Manifest stehen, werden komplett
   übersprungen (kein Jahr, kein Album, kein Track). Er ist strikt **konservativ: er überschreibt nie
   einen vorhandenen Wert** (ein kuratiertes/Lidarr-Album, ein vom Resolver
   gesetztes Jahr, eine positive Tracknummer bleiben unangetastet). Ein `album`
   gilt als *fehlend*, wenn es leer oder `Unknown Album` ist; ein vorhandenes
   Album gilt auch dann als befüllt, wenn es dem Songtitel entspricht. Ein aufgelöster
   Kompilations-/Sampler-Titel wird nie geschrieben. Die **eine bewusste
   Ausnahme** ist ein Jahr, das aus einem **YouTube**-Import stammt (das
   yt-dlp-Upload-/Veröffentlichungsjahr, nicht vertrauenswürdig): so eine Datei
   trägt einen dauerhaften `TXXX:CHARTS_SOURCE=youtube`-Herkunftsmarker (beim
   Import gesetzt, gegen das Provenance-Stripping whitelistet), und der Nachlauf
   **ersetzt** dieses vorhandene Jahr durch das echte Release-Jahr des Resolvers
   und entfernt danach den Marker. Jeder Schreibvorgang ist **mtime-erhaltend**
   (Navidromes „date added" bleibt). Er läuft als **periodischer Durchlauf** in
   der Scheduler-Schleife (teilt sich `BACKFILL_INTERVAL_HOURS`, die Deezer/MB-
   Deckel und `BACKFILL_SLEEP_MS`), ist pro Lauf gedeckelt
   (`METADATA_BACKFILL_LIMIT`, Standard 50; Cache-Hits sind gratis) und merkt
   sich seinen Fortschritt in `MUSIC_DIR/.charts-metadata-backfill-state.json`,
   sodass eine erledigte Datei nicht jeden Lauf neu abgefragt wird. Fail-open:
   ein Resolver-Miss oder Dateifehler bricht den Lauf nie ab. Knöpfe:
   `METADATA_BACKFILL_ENABLED` (Standard an), `METADATA_BACKFILL_LIMIT`,
   `METADATA_BACKFILL_MAX_TRIES` (Aufgeben nach N Resolver-Misses bei
   Nicht-YouTube-Dateien). Zwei Einmal-Skripte teilen denselben Kern:
   `scripts/backfill_metadata.py` läuft den konservativen Fill auf Wunsch über
   die Manifest-Songs (`--dry-run` Standard, `--apply`, `--limit`), und
   `scripts/fix_youtube_years.py` korrigiert das Jahr **historischer**
   YouTube-Songs (importiert bevor es den Marker gab), ausgewählt über das
   dauerhafte Manifest-Feld `source="youtube"` — nur das Jahr, nichts anderes.

   **Fehlende Jahre und Übersicht:** Bei weiterhin fehlendem Jahr bleibt die
   Datei auch nach einem Teilergebnis ohne Jahr für weitere Versuche vorgemerkt.
   Bei Nicht-YouTube-Dateien folgt nach dem Versuchslimit frühestens nach
   30 Tagen ein neuer Versuch mit frischen Abfragen aktivierter Deezer-/
   MusicBrainz-Quellen innerhalb der bestehenden Budgets;
   alte Cache-Ergebnisse werden hierfür nicht verändert. Für alte, bereits
   erledigte Einträge ohne Zeitstempel beginnt diese Frist bei der ersten
   Erkennung nach dem Update. Ein Ergebnis ist nicht garantiert; bereits
   vorhandene Jahre werden nicht ersetzt (YouTube-Ausnahme siehe oben).
   Nach dem Nachlauf veröffentlicht Import einen datierten Prüfstand der
   passenden Manifest-MP3s in `STATUS_DIR/missing-metadata.json`. Gemeldet
   werden fehlendes Jahr, Album, Tracknummer sowie nicht lesbare Tags. Eine
   fehlende Tracknummer gilt nach dem Backfill als `1` und wird danach nicht
   mehr als fehlend gemeldet. Auch ein Album, das dem Titel entspricht, gilt
   als Platzhalter. Nicht passende
   Manifest-Einträge und andere Dateien sind nicht abgedeckt.

   **Album-Neukorrektur (Opt-in, `scripts/backfill_metadata.py
   --recorrect-albums`):** Standardmäßig *füllt* der Nachlauf nur ein fehlendes
   Album und ändert ein bereits gesetztes nie. Das Flag `--recorrect-albums`
   schaltet einen zusätzlichen Modus ein (standardmäßig **aus**), der ein
   vorhandenes Album neu auflöst und **überschreibt** — aber **nur** für
   Dateien, die den Herkunftsmarker `TXXX:CHARTS_ALBUM_SRC=resolver` tragen.
   Dieser Marker wird gesetzt, sobald der Stack selbst ein Album vergibt (und
   ist gegen das Provenance-Stripping whitelistet, wie `CHARTS_SOURCE`), sodass
   ein **handkuratiertes Album des Users nie überschrieben** wird — es hat
   keinen `resolver`-Marker und wird komplett übersprungen. Der Modus ist bewusst
   **konservativ:** Er ersetzt das gespeicherte Album nur durch ein klar
   **nicht-Kompilation-, nicht-Live-, nicht-Best-of-, nicht-Soundtrack-
   Studioalbum** derselben Aufnahme; findet der Resolver kein solches Album,
   bleibt das vorhandene unangetastet. Der **periodische Durchlauf** und
   `fix_youtube_years.py` **korrigieren Alben nie stillschweigend** — eine
   Album-Neukorrektur passiert nur, wenn du dem Einmal-Skript explizit
   `--recorrect-albums` übergibst.
2. **Datei-Tags** (`mutagen`, `albumartist` bevorzugt).
3. **Fallback** auf den Dateinamen bzw. `Unknown Artist` / `Unknown Album`.

Für den Zielpfad werden die Bestandteile von dateisystem-/SMB-kritischen Zeichen
bereinigt (z. B. `/` → `_`); die **Tags** behalten aber den Originalwert (z. B.
`HUNTR/X`), damit `charts-sync` sauber matcht. Ergebnis:
`Music/<Artist>/<Album>/<Track>.<ext>`.

**Kanonische Künstler-Schreibweise:** Existiert der Künstler bereits als Ordner
in der Library (egal in welcher Groß-/Kleinschreibung), nimmt `charts-import`
dessen **echten** Ordnernamen für Pfad **und** Tag (`canonical_artist`). Das
verhindert Dubletten wie `rod stewart` neben `Rod Stewart` auf case-sensitiven
Dateisystemen (ext4) und lässt die etablierte Schreibweise gewinnen, egal was
Manifest/Tags sagen. Greift für **alle** Dienste, die charts-import nutzt
(songrequest, sync, download, flashback).

**Kanonische Schreibweise via Deezer (letzte Instanz):** Ist der Manifest-Name
eines Chart-Songs noch **GROSS**/verdächtig (z. B. ein durchgerutschter
FLASHBACK-Rohwert wie `OMD / ENOLA GAY`), löst `charts-import` die offizielle
Mixed-Case-Schreibweise **vor** dem Bilden von Pfad/Tags über die offene
Deezer-Such-API auf (`app/deezer.py`, `resolve_canonical`). Das ist die
**zentrale letzte Instanz**, damit nie ein GROSS-Name in die Library gelangt —
auch wenn `charts-flashback` ihn beim Schreiben der missing-Liste nicht sicher
auflösen konnte. Die Treffer-Validierung ist konservativ (asymmetrische
Ähnlichkeits-Schwelle `DEEZER_MATCH_MIN`/`_STRONG`/`_RELAX` + Klammer-Zusatz-
Strip): lieber GROSS lassen als falsch raten. Deezer wird nur bei GROSS-Verdacht
gefragt (saubere Namen bleiben unberührt, kein API-Overhead); das Ergebnis wird
gecacht (`.charts-flashback-deezer-cache.json`, gemeinsam mit flashback).

> **Unlösbare Fälle:** Findet Deezer keinen sicheren Treffer (Alias-Künstler wie
> OMD = „Orchestral Manoeuvres in the Dark", oder ein von FLASHBACK schlicht
> falsch benannter Titel), wird der Song **trotzdem importiert** (keine Lücke in
> der Library) und am Lauf-Ende per **Pushover-Sammelmeldung** zur manuellen
> Prüfung/Umbenennung gemeldet (`✏️ charts-import: N Name(n) prüfen`) — nie wird
> geraten.

**Herkunfts-/Encoder-Tags entfernen:** Beim Einsortieren entfernt `charts-import`
Herkunfts-Spuren aus den Tags (`strip_provenance_tags`): den Kommentar-Frame
(`COMM` – trägt bei Soulseek-Downloads fast immer Uploader-/Release-Group-
Signaturen wie „eXenz", „PMEDIA", `www.t.me/…` oder den fre:ac-Werbetext),
`TENC`/`TSSE` (Encoder/Rip-Tool), die URL-Frames `WXXX`/`WCOM`/`WOAF`/`WPUB`,
`TOWN` (File-Owner) sowie benutzerdefinierte `TXXX`-Freitext-Frames (z. B.
`TXXX:LOG`). Das Stripping entfernt jetzt **zusätzlich** `TMED` (Medientyp),
`WOAR` (Künstler-URL), `TOAL` (Original-Album — nur wenn der Wert `(CD-Rip)`
enthält) und `UFID` (nur wenn der Owner **nicht** die MusicBrainz-URL ist; die
MusicBrainz-Recording-ID bleibt erhalten). So landet keine Quellen-Spur in der
Library.
Zusätzlich (Upload-Seiten-Stempel wie `fordjonly.com`): **bedingungslos** entfernt
werden `WORS`, `TRSN`, `TRSO` (Internetradio-URL/-Name/-Besitzer) sowie `TIT1`,
`TIT3`, `GRP1` (Gruppierung/Untertitel; Player wie Substreamer zeigen `TIT3` als
Titel-Zusatz, z. B. „Power (fordjonly.com)"). **Nur wenn der Wert wie eine
Domain/URL aussieht** (`fordjonly.com`, `www.…`, `http://…`, `t.me/…`,
`@handle`) werden `TPUB`, `TCOP`, `TOPE` entfernt; echter Label-/Copyright-Text
(„Universal Music", „℗ 2020 Sony Music Entertainment") bleibt erhalten. Es
werden nur exakte 4-Zeichen-Frame-IDs geprüft, `TIT2`/`TPE1` etc. sind nie
betroffen.
**Geschützt (nie angefasst):** `TXXX:MusicBrainz*` und `TXXX:*replaygain*`
(Metadaten-IDs + Lautstärke-Normalisierung), die whitelisteten Stack-Marker
`TXXX:CHARTS_SOURCE` und `TXXX:CHARTS_ALBUM_SRC` (werden nie gestrippt) sowie
alle Standard-Tags (Titel/Album/Artist/Datum/Track/Cover). Verlustfrei (nur
Metadaten, kein Re-Encoding).

### `importer.py`

Der eigentliche Import. Scannt den Download-Ordner, prüft die Stabilität jeder
Datei, bildet den Zielpfad und kopiert bzw. verschiebt. Erkennt bereits
vorhandene Dateien über einen Grössenvergleich (günstig und für Dedup
ausreichend) und vergibt bei echten Namenskollisionen ein Zähler-Suffix
(`Track (2).mp3`).

### `cleanup.py`

Räumt den Download-Ordner auf und entfernt danach leere Unterordner. Zwei
Strategien, `KEEP_LATEST` hat Vorrang: entweder die N neuesten Downloads
behalten (`KEEP_LATEST`) oder Downloads älter als `RETENTION_DAYS` löschen. Sind
beide `0`, passiert nichts (Aufräumen deaktiviert).
Die Download-Bereinigung berücksichtigt ausschliesslich Audiodateien mit
unterstützter Endung ausserhalb versteckter Ordner und der Quarantäne.
Versteckte Dateien, Status- und Konfigurationsdateien sowie andere Dateitypen
werden weder mitgezählt noch gelöscht. Nicht-Audiodateien aus Downloads müssen
bei Bedarf separat bereinigt werden. Die separaten Regeln für Quarantäne und
Upgrade-Papierkorb gelten unverändert.

### `replaygain.py`

Misst die Lautheit einer MP3 mit ffmpeg (EBU R128) und schreibt den Track-Gain
als ReplayGain-2.0-Tag (`REPLAYGAIN_TRACK_GAIN`/`_PEAK`). Der Audio-Stream
bleibt unverändert (verlustfrei); ein ReplayGain-fähiger Player regelt die
Wiedergabe-Lautstärke. Zielpegel über `REPLAYGAIN_TARGET_LUFS` (Default −14 LUFS,
Streaming-Niveau). Braucht ffmpeg im Image. Fällt still
aus, wenn ffmpeg fehlt. **Hinweis:** Damit es hörbar wird, muss im Abspieler
(Navidrome-Web bzw. App) der ReplayGain-Modus aktiviert sein.

### `lidarr.py`

Optionale Lidarr-Integration (nur aktiv mit `LIDARR_URL` + `LIDARR_API_KEY`).
Setzt nach jedem Import die neu importierten Chart-Künstler in Lidarr auf
*unmonitored* (bzw. legt sie direkt unmonitored an), damit Lidarr sie kennt und
taggt, aber nicht ihren kompletten Katalog herunterlädt. Fehler werden nur
geloggt und beeinträchtigen den Import nicht.

### `backfill_covers.py`

Einmal-Skript (kein Teil des Scheduler-Loops). Rüstet Cover für die bestehende
Library nach. Ohne Flag nur fehlende Cover; mit `--fix-broken` werden zusätzlich
rechteckige Cover (CD-Scans) der **Chart-Songs** (Playlist-Einträge in
`PLAYLIST_DIR`) durch das quadratische Cover ersetzt. Mit
`--force-refresh` wird bei **allen** Chart-Songs das Cover neu geholt (Quelle laut
`COVER_SOURCES`, i. d. R. iTunes-Single-Artwork), auch bei bereits quadratischen
(nötig für Kassetten-/CD-Hüllen-Scans sowie um alte, schlechtere Cover wie eine
Demo-EP durch das dedizierte Single-Cover zu ersetzen). `--dry-run`
zeigt nur an, was passieren würde. Siehe „Betrieb & Wartung".

### `backfill_replaygain.py`

Einmal-Skript. Rüstet ReplayGain-Tags für die bestehenden **Chart-Songs** nach
(nur Playlist-Einträge, `PLAYLIST_DIR`). `--dry-run` zählt nur, `--overwrite`
berechnet auch vorhandene neu. Siehe „Betrieb & Wartung".

### `backfill.py` (automatisch, im Scheduler-Loop)

Anders als die beiden manuellen `backfill_*`-Einmal-Skripte läuft dieses Modul
**automatisch** mit: Der Import ist „fail-open" — ist beim Einsortieren eine
externe Quelle kurz nicht erreichbar (iTunes/Deezer für Cover, ffmpeg für
ReplayGain), wird der Song **trotzdem** importiert, dann aber ohne Cover/RG. Da
charts-import bereits vorhandene Songs nie wieder anfasst, bliebe diese Lücke
sonst dauerhaft. `backfill.py` holt sie periodisch nach (`BACKFILL_INTERVAL_HOURS`,
Default 24 h), nur über die **Chart-Songs aus dem Manifest** — die übrige
(Lidarr-)Library bleibt unangetastet. Es bettet fehlende Cover ein und berechnet
fehlendes ReplayGain; vorhandene Cover/Tags werden nie überschrieben.
Zusätzlich gleicht der Backfill **GROSS geschriebene flashback-Namen** gegen die
offizielle Deezer-Schreibweise ab (`BACKFILL_RECANON=1`, Default an): Nur bei
einem **sicheren** Deezer-Treffer wird umbenannt (Library-Ordner/Datei + Tags +
Manifest), unsichere Fälle (Alias-Künstler, von Deezer offiziell groß geführte
Namen wie ABBA/R.E.M.) bleiben unangetastet — nie geraten. Dafür wird vorher der
Deezer-Cache der Kandidaten invalidiert, damit alte „eingefrorene" Misses neu
aufgelöst werden. Es nutzt dieselbe Logik wie das manuelle
`scripts/recanonicalize_flashback.py` (ausgelagert nach `app/recanon.py`); das
manuelle Skript bleibt für gezielte Einzelläufe bestehen.

Vor einer Umbenennung werden Künstler-, Album- und Dateiziele geprüft.
Bestehende fremde Ziele oder mehrdeutige Case-Fallbacks führen zum sichtbaren
Abbruch ohne Tag-/Manifest-Korrektur; Ordner werden nicht automatisch vereinigt.
Case-only-Ziele sind nur erlaubt, wenn `samefile` und `lstat` denselben Eintrag bestätigen;
belegte Zwischenpfade bleiben unangetastet. Auch bereinigte Dateinamen wie
`Johnny B` zum Titel `Johnny B.` werden berücksichtigt.

### `notify.py`

Optionaler Pushover-Versand, nur aktiv wenn `PUSHOVER_TOKEN` und
`PUSHOVER_USER` gesetzt sind (sonst stiller No-op). Identisch zu `charts-sync`
und `jellyfin-webhook`.

### `main.py`

Einstiegspunkt (`python -m app.main`). `run_once()` führt Import + Cleanup aus,
loggt eine Zusammenfassung und schickt bei neuen Songs eine Pushover-Meldung.
Der Loop wiederholt das im konfigurierten Intervall und fängt Fehler ab, damit
der Dienst dauerhaft läuft.

---

## Installation auf dem Synology NAS

Download, Import und Tagesbericht verwenden identische Herkunftslabels
(`app/source_labels.py`, pro unabhängigem Build-Kontext kopiert). Benannte
Playlists und mitgeführte Energy-Kanäle erscheinen einzeln oder als gemeinsame
Herkunft eines einmal importierten Songs, ohne Änderungen der gespeicherten Quellen.
Energy und der Kanalname werden mit einem Punkt getrennt, z. B. **Energy · Energy 10s**.

charts-import wird **nicht** einzeln installiert. Es ist Teil des **charts-stack**,
der als EIN Projekt läuft: eine `compose.yml` + eine zentrale `.env` im
`charts-stack`-Ordner (z. B. `/path/to/charts-stack/`). Die
vollständige Installation steht in der **[Haupt-README](../README.md)**.

Nur diesen Dienst gezielt bauen/starten – aus dem `charts-stack`-Ordner:

```bash
docker compose up -d --build charts-import
```

Logs dieses Dienstes:

```bash
docker compose logs -f charts-import
```

Beim ersten Lauf siehst du pro Song `Kopiert: … -> …` bzw. `Verschoben: …`,
gefolgt von einer Zusammenfassung wie
`Lauf fertig: X Songs importiert, Y alte Downloads entfernt.`

---

## Aufbau der Pushover-Meldung

Szenen-Downloads tragen ihre echten Szenennamen aus dem Manifest, etwa
**Playlist: Mundart-Pop**. Mehrere Zuordnungen bleiben als gemeinsame Gruppe
erhalten, ohne denselben Import mehrfach zu zählen. Szenennamen werden für die
HTML-Meldung maskiert; Sonderzeichen verändern nicht die Formatierung.

Die Import-Sammelmeldung zeigt ♪ Künstler und Titel statt langer Dateipfade;
die Quellenüberschrift bleibt erhalten. Fehlen Künstler oder Titel, steht
stattdessen der Dateiname. Bei unklarer GROSS-Schreibweise kennzeichnet ♪
jeden betroffenen Song zur manuellen Prüfung.

Die Ablehnungsmeldung zeigt pro Datei eine Zeile mit ♪ und darunter den
unveränderten Ablehnungsgrund mit ↳; Leerzeilen trennen die Einträge. Datei und
Grund werden beim Kürzen gemeinsam behandelt. Das ändert keine Qualitätsprüfung
oder Quarantäne-Regel.

Die Aufschlüsselung (`N aus <Playlist>`) ist die Übersicht und bleibt immer vollständig. Layout der Übersicht (in allen Diensten gleich): bei einem Eintrag entfällt sie (der Block darunter trägt die Zahlen), bei zwei Einträgen steht sie in einer Zeile mit ` · `, ab drei Einträgen eine Zeile pro Eintrag.  Das 10-Einträge-Limit und das Zeichenbudget teilen sich die eine Zeile „… und N weitere“. Der Text hält immer Pushovers 1024-Zeichen-Limit ein (so gemessen, wie Pushover ihn erhält, HTML-escaped). Ist die Liste zu lang, wird nur zwischen ganzen Einträgen gekürzt und mit genau einer Zeile „… und N weitere“ abgeschlossen; Kopfzeile und Übersichtszeile werden nie abgeschnitten.

## Konfiguration (`.env`)

| Variable          | Default          | Bedeutung |
|-------------------|------------------|-----------|
| `COPY_MODE`       | `1`              | `1` = kopieren (Original bleibt zum Seeden liegen), `0` = verschieben. |
| `REQUIRE_MANIFEST`| `1`              | `1` = nur gezielt von charts-download geladene Songs (Manifest-Eintrag) importieren – hält Sampler-/Album-Tracks aus dem geteilten Downloads-Ordner draußen. `0` = alles importieren, was zuordenbar ist (z. B. für manuell abgelegte Dateien). |
| `KEEP_LATEST`     | `500`            | Die N neuesten Downloads behalten, Rest löschen. Gilt für **alle** Downloads gemeinsam (alle Playlists im selben Ordner), nicht pro Playlist. Hält den Share stabil bei ~N Dateien (Leecher-Schutz). `all` = nie löschen, `0` = deaktiviert. Hat Vorrang vor `RETENTION_DAYS`. |
| `RETENTION_DAYS`  | `0`              | Fallback (nur wenn `KEEP_LATEST=0`): Downloads älter als so viele Tage löschen. `0` = nie löschen. |
| `TRASH_RETENTION_DAYS` | `30`        | Papierkorb automatisch leeren: Upgrade-Versionen nach Datei-mtime, Quarantäne-Dateien nach Zeitpunkt des Verschiebens. `0` = nie. |
| `REJECTED_RETENTION_DAYS` | `90`     | Übrige Quarantäne-Audiodateien nach erfasster Dauer in den Papierkorb verschieben. `0` deaktiviert die Altersregel, nicht den Abgleich auf gute Ersatzversionen. |
| `MIN_BITRATE` | `256` | Mindestbitrate in kbit/s für MP3-Ersatzversionen beim Quarantäne-Abgleich. |
| `MIN_AGE_SECONDS` | `120`            | Datei erst einsortieren, wenn sie so lange unverändert ist. |
| `INTERVAL_MINUTES`| `30`             | Minuten zwischen zwei Läufen. |
| `HITPARADE_SOURCE_LABEL` | `hitparade` | Quell-Label, dessen **Mitgliedschaft** in der `+`-verknüpften Source eines Imports (z. B. `charts+hitparade`) ihn als hitparade-relevant markiert. Nur dann legt charts-import zusätzlich das Signal `.hitparade-resync-requested` an, damit `charts-hitparade` `hitparade.m3u` sofort neu rendert (statt erst am nächsten Sonntag). Verglichen wird pro `+`-Teil, nicht als Teilstring. |
| `RUN_ON_START`    | `1`              | Beim Start sofort einen Lauf machen. |
| `REJECT_ENABLED`  | `1`              | Türsteher aktiv: verdächtige/unbrauchbare Dateien nach `_rejected` verschieben statt einsortieren. `0` = aus. |
| `REJECT_UNKNOWN_ARTIST` | `1`        | Ablehnen, wenn kein brauchbarer Artist ermittelbar ist. Album wird nicht geprüft (Singles). |
| `REJECT_KEYWORDS` | *(Standardliste)*| Ablehnen bei Keyword im Dateinamen (Lyrics/Remix/Live …). Leer = Standardliste, `off`/`none` = aus, eigene Liste ersetzt. |
| `MIN_DURATION_SECONDS` | `90`        | Kürzere Dateien gelten als abgebrochene Downloads → abgelehnt und neu gesucht. `0` = aus. |
| `REPLAYGAIN`      | `1`              | Lautstärke beim Import normalisieren (ReplayGain-Tag, verlustfrei). Braucht ffmpeg. Der Player muss ReplayGain aktiviert haben. `0` = aus. |
| `REPLAYGAIN_TARGET_LUFS` | `-14`     | Ziel-Lautheit. `-18` = ReplayGain-Referenz (leiser), `-16` = Apple Music, `-14` = Spotify/YouTube (lauter). Größer = lauter. |
| `EMBED_COVERS`    | `1`              | Cover über die konfigurierten Quellen (`COVER_SOURCES`, Default iTunes→Deezer) suchen und in die MP3 einbetten (ID3-Tag, keine separate Datei). `0` = aus. |
| `COVER_SOURCES`   | `itunes,deezer`  | Cover-Quellen und Reihenfolge. iTunes hat die besten Single-Artworks (immer quadratisch), Deezer ist Fallback. `deezer` = nur Deezer. |
| `ITUNES_COVER_SIZE` | `1000`         | Kantenlänge der iTunes-Cover in px. |
| `ITUNES_MAX_RETRIES` | `3`           | Bei iTunes-Drosselung (HTTP 429/403) so oft erneut versuchen, bevor auf Deezer ausgewichen wird. |
| `ITUNES_RETRY_BASE_MS` | `800`       | Basis-Wartezeit vor dem ersten iTunes-Retry (danach verdoppelt). |
| `OVERWRITE_COVER` | `1`              | Bei Chart-Songs ein bereits eingebettetes Cover durch das neu gesuchte **Single**-Cover ersetzen (wichtig bei Songs aus Compilations/Samplern). Ersetzt nur, wenn eine Quelle ein Cover liefert. `0` = vorhandenes Cover nie überschreiben. |
| `BACKFILL_INTERVAL_HOURS` | `24`     | **Automatischer** Metadaten-Backfill: holt im Scheduler-Loop periodisch fehlende Cover/ReplayGain für die Chart-Songs (Manifest) nach — für Songs, die beim Import ohne Cover/RG blieben, weil eine Quelle kurz nicht erreichbar war. `0` = aus. |
| `BACKFILL_SLEEP_MS` | `400`          | Pause zwischen den Cover-API-Calls im Backfill (schont iTunes/Deezer-Rate-Limits). |
| `BACKFILL_LIMIT`  | `0`              | Max. nachgebesserte Dateien pro Backfill-Lauf (`0` = alle). Deckel gegen sehr lange Läufe. |
| `BACKFILL_RECANON`| `1`              | Im Backfill GROSS-flashback-Namen gegen die offizielle Deezer-Schreibweise abgleichen und bei sicherem Treffer korrigieren (umbenennen + Tags + Manifest). `0` = aus. |
| `PUID` / `PGID`   | `1027` / `100`   | User/Gruppe (youruser:users, wie Navidrome). |
| `TZ`              | `Europe/Zurich`  | Zeitzone. |
| `PUSHOVER_TOKEN`  | *(leer)*         | Optional: Pushover-App-Token. |
| `PUSHOVER_USER`   | *(leer)*         | Optional: Pushover-User-Key. |
| `PUSHOVER_DEVICE_IMPORT` | *(leer)* | Zielgeräte der Import-Sammelmeldungen in der zentralen `.env`, kommagetrennt. Leer = keine Sammelmeldung; kein globaler Rückfall. Fehlgeschlagene Gerätevalidierung verhindert den Versand. |
| `PUSHOVER_DEVICE_SONGREQUEST` | *(leer)* | Erlaubte Zielgeräte für individuelle Verfügbarkeitsmeldungen. Nur die Schnittmenge mit dem im Manifest gespeicherten Benutzerziel wird benachrichtigt. Leer = keine Verfügbarkeitsmeldung, auch für alte Aufträge. |
| `PUSHOVER_SONGREQUEST_ENABLED` | `1` | Separater Schalter für Verfügbarkeitsmeldungen, unabhängig von `PUSHOVER_IMPORT_ENABLED`. Änderungen erfordern eine Neuerstellung von `charts-import`. |
| `PUSHOVER_SOUND` | `incoming`         | Benachrichtigungston für die normale Import-Sammelmeldung (sowie rejected/flagged). Gültige Pushover-Töne: `pushover, magic, cosmic, intermission, bike, bugle, cashregister, classical, falling, gamelan, incoming, mechanical, pianobar, siren, spacealarm, tugboat, alien, climb, persistent, echo, updown, none` (= still), `vibrate`. Leer = Account-Default. Über `PUSHOVER_SOUND_IMPORT` in der `compose.yml` überschreibbar. |
| `PUSHOVER_SOUND_MANUAL` | `magic`     | Eigener Ton **nur** für die manuell via charts-songrequest angeforderte Verfügbarkeits-Meldung („🎵 Dein Song ist da!"). So hört der User am Ton, dass **sein** Song da ist, nicht nur ein Routine-Import. Gleiche gültige Töne wie `PUSHOVER_SOUND`; leer = Account-Default. Über `PUSHOVER_SOUND_MANUAL` in der `compose.yml` überschreibbar. |
| `PUSHOVER_DEVICES_TTL` | `3600`      | Optional: Cache-Dauer (Sekunden) für die zum Filtern geladene Geräteliste des Accounts. |
| `LIDARR_URL`      | *(leer)*         | Optional: Lidarr-Basis-URL (z. B. `http://<NAS-IP>:8686`). Leer = Integration aus. |
| `LIDARR_API_KEY`  | *(leer)*         | Lidarr-API-Key (Settings → General → Security). |
| `LIDARR_UNMONITOR`| `1`              | Importierte Chart-Künstler in Lidarr auf *unmonitored* setzen (kein Katalog-Download). |
| `LIDARR_ADD_MISSING` | `1`           | Noch nicht vorhandene Künstler in Lidarr neu anlegen (direkt unmonitored). `0` = nur vorhandene unmonitoren. |
| `LIDARR_QUALITY_PROFILE_ID` | `4`    | Quality-Profil-ID für die Neuanlage. |
| `LIDARR_METADATA_PROFILE_ID`| `1`    | Metadata-Profil-ID für die Neuanlage. |
| `LIDARR_ROOT_FOLDER` | `/music/Music` | Root-Folder-Pfad für die Neuanlage. |

Die Pfade im Container (`DOWNLOADS_DIR=/music/Charts`, `MUSIC_DIR=/music/Music`)
sind in der `compose.yml` gesetzt und müssen normalerweise nicht
geändert werden. Wichtig: `DOWNLOADS_DIR` muss **derselbe** Ordner sein, in den
slskd seine fertigen Downloads legt (`directories.downloads` in der
`slskd.yml`).

---

## Verzeichnis-Layout

### Auf dem Host (NAS)

| Pfad                            | Zweck |
|---------------------------------|-------|
| `/path/to/charts-stack` | Stack-Projektverzeichnis (Compose/Build, alle Dienste). |
| `/volume2/music/Charts`         | slskd-Downloads (Quelle für den Import). |
| `/volume2/music/Music`          | Navidrome-Library (Ziel des Imports). |

### Im Container

| Host (NAS)        | Container   | Zweck |
|-------------------|-------------|-------|
| `/volume2/music`  | `/music`    | ganze Musik-Freigabe (Lesen aus `Charts`, Schreiben nach `Music`). |

Konkret: `DOWNLOADS_DIR=/music/Charts`, `MUSIC_DIR=/music/Music`. Der Dienst
läuft als `youruser:users` (PUID 1027 / PGID 100), damit die einsortierten Dateien
denselben Eigentümer wie die übrige Musik haben und Navidrome sie lesen kann.

---

## Kopieren vs. Verschieben & Aufräumen

**Warum kopieren (Standard)?**
Soulseek erwartet, dass geladene Dateien eine Weile weiter zum Teilen
bereitstehen. Beim **Kopieren** (`COPY_MODE=1`) bleibt das Original im
Charts-Ordner (= slskd-Share) liegen, dein Song ist aber sofort auch in der
Library. So teilst du frisch Geladenes noch eine Weile, ohne deine gesamte
Sammlung freizugeben.

**Warum anzahl-basiert aufräumen (`KEEP_LATEST`)?**
Soulseek/slskd kennt **keinen** Seed-Zähler wie BitTorrent („lösche nach X
Uploads" geht technisch nicht). Wichtiger ist ohnehin die **Anzahl** der
geteilten Dateien (siehe Leecher-Abschnitt). Deshalb ist die Standard-Strategie
**anzahl-basiert**: `charts-import` behält immer die `KEEP_LATEST` neuesten
Downloads (Standard 500) und löscht nur den Überschuss.

Der Vorteil gegenüber zeitbasiertem Löschen: Der Share bleibt **stabil bei ~500
Dateien** (bei `KEEP_LATEST=500`), egal wie oft du manuell neue Songs suchst. Bei zeitbasiertem Löschen
(`RETENTION_DAYS`) würde der Share bei längeren Such-Pausen leerlaufen und dich
zum Leecher machen. `KEEP_LATEST` entkoppelt das Aufräumen komplett von deinem
Such-Rhythmus.

**Warum schützt das vor dem Leecher-Status?**
Andere Soulseek-Nutzer bewerten dich danach, **wie viele Dateien** du teilst,
nicht danach, wie viel real hochgeladen wird. Wer nur eine Handvoll Dateien
anbietet, gilt als „Leecher" und wird ausgebremst oder geblockt (slskd hat dafür
sogar eine eigene `leechers`-Gruppe). Mit `KEEP_LATEST=500` teilst du dauerhaft
rund 500 Dateien, sobald sich genug Downloads angesammelt haben. Das reicht
meist, um nicht als Leecher zu gelten. Reicht es nicht, teile zusätzlich einen
kleinen, festen Seed-Ordner (siehe unten).

**Alternative: alter-basiert (`RETENTION_DAYS`).**
Wer lieber zeitbasiert aufräumt, setzt `KEEP_LATEST=0` und `RETENTION_DAYS` auf
die gewünschte Anzahl Tage. Downloads werden dann gelöscht, sobald sie älter
sind. Nur sinnvoll, wenn regelmäßig neue Downloads reinkommen (z. B. bei
automatischer Suche), sonst läuft der Share leer.

**Upload einschränken, ohne als Leecher zu gelten.**
Nicht die Dateimenge reduzieren, sondern die **Bandbreite** begrenzen. In der
`slskd.yml` unter `transfers.upload` `slots` und `speed_limit` moderat setzen
(z. B. 3 Slots, 300 KiB/s). So bleibt dein Upstream frei, du teilst aber
weiterhin genug Dateien.

**Optionaler fester Seed-Ordner.**
Wer sicher nicht als Leecher gelten will, teilt zusätzlich einen kleinen,
dauerhaften Ordner mit z. B. 100–300 eigenen Tracks (nicht die ganze Library).
In slskd als zweites Share (`/seedmusic`) hinzufügen. So bist du ein „fairer"
Nutzer, ohne die komplette Sammlung freizugeben.

**Wann verschieben statt kopieren?**
Wenn du überhaupt nicht (weiter-)teilen willst: `COPY_MODE=0`. Dann wird die
Datei sofort aus dem slskd-Share in die Library verschoben und gar nicht mehr
angeboten. (Beachte: dauerhaftes Nicht-Teilen bremst dich im Soulseek-Netz als
„Leecher" aus.)

---

## Betrieb & Wartung

**Status / Logs:**

```bash
sudo docker compose logs -f          # live mitlesen
sudo docker compose logs --tail=50   # letzte 50 Zeilen
```

**Einen Lauf sofort auslösen** (Neustart mit `RUN_ON_START=1`):

```bash
sudo docker compose restart
```

**Konfiguration ändern:** `.env` anpassen, dann:

```bash
sudo docker compose up -d
```

**Cover für bestehende Songs nachrüsten (einmalig):**
Der Import bettet Cover nur für neu einsortierte Songs ein. Um die **bestehende**
Library nachzubessern, gibt es ein Einmal-Skript, das alle MP3s ohne Cover
findet und über die konfigurierten Quellen (iTunes→Deezer) nachrüstet:

```bash
# 1. Erst zaehlen/auflisten (aendert nichts):
sudo docker compose exec charts-import python -m app.backfill_covers --dry-run
# 2. Dann tatsaechlich nachruesten:
sudo docker compose exec charts-import python -m app.backfill_covers
```

**Fehlerhafte (rechteckige) Cover reparieren.** Manche slskd-Dateien bringen
verzerrte Cover mit (z. B. CD-Scans mit Vorder- und Rückseite nebeneinander).
Mit `--fix-broken` ersetzt der Backfill **rechteckige** Cover durch das
quadratische Single-Cover. Wichtig: `--fix-broken` betrachtet **nur die
Chart-Songs** (die in den `.m3u`-Playlists gelisteten Dateien, `PLAYLIST_DIR`),
**nicht** die ganze Library, damit deine übrige (Lidarr-verwaltete) Sammlung mit
ihren Album-/Compilation-Covern unangetastet bleibt. Quadratische Cover bleiben
ohnehin unangetastet, und ersetzt wird nur, wenn eine Quelle ein Cover liefert:

```bash
# Erst auflisten, was repariert wuerde (aendert nichts):
sudo docker compose exec charts-import python -m app.backfill_covers --fix-broken --dry-run
# Dann reparieren:
sudo docker compose exec charts-import python -m app.backfill_covers --fix-broken
```

**Kassetten-/CD-Scan-Cover ersetzen (quadratisch, aber falsch).** Manche
Quelldateien haben als „Cover" den Scan einer Kassetten- oder CD-Hülle (mit
Trackliste, Seite A/B). Beispiel: „Kylie Minogue – I Should Be So Lucky" zeigte
einen Kassettenhüllen-Scan. Solche Bilder sind **quadratisch** und werden von
`--fix-broken` daher **nicht** erkannt. Mit `--force-refresh` wird bei **allen**
Chart-Songs das Cover neu geholt (Quelle laut `COVER_SOURCES`, i. d. R.
iTunes-Single-Artwork; nur Playlist-Songs, nicht die ganze Library). Das ersetzt
auch alte, schlechtere Cover (z. B. eine Demo-EP durch das echte Single-Cover):

```bash
# Vorschau (ändert nichts):
sudo docker compose exec charts-import python -m app.backfill_covers --force-refresh --dry-run
# Ersetzen:
sudo docker compose exec charts-import python -m app.backfill_covers --force-refresh
```

**Alle je geladenen Chart-Songs erfassen (`--all-charts`).** `--force-refresh`
allein betrachtet nur die aktuell in den Playlists gelisteten Songs. Um **alle
je von charts-download geladenen** Chart-Songs zu erfassen – auch solche, die
inzwischen aus den Charts gefallen sind, aber noch in der Library liegen –
kombinierst du es mit `--all-charts`. Der Umfang kommt dann aus dem **Manifest**
(`MANIFEST_FILE`), das ausschließlich von charts-download geschrieben wird.

> **Wichtig – Lidarr-Sammlung bleibt unangetastet:** `--all-charts` fasst
> **nur** Dateien an, die im Manifest stehen (= von slskd geladene Chart-Songs).
> Deine übrige, von Lidarr verwaltete Sammlung steht nie im Manifest und wird
> daher **nie** verändert. Trotzdem immer erst mit `--dry-run` prüfen.

```bash
# Vorschau: ALLE je geladenen Chart-Cover, die neu geholt wuerden (aendert nichts):
sudo docker compose exec charts-import python -m app.backfill_covers --all-charts --force-refresh --dry-run
# Ersetzen (nur Manifest-Songs, keine Lidarr-Sammlung):
sudo docker compose exec charts-import python -m app.backfill_covers --all-charts --force-refresh
```

Für einen **einzelnen** Song geht es auch gezielt, ohne alle anzufassen:

```bash
sudo docker compose exec charts-import python -c "
from app import cover
cover.embed_cover('/music/Music/Kylie Minogue/Kylie (1988)/Kylie Minogue - Kylie - 01 - I Should Be So Lucky.mp3', 'Kylie Minogue', 'I Should Be So Lucky', overwrite=True)
"
```

**ReplayGain für bestehende Chart-Songs nachrüsten.** Der Import normalisiert
neue Songs automatisch (`REPLAYGAIN=1`). Für die bereits vorhandenen Chart-Songs
gibt es ein Einmal-Skript (nur Playlist-Songs, nicht die ganze Library):

```bash
# Erst zählen, was fehlt (ändert nichts):
sudo docker compose exec charts-import python -m app.backfill_replaygain --dry-run
# Dann berechnen + schreiben (nur Songs ohne ReplayGain-Tag):
sudo docker compose exec charts-import python -m app.backfill_replaygain
# Alle Chart-Songs neu berechnen (z. B. nach Änderung von REPLAYGAIN_TARGET_LUFS):
sudo docker compose exec charts-import python -m app.backfill_replaygain --overwrite
```

Damit die Normalisierung hörbar wird, im Abspieler den ReplayGain-Modus
aktivieren (Navidrome-Web: Einstellungen → ReplayGain; Apps wie Symfonium haben
eine eigene ReplayGain-Option).

Steuerung über Umgebungsvariablen: `BACKFILL_SLEEP_MS` (Pause zwischen
API-Calls, Default 400 ms, schont die APIs) und `BACKFILL_LIMIT` (max. Anzahl
pro Lauf, 0 = alle). Bereits vorhandene Cover werden nie überschrieben, Songs
ohne lesbare Tags übersprungen. Neu nachgerüstete Cover werden ebenfalls
quadratisch zugeschnitten. Läuft über die ganze `MUSIC_DIR`, kann bei
grosser Library also eine Weile dauern.

**flashback-Altlasten aufräumen (einmalig).** Vor der Deezer-Kanonisierung
schrieb `charts-flashback` Artist/Titel in GROSSBUCHSTABEN und mit `{JJJJ}` im
Namen; die entsprechenden Manifest-Einträge wirken nach (charts-import bildet
Pfad/Tag aus dem Manifest, nicht aus dem Dateinamen). Das idempotente Skript
`scripts/cleanup_flashback_legacy.py` entfernt diese vergifteten
`src=flashback`-Alt-Einträge (GROSS- bzw. `{JJJJ}`-Titel) aus dem Manifest und
räumt die zugehörigen `{JJJJ}`-Library-Dubletten weg. Die Jahr-Map
(`.charts-flashback-years.json`) bleibt unangetastet. Auf dem **NAS-Host**
ausführen (Library beschreibbar), zuerst mit `--dry-run`:

```bash
python charts-import/scripts/cleanup_flashback_legacy.py --dry-run
python charts-import/scripts/cleanup_flashback_legacy.py
```

**Konservativer Metadaten-Nachlauf über die Manifest-Songs (einmalig).** Füllt
**nur die fehlenden** Jahr/Album/Track auf den vom Stack geladenen/importierten
Songs (Manifest; die kuratierte Sammlung bleibt unangetastet) über den Resolver
und **überschreibt nie** einen vorhandenen Wert. Wenn keine Tracknummer
aufgelöst wird, wird bei fehlender Tracknummer `1` gesetzt (eine Ausnahme: ein
YouTube-markiertes Jahr wird durch das echte ersetzt). Teilt sich Logik +
Fortschritts-State mit dem periodischen Durchlauf. Im Container ausführen (dort
ist `/music` beschreibbar), **immer zuerst `--dry-run`** (der Standard); mit
`--apply` schreiben, mit `--limit N` deckeln:

```bash
sudo docker compose exec charts-import python -m scripts.backfill_metadata --dry-run
sudo docker compose exec charts-import python -m scripts.backfill_metadata --apply
```

**Jahr historischer YouTube-Songs korrigieren (einmalig).** Songs, die *vor*
der Einführung des Herkunftsmarkers aus YouTube importiert wurden, tragen ein
falsches (Upload-Jahr-)Jahr, das der konservative Durchlauf nicht anfasst. Das
Skript wählt sie über das dauerhafte Manifest-Feld `source="youtube"` und löst +
schreibt **nur das Jahr** neu (sonst nichts), mtime-erhaltend:

```bash
sudo docker compose exec charts-import python -m scripts.fix_youtube_years --dry-run
sudo docker compose exec charts-import python -m scripts.fix_youtube_years --apply
```

**Herkunfts-/Encoder-Tags aus der bestehenden Library entfernen (einmalig).**
Neue Importe werden automatisch bereinigt (siehe `tags.py`); für den **bereits**
vorhandenen Bestand gibt es ein Einmal-Skript. Es verletzt die Manifest-Regel
nicht: Der **Standardlauf ist ein reiner Bericht** (schreibt nie) über die ganze
Library (ohne Papierkorb `.charts-trash`, `@eaDir`, `#recycle` und Punkt-Ordner;
`--apply-list` verweigert Pfade darin) und listet Dateien, deren Frames `WORS`/`GRP1`/`TCOP`/`TIT1`/`TIT3`/
`TOPE`/`TPUB`/`TRSN`/`TRSO` einen Domain-/URL-artigen Wert tragen
(`Pfad<TAB>Frame<TAB>Wert`). Geschrieben wird **nur** für eine von dir geprüfte
Pfadliste (`--apply-list DATEI`, ein Pfad pro Zeile, relativ zu `MUSIC_DIR` oder
absolut, muss existieren und innerhalb von `MUSIC_DIR` liegen; Berichtszeilen
mit Tabs sind erlaubt). Entfernt werden nur die berichteten Frames, mtime bleibt
erhalten, gespeichert wird ID3v2.3. `--dry-run` zeigt die Wirkung vorab,
`--artist "<Name>"` begrenzt den Bericht auf einen Künstler-Ordner:
```bash
# 1. Bericht (read-only)
sudo docker compose exec charts-import python /app/scripts/strip_provenance_tags.py > report.txt
# 2. Geprüfte Pfade in eine Datei (z. B. /tmp/reviewed.txt) und anwenden
sudo docker compose exec charts-import python /app/scripts/strip_provenance_tags.py --apply-list /tmp/reviewed.txt --dry-run
sudo docker compose exec charts-import python /app/scripts/strip_provenance_tags.py --apply-list /tmp/reviewed.txt
```
Kuratierte Compilations (Bravo Hits, Kuschelrock) bleiben unberührt, solange du
sie nicht in die Liste aufnimmst. Danach einen Navidrome-Scan auslösen.

**Nach Code-Änderungen neu bauen:**

```bash
sudo docker compose up -d --build
```

Für den Import-Zeit-Metadaten-Resolver + einheitliches Tagging sind
**charts-import** (Resolver/Tags/Importer/Config/Provenance) und
**charts-songrequest** (verwirft das yt-dlp-`FFmpegMetadata`-Datum in
`youtube.py`) mit `docker compose build --no-cache <dienst>` neu zu bauen;
charts-download und charts-upgrade brauchen **keinen** Rebuild (keine
App-Änderung). Nach dem Kopieren der aktualisierten `lang/{en,de,fr}.json` in den
Bind-Mount beide neu starten, damit die i18n-Tabelle neu lädt:
`docker restart charts-import charts-songrequest`.

Speziell für den **manifest-scoped Metadaten-Nachlauf** braucht nur
**charts-import** den `--no-cache`-Rebuild (neues `backfill_metadata.py` +
Änderungen an `tags.py`/`importer.py`/`backfill.py`/`config.py`);
**charts-songrequest ist NICHT betroffen**, weil der YouTube-Herkunftsmarker
manifest-getragen ist und von charts-import gesetzt wird — `youtube.py` ändert
sich nicht. Es kamen neue i18n-Keys dazu, also den gemounteten
`lang/{en,de,fr}.json` aktualisieren und `docker restart charts-import`.

**Stoppen / entfernen:**

```bash
sudo docker compose down
```

---

## Troubleshooting

**Songs landen unter `Unknown Artist/Unknown Album`.**
Wenn der Download von charts-download kam, sollte das durch das Manifest
verhindert sein (saubere Tags werden gesetzt). Passiert es trotzdem, fehlt der
Manifest-Eintrag (z. B. Datei manuell in den Charts-Ordner gelegt) und die Datei
hat keine lesbaren Tags. Dann Tags nachpflegen (z. B. mit MusicBrainz Picard)
und die Datei erneut in den Charts-Ordner legen, oder den
Song von einer besser getaggten Quelle laden. slskd-Downloads sind i. d. R.
getaggt, ganz alte Rips manchmal nicht.

**Ein gerade laufender Download wird schon einsortiert.**
Sollte durch `MIN_AGE_SECONDS` verhindert werden. Wert erhöhen (z. B. `300`),
falls deine Downloads langsam sind.

**Der Song ist in der Library, taucht aber nicht in Navidrome auf.**
Navidrome muss erst scannen. Warte auf den nächsten `ND_SCANSCHEDULE` oder löse
im Navidrome-UI einen Scan aus. Erst danach kann `charts-sync` ihn in die
Playlist matchen.

**Dateien gehören dem falschen Benutzer.**
`PUID`/`PGID` prüfen (auf dem NAS mit `id youruser`). Sie müssen mit Navidrome und
slskd übereinstimmen, sonst kann Navidrome die Dateien evtl. nicht lesen.

**Cleanup löscht nichts.**
Bei `KEEP_LATEST` wird erst gelöscht, wenn mehr als `KEEP_LATEST` Dateien im
Ordner liegen. Bei der alter-basierten Variante `RETENTION_DAYS` prüfen (`0` =
deaktiviert). Sind beide `0`, ist das Aufräumen abgeschaltet. Sortiert/gelöscht
wird nach dem Änderungsdatum (`mtime`) der Datei.

---

## Ausbaupfad: Automatisierte Suche mit Soularr

Der manuelle Weg ist: `missing.txt` öffnen, Songs in der slskd-Weboberfläche
suchen und laden. `charts-import` übernimmt danach das Einsortieren. Für die
**automatische Suche** gibt es [Soularr](https://github.com/mrusse/soularr).

**Was ist Soularr?**
Soularr ist die Brücke zwischen **Lidarr** (dem „*arr"-Tool für Musik, analog zu
Sonarr für Serien / Radarr für Filme) und **slskd**. Es liest die „Wanted"-Liste
aus Lidarr, sucht die Titel automatisch in slskd, lädt sie und meldet sie an
Lidarr zurück. Es ist **für Musik** gedacht, nicht für Hörbücher.

**Wichtige Einschränkung für diesen Charts-Workflow:**
Soularr kann **keine `missing.txt` direkt verarbeiten**. Es braucht zwingend
**Lidarr** als Quelle der Wunschliste. Damit Soularr die Chart-Lücken schliesst,
müsstest du:

1. **Lidarr** aufsetzen (eigener Container).
2. Die fehlenden Künstler/Alben in Lidarr als „Monitored / Wanted" markieren.
3. **slskd** als Download-Client in Lidarr / über Soularr anbinden.
4. **Soularr** periodisch laufen lassen; es lädt die Wanted-Einträge via slskd.

Lidarr ist zudem **album-orientiert**, während Charts einzelne **Singles** sind.
Das passt konzeptionell nur mittelmässig – für einzelne Chart-Songs ist der
manuelle slskd-Weg oft direkter.

**Skizze eines Soularr-Setups** (nur wenn du den Lidarr-Weg gehen willst):

```yaml
# Ergaenzung zur bestehenden slskd/Lidarr-Landschaft. Nur Skizze!
services:
  soularr:
    image: mrusse08/soularr:latest
    container_name: soularr
    restart: unless-stopped
    environment:
      - TZ=Europe/Zurich
      - SCRIPT_INTERVAL=300        # Sekunden zwischen den Laeufen
    volumes:
      # Soularr-Konfiguration (config.ini + Zeitstempel)
      - /path/to/arr-stack/soularr:/data
      # Muss denselben Download-Ordner sehen wie slskd
      - /volume2/music/Charts:/downloads
```

Die eigentliche Konfiguration passiert in `config.ini` (im `/data`-Volume):
dort trägst du die **Lidarr-URL + API-Key**, die **slskd-URL + API-Key** und den
gemeinsamen `download_dir` ein. Den slskd-API-Key legst du vorher in der
`slskd.yml` an (`web.authentication.api_keys`). Details im
[Soularr-README](https://github.com/mrusse/soularr).

> **Empfehlung:** Für deinen reinen Charts-Anwendungsfall reicht die Kette
> `charts-sync` → manuelle slskd-Suche → `charts-import`. Soularr lohnt sich
> erst, wenn du ohnehin **Lidarr** für eine grössere, album-basierte
> Musikverwaltung einsetzt.

*Hinweis: Inhalte zu Soularr wurden aus Gründen der Lizenzkonformität
zusammengefasst und umformuliert.*

---

## FAQ

**Was passiert mit abgelehnten Dateien (Türsteher)?**
Sie werden nach `_rejected` im Charts-Ordner verschoben (nicht gelöscht), damit
du bei Bedarf reinschauen kannst. charts-import fasst diesen Ordner nicht mehr
an. Der zugehörige Song wird im charts-download-State freigegeben, sodass
charts-download beim nächsten Lauf eine andere (hoffentlich bessere) Version
sucht. Findet sich keine saubere Version, bleibt der Song in der missing.txt.
Wenn du den `_rejected`-Ordner nicht mehr brauchst, kannst du ihn einfach
löschen.

**Werden viele Dateien abgelehnt?**
charts-download filtert FLAC und nicht angeforderte Varianten bereits bei der
Suche. Seine Keyword-Liste ist unabhängig von `REJECT_KEYWORDS`: Ein explizit
gesuchter Remix kann hier weiterhin in Quarantäne landen, wenn `remix` im
Importfilter aktiv ist.

**Ein legitimer Song wird fälschlich abgelehnt.**
Prüfe den `_rejected`-Ordner. Bei einem Fehlalarm durch ein Keyword kannst du
`REJECT_KEYWORDS` anpassen oder mit `REJECT_ENABLED=0` den Türsteher ganz
abschalten. Bei „kein brauchbarer Artist" hilft es, die Datei-Tags zu pflegen.

**Woher kommen die Cover?**
charts-import sucht für jeden einsortierten Song (mit sauberen Chart-Metadaten)
das passende Cover über die konfigurierten Quellen (`COVER_SOURCES`, Default
**iTunes → Deezer**) und bettet es direkt in die MP3 ein (ID3-Tag, keine
separate Bilddatei). **iTunes/Apple** ist die Primärquelle, weil es den größten
Katalog mit dedizierten **Single-Artworks** in hoher Auflösung hat (immer
quadratisch); **Deezer** springt ein, wenn iTunes einen Song nicht kennt.
Die Trefferauswahl bevorzugt die echte Single bzw. das Original-Album und
sortiert Fremd-Versionen aus (Remix, Sped Up, Slowed, Live, Instrumental,
Piano-/Cover-Bands, Compilations/„Now That's What I Call"/KIDZ BOP sowie
Demo-EPs). Damit bekommt z. B. „Dominic Fike – Babydoll" das dedizierte
„Babydoll / White Keys"-Single-Cover statt des Demo-EP-Covers.

Das Cover wird über Künstler+Titel gesucht, liefert also das **Single-/
Original-Album-Cover**, auch wenn die Datei aus einer Compilation stammt. Mit
`OVERWRITE_COVER=1` wird ein bereits eingebettetes (z. B. Sampler-)Cover ersetzt.
iTunes-Cover sind bereits quadratisch; ein evtl. rechteckiges Deezer-Cover wird
mittig zugeschnitten (mit Pillow). Navidrome liest eingebettete Cover mit
höchster Priorität. Findet keine Quelle ein Cover, bleibt der Song ohne Artwork
(kein Fehler). Abschaltbar über `EMBED_COVERS=0`. Hinweis: Nur MP3 wird
unterstützt; FLAC-/andere Dateien werden übersprungen.

**Werden meine Original-Downloads gelöscht?**
Nur beim Aufräumen. Mit `KEEP_LATEST` (Standard) werden die ältesten Downloads
gelöscht, sobald mehr als `KEEP_LATEST` im Ordner liegen; die neuesten bleiben.
Im Kopier-Modus (Standard) bleibt bis dahin sowohl die Kopie in der Library als
auch das Original im Charts-Ordner bestehen.

**Was passiert bei doppelten Songs?**
Ist am Zielort bereits eine Datei gleicher Grösse, wird übersprungen. Bei einer
echten Namenskollision mit anderer Grösse wird ein Zähler-Suffix angehängt.

**Bekomme ich mit, was importiert wurde?**
Ja, wenn Pushover konfiguriert ist (`PUSHOVER_TOKEN` + `PUSHOVER_USER`). Nach
jedem Lauf mit neuen Songs kommt eine Meldung mit der Liste der einsortierten
Titel (bis zu 10, Rest als „… und X weitere"), je Titel mit `[playlist]`-Präfix
und einer Aufschlüsselung, wie viele Songs aus welcher Playlist stammen.

**Muss `charts-import` auf `charts-sync` warten?**
Nein. Beide laufen unabhängig in ihrem eigenen Intervall. Die Kette entsteht
über die gemeinsamen Ordner (`Charts`, `Music`), nicht über direkte
Kommunikation.
