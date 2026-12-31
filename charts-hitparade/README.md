# charts-hitparade

Der globale Benachrichtigungsmodus in charts-config kann auch Hitparade-Fehler
stummschalten; siehe [Pushover im Stack](../README.md#pushover-getrennte-empfänger--separate-recipients).

Im Modus **Watchdog und Fehllisten** sendet charts-hitparade
einmal täglich zur Digest-Uhrzeit eine gemeinsame Zusammenfassung der offenen
Einträge aus `missing.txt` (Charts-Hits) und `missing-hitparade.txt`. Gesendet
wird nur, wenn mindestens eine Liste Einträge enthält, und an die bestehende
`PUSHOVER_DEVICE_WATCHDOG`-Empfängerliste. Es wird keine neue Empfängerliste
benötigt; der Watchdog-Aktivierungsschalter gilt ebenfalls. Der Tagesstatus steht in
`state/.charts-admin-missing-report.json`.
Der Push-Titel lautet „Fehlende Charts-Songs“; darunter folgen Datum und eine
Übersicht der Anzahlen. Die Quellen heissen `🎸 Charts-Hits` und `🏆 Hitparade`.
Beide Dateien müssen lesbar sein; ansonsten prüft der Scheduler später erneut.
Bei langen Listen werden Einträge wegen Pushovers Zeichenlimit ausgelassen und
gezählt. Der Tagesstatus wird vor dem bestmöglichen Versand gespeichert;
Versandfehler werden am selben Tag nicht automatisch erneut versucht.

Globale Song-Zuordnungen aus [charts-config](../charts-config) haben beim
nächsten Playlist-Abgleich Vorrang; ungültige Ziele fallen auf normales
Matching zurück.

Der Library-Abgleich unterscheidet in Klammern benannte Remixe vom Original;
Einzelheiten stehen im [Sync-README](../charts-sync/README.md).

Nach passenden Imports, auch aus anderen Quellen, kann charts-import anhand
des gespeicherten Charts einen Cache-Resync anstossen. Einzelheiten und Grenzen
der Erkennung stehen im [Import-README](../charts-import/README.md).

`PUSHOVER_DEVICE_HITPARADE` in der zentralen `.env` enthält die Zielgeräte,
kommagetrennt. Leer = keine Nachricht, ohne globalen Rückfall.
Gerätevalidierung muss vor dem Versand erfolgreich sein.

Für Benutzer gibt es davon getrennt `PUSHOVER_DEVICE_HITPARADE_USERS`:
Gerätenamen kommagetrennt im Config-Umgebungseditor eintragen; leer bedeutet
kein Versand. Auch ein Admin trägt sein persönliches Gerät dort ein. Die
Geräte müssen zum konfigurierten Pushover-Konto gehören. Der Dienstschalter
`PUSHOVER_HITPARADE_ENABLED` gilt weiterhin; der globale Modus „Nur Watchdog“
unterdrückt diese Benutzermeldung nicht.

Am konfigurierten Wochentag vergleicht ein erfolgreicher Abruf die aktuelle
Ausgabe mit der datierten Vorwoche und meldet Neueintritte mit `#`-Platz.
Fehlende Titel sind mit `*` und einer Legende am Ende der jeweiligen Nachricht
als noch nicht in der Library markiert; dies garantiert
weder einen Download noch die sofortige Navidrome-Sichtbarkeit. Bei langen
Listen werden mehrere Pushover-Nachrichten gesendet. Ein extrem langer
einzelner Eintrag kann wegen Pushovers Zeichenlimit gekürzt werden. Gibt es
keine Neueintritte, wird keine Nachricht gesendet. Ist die Vorwoche nicht
abrufbar oder enthält eine der beiden Single-Listen nicht genau 100 erkannte
Titel, unterbleibt die Meldung und der Grund steht im Log.

Auch ein erfolgreicher Startlauf am konfigurierten Wochentag kann die Meldung
auslösen, gegebenenfalls vor der konfigurierten Uhrzeit. Der Versandstatus in
`state/.charts-hitparade-user-notifications.json` verhindert Wiederholungen
pro Chart und Woche und gehört ins State-Backup. Er wird **vor** dem
bestmöglichen Versand gespeichert: Bei Pushover-Fehlern oder einem Abbruch
kann eine Nachricht oder ein Teil fehlen und wird nicht automatisch wiederholt.
Fehler stehen im Log. Der Cache-Resync sendet keine Benutzermeldung.

Holt wöchentlich (sonntags) die **offizielle Schweizer Hitparade** von
[hitparade.ch](https://hitparade.ch) – die Single-Top-100 –, matcht sie gegen
deine Library und schreibt eine Playlist `hitparade.m3u` + eine Fehlliste
`missing-hitparade.txt`, die [`charts-download`](../charts-download) nachlädt.

Fünfte Chart-Quelle neben [`charts-sync`](../charts-sync) (Deezer/Last.fm) –
dieselbe Mechanik, nur eine andere Quelle: die offizielle IFPI-Schweiz-Chart.

---

## Was es macht

- **Sonntag 20:00** als Standard (konfigurierbar über `HITPARADE_WEEKDAY`/`HITPARADE_HOUR`):
  holt die aktuelle Top-100 von hitparade.ch.
- Matcht jeden Song gegen die Library (gleiche Logik wie charts-sync:
  Fuzzy-Match, `IGNORE_COMPILATIONS`).
- **Treffer** → `hitparade.m3u` (Navidrome-Playlist).
- **Fehlende** → `missing-hitparade.txt` → charts-download lädt die findbaren
  nach.

Die Playlist ist eine **Momentaufnahme der aktuellen Woche** (genau die 100
Songs der Woche, jeden Sonntag neu geschrieben). Herausgefallene Songs
verschwinden aus der Playlist, die heruntergeladenen Dateien bleiben aber in der
Library (auffindbar über Navidrome „Kürzlich hinzugefügt" und beim Künstler).

## Wie die Daten geholt werden (kein Headless-Browser)

hitparade.ch liefert die Top-100 als **HTML** aus – vorausgesetzt, man sendet
einen echten Browser-`User-Agent` (ohne UA kommt nur ein leerer Platzhalter).
Jeder Chart-Eintrag steht als `<div class="chart_title"><a ...><b>ARTIST</b><br>
TITEL</a></div>` im HTML; Artist/Titel werden daraus gelesen. Ein simpler
HTTP-Abruf reicht, **kein** Headless-Browser, **keine** API. Die Seite ist
entsprechend dem HTTP-Charset kodiert; ohne Charset-Angabe verwendet httpx
UTF-8 als Standard. So bleiben Umlaute und Akzente bei UTF-8-Antworten erhalten.

### Warum nur die Top-100 (`singles`) und nicht die CH-Artist-Charts

hitparade.ch hat auch eine „CH-Artists"-Liste (`singles-ch`). Diese wird aber
**per JavaScript/AJAX nachgeladen** – im HTML stehen dort 0 Songs. Mit der
reinen HTTP-Methode ist sie nicht abrufbar (es bräuchte einen Headless-Browser,
der den schlanken Stack unnötig schwer machen würde). Das ist verkraftbar: Die
Schweizer Acts, die gerade erfolgreich sind, laufen ohnehin in der Top-100 mit.
`HITPARADE_CHARTS=singles-ch` ist daher nicht empfohlen (würde dauerhaft als
Fehler gemeldet, weil 0 Songs).

## Monitoring

`RUN_ON_START=1` versucht auch beim nächtlichen Sonntagsstart die datierte
Seite des jüngsten Sonntags. Ein HTTP 404 kann bedeuten, dass diese Ausgabe noch
nicht veröffentlicht ist; das ist ohne spätere Quellenprüfung keine bestätigte
Ursache. Es wird nicht still die Vorwoche als aktuelle Ausgabe verwendet.
Ein fehlgeschlagener Start verbraucht den geplanten Tageslauf nicht.
Die tatsächliche NAS-Zeit folgt der bestehenden `.env`, nicht zwingend dem
Standard 20:00. Bleibt der Fehler nach dem geplanten Lauf bestehen, Logs und
die datierte Quellseite prüfen.

Liefert hitparade.ch **0 Songs** (Seite umgebaut/blockiert), meldet der Dienst
`status=error` → die Dashboard-Kachel wird rot/orange. Ist hitparade.ch
vorübergehend **nicht erreichbar** (5xx/Timeout), meldet der Lauf `idle` (kein
Scraper-Defekt, erholt sich von selbst). In **beiden** Fehlerfällen kommt eine
Pushover-Meldung, damit ein verpasster Lauf auffällt — der Watchdog sieht nur
den Container-Zustand, nicht einen fehlgeschlagenen Lauf in einem weiterhin
laufenden Container.

Ein fehlgeschlagener Lauf verbraucht den Tages-Slot **nicht**: Das wöchentliche
Run-Gate wird nur bei echtem Erfolg gestempelt. Ein Lauf, der an einem
vorübergehenden Abruffehler scheitert (auch ein `RUN_ON_START`-Lauf direkt nach
einem Container-Neustart), wird noch am selben Tag beim nächsten Scheduler-Check
erneut versucht, statt eine ganze Woche zu warten.

Dieser Wiederholungsversuch gilt am konfigurierten Wochentag **ab der
konfigurierten Uhrzeit**. Ein früher fehlgeschlagener Start wird vor diesem
Zeitfenster nicht bei jeder Prüfung erneut abgerufen. Der gespeicherte
Laufstatus ändert sich erst durch einen tatsächlichen Lauf oder Cache-Resync;
`next_run` wird unabhängig davon aktualisiert. Die aktuelle HTTP-Prüfung im
Dashboard läuft davon getrennt (Standard-Cache 120 Sekunden): gelb bedeutet
„Quelle erreichbar, neuer Lauf ausstehend“, nicht „datierte Ausgabe importiert“.

## Aufbau der Pushover-Meldung

Unter der Kopfzeile zeigt eine **Übersicht** jeden Chart mit seinen Zahlen (`Chart ✅n ⬇n`). Layout der Übersicht (in allen Diensten gleich): bei einem Eintrag entfällt sie (der Block darunter trägt die Zahlen), bei zwei Einträgen steht sie in einer Zeile mit ` · `, ab drei Einträgen eine Zeile pro Eintrag. Bei nur einem Chart entfällt sie: die Kopfzeile des Chart-Blocks (`89 vorhanden, 11 fehlen (von 100)`) ist die einzige Stelle mit den Zahlen. Spätere Charts bleiben so sichtbar, auch wenn der erste eine lange Fehlt-Liste hat. Die Fehler-Meldung wird ebenfalls auf die escapte Länge gekürzt. Der Text hält immer Pushovers 1024-Zeichen-Limit ein (so gemessen, wie Pushover ihn erhält, HTML-escaped). Ist die Liste zu lang, wird nur zwischen ganzen Einträgen gekürzt und mit genau einer Zeile „… und N weitere“ abgeschlossen; Kopfzeile und Übersichtszeile werden nie abgeschnitten.

## Konfiguration (zentrale `.env`)

| Variable | Default | Zweck |
| --- | --- | --- |
| `HITPARADE_ENABLED` | `true` | An/Aus-Schalter (`true`/`false`). `false` = Dienst pausieren: Container läuft weiter, kein Abruf, keine Playlist – Status **`idle`** (grau im Dashboard, **kein** Fehler). Toleranter Parser (`true`/`1`/`yes`/`on` bzw. `false`/`0`/`no`/`off`). |
| `HITPARADE_CHARTS` | `singles` | welche Charts (Komma-getrennt) |
| `HITPARADE_WEEKDAY` | `6` | Wochentag (0=Mo … 6=So) |
| `HITPARADE_HOUR` / `HITPARADE_MINUTE` | `20` / `0` | Uhrzeit des Laufs |
| `HITPARADE_RESYNC_CHECK_SECONDS` | `60` | Wie oft der Loop zwischen den Sonntagsläufen prüft, ob `charts-import` einen **Resync** ausgelöst hat (nur Datei-Check, günstig). Liegt ein Signal vor und wurde ein hitparade-relevanter Song importiert, wird `hitparade.m3u` sofort aus der gecachten Hitparade neu gerendert (ohne hitparade.ch erneut abzurufen; der Sonntagslauf bleibt unverändert). Signal-Datei `.hitparade-resync-requested` und Chart-Cache `.charts-hitparade-chart.json` liegen im `CHARTS_DIR`. |
| `MATCH_THRESHOLD` | `87` | Match-Schwelle (wie charts-sync) |
| `ARTIST_MIN_SCORE` | `60` | Künstler-Mindest-Score |
| `IGNORE_COMPILATIONS` | `1` | Compilation-Tracks beim Match ignorieren |
| `PUSHOVER_SOUND` | `falling` | Benachrichtigungston für diesen Dienst. Gültige Pushover-Töne: `pushover, magic, cosmic, intermission, bike, bugle, cashregister, classical, falling, gamelan, incoming, mechanical, pianobar, siren, spacealarm, tugboat, alien, climb, persistent, echo, updown, none` (= still), `vibrate`. Leer = Account-Default. Über `PUSHOVER_SOUND_HITPARADE` in der `compose.yml` überschreibbar. |

**Wichtig:** `missing-hitparade.txt` muss in der `MISSING_FILES`-Variable der
`.env` stehen, damit charts-download die fehlenden Songs nachlädt (in
`.env.example` bereits vorausgefüllt).

## Presence-Guard (kein Nachladen von Songs, die nur in Compilations überleben)

Bevor ein Song in `missing-hitparade.txt` geschrieben wird, prüft ein
**Presence-Guard** (`presence.py`, byte-identisch über sync / energy /
flashback / recommend / hitparade), ob der Song bereits irgendwo unter
`Music/<Artist>/` existiert – unabhängig vom Album-Ordner und **ohne** den
Compilation-Filter. Falls ja, landet der Song weiterhin in der Playlist (über
den bestehenden Pfad), wird aber nicht erneut geladen. Die Jahreszahl-Ausnahme
gilt nur für `Greatest Hits`; `Various Artists` und `Bravo Hits` bleiben auch
mit `(JJJJ)` im Pfad Compilations. Bei gleichem Match-Score gewinnt die
Nicht-Compilation-Version, danach das Künstleralbum mit Jahreszahl. Das gilt
auch bei `IGNORE_COMPILATIONS=0`. Dateien werden nicht gelöscht; die
Playlist-Verknüpfung wird beim nächsten Lauf/Cache-Resync neu gewählt.

> Ein Repo-Root-Paritätstest (`tests/test_shared_helper_parity.py`) erzwingt nun,
> dass diese duplizierten Helfer (`presence.py`, `_title_key`, `_artist_key`,
> `_looks_like_compilation`, …) über alle Dienste hinweg verhaltensgleich
> bleiben – driftet eine Kopie künftig weg, schlägt der Test fehl.

> 🇬🇧 English version: [README.en.md](README.en.md)
