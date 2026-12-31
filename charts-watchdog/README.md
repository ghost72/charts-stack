# charts-watchdog

Stiller Wächter für den charts-stack: überwacht alle Container und schickt eine
Pushover-Meldung, wenn einer ausfällt – und eine Entwarnung, wenn er sich wieder
erholt. Kein UI; das eigene Image erweitert `docker:28-cli` um `curl` und
CA-Zertifikate.

**Rohe Schlüssel wie `watchdog.notify.recovered_title` im Push?**
Die Recovery-Texte sind in den zentralen DE/EN/FR-Dateien enthalten. Prüfe den
tatsächlich gemounteten Stand auf der NAS; ein alter Script-/Sprachdateistand
ist eine mögliche Ursache, keine anhand eines Screenshots bestätigte Diagnose.
Kopiere das aktuelle `watch.sh` und die benötigten Sprachdateien, dann erstelle den Watchdog neu,
damit auch ein per Dateiaustausch aktualisierter Bind-Mount neu geöffnet wird:

```sh
cd /volume1/docker-ghost/charts-stack &&
docker compose up -d --force-recreate --no-deps charts-watchdog
```

Bei der ersten Umstellung auf das eigene Image oder nach Änderungen am
`Dockerfile` muss es zuerst gebaut werden:

```sh
docker compose build charts-watchdog &&
docker compose up -d --force-recreate --no-deps charts-watchdog
```

Spätere reine Skript-/Sprachdateiänderungen benötigen nur das Neuerstellen.
Stop-Meldungen während eines absichtlichen längeren Service-Stopps sind
erwartetes Monitoring, nicht automatisch ein neuer Defekt.

Gegenstück zu [`charts-dashboard`](../charts-dashboard) (Status-UI zum
Nachschauen); der Watchdog meldet sich **aktiv**, wenn etwas nicht stimmt.

## Manueller Push-Test

Immer genau ein registriertes Testgerät explizit setzen; `YOUR_TEST_DEVICE`
durch dessen Gerätenamen ersetzen. Keine Testmeldung an die normalen
Alarmempfänger senden und dafür nicht die produktive `.env` ändern:

```sh
docker exec -e PUSHOVER_DEVICE=YOUR_TEST_DEVICE charts-watchdog sh -c 'WATCHDOG_LIB_ONLY=1 . /watch.sh; notify "Charts-Test" "Watchdog HTTPS Test"'
```

Die Empfängerüberschreibung gilt nur für diesen Testprozess. Unbekannte Geräte
werden nicht durch Versand an alle ersetzt; die bestehende Validierung bleibt aktiv.

---

## Was gemeldet wird

Pro Container, nur bei Zustands**wechsel**:

- **unhealthy** – der Healthcheck schlägt an (z. B. slskd nicht mehr beim
  Soulseek-Server eingeloggt).
- **Neustart-Schleife** (`restarting`) – ein Container kommt nicht hoch.
- **gestoppt** (`exited`/`dead`) – unerwartet beendet und bleibt es.
- **Erholung** – zurück auf „läuft", Entwarnung.

## Externe/abhängige Dienste

Zusätzlich zu den Containern prüft der Watchdog periodisch die **Erreichbarkeit
der externen Dienste**, von denen der Stack abhängt – über die entsprechenden
Endpunkte des [`charts-dashboard`](../charts-dashboard):

- **slskd** – `/api/v0/server` meldet eingeloggt (`isLoggedIn`).
- **Lidarr** – `/api/v1/system/status` antwortet (nur wenn `LIDARR_URL` +
  `LIDARR_API_KEY` gesetzt sind, sonst nicht überwacht).
- **ListenBrainz** – `validate-token` antwortet überhaupt (auch HTTP 400 gilt
  als erreichbar).
- **Deezer** – Chart-Endpoint liefert HTTP 200 ohne Fehlerobjekt.
- **Last.fm** – Chart-Endpoint liefert HTTP 200 ohne Fehler (nur mit
  `LASTFM_API_KEY`, sonst nicht überwacht).
- **Apple Music Charts** – öffentlicher Most-played-Feed für
  `APPLE_CHARTS_COUNTRY` (Default `ch`), unabhängig vom iTunes-Such-Endpoint.
  Nur mit `APPLE_CHARTS_ENABLED=1`; sonst kein Abruf und kein Alarm.
  HTTP 200 und vorhandene Feed-/Ergebnis-/Künstler-/Titelfelder sind nötig.
  Dies ist ein einfacher Text-Plausibilitätscheck; die vollständige
  JSON-/Titelprüfung übernehmen Sync und Dashboard.
