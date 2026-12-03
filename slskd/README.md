> 🇩🇪 Deutsche Version. English: [README.en.md](README.en.md)

# slskd (Download-Engine für den charts-Stack)

[slskd](https://github.com/slskd/slskd) ist ein moderner Soulseek-Client mit
Web-UI und REST-API. Der charts-Stack nutzt ihn zum Suchen und Herunterladen von
Songs: **charts-download**, **charts-upgrade** und **charts-songrequest** sprechen
über die REST-API mit slskd.

> slskd ist ein eigener Dienst im gemeinsamen Compose-Projekt und benötigt
> einen eigenen Soulseek-Login.

## Wie es mit dem charts-Stack zusammenspielt

```
charts-download/-upgrade/-songrequest  --REST-API-->  slskd
                                                        |
                                           lädt nach  /downloads
                                                        |
                        = MUSIC_ROOT/Charts (Host)  = /downloads (charts-import)
                                                        |
                                              charts-import holt die Datei
```

Der entscheidende Punkt: slskds **`/downloads`** und **`/downloads`** in
charts-import zeigen auf **denselben Host-Ordner** (`MUSIC_ROOT/Charts`). Nur so
findet charts-import die fertigen Downloads. `MUSIC_ROOT` muss daher bei slskd
und allen charts-Diensten identisch sein.
`/charts` ist dagegen der separate gemeinsame Betriebszustand aus
`charts-stack/state/`, kein Download-Ordner und kein Soulseek-Share.

## Setup

> slskd ist Teil des **einen** charts-stack-Projekts. Es gibt keine eigene
> slskd-`.env` mehr – alle Werte stehen in der zentralen `.env` im
> charts-stack-Root (`MUSIC_ROOT`, `PUID`/`PGID`, `SLSKD_CONFIG_DIR`, `TZ`).
> Alle Befehle unten vom **charts-stack-Root** aus ausführen.

> **Wichtig – Reihenfolge:** Der `SLSKD_API_KEY` wird von dir SELBST gewählt
> (ein beliebiger langer Zufalls-String) und muss an ZWEI Stellen stehen: in der
> zentralen `.env` UND in der `slskd.yml`. Weil der `slskd`-Dienst in der
> `compose.yml` einen nicht-leeren `SLSKD_API_KEY` voraussetzt (`:?`-Guard),
> MUSST du ihn zuerst in die `.env` schreiben – sonst startet slskd gar nicht.
> Darum: erst Key festlegen (Schritt 1), dann starten (Schritt 2).

### 1. Key festlegen + in die zentrale `.env` schreiben

```bash
test -e .env || (umask 077; cp .env.example .env)
openssl rand -hex 32            # erzeugt einen Zufalls-Key - Ausgabe kopieren
```

Den erzeugten Key als `SLSKD_API_KEY=<dein-key>` in die **zentrale `.env`**
eintragen. charts-download, charts-upgrade, charts-songrequest und das Dashboard
lesen ihn von dort. `SLSKD_HOST` steht standardmäßig auf `http://slskd:5030`
(Containername im Projekt-Netz) – das passt im Ein-Projekt-Setup automatisch.

### 2. slskd starten (erzeugt die slskd.yml)

Vor dem Start den konfigurierten `SLSKD_CONFIG_DIR` anlegen und für den
Dienstbenutzer `PUID:PGID` schreibbar machen. Standardpfad:
`./slskd/slskd-config`.

```bash
docker compose up -d slskd
docker compose logs -f slskd
```

Beim ersten Start legt slskd unter `SLSKD_CONFIG_DIR` (Default
`./slskd/slskd-config`) eine `slskd.yml` an.

### 3. Soulseek-Login + DENSELBEN API-Key in die slskd.yml

`slskd.yml` (in `SLSKD_CONFIG_DIR`) öffnen und zwei Dinge eintragen:

**a) Soulseek-Account** – Benutzername und Passwort wählst du **selbst und
registrierst sie beim ersten Login direkt in slskd** (keine Anmeldung auf einer
Website; die slskd-Doku beschreibt den Ablauf):

