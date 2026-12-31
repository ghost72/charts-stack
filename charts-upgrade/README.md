> 🇩🇪 Deutsche Version. English: [README.en.md](README.en.md)

# charts-upgrade

Der globale Benachrichtigungsmodus in charts-config kann Upgrade-Meldungen
stummschalten; siehe [Pushover im Stack](../README.md#pushover-getrennte-empfänger--separate-recipients).

## Optionale Klangprüfung

`UPGRADE_SOUND_CHECK_ENABLED=1` aktiviert die getrennte, standardmässig
ausgeschaltete Prüfung. Sie liest Musik nur und löst selbst weder Download
noch Austausch aus. Der bestehende Upgrade-Workflow wird dadurch nicht
deaktiviert; `UPGRADE_DRY_RUN` steuert diesen separat.

Anhand des Manifests werden Dateien über Künstler und Titel zugeordnet. Dies ist
nur eine Näherung: ältere Importe können fehlen, und mehrere Dateien können zu
einem Titel passen. Die Config zeigt fehlende und mehrdeutige Zuordnungen,
Fortschritt und Fehler. Die in der Library erkannten Audioformate werden
geprüft, nicht nur MP3. Die gesamte Datei wird mit FFmpeg dekodiert; Fehler und
Zeitüberschreitungen gelten nicht als unauffällig. Pro Lauf sind höchstens
`MAX_SCAN_PER_RUN` neue/geänderte Dateien, etwa fünf Minuten plus maximal
eine Minute für die letzte Datei vorgesehen. Ergebnisse werden bei Änderungen
neu gemessen, Fehler später wiederholt.
Ab dem nächsten Lauf mit dieser Version enthält der Bericht zusätzlich die
ausstehenden Dateien sowie fehlende und mehrdeutige Titelzuordnungen für die
Config-Filter. Bestehende Berichte und Bestätigungen bleiben erhalten.

FFmpeg hört nicht: Die Prüfung zählt nach Konvertierung in 16-Bit-PCM
Spitzenwerte. Ein FFmpeg-Spitzenzählwert ab 100 bei einem Peak ab -0,01 dBFS ergibt
einen **Verdacht**, keine Diagnose. MP3-Dekodierung und lautes Mastering können
die Messung beeinflussen; leise verzerrte Aufnahmen, Bassprobleme und Defekte
von Lautsprechern oder Verstärkern können unentdeckt bleiben. Messung nur an
künstlichen Testsignalen verifiziert, nicht an realen Problemdateien kalibriert.
Ein lokaler Test mit einem unverzerrten 997-Hz-Sinus ergab beim WAV keinen
Verdacht, nach MP3-Kodierung aber 108 Spitzen und damit einen Verdacht. Die
Meldung belegt somit nicht, dass die Aufnahme hörbar schlecht klingt.

Die Liste steht in Config unter **Fehlende Songs → Klangproblem** und ordnet
Verdachtsfälle nach dem bestehenden FFmpeg-Zählwert in
100–999, 1'000–9'999 und ab 10'000 ein; höhere Werte stehen zuerst. Die
Grenzen sind nicht anhand von Hörproben kalibriert und kein Wahrscheinlichkeits-
oder Qualitätsurteil. Songlänge, Kanäle und FFmpeg-Version beeinflussen den
Zählwert; er ist keine exakte Zahl abgeschnittener Samples.

Neue oder geänderte Verdachtsfälle werden frühestens einmal pro 24 Stunden über die für
Upgrade konfigurierten Pushover-Geräte gemeldet; die Annahme durch mindestens
ein Gerät zählt als gesendet. Fehler bei anderen Geräten stehen im Log und
werden für diese Meldung nicht wiederholt. Der Bericht liegt unter
`state/.charts-status/sound-check.json`. Diese Datei und die Musik nicht
überschreiben.
In Config bestätigte Verdachtsfälle bleiben bis zur Änderung von Dateigrösse
oder Änderungszeit ausgeblendet
und werden für denselben Dateistand nicht erneut gemeldet. Die Bestätigungen
stehen separat in `state/.charts-status/sound-check-confirmed.json`.

Ungültige Titel-only-Suchen wie „1 + 1“ werden mit Warnung übersprungen:
Soulseek benötigt einen nicht ausgeschlossenen Begriff mit zwei Zeichen.
Die vollständige Suche mit Künstler bleibt erhalten.

Bei der Ersatzsuche wird „Best Of You“ nicht allein wegen `best of` verworfen.
„Bravo The Hits“, „Club Hits“ und „CURRENT_HITS“ im Ordnerpfad gelten als
Sampler-Hinweise. Der konservative Album-Scanner bleibt unverändert.

Räumt den **Altbestand** der Navidrome-Library qualitativ auf. Findet Songs mit
schlechter Qualität und lädt eine echte bessere Version nach – ersetzt aber
**nur**, wenn die neue Datei nachweislich besser ist.

Auch Upgrade-Suchen warten auf gespeicherte slskd-Ergebnisse. Ein unbestätigter
Suchabschluss wird als Fehler gemeldet und der Suchdatensatz nicht gelöscht:
[Suchabschluss und Diagnose](../slskd/README.md#suchabschluss-und-fehlerdiagnose).

Zwei Arten von „schlecht" werden erkannt:

1. **Niedrige Bitrate** – die Datei ist ehrlich unter `BAD_BITRATE` (z.B. ein
   alter 128-kbps-Rip).
2. **Upsampling / gefälschte Bitrate** – die Datei *behauptet* z.B. 320 kbps,
   hat real aber nur den Frequenzumfang einer 128er (hochtranskodiert). Das ist
   der häufigere, unsichtbare Fall: Der Tag lügt.

## Wie das Upsampling erkannt wird (Frequenz-Cutoff)

Ein MP3-Encoder wirft oberhalb einer bitratenabhängigen Grenze alles weg
(Lowpass). Faustregel:

| Bitrate | echter Cutoff |
|---------|---------------|
| 128 kbps | ~16 kHz |
| 192 kbps | ~19 kHz |
| 256 kbps | ~19–20 kHz |
| 320 kbps | ~20–20.5 kHz |

Behauptet eine Datei 320 kbps, hat aber real nur bis ~16 kHz Energie, ist sie
mit hoher Wahrscheinlichkeit upgesampelt. charts-upgrade misst den echten Cutoff
mit **ffmpeg** (`aspectralstats`/`rolloff`, Median über alle Frames) und
vergleicht ihn mit der Bitraten-Erwartung.

**Konservativ by design** – Ziel ist, möglichst KEINE legitimen Songs fälschlich
zu treffen:

- Kann der Cutoff nicht gemessen werden (ffmpeg-Problem) → Datei gilt als **ok**,
  wird nie angefasst.
- Nur wenn der Cutoff **deutlich** unter der Erwartung liegt (Toleranz
  `CUTOFF_TOLERANCE_KHZ`, Standard 2 kHz), gilt die Datei als upgesampelt.
- Alte/akustische Aufnahmen mit von Natur aus wenig Höhen sind ein bekannter
  Grenzfall – die Toleranz reduziert Fehlalarme. Im Zweifel lieber nicht
  anfassen.

## Sicherer Ersatz (Download → messen → nur bei echtem Upgrade ersetzen)

Soulseek ist voll von fake-320ern – die neue Datei könnte genauso upgesampelt
sein. Deshalb wird nie blind getauscht:

1. Ersatz bei slskd suchen (`REJECT_COMPILATIONS=1`, keine Sampler; nur MP3 ≥
   `MIN_BITRATE`).
2. Beste Version laden, auf Abschluss warten.
3. **Echten Cutoff der geladenen Datei messen** und mit der vorhandenen
   vergleichen (`quality_key`: echter Cutoff dominiert, Bitrate nur
   Tie-Breaker).
4. **Nur wenn wirklich besser** → Manifest-Eintrag mit `replace=true`;
   charts-import ersetzt die vorhandene Datei (alte in den Papierkorb
   `.charts-trash/`, reversibel).
5. **Nicht besser** → Anbieter für genau diesen Song vormerken
   (Blockliste, Verfall nach 30 Tagen) und nicht übernehmen. So wird nicht
   endlos derselbe Müll vom selben Anbieter geladen. Andere Songs des Anbieters
   bleiben erlaubt.

Wenn nach dem Ausfiltern nichts Besseres übrig ist, bleibt die **vorhandene
Datei** – es wird nie eine schlechtere eingespielt.

Der Suchfilter erlaubt Wörter und geklammerte Varianten, die bereits im
gesuchten Künstler/Titel stehen; zusätzliche ausgeschlossene Varianten bleiben
gesperrt. Die Dateinamenprüfung ist heuristisch und garantiert keine Identität.
Sampler-, Bitraten- und Qualitätsprüfungen bleiben davon unabhängig.

## Compilations sind tabu

Kuratierte Compilations (Bravo Hits, Kuschelrock, …) sind vollständige Alben und
werden **nie** track-weise durch Soulseek-Singles ersetzt. Der Scanner
überspringt Compilation-Ordner komplett – erkannt über die Pfad-Heuristik
(`various`, `best of`, Ordner `Hits 90`, …) **plus** Künstler-Streuung im Album-Ordner
(viele verschiedene Artists = Sampler). Steuerbar über `SKIP_COMPILATIONS`.

## Stellung in der Kette

```
charts-sync  → charts-download → slskd → charts-import → Navidrome
                                              ▲
charts-upgrade (Altbestand) ──────────────────┘
   scannt Library, lädt Ersatz + schreibt replace-Manifest;
   charts-import führt den Tausch aus (bei echtem Cutoff-Upgrade)
```

charts-upgrade nutzt bewusst dieselben (kopierten) Bausteine wie die
Schwester-Dienste: `matching.py`, `slsk.py`, `manifest.py`, `notify.py`,
`quality.py` – keine Laufzeit-Abhängigkeit zwischen den Containern.

> **Der Upsampling-Check läuft auch im laufenden Betrieb:** charts-import prüft
> jede frisch heruntergeladene Datei mit demselben `quality.py` und lehnt
> fake-320er ab (Quarantäne + Neusuche). So kommt ab sofort auch über
> charts-download / charts-songrequest kein upgesampelter Müll mehr rein –
> charts-upgrade kümmert sich um den **Altbestand**.

## Container

| Container | Zweck |
|-----------|-------|
| `charts-upgrade` | Scheduler-Loop: scannt die Library, lädt/prüft/ersetzt. Kein Webserver. |

Braucht **ffmpeg** im Image (für die Cutoff-Messung) – ist im Dockerfile
enthalten.

## Setup

### 1. Konfiguration

```bash
cp .env.example .env
# mindestens SLSKD_API_KEY setzen. Pushover optional.
```

Für `PUSHOVER_DEVICE_UPGRADE` in der zentralen `.env` sind mehrere Geräte kommagetrennt möglich (z.B.
`iPhone-Max,Tablet-Anna`) — es wird pro Gerät eine eigene Nachricht
gesendet. Alle Geräte gehören zum selben Pushover-Account. Leeres Feld =
keine Nachricht, ohne globalen Rückfall. Ungültige/deaktivierte Gerätenamen
werden vor dem Senden automatisch entfernt — sonst stellt Pushover einen
unbekannten Namen ersatzweise an **alle** Geräte zu (Doppel-Push). Die dafür
geladene Geräteliste wird `PUSHOVER_DEVICES_TTL` Sekunden gecacht (Default
`3600`). Schlägt die Validierung fehl, wird nicht gesendet.

`PUSHOVER_SOUND` steuert den Benachrichtigungston dieses Dienstes
(Code-Default `cosmic`). Gültige Pushover-Töne: `pushover, magic, cosmic,
intermission, bike, bugle, cashregister, classical, falling, gamelan, incoming,
mechanical, pianobar, siren, spacealarm, tugboat, alien, climb, persistent,
echo, updown, none` (= still), `vibrate`. Leer = Account-Default (kein
`sound`-Feld). Über `PUSHOVER_SOUND_UPGRADE` in der `compose.yml`
überschreibbar.

Wichtige Schalter (siehe `.env.example` für alle):

| Variable | Default | Bedeutung |
|----------|---------|-----------|
| `BAD_BITRATE` | `256` | Songs mit echter Bitrate darunter gelten als schlecht |
| `CHECK_UPSAMPLED` | `1` | Upsampling per Frequenz-Cutoff erkennen |
| `CUTOFF_TOLERANCE_KHZ` | `2.0` | wie weit der Cutoff unter der Erwartung liegen darf |
| `SKIP_COMPILATIONS` | `1` | Compilation-Ordner nie upgraden |
| `MAX_PER_RUN` | `10` | max. bestätigte Upgrades pro Lauf |
| `MAX_SCAN_PER_RUN` | `200` | max. Dateien, die pro Lauf mit ffmpeg analysiert werden (CPU-Schutz) |
| `INTERVAL_MINUTES` | `1440` | Lauf-Intervall (Default 24h) |
| `DRY_RUN` | `1` | **nur analysieren/melden, nichts laden** – so starten! |

### 2. Deploy (auf `your-nas`)

Code nach `/path/to/charts-upgrade/` kopieren (z. B. auf HDD), dann:

```bash
sudo docker compose up -d --build
```

oder über den Container Manager (Projekt auf den Ordner mit `compose.yml`
zeigen lassen).

### 3. Erst im Testlauf beobachten (DRY_RUN)

Mit `DRY_RUN=1` (Default) lädt der Dienst **nichts**. Er scannt, meldet per
Log/Pushover, welche Songs er als schlecht/upgesampelt einstuft, und was er
laden würde:

```bash
sudo docker compose logs -f charts-upgrade
```

**Prüfe die gemeldeten Fälle an echten Beispielen aus deiner Library** (z.B. mit
Spek das Spektrogramm ansehen). Passt die Erkennung, `CUTOFF_TOLERANCE_KHZ` ggf.
feinjustieren (größer = nachsichtiger). Erst dann `DRY_RUN=0` setzen.

### 4. Scharf schalten

```bash
# in .env: DRY_RUN=0
sudo docker compose up -d
```

## CPU-Hinweis (DS1621+)

Die Cutoff-Messung dekodiert jede geprüfte Datei einmal mit ffmpeg. Auf der
DS1621+ (4 Kerne, kein HW-Transcoding) ist der **Erst-Durchlauf** über die ganze
Library spürbar. Deshalb:

- Der Analyse-Cache im State (`.charts-upgrade-state.json`, Schlüssel
  `seen`) merkt sich pro Datei `mtime:size` – jede Datei wird **nur einmal**
  dekodiert. Spätere Läufe prüfen nur neue/geänderte Dateien.
- `MAX_SCAN_PER_RUN` deckelt die Analyse pro Lauf. Der Dienst arbeitet sich über
  mehrere Läufe schonend durch den Bestand, statt alles auf einmal zu rechnen.
- Läuft standardmäßig nur alle 24h. Für einen schnelleren Erst-Scan das
  Intervall/`MAX_SCAN_PER_RUN` temporär (nachts) hochsetzen.

## Daten & Pfade

| Host-Pfad | Zweck |
|-----------|-------|
| `/volume2/music/Music` | Navidrome-Library (read-only gescannt) |
| `charts-stack/state` | gemeinsamer State und Manifest |
| `/volume2/music/Music/.charts-trash/` | Papierkorb ersetzter Versionen (charts-import, reversibel) |

## Betrieb

```bash
# Logs
sudo docker compose logs -f charts-upgrade

# Neu bauen/starten nach Code-Änderung
sudo docker compose up -d --build

# Stoppen
sudo docker compose down
```

## Aufbau der Pushover-Meldung

Zusätzlich meldet Upgrade bei offenen Metadaten unter dem Titel
`⬆️ charts-upgrade` mit der Überschrift `🏷️ Fehlende Metadaten` die Anzahl
je Feld und unlesbare Tags aus dem letzten datierten Import-Nachlauf. Die vollständige
Liste und manuelle Korrektur stehen in charts-config im Tag-Editor. Die Zahlen
betreffen passende Manifest-MP3s und können bis zum nächsten Nachlauf veralten.
Jahr, Album, Tracknummer und unlesbare Tags stehen jeweils auf einer eigenen
Zeile. Der Stand wird in lokaler Dienst-Zeit mit Zeitzone, ohne ISO-Bruchteile
angezeigt. Der Hinweis nennt ausdrücklich die manuelle Ergänzung/Korrektur in
charts-config → Tag-Editor; dadurch werden keine Dateien automatisch geändert.

Jeder Song ist ein unteilbarer Dreizeilen-Eintrag (Song, Grund, Leerzeile) und wird nie zerschnitten; das 15-Einträge-Limit behält seinen eigenen Hinweis. Der Text hält immer Pushovers 1024-Zeichen-Limit ein (so gemessen, wie Pushover ihn erhält, HTML-escaped). Ist die Liste zu lang, wird nur zwischen ganzen Einträgen gekürzt und mit genau einer Zeile „… und N weitere“ abgeschlossen; Kopfzeile und Übersichtszeile werden nie abgeschnitten.