- **iTunes** – Such-Endpoint erreichbar; eine **Drosselung** (HTTP 429/403) gilt
  bewusst als erreichbar, **nicht** als Ausfall.

Fällt ein Dienst länger als `WATCH_EXTERNAL_DEBOUNCE_SECONDS` (Default `600` =
**10 min**) **durchgehend** aus, kommt **eine** Pushover-Meldung – und eine
Entwarnung, sobald er sich wieder erholt. Kurze transiente Timeouts lösen
**nie** sofort eine Meldung aus (gleiche Entprell-/Cooldown-Logik wie bei den
Containern, nur mit eigenem Zustands-Namespace, damit sich der externe
slskd-Check nicht mit dem slskd-**Container** in die Quere kommt).

**Pushover** wird mitgeprüft, aber **bewusst nicht per Pushover gemeldet** – eine
Pushover-Störung per Pushover melden zu wollen wäre zirkulär. Ein Ausfall oder
ungültige Credentials landen daher **nur im Container-Log**, nie als Push.

HTTPS-Anfragen verwenden `curl` mit Zertifikatsprüfung. Bei einem TLS- oder
CA-Fehler gibt es keinen ungesicherten Wiederholungsversuch: Der Dienstcheck
meldet einen Verbindungsfehler; Pushover-Meldungen können ausbleiben und
Versandfehler stehen im Watchdog-Log. HTTP-Verbindungen zu internen Diensten
wie slskd bleiben unverändert möglich.

## Status-Fehler der Dienste (dritte Zustandsmaschine)

Neben den Container-Zuständen und den externen Diensten überwacht der Watchdog
auch, ob ein Dienst selbst einen **Fehler** meldet: schreibt ein Dienst
`status="error"` in seine `<dienst>.json` (dieselben Status-Dateien, die auch
das [`charts-dashboard`](../charts-dashboard) liest), kommt eine Pushover-
Meldung – und eine Entwarnung, sobald der Dienst wieder stabil `ok` oder `idle`
meldet. `running` sowie fehlende oder unlesbare Statuswerte gelten weder als
Fehler noch als Erholung; ein bestehender Alarm bleibt offen, bis ein Lauf
erfolgreich endet oder der Dienst `idle` meldet. So fällt z. B. ein
ausgefallener Chart-Source oder eine kaputte Energy-ICY-Quelle auf, auch wenn
der Container selbst munter „läuft".
Meldet ein aktualisierter Energy- oder Sync-Dienst nach bestätigtem Versand
`error_notification_owner` mit seinem eigenen Dienstnamen, übernimmt er seine
Fehler- und Entwarnungsmeldung selbst. Der Watchdog erzeugt dafür keinen zweiten
Status-Push. Ohne diese Bestätigung bleibt die Statusüberwachung aktiv;
Container- und externe Verbindungsalarme sind davon unabhängig.