```yaml
soulseek:
  username: <dein-soulseek-benutzer>
  password: <dein-soulseek-passwort>
```

**b) API-Key mit Rolle `readwrite`** – **exakt derselbe** Key wie in der `.env`
(aus Schritt 1):

```yaml
web:
  authentication:
    api_keys:
      charts:
        key: <derselbe-key-wie-in-der-.env>
        role: readwrite
```

Danach slskd neu starten (vom charts-stack-Root):

```bash
docker compose restart slskd
```

### 4. Rest starten

```bash
docker compose up -d --build
```

## Ports

| Port | Zweck |
|------|-------|
| `5030` | Web-UI + REST-API (im LAN / Projekt-Netz) |
| `50300` | Soulseek-Peer-Port (eingehende Verbindungen) |

## Netz

Alle Dienste laufen in **einem** compose-Projekt und teilen sich automatisch
dessen Projekt-Netz – die charts-Dienste erreichen slskd über den Containernamen
`http://slskd:5030`. Du musst **kein** Netz von Hand anlegen.

## Daten & Pfade

| Host-Pfad | Container | Zweck |
|-----------|-----------|-------|
| `SLSKD_CONFIG_DIR` | `/app` | slskd.yml + Datenbank (persistent) |
| `MUSIC_ROOT/Charts` | `/downloads` | Download-Ziel (= `/downloads` in charts-import) |
| `MUSIC_ROOT/SeedShare` | `/seedmusic` | optionaler Seed-Ordner (Teilen im Netz) |

## Version

Image ist auf `slskd/slskd:0.26.0` gepinnt (statt `:latest`), für
reproduzierbare Deployments. Vor einem Update den slskd-Changelog prüfen.

## Suchabschluss und Fehlerdiagnose

Download, Upgrade und Songrequest warten auf **`isComplete` und `endedAt`**.
In slskd 0.26.0 kann der Completed-Status vor dem letzten Speichern der
Ergebnisse sichtbar werden. Ein vorzeitiges DELETE kann mit diesem Schreiben
kollidieren. Erst nach bestätigtem Abschluss werden Ergebnisse gelesen und der
Suchdatensatz entfernt; Download-Transfers werden dabei nicht gelöscht.

Nach `SEARCH_WAIT_SECONDS` (Standard 25 s) wird nur die betreffende Suche
gestoppt und bis zu weitere 5 s auf die Finalisierung gewartet. API-Laufzeiten
kommen hinzu. Bleibt der Abschluss unbestätigt oder scheitert die Status-/Stop-
Abfrage, wird ein Fehler gemeldet: keine erfundene leere Trefferliste und kein
DELETE. Eine fehlgeschlagene Bereinigung einer abgeschlossenen Suche wird
ebenfalls geloggt; erfolgreich gelesene Ergebnisse bleiben nutzbar.

`DbUpdateConcurrencyException` ist kein Beleg für eine defekte Musikdatei oder
eine zerstörte Datenbank. Nach Übernahme der drei Suchdienste neue Logs prüfen;
weitere Fehler können andere Schreiber oder ein slskd-Problem betreffen.
Datenbank und persistentes `/app` nicht löschen, um die Meldung zu beseitigen.

Ein gesundes Login-Healthcheck-Ergebnis garantiert weder erreichbare Peers noch
fertige Downloads. `restart: unless-stopped` allein startet einen weiterhin
laufenden, aber `unhealthy` markierten Container **nicht** automatisch neu.
Peer-Verbindungsfehler getrennt vom Such-/Datenbankfehler untersuchen.

Shares stammen aus der privaten `slskd.yml`, nicht allein aus den Mounts.
Meldungen über nicht mehr vorhandene lokale Share-Dateien können nach Cleanup
auf einen veralteten Share-Index hindeuten. Zuerst den konkreten Pfad prüfen,
danach gegebenenfalls in der slskd-Web-UI neu scannen. `_rejected` sollte nicht
ungeprüft mitgeteilt werden; Share-Auswahl/Ausschlüsse bewusst in der bestehenden
Konfiguration prüfen. Keine Live-Konfiguration durch Beispiele ersetzen.
