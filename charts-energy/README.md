# charts-energy

Der globale Benachrichtigungsmodus in charts-config kann auch Energy-Fehler
stummschalten; siehe [Pushover im Stack](../README.md#pushover-getrennte-empfänger--separate-recipients).

Globale Song-Zuordnungen aus [charts-config](../charts-config) gelten im OWN-
und LIBRARY-Abgleich; FEED-Titel werden von charts-sync abgeglichen. Ungültige
Ziele fallen auf normales Matching zurück.

Beim Library-Abgleich werden ausdrücklich in Klammern benannte Remixe vom
Original und von anderen Remixen unterschieden. Anders geschriebene Versionen
werden dadurch nicht zuverlässig erkannt.

Pollt die Schweizer **NRJ / energy.ch**-Webradio-Kanäle auf ihren aktuell
gespielten Song (über die Icecast-**ICY**-In-Stream-Metadaten auf den
Infomaniak-Stream-Hosts), sammelt die beobachteten Spins, matcht sie gegen deine
Library und speist die fehlenden in die bestehende
[`charts-download`](../charts-download)-Pipeline ein – dieselbe Mechanik wie
[`charts-hitparade`](../charts-hitparade), nur eine andere Quelle.

Es gibt **keine** nutzbare JSON-API; der ICY-Metadatenblock ist der einzige Weg.
Der Dienst wird
**standardmässig deaktiviert** ausgeliefert (`ENERGY_ENABLED=0`, leere
Kanalliste), damit ein frischer Clone nicht ungefragt Icecast anzapft.

---

## Energy Xmas für Genre-Playlists

Optional kann `charts-sync` beobachtete Titel von Energy Xmas als Quelle einer
Genre-Playlist nutzen. Voraussetzung sind aktualisierte Versionen von
`charts-config` und `charts-sync`, ein aktivierter Energy-Dienst und ein
beschreibbares, von beiden Diensten gemeinsam genutztes `CHARTS_DIR`.

1. `ENERGY_ENABLED=1` setzen. In der **bestehenden** Kanal-JSON-Liste diesen
   Eintrag ergänzen; vorhandene Kanäle behalten und JSON-Kommas beachten:

   ```json
   {"slug":"energyxmas","mode":"feed","theme":"genre-xmas","enabled":true}
   ```

   Ist `ENERGY_CHANNELS_FILE` gesetzt, hat diese Datei Vorrang. Beim
   mitgelieferten Compose-Mount entspricht `/config/energy-channels.json` der
   Host-Datei `charts-energy/energy-channels.json`. Andernfalls den Eintrag
   zur bestehenden `ENERGY_CHANNELS`-JSON-Liste in der zentralen `.env`
   hinzufügen. Keine Beispiele über vorhandene Dateien kopieren.
2. Im Projektverzeichnis, bei Verwendung der gemounteten Kanaldatei, das JSON
   prüfen und nur bei erfolgreicher Prüfung den Energy-Container neu erstellen:

   ```bash
   docker compose run --rm --no-deps --entrypoint python charts-energy -m json.tool /config/energy-channels.json > /dev/null && echo "JSON gültig"
   ```

   ```bash
   docker compose up -d --force-recreate --no-deps charts-energy
   ```

   Für eine `ENERGY_CHANNELS`-Änderung ebenfalls den Container neu erstellen.
   Die anderen Kanäle und persistenten Daten bleiben erhalten.
3. In charts-config unter **Genre-Playlists** eine Playlist anlegen oder
   bearbeiten, `Energy Xmas` als Quelle hinzufügen und speichern. Die
   Feed-Konfiguration allein fügt keiner Playlist eine Quelle hinzu.

Zur Kontrolle im Projektverzeichnis:

```bash
docker compose logs --since 30m --tail 200 charts-energy
docker compose logs --since 30m --tail 200 charts-sync
```

Energy sammelt nur tatsächlich beobachtete Radiosongs, keinen vollständigen
Katalog und keine getrennten Xmas-Pop-/Rock-/Klassik-Kanäle. Die
Übergabedatei `state/.charts-energy-feed-genre-xmas.json` erscheint erst,
wenn ein erfolgreicher Poll Tracks für das Thema speichert. Nichtleere Feeds
werden bei jedem Poll aktualisiert, unabhängig vom Library-/Jahresabgleich.
Ein reiner Feed-Abgleich scannt die Library gar nicht. Polling und ICY-Abrufe
können trotzdem dauern. Config speichert nur die Quellenregel
und erzeugt keinen Radio-Feed und keine leere Ersatzdatei. Bei null beobachteten
Titeln bleibt ein bestehender Feed unverändert; ohne bisherigen Feed wird
keiner erfunden. Ein Start mit der erwarteten Kanalzahl
belegt noch keinen erfolgreichen Xmas-Abruf. Fehlt der Feed, ist er leer,
ungültig oder älter als `ENERGY_FEED_MAX_AGE_HOURS` (Standard 48 Stunden),
meldet Sync einen Fehler: Eine bestehende Mischplaylist bleibt erhalten,
eine neue wird noch nicht erstellt, und diese Regel erzeugt in diesem Lauf
keine neuen Downloadaufträge. Andere erfolgreiche Regeln laufen weiter.
Bei leerem Feed oder Streamproblemen die Energy-Logs und später den nächsten
Sync prüfen. Nach erfolgreichem Download und Import können fehlende Songs bei
einem späteren Sync in der M3U erscheinen.
Die **erstmalige** nichtleere Veröffentlichung eines Themen-Feeds fordert Sync
über das gemeinsame `RESYNC_SIGNAL` an (Standard `.resync-requested` im
`CHARTS_DIR`). Energy und Sync müssen dieselbe Signaldatei sehen. Routine-Polls
fordern keine vollständigen Sync-Scans an. Neue Signale während eines laufenden
Syncs bleiben für den Folgelauf erhalten; der laufende Scan wird nicht abgebrochen.
Ein Fehler im anschliessenden Library-Abgleich bleibt als Energy-Fehler sichtbar,
auch wenn der Feed bereits erfolgreich geschrieben wurde.

### Polling und Abgleich laufen getrennt

Der Polling-Thread besitzt State und Feed-Dateien. Ein einzelner zusätzlicher
Worker verarbeitet Library-Abgleich, eigene Playlists und Liveness-Prüfungen
nacheinander. Während er arbeitet, wird kein weiterer Auftrag eingereiht.
Polling läuft weiter; seine ICY-Netzwerkaufrufe können es weiterhin verzögern,
ein langer Library-Scan oder MusicBrainz-Abruf dagegen nicht mehr.
Ein leerer erster `StreamTitle` löst für jeden aktiven Kanal bei Bedarf einen
separaten Hintergrundabruf aus; höchstens ein solcher Abruf pro Kanal läuft
gleichzeitig. Er wartet etwa fünf Minuten auf einen späteren Titel (ein
laufender Lesevorgang kann bis zum Lese-Timeout länger dauern) und hält
die übrigen Kanäle nicht auf. Das verbraucht währenddessen Stream-Bandbreite.
Der Polling-Thread übernimmt das Ergebnis beim nächsten Poll und bleibt der
einzige Schreiber für State und Feeds.
Auch ein Metadatenblock ohne Titel startet den begrenzten Hintergrundabruf.
Ein Titel mit einem eindeutigen Sendezeitpunkt, der mehr als eine Stunde
zurückliegt, wird nicht als aktuelle Beobachtung gespeichert. Stattdessen
erscheint eine Warnung im Log; der Hintergrundabruf wartet auf aktuelle Daten.
Fehlende oder nicht eindeutig lesbare Zeitangaben behalten den bisherigen
Titel-/Deduplizierungsabgleich. Ein eingefrorener Sender kann lokal nicht
repariert werden; es werden weder Titel erfunden noch andere Sender zugeordnet.

Quellenfehler werden mit lesbaren Sendernamen, Slugs und dem zuletzt neu
erfassten Zeitpunkt gemeldet. Eine vom Energy-Dienst erfolgreich versandte
Fehlermeldung setzt `error_notification_owner` in seinem Status. Der aktuelle
Watchdog meldet denselben Status dann nicht zusätzlich; Container- und
Verbindungsalarme bleiben aktiv. Scheitert der Energy-Push, bleibt die
Watchdog-Statusüberwachung als Rückfallebene aktiv. Beide Dienste müssen
aktualisiert werden. Die Meldung bleibt auf das Pushover-Limit begrenzt.

Der Worker liest einen State-Snapshot und schreibt keine Feeds zurück. Neu
beobachtete Library-/OWN-Titel werden erst im nächsten Abgleich berücksichtigt;
Feed-Titel sind schon nach dem Poll verfügbar. Health-/Status-Schreiber laufen
nicht gleichzeitig. Die Push-Zahlen beschreiben den Abgleich-Snapshot und
können deshalb älter als der aktuelle Feed sein. Liveness kann bis zum Ende
eines laufenden Abgleichs warten. Schreibfehler beim Poll werden explizit
geloggt und weitergereicht, nicht als erfolgreich gespeicherte Spins gezählt.

## Drei Integrations-Modi pro Kanal

Für eine Genre-Playlist kann Energy Xmas optional im FEED-Modus mit dem Thema
`genre-xmas` bereitgestellt werden. Den Kanal zur bestehenden Kanalliste
hinzufügen, nichts ersetzen; die Auswahl der Quelle erfolgt separat in
charts-config. Es werden nur tatsächlich beobachtete Radiosongs übernommen.

- **OWN (eigene Playlist)** – z. B. Pop/Hits/Love: charts-energy schreibt eine
  eigene `energy-<slug>.m3u` + `missing-energy-<slug>.txt`, genau wie hitparade.
  Der Playlist-Name **muss** im reservierten Namensraum `energy-*.m3u` liegen
  (Namen werden kleingeschrieben/normalisiert; jeder Nicht-`energy-`-Name wird
  abgelehnt). So kollidiert ein OWN-Kanal nie mit einer kuratierten
  charts-sync-Playlist. Zwei Schreiber zielen nie auf dieselbe `.m3u` (und auch
  nie auf dieselbe Fehlliste). Um in eine bestehende/gemeinsame Playlist zu
  schreiben, immer `feed` nutzen, nie `own`.
  Für bereits vorhandene OWN-M3Us kann in charts-config unter **Künstler &
  Szenen → Künstler-Durchmischung** pro Datei eine stabile Künstler-Verteilung
  aktiviert werden. Sie ist standardmässig aus und wirkt beim nächsten
  erfolgreichen Energy-Abgleich; Feed- und Library-Modus bleiben unverändert.
- **FEED (in bestehendes Thema)** – z. B. Mundart: charts-energy schreibt
  **keine** eigene Playlist, sondern eine **Übergabe-Datei pro Thema**
  (`.charts-energy-feed-<theme>.json`). [`charts-sync`](../charts-sync) liest
  diese als zusätzlichen Feed eines bestehenden Themas – so bleibt es bei
  **genau einer** `mundart.m3u` (von charts-sync geschrieben). Energy-Tracks
  werden dort gegen die Deezer/Last.fm-Quellen entdoppelt und **nach** ihnen
  einsortiert (Positions-Priorität bleibt bei den kuratierten Charts).
- **LIBRARY (nur nachladen, keine Playlist)** – z. B. Dekaden (80er/90er):
  charts-energy schreibt **keine** `.m3u`, sondern füllt wie
  [`charts-flashback`](../charts-flashback) nur die **gemeinsame Library** auf:
  pro Lauf eine gemeinsame Fehlliste (`missing-energy-library.txt`, von
  charts-download nachgeladen) und – für jeden **fehlenden** Song – ein
  Erscheinungsjahr in die **gemeinsame Jahr-Map**
  (`.charts-flashback-years.json`, von charts-import gelesen). Das Jahr taucht
  **nie** im Pfad/Dateinamen auf, nur als Tag – so landet der Song über die
  **Navidrome Smart Playlists (NSP)** in der richtigen Dekade. Die **Dekade**
  ist zuverlässig (über den Slug `energy80s` → 1980er + Clamp), das exakte Jahr
  ist best effort über MusicBrainz.
  Fehlende Songs werden kanalübergreifend entdoppelt und in der gemeinsamen
  Fehlliste abwechselnd je Kanal einsortiert, statt einen Kanal komplett vor den
  nächsten zu stellen. Hat der Abgleich keine fehlenden Titel mehr und liegen
  Beobachtungen aller aktiven Library-Kanäle vor, wird die alte Fehlliste geleert.
  Unbeobachtete Kanäle gelten nicht als Nachweis für einen leeren Rückstand.
  - **Library-Match toleriert einen abschließenden `(Untertitel)`** (nur im
    Match-Key): der Titel auf der Platte darf einen beschreibenden Klammer-Zusatz
    tragen, den der Radio-Stream weglässt, sodass ein kurzer Stream-Titel
    trotzdem auf eine vorhandene Datei mit Untertitel matcht – z. B. matcht das
    *„Against All Odds"* aus dem Stream die vorhandene Datei *„Against All Odds
    (Take a Look at Me Now)"*. Numerische/Teil-Zusätze wie `(Part 2)` bleiben
    eigenständig und werden **nicht** zusammengeführt.

Pro Kanal wird der Infomaniak-Stream mit dem Header `Icy-MetaData: 1` geöffnet,
ein Metadatenblock gelesen und die Verbindung geschlossen. Bei einem leeren
`StreamTitle` folgt der oben beschriebene begrenzte Hintergrundabruf. Der
`StreamTitle` wird am **U+02D7 `˗`** (MODIFIER LETTER MINUS SIGN, **nicht** am
ASCII-Bindestrich) in Artist/Titel getrennt; nur Einträge mit `type=music`
werden behalten (Werbung/Jingles raus). Entdoppelt wird pro Spin über
`startedAt`+`plId`. Die ICY-Lese nutzt die Stdlib (`http.client`/`ssl`, normale
TLS-Prüfung) – **keine** neue Abhängigkeit.

Ein verpasster Block (zwischen zwei Songs, kein Metadaten-Host) ist ein
stiller `None` – ein transienter Lesefehler eine WARN-Zeile. Ein ausbleibender
Kanal kann nach dem Health-Schwellenwert einen Dienst-Fehler auslösen.

## Kanäle entdecken

```bash
docker compose run --rm charts-energy python -m app.discover          # Liste
docker compose run --rm charts-energy python -m app.discover --probe energypop
```

`--list` zeigt die bestätigten Slugs (Anzeige | Slug | Genre); `--probe <slug>`
prüft einen geratenen Slug (HTTP 200 + `icy-name`-Header ⇒ echter Kanal).
CLI-Probe und täglicher Liveness-Check lesen dabei nur die HTTP-Header und
schließen den Stream sofort, ohne Audiodaten einzulesen. Ein normaler,
vollständig lesender GET würde bei einem kontinuierlichen Radiostream den
jeweiligen Prüflauf dauerhaft blockieren; ein Lese-Timeout begrenzt nur Pausen
zwischen Datenpaketen. Darum bleibt die Probe auf HTTP-Header begrenzt.

> **Ehrliche Einschränkung (Liveness-Re-Check, G2):** Der tägliche
> Liveness-Check (`ENERGY_LIVENESS_*`) prüft **nur die bereits bekannten** Slugs
> aus `discover.py::CONFIRMED_CHANNELS` erneut und zeigt deren Zustand als
> live/offline-Badge in charts-config. Er kann **keine** brandneuen
> Energy-Kanäle automatisch entdecken – das energy.ch-Verzeichnis wird per
> JavaScript gerendert. Ein wirklich neuer Kanal muss weiterhin **von Hand** in
> `CONFIRMED_CHANNELS` (und den charts-config-Spiegel) ergänzt werden. Es gibt
> bewusst keinen spekulativen „Slug-Rater". Ein Alarm wird nur für einen Kanal
> ausgelöst, der schon einmal live war und über die Schwelle hinweg weg bleibt.

## Aufbau der Pushover-Meldung

Der normale Energy-Status wird **höchstens einmal pro 24 Stunden** versendet,
beim ersten geeigneten Abgleich nach Ablauf des Intervalls, nicht zu einer
festen Uhrzeit. Der erste Abgleich nach Installation dieser Regel kann sofort
eine Meldung senden. Der Zeitpunkt eines erfolgreichen Versands wird unter
`CHARTS_DIR/.charts-energy-notify-time` gespeichert und über Neustarts
beibehalten. Ein Versand zählt als erfolgreich, wenn Pushover die Nachricht
für mindestens ein Zielgerät annimmt; Probleme bei anderen Geräten werden
protokolliert. Ohne erfolgreiche Zustellung wird beim nächsten Abgleich erneut
versucht. Bei unlesbarem Zeitstempel wird die normale Meldung ausgesetzt und
ein Fehler protokolliert; kann der Zeitstempel nach einem Versand nicht
gespeichert werden, gilt die Sperre nur bis zum Neustart im Speicher.

Der Abgleich, die Fehllisten und das Dashboard laufen weiterhin im eingestellten
Intervall; eine Änderung der Fehlzahl löst keine zusätzliche Statusmeldung aus.
Fehler- und Wiederherstellungsmeldungen behalten ihre bisherigen eigenen
Regeln und werden durch diese 24-Stunden-Sperre nicht unterdrückt.

Für direkte OWN-/LIBRARY-Downloadlisten werden die Kanalnamen pro Song als
`#ENERGY_CHANNELS:`-JSON-Kommentar mitgegeben. LIBRARY behält seine gemeinsame
Queue, Reihenfolge, Deduplikation und Jahr-Map; bei einem Song aus mehreren
Kanälen bleiben alle Namen erhalten, ohne zusätzlichen Download. Download,
Import und Tagesbericht zeigen diese Herkunft einheitlich. Alte Transfers/
Importprotokolle erhalten keine erfundene Kanalzuordnung. FEED bleibt der
bestehende thematische Weg über die benannten Sync-Playlists.

Die Übersicht zeigt die Anzahl aktiver Kanäle: Feed-Kanäle mit Name, Thema
und Anzahl vom Radio-Stream eingelesener Einträge, eigene Kanäle sowie die
zusammengefassten Library-Kanäle. Library und eigene Playlists behalten ihre Abgleichsummen;
darunter folgen die fehlenden Songs. Die Kanalzahl umfasst auch Feeds mit null
beobachteten Titeln; null allein belegt keinen Offline-Status.
Bei sehr vielen oder langen Kanalnamen kann die Übersicht mit „…“ enden. Der Text
bleibt innerhalb von Pushovers 1024-Zeichen-Limit (HTML-escaped). Songlisten
werden nur zwischen ganzen Einträgen gekürzt; nicht angezeigte fehlende Titel
stehen in einer „… und N weitere“-Zeile.

Die Feed-Kanalzahl zählt gespeicherte Stream-Einträge je Kanal; derselbe Song
kann mehrfach enthalten sein. Sie zählt weder Downloads noch die deduplizierten
Titel einer Übergabedatei für ein gemeinsames Thema. Ein Feed
bestätigt weder die Verarbeitung durch charts-sync noch einen Playlist-Eintrag. Themen wie
`mundart` und `charts` sind Energy-Übergaben; Apple und Deezer stehen in der
Quellenübersicht der jeweiligen charts-sync-Meldung. Reine
Feed-Läufe zeigen keine erfundenen Library-Abgleichzahlen. Die Library-Fehlzahl
ist eine aktuelle Abgleich-Momentaufnahme und keine Zahl aktiver Downloads. Sie
kann durch neu beobachtete Titel steigen und
sinkt erst, wenn ein späterer Abgleich importierte Dateien erkennt.

Im **library-Modus** werden wiederholte Spins desselben normalisierten
Künstlers/Titels über Kanäle hinweg nur einmal als vorhanden oder fehlend
gezählt und in die gemeinsame Fehlliste geschrieben. „N weitere“ zählt dort
nur nicht angezeigte fehlende Songs; bereits vorhandene Songs werden nicht als
Download-Rückstand mitgezählt.

## Konfiguration (zentrale `.env`)

| Variable | Default | Zweck |
| --- | --- | --- |
| `ENERGY_ENABLED` | `0` (**aus**) | An/Aus-Schalter. `false` = Dienst pausieren: Container läuft weiter, kein Polling/Playlist – Status **`idle`** (grau im Dashboard, **kein** Fehler). Toleranter Parser (`true`/`1`/`yes`/`on` bzw. `false`/`0`/`no`/`off`). |
| `ENERGY_CHANNELS` | *(leer)* | Kanalliste als **JSON** (einzeilig). Jeder Eintrag: `slug`, optional `title`, `enabled`, `mode` (`own`/`feed`/`library`), für `own` optional `playlist`/`missing` (Namensraum `energy-*.m3u`), für `feed` das `theme`, für `library` optional `decade` (Override des Slug-Jahrzehnts). |
| `ENERGY_CHANNELS_FILE` | *(leer)* | Pfad zu einer mehrzeiligen JSON-Datei – hat Vorrang vor `ENERGY_CHANNELS`. |
| `ENERGY_POLL_SECONDS` | `90` | Poll-Intervall pro Kanal (60–120 s empfohlen). |
| `ENERGY_MATCH_INTERVAL_MINUTES` | `30` | Wie oft gematcht + geschrieben wird (teurer Library-Scan, daher vom Poll entkoppelt). |
| `RESYNC_SIGNAL` | `CHARTS_DIR/.resync-requested` | Gemeinsame Anforderung an charts-sync bei erstmaligem nichtleerem Themen-Feed; muss in Energy/Sync auf dieselbe Datei zeigen. Routine-Polls setzen kein Signal. |
| `ENERGY_TRACK_RETENTION_DAYS` | `30` | Spins älter als X Tage fallen aus dem Puffer. |
| `ENERGY_MAX_TRACKS_PER_CHANNEL` | `500` | Obergrenze pro Kanal (neueste behalten). |
| `MATCH_THRESHOLD` | `87` | Match-Schwelle (wie charts-sync). |
| `ARTIST_MIN_SCORE` | `60` | Künstler-Mindest-Score. |
| `IGNORE_COMPILATIONS` | `1` | Compilation-Tracks beim Match ignorieren. Ein Präsenz-Guard verhindert aber (library- UND own-Modus) einen erneuten Download, sobald unter `<Künstler>/` bereits eine Kopie des Songs existiert – auch in einem Compilation-benannten Ordner (`Greatest Hits`) oder einem Lidarr-`(YYYY)`-Album. Die Jahreszahl-Ausnahme gilt nur für `Greatest Hits`; echte Sampler (`Various Artists`, `Bravo Hits` usw.) bleiben auch mit Jahreszahl gefiltert. Bei gleichem Match-Score gewinnt die Nicht-Compilation-Version, danach das Künstleralbum mit Jahreszahl, auch bei `0`. Vorhandene Musikdateien bleiben erhalten; own-Playlists wechseln beim nächsten Matching-Lauf auf den neu gewählten Pfad. |
| `MB_ENABLED` | `1` | **library-Modus:** MusicBrainz-Jahresauflösung an/aus (für die Dekaden-NSPs). |
| `MB_USER_AGENT_ENERGY` | `charts-energy/1.0 (self-hosted)` | User-Agent für die MusicBrainz-Abfrage (MB verlangt einen aussagekräftigen UA). |
| `MB_RATE_SLEEP` | `1.1` | Pause (s) vor jeder MB-Abfrage (~1 req/s, höflich zu MusicBrainz). |
| `MB_SCORE_MIN` | `90` | Minimaler MB-Recording-Score, damit ein Treffer zählt. |
| `ENERGY_LIBRARY_MISSING_FILE` | `missing-energy-library.txt` | **library-Modus:** EINE gemeinsame Fehlliste aller library-Kanäle. In `MISSING_FILES` ergänzen. |
| `ENERGY_DEAD_RUNS_THRESHOLD` | `48` | **Source-Health (G1):** ein zuvor produzierender Kanal gilt nach so vielen Läufen ohne neuen Spin als tot (~30 min/Lauf → 48 ≈ 24 h Stille). |
| `ENERGY_CANARY_DEAD_RUNS_THRESHOLD` | `4` | **Source-Health (G1):** Format-Canary – feuert, wenn so viele Läufe am Stück **kein** aktiver Kanal einen gültigen Spin liefert (≈ 2 h → Trennzeichen/Typ-Bruch im ICY-Feed). |
| `ENERGY_LIVENESS_INTERVAL_HOURS` | `24` | **Liveness (G2):** Abstand (h) der täglichen Re-Probe der bekannten Kanalliste. |
| `ENERGY_LIVENESS_ON_START` | `1` | **Liveness (G2):** zusätzlich eine Probe beim Start (`0` = aus). |
| `ENERGY_LIVENESS_DEAD_PROBES_THRESHOLD` | `3` | **Liveness (G2):** Alarm nach so vielen aufeinanderfolgenden toten Proben eines zuvor live gewesenen Kanals (3 tägliche Proben ≈ 3 Tage weg). |
| `ENERGY_HEALTH_FILE` | `.charts-energy-health.json` | Sidecar-Health-Datei (Detektor-Buchhaltung, **kein** Dashboard-Payload) im `CHARTS_DIR`, fail-open geladen. |
| `PUSHOVER_SOUND` | `falling` | Benachrichtigungston für diesen Dienst. Leer = Account-Default. |
| `PUSHOVER_DEVICE_ENERGY` | *(leer)* | Zielgeräte in der zentralen `.env`, kommagetrennt. Leer = keine Nachricht; kein globaler Rückfall. Gerätevalidierung muss erfolgreich sein. |

> Pro `library`-Kanal optional ein `decade`-Override im JSON (z. B.
> `"decade":"1980"`); ohne wird das Jahrzehnt aus dem Slug `energy80s` →
> `1980` abgeleitet. Ein Nicht-Dekaden-Slug (z. B. `energypop`) ergibt „kein
> Jahrzehnt": dann nur das MusicBrainz-Jahr, sonst gar kein Jahr-Tag.

Der Zustand (`.charts-energy-state.json`) und die FEED-Übergabedateien
(`.charts-energy-feed-<theme>.json`) liegen im `CHARTS_DIR`.

## Einschalten

`ENERGY_ENABLED=1` setzen und eine Kanalliste eintragen. Zwei Beispiele:

**Mundart-Auffüllung (FEED) – füllt die bestehende `mundart.m3u` auf:**

```dotenv
ENERGY_CHANNELS=[{"slug":"energymadeinswitzerland","mode":"feed","theme":"mundart","enabled":true}]
```

> Hinweis: Der Swiss-Kanal heisst **„Energy Made In Switzerland"**
> (`energymadeinswitzerland`) – es gibt keinen Kanal namens „Mundart". Er ist
> etwas breiter als reine Mundart (auch Schweizer Acts in anderen Sprachen) und
> eignet sich daher gut zum **Auffüllen** der Deezer-Mundart-Liste.

**Pop als eigene Playlist (OWN):**

```dotenv
ENERGY_CHANNELS=[{"slug":"energypop","title":"Energy Pop 🎶","mode":"own","playlist":"energy-pop.m3u","enabled":true}]
```

Bei einem **OWN**-Kanal die erzeugte Fehlliste in `MISSING_FILES` ergänzen (eine
Zeile in der `.env`), damit charts-download sie nachlädt:

```dotenv
MISSING_FILES=/charts/missing.txt;/charts/missing-energy-pop.txt
```

> Der ausgelieferte `MISSING_FILES`-Default bleibt `"/charts/missing.txt"`.
> FEED-Kanäle erzeugen **keine** eigene `missing-energy-*`-Datei – ihre
> fehlenden Songs landen in der Fehlliste des Themas (z. B. `missing-mundart.txt`,
> von charts-sync geschrieben).

### Dekaden (80er/90er) – nur nachladen via LIBRARY

Dekaden brauchen **keine** eigene Playlist mehr: die Dekaden-Kanäle laufen im
**LIBRARY**-Modus, füllen die gemeinsame Library auf und bekommen pro Song ein
Erscheinungsjahr (als Tag, **nicht** im Datei-/Ordnernamen). Die Dekaden-Anzeige
übernehmen die **Navidrome Smart Playlists**, die nach Jahr filtern. Dafür nur
die eine gemeinsame library-Fehlliste in `MISSING_FILES` ergänzen:

```dotenv
# Dekaden (nur nachladen -> NSP, keine Playlist).
ENERGY_CHANNELS=[{"slug":"energy80s","mode":"library","enabled":true},{"slug":"energy90s","mode":"library","enabled":true}]
MISSING_FILES=/charts/missing.txt;/charts/missing-energy-library.txt
```

> Die **Dekade** ist zuverlässig (aus dem Slug + Clamp), das exakte Jahr ist
> best effort über MusicBrainz – für die Dekaden-NSP ist genau das, was zählt.
> Ein `decade`-Override pro Kanal ist möglich (z. B. `"decade":"1980"`).

### Kombinierte Config (mehrere Kanäle, alle Modi auf einmal)

Die Modi lassen sich frei mischen – alles in **einer** `ENERGY_CHANNELS`-Zeile.
Ein realistisches Beispiel: Mundart **und** Hits je als `feed` in die
bestehenden Playlists `mundart.m3u`/`charts.m3u`, die Dekaden als `library`:

```dotenv
ENERGY_ENABLED=1
ENERGY_CHANNELS=[{"slug":"energymadeinswitzerland","mode":"feed","theme":"mundart","enabled":true},{"slug":"energyhits","mode":"feed","theme":"charts","enabled":true},{"slug":"energy80s","mode":"library","enabled":true},{"slug":"energy90s","mode":"library","enabled":true}]
# library-Kanäle brauchen die gemeinsame Fehlliste in MISSING_FILES:
MISSING_FILES=/charts/missing.txt;/charts/missing-mundart.txt;/charts/missing-energy-library.txt
```

Für jedes `feed`-Thema muss die **Gegenseite** in `charts-sync/charts.json`
denselben `theme`-Wert tragen (siehe `charts-sync/charts.json.example`): beim
`mundart.m3u`-Block `{ "service": "energy", "theme": "mundart" }`, beim
`charts.m3u`-Block `{ "service": "energy", "theme": "charts" }`. Producer
(`.env`) und Consumer (`charts.json`) müssen beim `theme` **byte-identisch**
sein – ein Tippfehler sieht aus wie „Energy hat nichts beigetragen", nicht wie
ein Fehler.

### Config aus Datei statt Env (empfohlen bei mehreren Kanälen)

Statt der einzeiligen `ENERGY_CHANNELS`-Variable kann die Kanalliste aus einer
lesbaren, mehrzeiligen Datei geladen werden – genau das Gegenstück zu
`CHARTS_FILE` bei charts-sync. Dazu `ENERGY_CHANNELS_FILE=/config/energy-channels.json`
in der `.env` setzen und `charts-energy/energy-channels.json` anlegen (Vorlage:
[`energy-channels.json.example`](energy-channels.json.example)). Die Datei wird
read-only unter `/config/energy-channels.json` gemountet und hat **Vorrang** vor
der einzeiligen `ENERGY_CHANNELS`-Zeile. Priorität: `ENERGY_CHANNELS_FILE` >
`ENERGY_CHANNELS` > Default (leer). Bei mehreren Kanälen ist das der empfohlene
Weg.

## Monitoring

Verpasste ICY-Lesevorgänge sind transient (eine WARN-Zeile, weiter geht's). Nur
wenn der **Match-/Output-Lauf** selbst wirft, meldet der Dienst `status=error`
(Dashboard-Kachel rot + Pushover). Deaktiviert = `idle` (graue Kachel).

> 🇬🇧 English version: [README.en.md](README.en.md)