Im globalen Modus „Nur Watchdog“ übernimmt der Watchdog auch
Statusfehler, deren frühere direkte Dienstmeldung bestätigt wurde. Ein bereits
vom Watchdog gemeldeter Fehler bleibt bis zur Erholung in seiner Zuständigkeit,
auch wenn der Modus zwischenzeitlich wieder auf „Alle“ wechselt. Nicht jeder
interne Fehler erzeugt einen überwachten Status; Details im
[Stack-README](../README.md#pushover-getrennte-empfänger--separate-recipients).

Diese **dritte Zustandsmaschine** ist rein additiv – die Container- und die
Externe-Dienste-Maschine bleiben unberührt. Sie nutzt dieselbe Entprell-/
Erholungs-/Cooldown-Logik wie die Container (ein Status-Fehler ist ein echtes
Problem), aber einen **eigenen Marker-Namespace** (`st-…`), damit sie sich mit
den anderen beiden Maschinen nicht in die Quere kommt. Dafür mountet die
`compose.yml` das Status-Verzeichnis **read-only** in den Container
(`./state` → `/charts:ro`, mit `.charts-status/`) – dieselbe
Host-Quelle, die auch Dashboard und charts-energy nutzen.

- `WATCH_STATUS_ENABLED` (Default `1`) schaltet die ganze Status-Schleife
  an/aus (`0` = übersprungen).
- `WATCH_STATUS_DIR` (Default `/charts/.charts-status`) ist das Verzeichnis der
  `<dienst>.json`-Status-Dateien im Container.
- `WATCH_STATUS_SERVICES` ist die Leerzeichen-getrennte Liste der zu
  überwachenden Dienstnamen (die `<dienst>.json`-Basisnamen); Default sind die
  zehn Status-schreibenden Dienste.

## Wie die Meldungen aussehen

Die Pushover-Meldungen sind im gleichen emoji-reichen Stil wie die der übrigen
Dienste gehalten (nicht mehr das nüchterne `OK:`/`Problem:` von früher):

- **Erholung:** Titel mit `✅` (z. B. `✅ charts-dashboard wieder online`), Text
  mit `🎉`.
- **Container ausgefallen:** `🚨 <dienst> ausgefallen`.
- **Externer Dienst nicht erreichbar:** `📡 <dienst> nicht erreichbar`.
- **Dienst meldet `status=error`:** z. B.
  `⚠️ charts-sync: Berechtigungsproblem`. Eindeutige Fehlermeldungen werden als
  Berechtigungsproblem, fehlender Speicherplatz, schreibgeschütztes Dateisystem
  oder nicht verfügbare Datei/Ordner eingeordnet. Andere Meldungen bleiben
  neutral **Dienstfehler**, statt jede Störung als Quellenfehler zu bezeichnen.
  Der Text zeigt den **lesbaren Dienst-Fehlertext** inklusive betroffenen Pfads auf
  einer eigenen Zeile – der rohe `HTTPConnectionPool(...) / Max retries
  exceeded …`-Dump von urllib3/requests wird gekürzt, damit die Push-Meldung
  nicht zur Textwand wird (sehr lange Meldungen werden nach ca. 160 Zeichen
  gekürzt). Anführungszeichen und Backslashes bleiben erhalten; Zeilenumbrüche
  werden zu Leerzeichen. Fehlt ein Fehlertext, fordert die Meldung ausdrücklich
  zur Prüfung des Dienst-Logs auf.

Der Watchdog liest dafür ausschliesslich `message` aus der Statusdatei,
keine vollständigen Container-Logs oder Tracebacks. Er verändert keine Rechte.
Die Kategorie beschreibt den gemeldeten Fehler, nicht automatisch dessen
Ursache: Bei `Permission denied` müssen Benutzer, Mount und Rechte geprüft werden.
Zum Übernehmen `charts-watchdog/watch.sh` und die zentralen `lang/`-Dateien
kopieren und den Watchdog mit dem oben angegebenen Befehl **neu erstellen**.
Nach dem initialen Image-Build ist für reine Skript-/Sprachdateiänderungen
kein weiterer Build nötig; die übrigen Dienste müssen nicht neu gestartet
werden. Einen produktiven Dienst nicht absichtlich für einen Test beschädigen.

Alle sichtbaren Texte liegen in `lang/{en,de,fr}.json` (siehe „Sprache") – die
Emojis/Formulierungen sind dort hinterlegt, der Code enthält keine
fest verdrahteten Nachrichten.

## Kein Melde-Spam

Pro Problem-Episode gibt es garantiert **eine** Problem-Meldung und **eine**
Entwarnung, solange der Watchdog nicht neu erstellt wird. Seine Marker liegen
im Container und beginnen nach dem Neuerstellen ohne gespeicherten Zustand:

- **Entprellung:** ein Problem wird erst gemeldet, wenn es `WATCH_DEBOUNCE_POLLS`
  Polls am Stück anhält (gegen kurze Start-/Neustart-Zucker beim Deploy).
- **Erholung erst stabil:** die Entwarnung kommt erst nach `WATCH_RECOVER_POLLS`
  OK-Polls am Stück. Eine flippernde App (ok/problem/ok/…) erreicht die Schwelle
  nie → keine Entwarnung → auch keine erneute Problem-Meldung.
- **Cooldown:** nach einer Problem-Meldung bleibt es für `WATCH_COOLDOWN_SECONDS`
  still für diese App – egal wie oft sie flippert.

## Konfiguration (zentrale `.env`)

| Variable | Default | Zweck |
| --- | --- | --- |
| `WATCH_CONTAINERS` | alle Stack-Container | Leerzeichen-getrennte Liste |
| `WATCH_INTERVAL_SECONDS` | `30` | Poll-Intervall |
| `WATCH_DEBOUNCE_POLLS` | `2` | Polls bis zur Problem-Meldung |
| `WATCH_TRANSIENT_DEBOUNCE_POLLS` | `8` | Polls, die ein transienter Zustand (created/starting/restarting) anhalten muss, bevor er als hängend gilt (entprellt kurze Neustarts) |
| `WATCH_RECOVER_POLLS` | `3` | OK-Polls bis zur Entwarnung |
| `WATCH_COOLDOWN_SECONDS` | `1800` | Ruhe nach einer Meldung (pro App) |
| `WATCH_EXTERNAL_DEBOUNCE_SECONDS` | `600` | Sekunden durchgehend nicht erreichbar vor der Meldung (externe Dienste, Default 10 min) |
| `WATCH_STATUS_ENABLED` | `1` | Status-Fehler-Maschine an/aus (`0` = übersprungen) |
| `WATCH_STATUS_DIR` | `/charts/.charts-status` | Verzeichnis der `<dienst>.json`-Status-Dateien (neuer ro-Mount) |
| `WATCH_STATUS_SERVICES` | zehn Status-Dienste | Leerzeichen-getrennte Dienstnamen, deren `status="error"` gemeldet wird |
| `SLSKD_HOST` / `SLSKD_API_KEY` | `http://slskd:5030` / – | slskd-Check (`/api/v0/server`) |
| `LIDARR_URL` / `LIDARR_API_KEY` | *(leer)* | optional – nur mit beiden wird Lidarr überwacht |
| `LASTFM_API_KEY` | *(leer)* | optional – nur mit Key wird Last.fm überwacht |
| `APPLE_CHARTS_ENABLED` | `0` | Optionaler Apple-Charts-Check mit derselben Ausfall-/Entwarnungslogik |
| `APPLE_CHARTS_COUNTRY` | `ch` | Überwachtes Länderkürzel, passend zum Apple-Feed |
| `PUSHOVER_TOKEN` / `PUSHOVER_USER` | – | ohne diese nur Log, keine Meldung |
| `PUSHOVER_DEVICE_WATCHDOG` | *(leer)* | Alarmempfänger in der zentralen `.env`, kommagetrennt. Leer = keine Alarme! Kein globaler Rückfall; fehlgeschlagene Gerätevalidierung verhindert den Versand. |
| `PUSHOVER_SOUND` | `siren` | Benachrichtigungston für die Watchdog-Alarme. Gültige Pushover-Töne: `pushover, magic, cosmic, intermission, bike, bugle, cashregister, classical, falling, gamelan, incoming, mechanical, pianobar, siren, spacealarm, tugboat, alien, climb, persistent, echo, updown, none` (= still), `vibrate`. Leer = Account-Default. Über `PUSHOVER_SOUND_WATCHDOG` in der `compose.yml` überschreibbar. |
| `PUSHOVER_DEVICES_TTL` | `3600` | Optional: Cache-Dauer (Sekunden) für die zum Filtern geladene Geräteliste des Accounts. |

## Wie es funktioniert

Das Skript `watch.sh` fragt pro Container Status + Health ab. Es ändert **nichts**
an anderen Containern – es liest nur und schickt bei Bedarf eine Pushover-
Nachricht.

Der Zugriff auf die Docker-Engine läuft **nicht** direkt über den Socket, sondern
**read-only** über den `charts-docker-proxy`
(`DOCKER_HOST=unix:///run/docker-proxy/docker.sock`). Der Watchdog läuft dadurch als
**unprivilegierter User** (youruser), nicht als root – nur der kleine Proxy berührt
den Socket, und der lässt ausschließlich lesende Abfragen durch.

Der Proxy hat kein Netzwerk und keinen TCP-Listener. Nur Proxy, Watchdog und
Dashboard teilen das Socket-Volume; die Clients mounten es read-only. Der Socket
hat Modus `0660` und Gruppe `PGID` (Standard 100). Watchdog und Dashboard behalten
ihr Anwendungsnetz für slskd und externe Prüfungen. Inspect-Antworten können
Secrets enthalten; beide Clients bleiben vertrauenswürdig. Vor Umstellung das
neue Proxy-Image bauen und testen, dann alle drei Dienste gezielt neu erstellen.

## Sprache

Die nach außen sichtbaren Watchdog-Texte (Pushover-Meldungen, Zustands-
beschreibungen, Log-Zeilen) folgen `CHARTS_LANG` – leer = Englisch, `de`/`fr`
verfügbar – aus dem zentralen `charts-stack/lang/`-Satz (dieselben Dateien, die
auch die Python-Dienste nutzen; read-only nach `/lang` gemountet). Fehlt die
Sprachdatei, degradiert der Watchdog sauber auf Englisch bzw. den Key-Namen und
läuft weiter.

Bewusst **nicht** übersetzt bleiben die internen Zustandswörter
(`running-healthy`, `ok`, `problem`, `transient` …) und Eigennamen der externen
Dienste (slskd, Lidarr, ListenBrainz, Deezer, Last.fm, Apple Music, iTunes) – sie sind
technische Marker bzw. Produktnamen, keine Anzeigetexte.

> 🇬🇧 English version: [README.en.md](README.en.md)
