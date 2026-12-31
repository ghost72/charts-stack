# charts-stack

**[English](#english) · [Deutsch](#deutsch)**

A self-hosted set of small Docker services that turns online charts and your
listening habits into music playlists for **Navidrome** and fills missing songs
via **Soulseek (slskd)**. A "Spotify-like" experience for your own music
collection – no subscription, fully local.

> ⚠️ **Legal notice / Disclaimer.** charts-stack is a personal-use tool. It
> automates downloads over the Soulseek P2P network and can fetch copyrighted
> material. You are solely responsible for using it in compliance with the
> copyright and licensing laws of your jurisdiction, and for only downloading
> content you are legally entitled to. The authors provide this software "as is",
> for lawful personal use only, and accept no responsibility or liability for any
> misuse or for any legal consequences arising from its use. See LICENSE.

![charts-stack dashboard](screenshots/services.png)

---

## English

### What does the stack do?

Several independent services plus slskd as the download engine. The processing
services are coupled **only through shared folders** (one music, one charts
folder) – no service calls another directly. The whole stack is **one** compose
project with **one** central `.env`.

The stack feeds a **Navidrome** music server (required) – that is where the
playlists and the library live. To enjoy the result like a streaming service you
point any **Subsonic-compatible app** at Navidrome: on iPhone e.g.
**Substreamer** (free), **Amperfy** (free) or **play:Sub** (paid), on Android
e.g. **Substreamer** (free), **Ultrasonic** (free) or **Symfonium** (paid).
Which one is a matter of taste. Navidrome speaks the Subsonic API, so practically
any Subsonic client works, on any platform.

| Service | Job | Interval |
| --- | --- | --- |
| **charts-sync** | Fetches Deezer/optional Last.fm or Apple Music charts and Energy handoffs, matches against your library, writes `.m3u` playlists + `missing-*.txt` | 12 h |
| **charts-hitparade** | Fetches the official Swiss charts (Top 100) weekly, writes `hitparade.m3u` + `missing-hitparade.txt` | Sun 20:00 |
| **charts-flashback** | Collects the FLASHBACK FM main stream rotation (all decades mixed) and grows the library (downloads, no playlist; year tag for the decade NSPs) | 2 h |
| **charts-energy** | Uses the Swiss NRJ/energy.ch ICY webradio stream as a source; three per-channel modes (own playlist / feed into a charts-sync theme / grow the library); **disabled by default** | continuous poll (`ENERGY_POLL_SECONDS` ~90 s) + match every ~30 min |
| **charts-download** | Reads `missing-*.txt`, searches/downloads via slskd (optional quality-gated YouTube fallback), writes the **manifest** | 60 min |
| **charts-import** | Imports finished downloads into the library (tags, cover, ReplayGain, optional Lidarr unmonitor; keeps Navidrome "date added" stable on retag/upgrade via `PRESERVE_MTIME`, default on) | 30 min |
| **charts-digest** | Sends a daily Pushover summary of songs newly added to the library (grouped by source) | daily 09:00 |
| **charts-recommend** | Grows the shared library from the public listening taste of several ListenBrainz users (downloads, no playlist) | 24 h |
| **charts-upgrade** | Replaces low-bitrate songs with better versions | on-demand |
| **charts-songrequest** | Web UI (FastAPI), multi-user login, three tabs: request a song (slskd search), upload an MP3, or import from a YouTube URL | on-demand |
| **charts-watchdog** | Watches all containers and notifies via Pushover when one fails or recovers | 30 s |
| **charts-dashboard** | Web UI (FastAPI) showing status of all services, connections, run stats, and an "in progress" overview (active downloads, queue, quarantine, upgrade) | service |
| **charts-config** | Password-protected web UI (port 5058) with source finder, Energy browser, general artist/scene playlists and optional main playlist filter, and manual tag editor | service |
| **slskd** | Soulseek client, the download engine (needs its own Soulseek login) | service |

### Shared storage and the manifest

Services share the project state and two folders under `MUSIC_ROOT` (for example
`/volume2/music`):

- **`MUSIC_ROOT/Music`** – your Navidrome library (read + playlists written).
- **`MUSIC_ROOT/Charts`** – slskd downloads and quarantine.
- **`./state`** – shared operational data, including artist selections, the
  manifest, missing lists, caches and status. Back up this directory along
  with the project configuration.

The **manifest** is the glue: charts-download/-songrequest write clean metadata
per downloaded file; charts-import reads it and tags/imports the file correctly.
slskd downloads into `Charts/` (its `/downloads`), which is exactly where
charts-import looks.

Each Charts service checks `state/.charts-state-ready` before starting; no
separate check container is needed. The `scripts/` directory, including
`scripts/state_guard.sh` and `scripts/migrate_shared_state.py`, is part of the
distribution and must be copied with `compose.yml`; it is not generated at
startup. The migration script creates `state/` and its marker only after
successful preparation. An empty directory created by Docker is not enough.
See [shared-state migration](#shared-state-migration) before starting a new or
existing installation.

When upgrading an installation that still has the earlier one-shot
`charts-state-check` container, recreate the Charts services with the new
Compose file and guard script, then inspect and remove only that stopped,
obsolete container. Do not remove unrelated orphan containers or volumes.

### Shared-state migration

Back up the existing configuration and state first. Copy the application,
Compose file and both `scripts/` files from the same version
without replacing `.env` or runtime data. Stop **all** stack services before
copying state; do not run the old and new layouts simultaneously. The script
copies and checksums state files, leaves originals untouched, and refuses an
existing destination. If copying fails, leave services stopped; no ready marker
is published. Inspect the reported error before retrying. Do not remove the
originals until the new layout and backups have been verified.

The script selects `.charts-*`, `.songrequest-*`, `.artist-data-*`,
`.artist-selection-*`, known resync signals, `missing*.txt` and the metadata
backfill state. It excludes locks and audio. Inspect the effective configured
paths of **every** service first: for additional state files directly in the
old Charts directory, pass `--extra-state filename` for each one. An override
outside that directory, a nested custom path, or a path still pointing to the
old `/music/Charts` requires a separately reviewed migration and configuration
change; do not silently proceed. Keep external configuration such as slskd's
`SLSKD_CONFIG_DIR` in the backup scope too.

Set `MUSIC_ROOT`, `PUID` and `PGID` in the shell to the actual values from your
configuration. On an existing installation with artist assignments, include
`--require-selection`; it refuses to proceed if that file is missing or invalid.
For a fresh installation, omit that flag; the empty Music and Charts
directories must already exist. Do not create `state/` yourself. If an earlier
start created it without a marker, inspect it before proceeding; the migration
refuses any existing destination to avoid overwriting data.
The example requires the `python:3.12-slim` image; on a fresh machine, run
`docker pull python:3.12-slim` first if it is not already present.

```sh
# Replace the example values with your own, then run in the project directory.
export MUSIC_ROOT=/volume2/music
export PUID=1027 PGID=100
(
  set -e
  test -d "$MUSIC_ROOT/Charts" && test -d "$MUSIC_ROOT/Music"
  test ! -e state && test ! -L state
  docker image inspect python:3.12-slim >/dev/null
  docker compose config --quiet
  docker compose build charts-config charts-import charts-dashboard charts-songrequest
  docker compose stop
  ids="$(docker compose ps -a -q)"
  for id in $ids; do
    test "$(docker inspect --format '{{.State.Running}}' "$id")" = false
  done
  docker run --rm --network none --user 0:0 \
    -v "$MUSIC_ROOT/Charts:/migration/charts:ro" \
    -v "$MUSIC_ROOT/Music:/migration/music:ro" \
    -v "$PWD:/project" \
    python:3.12-slim python /project/scripts/migrate_shared_state.py \
    --charts /migration/charts --music /migration/music --target /project/state \
    --uid "$PUID" --gid "$PGID" --require-selection
  docker compose up -d
)
```

Verify actual mounts, artist assignments, uploads, imports, queues, dashboard
and subsequent scheduled runs. A backup protects against failures beyond this
migration; the marker and cleanup guard are not backups. The per-service guard
also runs when an individual service starts or restarts; it cannot protect an
already running process if the state changes afterwards.

### Requirements

- Docker + Docker Compose (tested on Synology DSM 7, but runs anywhere).
- **Navidrome** as the music server (the `.m3u` playlists land in its library).
- A **Soulseek account** (free) for slskd.
- Optional: **Last.fm** API key (genre filter + recommendations), **ListenBrainz**
  account (recommendations), **Lidarr** (unmonitor), **Pushover** (notifications).

> **Setting up Pushover (optional).** Notifications are completely optional –
> without `PUSHOVER_TOKEN`/`PUSHOVER_USER` all services keep running silently
> (log only). If you want them, you need **two** values from your Pushover
> account ([pushover.net](https://pushover.net)):
> 1. `PUSHOVER_USER` – your personal **user key** (shown at the top of the
>    dashboard after you log in).
> 2. `PUSHOVER_TOKEN` – the **API token of your own Application**, which you
>    create once under "Create an Application/API Token".
>
> The **sender name** of the push message is the **name of that Application** –
> changeable **only in the Pushover web UI** (edit the Application), not via a
> variable in this repo. If you rename the app, new messages arrive under the
> new name; already delivered ones keep the old one. **Tip:** name the Pushover
> Application `charts-stack` when you create it, so the notifications show up
> under that name on your phone.

### Pushover: getrennte Empfänger / separate recipients

Ein gemeinsamer `PUSHOVER_TOKEN` und `PUSHOVER_USER` werden für alle Dienste
verwendet. In der zentralen `.env` hat jeder Sender eine eigene Geräteliste,
z. B. `PUSHOVER_DEVICE_SYNC=Ghosts-iPhone,Tablet` und
`PUSHOVER_DEVICE_WATCHDOG=Ghosts-iPhone`. Namen stammen aus demselben
Pushover-Account. Leer oder nicht gesetzt bedeutet **keine Nachricht**,
auch beim Watchdog. Es gibt keinen Rückfall auf das frühere globale
`PUSHOVER_DEVICE`. Vor dem Upgrade die gewünschten Listen explizit setzen;
bestehende Zugangsdaten nicht durch die Vorlage ersetzen. Die vorhandenen
`PUSHOVER_<SERVICE>_ENABLED`-Schalter können zusätzlich stummschalten.

Gerätenamen werden bereinigt, dedupliziert und gegen die Account-Geräteliste
validiert. Ohne erfolgreiche Validierung wird nicht gesendet. Die Geräteliste
wird entsprechend `PUSHOVER_DEVICES_TTL` gecacht; nach Änderungen an Geräten
den betroffenen Dienst neu erstellen, damit kein alter Cache verwendet wird.
`charts-songrequest` sendet nicht selbst: `charts-import` versendet die
Verfügbarkeitsmeldung unabhängig von seinen Sammelmeldungen. Das Benutzerziel
aus `USER_PUSHOVER_DEVICES` muss zusätzlich in `PUSHOVER_DEVICE_SONGREQUEST`
stehen; leer unterdrückt auch Benachrichtigungen älterer Aufträge.

Im Header von charts-config steuert **Meldungen** global die Dienstmeldungen:
**Alle Dienstmeldungen**, **Nur Watchdog** oder **Watchdog und Fehllisten**.
Die Auswahl wirkt
sofort für sämtliche Empfänger der Dienst-Gerätelisten, nicht pro Person.
Digest, Watchdog und persönliche Songrequest-Meldungen sind unabhängig; für
sie gelten weiterhin ihre eigenen Empfängerlisten und Aktivierungsschalter.
Auch die übrigen Dienst-Schalter und Gerätefreigaben bleiben gültig: „Alle“
aktiviert keine ausgeschalteten Dienste und ergänzt keine Geräte. Normale
Benutzer nur bei Digest und Songrequest eintragen; Admin-Geräte auch bei den
gewünschten Diensten. Das Verwaltungs-Admin-Konto ist vom persönlichen
Navidrome- und Songrequest-Zugang zu trennen. Ist dasselbe Gerät bereits als
persönlicher Digest-Empfänger eingetragen, ist kein zweiter Admin-Eintrag
nötig; doppelte Gerätenamen innerhalb der Digest-Liste werden dedupliziert.

„Nur Watchdog“ unterdrückt auch direkte Fehler- und
Wiederherstellungsmeldungen der übrigen Dienste. Der Watchdog erkennt nicht
jeden internen Fehler; Status und Logs weiterhin prüfen. Unterdrückte Meldungen
werden nicht für eine spätere Zustellung vorgemerkt; einzelne Dienste können
bei einem späteren Lauf erneut melden. Der Modus liegt in
`state/.charts-notification-mode` und gehört ins State-Backup. Fehlt die Datei,
gilt zum Erhalt des bisherigen Verhaltens „Alle“. Eine ungültige oder nicht
lesbare Datei unterdrückt Dienstmeldungen und wird im Log gemeldet.

„Watchdog und Fehllisten“ lässt die Dienstmeldungen ebenfalls auf
Watchdog beschränkt und sendet zusätzlich einmal täglich eine gemeinsame Liste
offener Einträge aus `missing.txt` (Charts-Hits) und
`missing-hitparade.txt` an die bestehende
`PUSHOVER_DEVICE_WATCHDOG`-Empfängerliste. Der Versand beginnt zur vorhandenen
Digest-Uhrzeit; ohne offene Einträge wird nichts gesendet. Es gibt keine neue
Empfänger-Konfiguration; der vorhandene Watchdog-Aktivierungsschalter gilt
ebenfalls. Der Versandstatus liegt in
`state/.charts-admin-missing-report.json` und gehört ins State-Backup.
Die Auswahl speichert `important` in `state/.charts-notification-mode` und
`enabled` in `state/.charts-admin-missing-mode`; auch diese Dateien gehören ins
State-Backup. Beide Fehllisten müssen lesbar sein, sonst wird später erneut
geprüft. Lange Berichte werden auf Pushovers Nachrichtenlimit gekürzt und
kennzeichnen ausgelassene Einträge. Der Tagesstatus wird vor dem bestmöglichen
Versand gespeichert: Bei Versandfehlern gibt es am selben Tag keinen
automatischen erneuten Versuch.
Der Push-Titel lautet „Fehlende Charts-Songs“; im Text stehen Datum und die
beiden Quellen mit eigenen Emoji-Überschriften.

All services share one `PUSHOVER_TOKEN` and `PUSHOVER_USER`, but each sender has
its own comma-separated `PUSHOVER_DEVICE_<SERVICE>` list in the central `.env`.
Empty or unset means **no notification**, including watchdog alarms. There is
no fallback to the former global `PUSHOVER_DEVICE`. Configure desired lists
explicitly before upgrading; do not replace live credentials with examples.
Enable switches remain available. Failed device validation prevents delivery.
Device lists are cached for `PUSHOVER_DEVICES_TTL`; recreate senders after
account-device changes to clear their caches. Songrequest availability messages
are sent by `charts-import` through a separate channel: user targets stored in
the manifest must also appear in `PUSHOVER_DEVICE_SONGREQUEST`.

The **Alerts** menu in the charts-config header selects **All service
notifications**, **Watchdog only**, or **Watchdog and missing lists**,
effective immediately for all recipients of the service device lists. In the
last mode, a daily summary of open chart and Hitparade missing-list entries is
sent to the existing watchdog recipients at the digest time; the watchdog
enable switch also applies. Digest, watchdog and personal
Songrequest notifications remain independent. Existing service enable switches
and recipient lists still apply; the mode does not add devices or enable
disabled services. Use personal Navidrome and Songrequest accounts separately
from administrative access.

The watchdog-only mode also suppresses direct service error and recovery
notifications; the watchdog cannot detect every internal failure. Suppressed
messages are not queued, although services may report again on a later run.
The setting is stored in
`state/.charts-notification-mode`, included in state backups. A missing file
preserves the previous behavior (all); an invalid or unreadable file suppresses
service notifications and logs the error.

### Installation (one project, one `.env`)

The whole stack is **one** project: a single `compose.yml` with all services
and one central `.env` for shared settings.

For a **new installation**, use the files from the same release, including
the hidden `.env.example`. The web editor is available only after the first
start, so set the initial paths and credentials by hand.

```bash
# 1. From the charts-stack project directory, create .env only if it is missing:
test -e .env || (umask 077; cp .env.example .env)
#    Set the local paths, user/group IDs and credentials:
#      MUSIC_ROOT, SLSKD_API_KEY, PUID, PGID,
#      SONGREQUEST_USERS   (charts-songrequest crashes otherwise - security gate),
#      DASHBOARD_PASSWORD  (charts-dashboard crashes otherwise - security gate),
#      CONFIG_PASSWORD     (charts-config crashes otherwise - security gate).
#    Shortcut: ONE shared APP_USERS (or APP_PASSWORD) covers BOTH the dashboard
#      and the config login instead of DASHBOARD_PASSWORD + CONFIG_PASSWORD.
#    Optional: RECOMMEND_LISTENBRAINZ_USERS (charts-recommend), LISTENBRAINZ_TOKEN.

# Create the two file bind-mount sources before Docker can create directories
# at those paths. Existing files are never replaced. Leave CHARTS_FILE and
# ENERGY_CHANNELS_FILE empty if you configure their JSON values in the UI.
test -e charts-sync/charts.json || (umask 077; cp charts-sync/charts.json.example charts-sync/charts.json)
test -e charts-energy/energy-channels.json || (umask 077; cp charts-energy/energy-channels.json.example charts-energy/energy-channels.json)
test -f charts-sync/charts.json && test -f charts-energy/energy-channels.json || {
  echo "Expected regular JSON files; inspect existing paths before continuing." >&2
  exit 1
}

# 2. Create the data and backup directories BEFORE the first start with the right
#    ownership (otherwise Docker creates them as root on bind-mount and the
#    services, running as PUID:PGID, cannot write).
#    NOTE: $MUSIC_ROOT lives in your .env, it is NOT a shell variable - export
#    it first with the SAME value you set in the .env, otherwise the commands
#    would target the filesystem root:
export MUSIC_ROOT=/volume2/music   # use the SAME value as in your .env
mkdir -p "$MUSIC_ROOT/Music" "$MUSIC_ROOT/Charts" "$MUSIC_ROOT/SeedShare" .env-backups
# Use your own PUID:PGID and run with sufficient privileges:
chown 1027:100 .env .env-backups charts-sync/charts.json charts-energy/energy-channels.json "$MUSIC_ROOT/Music" "$MUSIC_ROOT/Charts" "$MUSIC_ROOT/SeedShare"
chmod 600 .env
chmod 700 .env-backups
```

3. Prepare the shared state using [shared-state migration](#shared-state-migration).
   Configure and start [slskd](slskd/README.en.md#setup). The same API key
   goes in `.env` and `slskd.yml`. Then run
   `docker compose config --quiet && docker compose up -d --build`.
4. Open `http://<server>:5058` (or your configured `CONFIG_PORT`) and sign in
   to `charts-config`.

After deployment, the authenticated `charts-config` UI can manage the central
`.env` in its **.env** tab. Saving rebuilds it from `.env.example`, carries
forward existing values and preserves extra active variables. Credentials and
custom variables are initially hidden; an eye button fetches and reveals one
value at a time for any signed-in Config user. Use HTTPS and restrict access.
Before a file change, a private backup is written to
`.env-backups/`. `charts-config` remains unprivileged and has write access only
for this feature to the mounted `.env` and backup directory; `.env.example` is
read-only. The host file and backup directory must be writable by the
configured `PUID:PGID`. The editor does not modify `compose.yml`, `slskd.yml`
or external JSON files. Saving does not restart containers.

**Updating an existing installation:** Back up and keep your live `.env`,
slskd settings and local JSON files. Copy the new `compose.yml`, `.env.example`
and application files from the same release. Do not copy `.env.example` over
the live `.env`. Once the new editor is running, review any new settings
before saving.

**With the Synology Container Manager:** Project → Create → point the path at
this `charts-stack` folder → it finds `compose.yml` and `.env` automatically.
After **code changes**, **rebuild** the affected services (Container Manager:
Project → Action → Build; CLI: `docker compose up -d --build <service>`).
`charts-watchdog` is a pure shell script with no image of its own – there a
restart is enough (`docker compose up -d --force-recreate charts-watchdog`), no
rebuild. Pure `.env` changes need no image rebuild; to apply them, recreate the
affected containers from the project directory:
`docker compose up -d --no-deps --force-recreate <service...>`. The .env tab
shows the service list for saved changes.

**Moving the project to another NAS volume (for example NVMe to HDD):** Stop
the stack first and preserve the entire project folder, including `.env`,
`slskd/slskd-config` (configuration and DB), local JSON configuration and
`lang/`. Relative mounts and build contexts follow the project folder; there
are no hard-coded Volume-4 paths in `compose.yml`. Update any absolute
`SLSKD_CONFIG_DIR` override in the live `.env`; keep `MUSIC_ROOT` unchanged
unless the music library itself moves. Update the Container Manager project
directory, validate with `docker compose config --quiet`, and recreate the
containers from the new directory with the same project name. A restart alone
does not update mounts. Reuse existing images; this move does not require an
image update or rebuild. If the stack is outside the shared folder being
moved, it must be handled separately. Verify actual container mount sources
and slskd settings before resuming automation.

> **Synology tip:** `docker compose up -d --build` can reuse stale build layers
> on Synology, so a code change may not take effect (the `COPY app/` layer is
> served from cache and your new files are not picked up). The reliable fix is a
> **cache-free rebuild** of the affected service:
> ```bash
> docker compose build --no-cache <service> && docker compose up -d <service>
> ```
> (or the Container Manager's **Clean build**). After deploying code, verify the
> container actually has it, e.g. `docker exec <service> grep -c <a-new-marker> /app/app/<file>.py` should be > 0.
>
> **Rebuild EVERY service a change touches, not just the obvious one.** A single
> feature often spans several services (e.g. an upload flow that also edits
> `charts-import`'s rejection logic and `charts-digest`'s labels). If you rebuild
> only the front-facing service, the others keep running old code and silently
> misbehave (e.g. `charts-import` kept rejecting an `accept_anyway` upload because
> it had not been rebuilt). Check the commit's file list and rebuild each service
> whose `app/` changed; verify with the `grep -c <marker>` check above per service.
>
> **After rebuilding a web UI** (dashboard, config, songrequest), hard-reload
> the browser (Cmd/Ctrl+Shift+R) – Safari in particular caches CSS/JS
> aggressively and otherwise serves the old assets.
>
> **When a change adds or edits i18n keys** (`lang/{en,de,fr}.json`): those files
> are bind-mounted (not baked into the image by `COPY app/`), so a `--no-cache`
> rebuild alone does **not** pick them up. Two things are needed: (1) the updated
> `lang/*.json` must reach the mounted folder (for example by copying them to
> the NAS project directory, or via `git pull` if it is a Git checkout),
> and (2) **restart the service** so its process reloads the table into memory
> (`docker restart <service>`). A service whose process is still running keeps the
> old table in RAM and renders raw key names (e.g. `tab_request`) until restarted.
> Verify with `docker exec <service> grep -c <new.key> /lang/en.json` (> 0).

> **First run / what healthy looks like.** The three web UIs are always started,
> so their passwords are part of the minimum config: songrequest on `:5056`,
> dashboard on `:5057`, config on `:5058`. After the first start the services
> may initially sit **idle** until an enabled source has written a
> `missing-*.txt` – that is normal. Radio/recommendation sources can supply
> requests independently of charts-sync (runs every 12 h). Watch the dashboard at
> `http://<host>:5057`; slskd must show **logged in** to the Soulseek server.

### Connecting Navidrome

charts-stack only produces the `.m3u` playlists and sorts the music into
`MUSIC_ROOT/Music` – playback happens through **Navidrome** (a separate service,
not part of this stack). To make them work together:

- Navidrome must mount `MUSIC_ROOT/Music`: both imported audio and generated
  `.m3u` playlists live there. `MUSIC_ROOT/Charts` holds download staging,
  missing lists and state; it is not required for playlist playback.
- Enable **playlist scanning** in Navidrome (`ND_PLAYLISTPARSING_ENABLED=true`)
  so the playlists written by charts-sync (`charts.m3u`, `mundart.m3u`) show up
  in Navidrome.
- Run Navidrome as the **same** uid/gid as the charts-stack services so all
  services can read/write the shared folders.
- Navidrome scans periodically; new songs/playlists appear after the next scan.

A minimal Navidrome `compose.yml` that works with charts-stack (it is a separate
project, not part of this stack; the placeholders read the same central `.env`).
Note: because this is a separate compose project, make sure it also has access
to the `MUSIC_ROOT` value (the same one as in the charts-stack `.env`) – e.g.
keep its `.env` next to it or hard-code the path:

```yaml
services:
  navidrome:
    image: deluan/navidrome:latest   # pin a version for production
    container_name: navidrome
    # Run as the SAME uid:gid as the charts-stack services so every service can
    # read/write the shared folders. The official image uses `user:` for this,
    # NOT PUID/PGID/UMASK (those are ignored by this image).
    user: "${PUID}:${PGID}"
    environment:
      - TZ=${TZ}
      - ND_SCANSCHEDULE=@every 1h
      - ND_DELETEMISSINGFILES=false
      - ND_LOGLEVEL=info
      - ND_MUSICFOLDER=/Music
      - ND_PLAYLISTPARSING_ENABLED=true
    volumes:
      - ./navidrome-data:/data                 # Navidrome config + DB
      - ${MUSIC_ROOT}/Music:/Music:ro          # audio + generated M3U playlists
    ports:
      - 4533:4533
    restart: unless-stopped
```

That's it. The services talk to each other over the automatically created
project network (e.g. charts-download → `http://slskd:5030`); you don't need to
create a network. All variables have sensible defaults – in the `.env` you only
set your own/required values.

**What runs when:** slskd is a permanent service; charts-sync (12 h) generates
playlists + `missing-*.txt`; charts-download (60 min) downloads the missing
songs; charts-import (30 min) imports them; charts-recommend (24 h),
charts-upgrade and charts-songrequest are optional. charts-dashboard (status UI)
and charts-watchdog (Pushover alerts) run optionally alongside; the small
`charts-docker-proxy` is infrastructure, runs automatically via the `compose.yml`
and needs **no** configuration (it only grants the status services read-only
Docker access).

**Controlling individual services:** from the charts-stack folder, e.g.
`docker compose restart slskd` or `docker compose up -d charts-sync`.

### Playlist configuration and library-only sources

Configure the table's environment variables in **charts-config → .env**.
Artist, scene and genre rules are managed in **Artists & scenes**.
The file-based alternatives described below are configured manually in `.env`.

| Output / purpose | Where to configure | Playlist writer |
| --- | --- | --- |
| Main playlists such as `charts.m3u` and `mundart.m3u` | `CHARTS`: one JSON entry per playlist, with `name`, `title`, `sources` and `missing`; [source reference](CHARTS-SOURCES.en.md) | `charts-sync` |
| Additional artist-scene playlists, `charts-<scene>.m3u` | Artists & scenes: link/enable artists, assign scenes and enable additional scene playlists; [guide](charts-config/README.en.md) | `charts-sync` |
| Official Deezer genre playlists, `charts-<name>.m3u` | Artists & scenes → Genre playlists: choose a genre and source limit; [guide](charts-config/README.en.md#deezer-genre-playlists) | `charts-sync` |
| Swiss hit parade (`hitparade.m3u` for singles) | `HITPARADE_ENABLED`, `HITPARADE_CHARTS`, schedule; [guide](charts-hitparade/README.en.md) | `charts-hitparade` |
| Energy channel with its own `energy-*.m3u` | `ENERGY_ENABLED` and `ENERGY_CHANNELS` entry with `mode:"own"`; [guide](charts-energy/README.en.md) | `charts-energy` |
| Energy input to an existing main playlist | Channel `mode:"feed"` plus an Energy source with the matching `theme` in that playlist's `CHARTS` entry | `charts-sync`, no second Energy M3U |
| Library-only radio collection | Energy channels with `mode:"library"` or `FLASHBACK_ENABLED`/`FLASHBACK_CHANNELS`; [Energy](charts-energy/README.en.md), [Flashback](charts-flashback/README.en.md) | No own M3U |
| Library-only recommendations | `RECOMMEND_LISTENBRAINZ_USERS`, `RECOMMEND_SOURCES`; [guide](charts-recommend/README.en.md) | No own M3U |

`CHARTS_ARTIST_PLAYLIST` selects the existing main playlist to which the
optional artist filter applies; it does not create a playlist or define its
sources. Scene/genre rules are stored separately in the Charts data directory,
not in `CHARTS`. Preserve that selection during updates.

**Choose one configuration source:** a successfully loaded `CHARTS_FILE`
overrides `CHARTS`. For editing JSON in the UI, leave `CHARTS_FILE` empty.
For file-based configuration, edit `charts-sync/charts.json` and set
`CHARTS_FILE=/config/charts.json`. The UI does not edit that file.
The template contains additional examples: remove unused entries/explanatory
strings before activating it. Without a Last.fm key, disable its example
sources. Energy has the same choice: `ENERGY_CHANNELS_FILE` takes precedence
over `ENERGY_CHANNELS`; see its service guide.

After environment or bind-mounted JSON changes, recreate the affected services
from the project directory; no image build is needed. For a CHARTS change:

```bash
docker compose up -d --no-deps --force-recreate charts-sync
```

For Energy settings, use `charts-energy` instead. Artist/scene/genre saves
instead apply on the next Sync without a rebuild. A source limit is not a
guaranteed playlist size: M3Us contain matched library files, not pending
downloads. An existing M3U can also be left over from an earlier configuration.

Library-only means **no own M3U**, not exclusion from other playlists: imported
songs may later match a chart, scene or genre rule. Download/slskd/import
perform the actual transfer; [songrequest](charts-songrequest/README.en.md)
adds manual requests, while [upgrade](charts-upgrade/README.en.md) improves
existing files. Dashboard, watchdog and digest report state; they are not
music sources.

### The MISSING_FILES wiring (recommend → download)

For each additional ordinary playlist, add its configured `missing` file to
`MISSING_FILES`, using the container path `/charts/<filename>`. Scene and
Deezer-genre requests in `.charts-scene-missing.txt` are picked up automatically;
they need no extra entry. Download and Import run before a subsequent Sync can
include newly acquired files in a playlist.

For **charts-download** to also fetch the download list from
**charts-recommend**, its **one** combined `missing-recommend.txt` must be in the
`MISSING_FILES` variable of the central `.env`. It is pre-filled in
`.env.example`:

```
MISSING_FILES=/charts/missing.txt;/charts/missing-mundart.txt;/charts/missing-flashback.txt;/charts/missing-hitparade.txt;/charts/missing-recommend.txt
```

Without this, charts-recommend still writes the lists but charts-download ignores
them. (Missing files are harmless – just a log warning.)

The same applies to **charts-energy** `library` channels: they write their
missing songs into the shared `missing-energy-library.txt`, so append
`/charts/missing-energy-library.txt` to `MISSING_FILES` if you enable a library
channel (it is an optional add-on, not part of the default list above – mirrors
`.env.example`).

> **Decades (80s/90s …):** These no longer run through a dedicated charts-sync
> playlist, but through **charts-flashback** (fills the library from the
> FLASHBACK FM rotation) + **Navidrome Smart Playlists (NSP)** that filter the
> library by year. The other decade source is **charts-energy** in `library`
> mode (e.g. energy80s/energy90s → MusicBrainz year tag → the same NSPs, sharing
> the `.charts-flashback-years.json` file). charts-sync only fetches the
> international + Swiss charts and Mundart. Reason: the NSPs cover the *whole*
> library (broader + better quality than a single Deezer playlist).

### Your own chart sources (Deezer / Last.fm / Apple Music)

In `charts-sync` the `CHARTS` variable (JSON) defines the playlists and their
sources. Each source may carry an optional, backward-compatible `service` field
(`deezer`/`lastfm`/`apple`/`energy`). The bundled IDs are **examples** – replace them with your
own. The full field and ID reference plus ready-made examples (country, 80s/90s,
…) is in **[`CHARTS-SOURCES.en.md`](CHARTS-SOURCES.en.md)**. New source IDs are
easy to find via the **source finder** in
[charts-config](charts-config) (port 5058; Deezer playlist search, genre table,
Last.fm tag check, Apple Music country charts). See `charts-sync/README.en.md`.

**On/off per service:** `charts-hitparade` and `charts-flashback` each have a
switch `HITPARADE_ENABLED` / `FLASHBACK_ENABLED` (`true`/`false`, default
`true`). `false` pauses the service (container stays, no error) – shown in the
dashboard as a grey **`idle`** status instead of red.

### Monitoring: dashboard & watchdog

Two services keep an eye on the stack:

- **charts-dashboard** – a web UI (default port `5057`) that shows at a glance:
  are all containers running, is slskd logged in to the Soulseek server, is
  Lidarr reachable, and what each service processed last (exact run stats).
  Password-protected with its **own** login (user `admin` + `DASHBOARD_PASSWORD`).
  See `charts-dashboard/README.en.md`.
- **charts-watchdog** – no UI, a silent guard: it watches all containers and
  sends **one** Pushover message when one fails (and an all-clear on recovery).
  See `charts-watchdog/README.en.md`.

A third web UI sits alongside them:

- **charts-config** – an authenticated web UI (default port `5058`) hosting the
  **source finder** (Deezer playlist/artist search, Deezer genre table, Last.fm
  tag check, Apple Music country charts → ready `charts-sync` snippets) and the **Energy-channel browser**
  (per-channel `ENERGY_CHANNELS` snippet + live status), plus general artist/scene
  management, official Deezer genre-chart playlists, optional main-playlist
  filtering and the manual tag editor. Its **.env** tab manages the central
  environment with private backups; the separate `charts.json` remains
  untouched. Password-protected with its **own** login (user `admin` +
  `CONFIG_PASSWORD`). See `charts-config/README.en.md`.

Neither the dashboard nor the watchdog accesses the Docker socket directly; both
go **read-only** through a
small `charts-docker-proxy` (read requests only, no container start/stop).
The proxy has `network_mode: none` and no TCP listener. Only proxy, dashboard
and watchdog mount the `docker-proxy-socket` volume; the clients mount it
read-only and use `DOCKER_HOST=unix:///run/docker-proxy/docker.sock`.
The socket has mode `0660` and group `${PGID:-100}`. Both clients retain
their normal application network for slskd and external checks. Docker inspect
responses can still contain secrets: the two monitoring clients remain trusted
Docker API readers. Do not mount this volume into other services.
Build and test the new proxy image before changing production Compose:
`docker build --network=none -t charts-docker-proxy:unix-test ./charts-docker-proxy`,
then `sh tests/check_docker_proxy_socket.sh`. This uses a disposable socket
volume and two containers with filtered access to the engine, but no application
data. Do not roll out if it fails. Preserve NAS-specific Compose settings,
promote the tested image with `docker image tag charts-docker-proxy:unix-test
charts-docker-proxy:latest`, validate Compose and recreate only
`charts-docker-proxy`, `charts-watchdog` and
`charts-dashboard` with `docker compose up -d --no-deps --no-build
--force-recreate charts-docker-proxy charts-watchdog charts-dashboard`.
Only the proxy needs a new image; no data migration or host firewall change is
needed. Dashboard and monitoring briefly restart; Watchdog's alert markers reset.
Dashboard and watchdog therefore run as an unprivileged user, not as root. The
run stats come from small JSON files each service writes into
`state/.charts-status/`.

| Dashboard: live connections | charts-config: source finder |
| --- | --- |
| ![Dashboard connections view](screenshots/connections.png) | ![charts-config source finder](screenshots/source_finder.png) |
| charts-config: Energy channel browser | |
| ![charts-config Energy channel browser](screenshots/energy_channels_finder.png) | |

### Language (logs, Pushover, dashboard)

Every user-facing text – log messages, Pushover notifications and the dashboard
UI – is switchable through **one** variable:

```
CHARTS_LANG=        # empty = English (default) | de = German | fr = French
```

- The variable lives in the central `.env` and applies to **all** services
  (each container receives it plus the shared `./lang` folder mounted
  read-only). After a change restart the services (`docker compose up -d`); a
  pure `.env` change only needs a restart.
- Translations live **centrally** in `lang/en.json`, `lang/de.json` and
  `lang/fr.json` – one file per language, shared across all services (like the
  `.env`). English is the default and fallback: a text missing in the chosen
  language falls back to English, and if that is missing too, to the key name.
  An unknown `CHARTS_LANG` (typo) silently falls back to English – no service
  crashes over it.
- **Code comments are intentionally not translated** (they target developers,
  not users).

#### Contributing a language

1. Copy `lang/en.json` to `lang/<code>.json` (e.g. `lang/it.json` for Italian –
   `<code>` is any short code you then set in `CHARTS_LANG`).
2. Translate **the values** (the text on the right), **not the keys** (left).
3. Leave placeholders unchanged: `{name}` fields (Python services) and `%s`
   (the `watchdog.*` keys only) must match `en.json` in count and – for
   `{name}` – in name. Do not add extra curly braces.
4. Set `CHARTS_LANG=<code>`, restart the services. Any key missing from your
   file shows the English text, so you can start incomplete.

A test (`charts-sync/tests/test_i18n.py`) ensures all shipped language files
carry the same keys and placeholders. Tests are maintained in the private
development checkout and are not included in public releases.

### Contributing & Issues

Contributions are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) before
opening a pull request – it covers the commit/comment language, the i18n parity
rule and how to run a service's tests. Found a bug or have an idea? Open an issue
in the [issue tracker](../../issues) (a bug report template is provided). For
**security** problems, do **not** open a public issue – see
[SECURITY.md](SECURITY.md) for the private reporting channel.

### License

MIT – see [LICENSE](LICENSE).

---

## Deutsch

> ⚠️ **Rechtlicher Hinweis / Haftungsausschluss.** charts-stack ist ein Werkzeug
> für den persönlichen Gebrauch. Es automatisiert Downloads über das
> Soulseek-P2P-Netzwerk und kann urheberrechtlich geschütztes Material laden. Du
> bist allein dafür verantwortlich, es im Einklang mit dem Urheber- und
> Lizenzrecht deines Landes zu nutzen und ausschließlich Inhalte zu laden, zu
> denen du berechtigt bist. Die Software wird „wie besehen", ausschließlich für
> den rechtmäßigen privaten Gebrauch bereitgestellt; die Autoren übernehmen keine
> Verantwortung oder Haftung für Missbrauch oder rechtliche Folgen. Siehe LICENSE.

### Was macht der Stack?

Mehrere eigenständige Dienste plus slskd als Download-Engine. Die Verarbeitungs-
Dienste sind **nur über gemeinsame Ordner** gekoppelt (ein Musik- und ein
Charts-Ordner) – kein Dienst ruft einen anderen direkt auf. Der ganze Stack ist
**ein** compose-Projekt mit **einer** zentralen `.env`.

Der Stack füttert einen **Navidrome**-Musikserver (vorausgesetzt) – dort liegen
die Playlists und die Library. Um das Ganze wie einen Streaming-Dienst zu
geniessen, richtest du eine beliebige **Subsonic-kompatible App** auf Navidrome:
auf dem iPhone z. B. **Substreamer** (gratis), **Amperfy** (gratis) oder
**play:Sub** (kostenpflichtig), auf Android z. B. **Substreamer** (gratis),
**Ultrasonic** (gratis) oder **Symfonium** (kostenpflichtig). Welche davon ist
Geschmackssache. Navidrome spricht die Subsonic-API, deshalb funktioniert
praktisch jeder Subsonic-Client auf jeder Plattform.

| Dienst | Aufgabe | Intervall |
| --- | --- | --- |
| **charts-sync** | Holt Deezer-/optionale Last.fm- oder Apple-Music-Charts und Energy-Übergaben, matcht gegen deine Library, schreibt `.m3u`-Playlists + `missing-*.txt` | 12 h |
| **charts-hitparade** | Holt wöchentlich die offizielle Schweizer Hitparade (Top-100), schreibt `hitparade.m3u` + `missing-hitparade.txt` | So 20:00 |
| **charts-flashback** | Sammelt die Rotation vom FLASHBACK-FM-Hauptstream (alle Dekaden gemischt) und lässt die Library wachsen (Nachladen, keine Playlist; Jahr-Tag für die Dekaden-NSP) | 2 h |
| **charts-energy** | Nutzt den Schweizer NRJ-/energy.ch-ICY-Webradio-Stream als Quelle; drei Modi pro Kanal (eigene Playlist / Feed in ein charts-sync-Thema / Library wachsen lassen); **standardmäßig deaktiviert** | Dauer-Poll (`ENERGY_POLL_SECONDS` ~90 s) + Match alle ~30 min |
| **charts-download** | Liest `missing-*.txt`, sucht/lädt via slskd (optional qualitätsgeprüfter YouTube-Fallback), schreibt das **Manifest** | 60 min |
| **charts-import** | Sortiert fertige Downloads in die Library ein (Tags, Cover, ReplayGain, optional Lidarr-Unmonitor; hält Navidromes „date added" bei Retag/Upgrade stabil über `PRESERVE_MTIME`, Default an) | 30 min |
| **charts-digest** | Schickt täglich eine Pushover-Zusammenfassung der neu in die Library gekommenen Songs (nach Quelle gruppiert) | täglich 09:00 |
| **charts-recommend** | Lässt die gemeinsame Library aus dem öffentlichen Hörgeschmack mehrerer ListenBrainz-User wachsen (Nachladen, keine Playlist) | 24 h |
| **charts-upgrade** | Ersetzt Songs mit niedriger Bitrate durch bessere Versionen | on-demand |
| **charts-songrequest** | Web-UI (FastAPI) zum manuellen Anfordern einzelner Songs (Mehrbenutzer-Login) | on-demand |
| **charts-watchdog** | Überwacht alle Container und meldet per Pushover, wenn einer ausfällt oder sich erholt | 30 s |
| **charts-dashboard** | Web-UI (FastAPI) mit Status aller Dienste, Verbindungen und Lauf-Statistik | Dienst |
| **charts-config** | Passwortgeschützte Web-UI (Port 5058) mit Quellen-Finder, Energy-Browser, allgemeinen Künstler-/Szenen-Playlists und optionalem Hauptplaylist-Filter sowie Tag-Editor | Dienst |
| **slskd** | Soulseek-Client, die Download-Engine (eigenes Soulseek-Login) | Dienst |

### Gemeinsame Speicherorte und das Manifest

Die Dienste teilen sich den Projekt-State und zwei Ordner unter `MUSIC_ROOT`
(z. B. `/volume2/music`):

- **`MUSIC_ROOT/Music`** – deine Navidrome-Library (gelesen + Playlists geschrieben).
- **`MUSIC_ROOT/Charts`** – slskd-Downloads und Quarantäne.
- **`./state`** – gemeinsame Betriebsdaten, darunter Künstler-Zuordnungen,
  Manifest, Fehllisten, Caches und Status. Dieses Verzeichnis zusammen mit der
  Projektkonfiguration sichern.

Das **Manifest** ist der Klebstoff: charts-download/-songrequest schreiben pro
geladener Datei die sauberen Metadaten hinein; charts-import liest es und taggt/
einsortiert die Datei korrekt. slskd lädt nach `Charts/` (= sein `/downloads`),
genau dort sucht charts-import.

Jeder Charts-Dienst prüft beim Start den State-Marker; ein zusätzlicher
Prüfcontainer ist nicht nötig. `scripts/` mit `state_guard.sh` und
`migrate_shared_state.py` gehört zur Auslieferung und muss zusammen mit
`compose.yml` übernommen werden; die Skripte werden nicht automatisch erzeugt.
Das Migrationsskript erstellt `state/` und den Marker erst nach erfolgreicher
Vorbereitung. Ein von Docker angelegtes leeres Verzeichnis genügt nicht.

Bei einem Update vom früheren einmaligen `charts-state-check` die Dienste mit
der neuen Compose-Datei und dem Prüfskript neu erstellen. Anschliessend nur den
gestoppten, veralteten Prüfcontainer nach Prüfung gezielt entfernen; keine
anderen verwaisten Container oder Volumes löschen.

Vor dem ersten Start und beim Umstieg die
[State-Migration](#shared-state-migration) durchführen. **Neuinstallation:**
Die leeren Verzeichnisse `MUSIC_ROOT/Music` und `MUSIC_ROOT/Charts` müssen
vorhanden sein; im Beispiel `--require-selection` weglassen, da noch keine
Künstlerauswahl existiert. Das Skript erstellt `state/` selbst. Ein bereits
vorhandenes Ziel wird nicht überschrieben; falls ein vorheriger Start ein
leeres `state/` angelegt hat, erst dessen Inhalt prüfen, bevor du fortfährst.
Das Beispiel benötigt das Image `python:3.12-slim`; bei einer Neuinstallation
gegebenenfalls vorher `docker pull python:3.12-slim` ausführen.

### Voraussetzungen

- Docker + Docker Compose (getestet auf Synology DSM 7, läuft aber überall).
- **Navidrome** als Musik-Server (die `.m3u`-Playlists landen in dessen Library).
- Ein **Soulseek-Account** (kostenlos) für slskd.
- Optional: **Last.fm**-API-Key (Genre-Filter + Empfehlungen), **ListenBrainz**-
  Account (Empfehlungen), **Lidarr** (Unmonitor), **Pushover** (Benachrichtigungen).

> **Pushover einrichten (optional).** Benachrichtigungen sind komplett optional –
> ohne `PUSHOVER_TOKEN`/`PUSHOVER_USER` laufen alle Dienste still weiter (nur
> Log). Wenn du sie willst, brauchst du **zwei** Werte aus deinem Pushover-Account
> ([pushover.net](https://pushover.net)):
> 1. `PUSHOVER_USER` – dein persönlicher **User-Key** (nach dem Login oben im
>    Dashboard sichtbar).
> 2. `PUSHOVER_TOKEN` – das **API-Token einer eigenen Application**, die du
>    einmalig unter „Create an Application/API Token" anlegst.
>
> Der **Absendername** der Push-Nachricht ist der **Name dieser Application** –
> änderbar **nur im Pushover-Web** (Application bearbeiten), nicht über eine
> Variable in diesem Repo. Benennst du die App um, kommen neue Nachrichten unter
> dem neuen Namen; bereits zugestellte behalten den alten. **Tipp:** Nenne die
> Pushover-Application beim Anlegen `charts-stack`, dann erscheinen die
> Benachrichtigungen auf dem Handy unter diesem Namen.

### Installation (ein Projekt, eine `.env`)

Der ganze Stack ist **ein** Projekt: eine `compose.yml` mit allen Diensten,
eine zentrale `.env` für gemeinsame Einstellungen.

Für eine **Neuinstallation** die Dateien aus demselben Release übernehmen,
einschliesslich der versteckten `.env.example`. Der Webeditor steht erst
nach dem ersten Start zur Verfügung. Pfade und Zugangsdaten deshalb zuerst
von Hand eintragen.

```bash
# 1. Im charts-stack-Projektordner .env nur anlegen, wenn sie noch nicht existiert:
test -e .env || (umask 077; cp .env.example .env)
#    Lokale Pfade, Benutzer-/Gruppen-IDs und Zugangsdaten eintragen:
#      MUSIC_ROOT, SLSKD_API_KEY, PUID, PGID,
#      SONGREQUEST_USERS   (charts-songrequest crasht sonst - Sicherheits-Gate),
#      DASHBOARD_PASSWORD  (charts-dashboard crasht sonst - Sicherheits-Gate),
#      CONFIG_PASSWORD     (charts-config crasht sonst - Sicherheits-Gate).
#    Abkuerzung: EIN gemeinsames APP_USERS (oder APP_PASSWORD) deckt BEIDE Logins
#      ab - Dashboard UND Config - statt DASHBOARD_PASSWORD + CONFIG_PASSWORD.
#    Optional: RECOMMEND_LISTENBRAINZ_USERS (charts-recommend), LISTENBRAINZ_TOKEN.

# Die beiden Datei-Bind-Mount-Quellen vor Docker anlegen, damit dort keine
# Verzeichnisse entstehen. Vorhandene Dateien werden nicht ersetzt.
# CHARTS_FILE und ENERGY_CHANNELS_FILE fuer JSON-Verwaltung im UI leer lassen.
test -e charts-sync/charts.json || (umask 077; cp charts-sync/charts.json.example charts-sync/charts.json)
test -e charts-energy/energy-channels.json || (umask 077; cp charts-energy/energy-channels.json.example charts-energy/energy-channels.json)
test -f charts-sync/charts.json && test -f charts-energy/energy-channels.json || {
  echo "Regulaere JSON-Dateien erwartet; vorhandene Pfade zuerst pruefen." >&2
  exit 1
}

# 2. Daten- und Sicherungsordner VOR dem Start mit den richtigen Rechten anlegen
#    (sonst legt Docker sie beim Bind-Mount als root an -> die Dienste laufen
#    unter PUID:PGID und koennen nicht schreiben).
#    ACHTUNG: $MUSIC_ROOT steht in deiner .env, ist KEINE Shell-Variable - zuerst
#    mit DEMSELBEN Wert wie in der .env exportieren, sonst zielen die Befehle auf
#    das Wurzelverzeichnis des Dateisystems:
export MUSIC_ROOT=/volume2/music   # DENSELBEN Wert wie in deiner .env verwenden
mkdir -p "$MUSIC_ROOT/Music" "$MUSIC_ROOT/Charts" "$MUSIC_ROOT/SeedShare" .env-backups
# Eigene PUID:PGID einsetzen und mit den nötigen Rechten ausführen:
chown 1027:100 .env .env-backups charts-sync/charts.json charts-energy/energy-channels.json "$MUSIC_ROOT/Music" "$MUSIC_ROOT/Charts" "$MUSIC_ROOT/SeedShare"
chmod 600 .env
chmod 700 .env-backups
```

3. Zuerst den gemeinsamen State gemäss [Migration](#shared-state-migration)
   vorbereiten. [slskd](slskd/README.md#setup) konfigurieren und starten. In `.env` und
   `slskd.yml` denselben API-Schlüssel verwenden. Dann
   `docker compose config --quiet && docker compose up -d --build` ausführen.
4. `http://<server>:5058` (bzw. den eingestellten `CONFIG_PORT`) öffnen und
   in `charts-config` anmelden.

Nach der Inbetriebnahme kann die passwortgeschützte `charts-config`-Oberfläche
die zentrale `.env` im Tab **.env** verwalten. Beim Speichern wird sie anhand
der `.env.example` neu aufgebaut; bestehende Werte und zusätzliche aktive
Variablen bleiben erhalten. Zugangsdaten und eigene Variablen sind zunächst
verborgen; das Auge lädt und zeigt einen Wert einzeln für jeden angemeldeten
Config-Benutzer. HTTPS verwenden und den Zugang beschränken. Vor jeder
Dateiänderung wird eine private Sicherung in
`.env-backups/` angelegt. `charts-config` bleibt unprivilegiert und erhält für
diese Funktion Schreibzugriff auf die gemountete `.env` und das
Sicherungsverzeichnis; `.env.example` ist read-only. Die Hostdatei und das
Sicherungsverzeichnis müssen für die konfigurierte `PUID:PGID` schreibbar sein.
Der Editor ändert weder `compose.yml` noch `slskd.yml` oder externe
JSON-Dateien. Speichern startet keine Container neu.

**Bestehende Installation aktualisieren:** Die Live-`.env`, die
slskd-Einstellungen und lokale JSON-Dateien sichern und behalten. Die neue
`compose.yml`, `.env.example` und Anwendungsdateien aus demselben Release
übernehmen. `.env.example` nicht über die Live-`.env` kopieren. Neue
Einstellungen nach dem Update zuerst im Editor prüfen, dann speichern.

**Mit dem Synology Container Manager:** Projekt → Erstellen → Pfad auf diesen
`charts-stack`-Ordner → er findet die `compose.yml` und die `.env` automatisch.
Nach **Code-Änderungen** die betroffenen Dienste neu **bauen** (im Container
Manager: Projekt → Aktion → Erstellen; per CLI: `docker compose up -d --build
<dienst>`). `charts-watchdog` ist ein reines Shell-Skript ohne eigenes Image –
dort reicht ein Neustart (`docker compose up -d --force-recreate charts-watchdog`),
kein Rebuild. Reine `.env`-Änderungen brauchen keinen Image-Rebuild. Zum
Anwenden die betroffenen Container aus dem Projektordner neu erstellen:
`docker compose up -d --no-deps --force-recreate <dienst...>`. Der .env-Tab
zeigt die Diensteliste für gespeicherte Änderungen.

**Projekt auf ein anderes NAS-Volume verschieben (z. B. NVMe auf HDD):** Erst
den Stack stoppen und den vollständigen Projektordner einschließlich `.env`,
`slskd/slskd-config` (Konfiguration und DB), lokaler JSON-Konfigurationen und
`lang/` erhalten. Relative Mounts und Build-Kontexte folgen dem Projektordner;
`compose.yml` enthält keine festen Volume-4-Pfade. Absolute Überschreibungen
von `SLSKD_CONFIG_DIR` in der Live-`.env` anpassen; `MUSIC_ROOT` bleibt gleich,
solange die Musikbibliothek nicht umzieht. Im Container Manager den neuen
Projektordner verwenden, mit `docker compose config --quiet` prüfen und die
Container unter demselben Projektnamen aus dem neuen Ordner neu erstellen.
Ein Neustart allein aktualisiert keine Mounts. Bestehende Images verwenden;
der Umzug benötigt kein Image-Update und keinen Rebuild. Liegt der Stack
außerhalb des verschobenen Shares, muss er separat umgezogen werden. Vor dem
Wiederaufnehmen der Automatik tatsächliche Mount-Quellen und slskd-Einstellungen
prüfen.

> **Synology-Tipp:** `docker compose up -d --build` kann auf Synology alte
> Build-Layer wiederverwenden, sodass eine Code-Änderung nicht greift (die
> `COPY app/`-Schicht kommt aus dem Cache, die neuen Dateien landen nicht im
> Image). Der zuverlässige Weg ist ein **Rebuild ohne Cache** des betroffenen
> Dienstes:
> ```bash
> docker compose build --no-cache <dienst> && docker compose up -d <dienst>
> ```
> (oder im Container Manager „Neu erstellen" / Clean build). Nach einem
> Code-Deploy prüfen, ob der Container ihn wirklich hat, z. B.
> `docker exec <dienst> grep -c <neuer-marker> /app/app/<datei>.py` muss > 0 sein.
>
> **JEDEN Dienst neu bauen, den eine Änderung berührt – nicht nur den
> offensichtlichen.** Ein Feature erstreckt sich oft über mehrere Dienste (z. B.
> ein Upload-Flow, der auch die Ablehn-Logik von `charts-import` und die Labels
> von `charts-digest` ändert). Baut man nur den sichtbaren Dienst neu, laufen die
> anderen mit altem Code weiter und verhalten sich still falsch (z. B. hat
> `charts-import` einen `accept_anyway`-Upload weiter abgelehnt, weil es nicht neu
> gebaut war). Die Dateiliste des Commits prüfen und jeden Dienst neu bauen,
> dessen `app/` sich geändert hat; pro Dienst mit dem `grep -c <marker>`-Check
> oben verifizieren.
>
> **Nach dem Neubauen einer Web-UI** (Dashboard, Config, Songrequest) den
> Browser hart neu laden (Cmd/Ctrl+Shift+R) – gerade Safari cacht CSS/JS
> aggressiv und zeigt sonst die alten Dateien.
>
> **Wenn eine Änderung i18n-Keys hinzufügt oder ändert** (`lang/{en,de,fr}.json`):
> Diese Dateien sind per Bind-Mount eingebunden (nicht via `COPY app/` ins Image
> gebacken), ein `--no-cache`-Rebuild allein zieht sie also **nicht**. Zwei Dinge
> sind nötig: (1) die aktualisierten `lang/*.json` müssen in den gemounteten
> Ordner (z. B. durch Kopieren ins NAS-Projektverzeichnis oder per `git pull`,
> falls es ein Git-Checkout ist), und (2) den Dienst **neu starten**, damit
> der Prozess die Tabelle neu in den Speicher lädt (`docker restart <dienst>`).
> Ein noch laufender Prozess behält die alte Tabelle im RAM und zeigt rohe
> Key-Namen (z. B. `tab_request`) bis zum Neustart. Prüfen mit
> `docker exec <dienst> grep -c <neuer.key> /lang/en.json` (> 0).

> **Erster Start / wie „gesund" aussieht.** Die drei Web-UIs werden immer
> gestartet, daher gehören ihre Passwörter zur Minimal-Konfiguration:
> Songrequest auf `:5056`, Dashboard auf `:5057`, Config auf `:5058`. Nach dem
> ersten Start können Dienste **im Leerlauf** stehen, bis eine aktivierte Quelle
> eine `missing-*.txt` geschrieben hat – das ist normal. Radio-/Empfehlungsquellen
> können unabhängig von charts-sync (alle 12 h) Anfragen liefern.
> Beobachte das Dashboard unter `http://<host>:5057`; slskd muss beim
> Soulseek-Server als **eingeloggt** erscheinen.

Das war's. Die Dienste reden über das automatisch angelegte Projekt-Netz
miteinander (z. B. charts-download → `http://slskd:5030`); ein eigenes Netz musst
du nicht anlegen. Alle Variablen haben sinnvolle Defaults – in der `.env` setzt
du nur deine eigenen/Pflicht-Werte.

### Navidrome anbinden

charts-stack erzeugt nur die `.m3u`-Playlists und sortiert die Musik in
`MUSIC_ROOT/Music` ein – abgespielt wird über **Navidrome** (separater Dienst,
nicht Teil dieses Stacks). Damit es zusammenspielt:

- Navidrome muss `MUSIC_ROOT/Music` einbinden: Dort liegen importierte Musik
  und erzeugte `.m3u`-Playlists. `MUSIC_ROOT/Charts` enthält Download-Staging,
  Fehllisten und Status; für Playlist-Wiedergabe wird es nicht benötigt.
- In Navidrome den **Playlist-Scan** aktivieren (`ND_PLAYLISTPARSING_ENABLED=true`),
  damit die von charts-sync geschriebenen Playlists (`charts.m3u`, `mundart.m3u`)
  in Navidrome erscheinen.
- Navidrome unter **derselben** UID/GID laufen lassen wie die charts-stack-
  Dienste, damit alle Dienste die gemeinsamen Ordner lesen/schreiben können.
- Navidrome scannt periodisch; neue Songs/Playlists tauchen nach dem nächsten
  Scan auf.

Eine minimale Navidrome-`compose.yml`, die mit charts-stack zusammenspielt (es
ist ein separates Projekt, nicht Teil dieses Stacks; die Platzhalter lesen
dieselbe zentrale `.env`). Hinweis: Da es ein separates compose-Projekt ist,
muss auch dieses Zugriff auf den `MUSIC_ROOT`-Wert haben (derselbe wie in der
charts-stack-`.env`) – z. B. seine `.env` daneben legen oder den Pfad fest
eintragen:

```yaml
services:
  navidrome:
    image: deluan/navidrome:latest   # für den Produktivbetrieb eine Version pinnen
    container_name: navidrome
    # Unter DERSELBEN uid:gid wie die charts-stack-Dienste laufen, damit jeder
    # Dienst die gemeinsamen Ordner lesen/schreiben kann. Das offizielle Image
    # nutzt dafür `user:`, NICHT PUID/PGID/UMASK (die ignoriert dieses Image).
    user: "${PUID}:${PGID}"
    environment:
      - TZ=${TZ}
      - ND_SCANSCHEDULE=@every 1h
      - ND_DELETEMISSINGFILES=false
      - ND_LOGLEVEL=info
      - ND_MUSICFOLDER=/Music
      - ND_PLAYLISTPARSING_ENABLED=true
    volumes:
      - ./navidrome-data:/data                 # Navidrome Config + DB
      - ${MUSIC_ROOT}/Music:/Music:ro          # Musik + erzeugte M3U-Playlists
    ports:
      - 4533:4533
    restart: unless-stopped
```

**Was wann läuft:** slskd ist Dauerdienst; charts-sync (12 h) erzeugt Playlists +
`missing-*.txt`; charts-download (60 min) lädt die fehlenden Songs; charts-import
(30 min) sortiert sie ein; charts-recommend (24 h), charts-upgrade und
charts-songrequest sind optional. charts-dashboard (Status-UI) und
charts-watchdog (Pushover-Alarme) laufen optional mit; der kleine
`charts-docker-proxy` ist Infrastruktur, läuft automatisch über die
`compose.yml` mit und braucht **keine** Konfiguration (er gibt den Status-Diensten
nur lesenden Docker-Zugriff).

**Einzelne Dienste steuern:** vom charts-stack-Ordner aus, z. B.
`docker compose restart slskd` oder `docker compose up -d charts-sync`.

### Playlist-Konfiguration und reine Library-Quellen

Die Umgebungsvariablen der Tabelle stehen in **charts-config → .env**.
Künstler-, Szenen- und Genre-Regeln werden unter **Künstler & Szenen** verwaltet.
Die unten beschriebenen Datei-Alternativen werden manuell in `.env` gesetzt.

| Ausgabe / Zweck | Wo konfigurieren? | Playlist-Schreiber |
| --- | --- | --- |
| Hauptplaylists wie `charts.m3u` und `mundart.m3u` | `CHARTS`: ein JSON-Eintrag je Playlist mit `name`, `title`, `sources` und `missing`; [Quellenreferenz](CHARTS-SOURCES.md) | `charts-sync` |
| Zusätzliche Künstler-Szenen, `charts-<szene>.m3u` | Künstler & Szenen: Künstler verknüpfen/aktivieren, Szenen zuordnen und Zusatzplaylists einschalten; [Anleitung](charts-config/README.md) | `charts-sync` |
| Offizielle Deezer-Genre-Playlists, `charts-<name>.m3u` | Künstler & Szenen → Genre-Playlists: Genre und Quell-Limit wählen; [Anleitung](charts-config/README.md#deezer-genre-playlists) | `charts-sync` |
| Schweizer Hitparade (`hitparade.m3u` für Singles) | `HITPARADE_ENABLED`, `HITPARADE_CHARTS`, Zeitplan; [Anleitung](charts-hitparade/README.md) | `charts-hitparade` |
| Energy-Kanal mit eigener `energy-*.m3u` | `ENERGY_ENABLED` und `ENERGY_CHANNELS`-Eintrag mit `mode:"own"`; [Anleitung](charts-energy/README.md) | `charts-energy` |
| Energy-Quelle für eine vorhandene Hauptplaylist | Kanal mit `mode:"feed"` plus Energy-Quelle mit passendem `theme` im `CHARTS`-Eintrag dieser Playlist | `charts-sync`, keine zweite Energy-M3U |
| Radio-Sammlung nur für die Library | Energy-Kanäle mit `mode:"library"` oder `FLASHBACK_ENABLED`/`FLASHBACK_CHANNELS`; [Energy](charts-energy/README.md), [Flashback](charts-flashback/README.md) | Keine eigene M3U |
| Empfehlungen nur für die Library | `RECOMMEND_LISTENBRAINZ_USERS`, `RECOMMEND_SOURCES`; [Anleitung](charts-recommend/README.md) | Keine eigene M3U |

`CHARTS_ARTIST_PLAYLIST` wählt die bestehende Hauptplaylist für den optionalen
Künstlerfilter. Es erzeugt keine Playlist und definiert keine Musikquellen.
Szenen-/Genre-Regeln liegen separat im Charts-Datenordner, nicht in `CHARTS`.
Diese Auswahl beim Update erhalten.

**Eine Konfigurationsquelle wählen:** Eine erfolgreich geladene `CHARTS_FILE`
hat Vorrang vor `CHARTS`. Für JSON-Bearbeitung im UI `CHARTS_FILE` leer lassen.
Für Datei-Verwaltung `charts-sync/charts.json` bearbeiten und
`CHARTS_FILE=/config/charts.json` setzen; der UI-Editor ändert diese Datei nicht.
Die Vorlage enthält weitere Beispiele: ungenutzte Einträge/Erklärungsstrings
vor Aktivierung entfernen. Ohne Last.fm-Key dessen Beispielquellen deaktivieren.
Bei Energy hat entsprechend `ENERGY_CHANNELS_FILE` Vorrang vor `ENERGY_CHANNELS`;
Details in der Dienstanleitung.

Nach Änderungen an Umgebung oder bind-gemounteten JSON-Dateien die betroffenen
Dienste aus dem Projektordner recreaten; kein Image-Build nötig.
Beispiel für eine CHARTS-Änderung:

```bash
docker compose up -d --no-deps --force-recreate charts-sync
```

Bei Energy-Einstellungen stattdessen `charts-energy` verwenden.
Künstler-/Szenen-/Genre-Speichern wirkt dagegen beim nächsten Sync ohne Rebuild.
Das Quell-Limit garantiert keine Playlist-Grösse: M3Us enthalten zugeordnete
Library-Dateien, keine ausstehenden Downloads. Eine vorhandene M3U kann auch
aus einer älteren Konfiguration übrig sein.

Nur Library bedeutet **keine eigene M3U**, nicht Ausschluss aus anderen
Playlists: importierte Songs können später zu Charts, Szenen oder Genres passen.
Download/slskd/Import führen die Übertragung aus;
[Songrequest](charts-songrequest/README.md) ergänzt manuelle Wünsche,
[Upgrade](charts-upgrade/README.md) verbessert vorhandene Dateien.
Dashboard, Watchdog und Digest melden Zustände, sind aber keine Musikquellen.

### Die MISSING_FILES-Kopplung (recommend → download)

Für jede zusätzliche gewöhnliche Playlist deren konfigurierte `missing`-Datei
in `MISSING_FILES` aufnehmen, mit Containerpfad `/charts/<dateiname>`.
Szenen-/Deezer-Genre-Anfragen aus `.charts-scene-missing.txt` werden automatisch
berücksichtigt und brauchen keinen weiteren Eintrag. Erst nach Download und
Import kann ein folgender Sync neu beschaffte Dateien in die Playlist aufnehmen.

Damit **charts-download** auch die Nachlade-Liste von **charts-recommend**
nachlädt, muss deren **eine** kombinierte `missing-recommend.txt` in der
`MISSING_FILES`-Variable der zentralen `.env` stehen. Das ist in der
`.env.example` bereits vorausgefüllt:

```
MISSING_FILES=/charts/missing.txt;/charts/missing-mundart.txt;/charts/missing-flashback.txt;/charts/missing-hitparade.txt;/charts/missing-recommend.txt
```

Nicht vorhandene Dateien sind harmlos – es gibt nur eine Log-Warnung.

Dasselbe gilt für **charts-energy**-`library`-Kanäle: sie schreiben ihre
fehlenden Songs in die gemeinsame `missing-energy-library.txt` – hänge daher
`/charts/missing-energy-library.txt` an `MISSING_FILES` an, wenn du einen
library-Kanal aktivierst (optionaler Zusatz, nicht Teil der Default-Liste oben –
spiegelt die `.env.example`).

> **Dekaden (80er/90er …):** Diese laufen **nicht mehr** über eine eigene
> charts-sync-Playlist, sondern über **charts-flashback** (füllt die Library aus
> der FLASHBACK-FM-Rotation) + **Navidrome Smart Playlists (NSP)**, die die
> Library nach Jahr filtern. Die andere Dekaden-Quelle ist **charts-energy** im
> `library`-Modus (z. B. energy80s/energy90s → MusicBrainz-Jahr-Tag → dieselben
> NSP, teilt sich die `.charts-flashback-years.json`). charts-sync lädt nur noch
> die internationalen + Schweizer Charts und Mundart. Grund: die NSP greifen die
> *ganze* Library ab (breiter + bessere Qualität als eine einzelne
> Deezer-Playlist).

### Eigene Chart-Quellen (Deezer / Last.fm / Apple Music)

In `charts-sync` definiert die Variable `CHARTS` (JSON) die Playlists und ihre
Quellen. Jede Quelle kann ein optionales, abwärtskompatibles `service`-Feld
(`deezer`/`lastfm`/`apple`/`energy`) tragen. Die mitgelieferten IDs sind **Beispiele** – ersetze
sie durch deine eigenen. Die vollständige Feld- und ID-Referenz samt fertiger
Beispiele (Country, 80er/90er …) steht in **[`CHARTS-SOURCES.md`](CHARTS-SOURCES.md)**.
Neue Quellen-IDs findest du bequem über den **Quellen-Finder** in
[charts-config](charts-config) (Port 5058; Deezer-Playlist-Suche, Genre-Tabelle,
Last.fm-Tag-Prüfung, Apple-Music-Ländercharts). Details in `charts-sync/README.md`.

**An/Aus pro Dienst:** `charts-hitparade` und `charts-flashback` haben je einen
Schalter `HITPARADE_ENABLED` / `FLASHBACK_ENABLED` (`true`/`false`, Default
`true`). `false` pausiert den Dienst (Container bleibt, kein Fehler) – im
Dashboard als grauer **`idle`**-Status statt rot.

### Monitoring: Dashboard & Watchdog

Zwei Dienste behalten den Stack im Auge:

- **charts-dashboard** – eine Web-Oberfläche (Standard-Port `5057`), die auf einen
  Blick zeigt: laufen alle Container, ist slskd beim Soulseek-Server eingeloggt,
  ist Lidarr erreichbar, und was hat jeder Dienst zuletzt verarbeitet (exakte
  Lauf-Statistik). Passwortgeschützt mit **eigenem** Login (Benutzer `admin` +
  `DASHBOARD_PASSWORD`). Details in `charts-dashboard/README.md`.
- **charts-watchdog** – kein UI, sondern ein stiller Wächter: er überwacht alle
  Container und schickt **eine** Pushover-Meldung, wenn einer ausfällt (und eine
  Entwarnung bei Erholung). Details in `charts-watchdog/README.md`.

Daneben steht eine dritte Web-UI:

- **charts-config** – eine passwortgeschützte Web-UI (Standard-Port `5058`) mit dem
  **Quellen-Finder** (Deezer-Playlist-/Künstler-Suche, Deezer-Genre-Tabelle,
  Last.fm-Tag-Prüfung, Apple-Music-Ländercharts → fertige `charts-sync`-Snippets) und dem
  **Energy-Kanal-Browser** (fertiges `ENERGY_CHANNELS`-Snippet je Kanal +
  Live-Status), plus allgemeiner Künstler-/Szenenverwaltung, offiziellen
  Deezer-Genre-Chart-Playlists, optionalem Hauptplaylist-Filter und manuellem
  Tag-Editor. Ihr **.env**-Tab verwaltet die zentrale Konfiguration mit privaten
  Sicherungen; die separate `charts.json` bleibt unverändert. Details in
  `charts-config/README.md`.

Dashboard und Watchdog greifen **nicht** direkt auf den Docker-Socket zu,
sondern **read-only**
über einen kleinen `charts-docker-proxy` (nur lesende Abfragen erlaubt, kein
Container-Start/-Stop). Dashboard und Watchdog laufen dadurch als
unprivilegierter User, nicht als root. Der Proxy hat `network_mode: none` und
keinen TCP-Listener. Nur Proxy, Dashboard und Watchdog mounten das Volume
`docker-proxy-socket`; die Clients read-only und mit
`DOCKER_HOST=unix:///run/docker-proxy/docker.sock`. Der Socket hat Modus `0660`
und Gruppe `${PGID:-100}`. Beide Clients behalten ihr normales Anwendungsnetz
für slskd und externe Prüfungen. Docker-Inspect-Antworten können weiterhin
Secrets enthalten: Die beiden Monitoring-Clients bleiben vertrauenswürdige
Docker-API-Leser. Dieses Volume nicht in andere Dienste einbinden.
Vor Änderung der produktiven Compose-Datei das neue Proxy-Image bauen:
`docker build --network=none -t charts-docker-proxy:unix-test ./charts-docker-proxy`.
Danach `sh tests/check_docker_proxy_socket.sh` ausführen. Der Test nutzt ein
Wegwerf-Socket-Volume und zwei Container mit gefiltertem Engine-Zugriff, ohne
Anwendungsdaten. Bei Fehler nicht ausrollen. NAS-spezifische Compose-Einstellungen
erhalten, das getestete Image mit `docker image tag charts-docker-proxy:unix-test
charts-docker-proxy:latest` übernehmen, Compose prüfen und nur diese drei Dienste
neu erstellen:
`docker compose up -d --no-deps --no-build --force-recreate
charts-docker-proxy charts-watchdog charts-dashboard`.
Nur der Proxy benötigt ein neues Image; kein Datenumzug oder Eingriff in die
Host-Firewall. Dashboard und Monitoring starten kurz neu, und die temporären
Watchdog-Alarmmarker werden zurückgesetzt. Die
Lauf-Statistik stammt aus kleinen JSON-Dateien, die jeder Dienst in
`state/.charts-status/` schreibt.

| Dashboard: Live-Verbindungen | charts-config: Quellen-Finder |
| --- | --- |
| ![Dashboard Live-Verbindungen](screenshots/connections.png) | ![charts-config Quellen-Finder](screenshots/source_finder.png) |
| charts-config: Energy-Kanal-Browser | |
| ![charts-config Energy-Kanal-Browser](screenshots/energy_channels_finder.png) | |

### Secrets & Portabilität

- **Keine Secrets im Repo.** Alle Keys/Passwörter kommen aus der `.env` (per
  `.gitignore` ausgeschlossen); versioniert ist nur `.env.example`.
- Alle Host-Pfade laufen über `MUSIC_ROOT`, Benutzer über `PUID`/`PGID` – ein
  Umzug auf ein anderes System braucht nur `.env`-Anpassungen, keine compose-Edits.

### Sprache (Logs, Pushover, Dashboard)

Alle sichtbaren Texte – Log-Meldungen, Pushover-Benachrichtigungen und die
Dashboard-Oberfläche – lassen sich über **eine** Variable umschalten:

```
CHARTS_LANG=        # leer = Englisch (Default) | de = Deutsch | fr = Français
```

- Die Variable steht in der zentralen `.env` und gilt für **alle** Dienste
  (jeder Container bekommt sie plus den gemeinsamen `./lang`-Ordner read-only
  gemountet). Nach einer Änderung die Dienste neu starten
  (`docker compose up -d`), bei reiner `.env`-Änderung reicht ein Restart.
- Die Übersetzungen liegen **zentral** in `lang/en.json`, `lang/de.json` und
  `lang/fr.json` – eine Datei je Sprache, geteilt über alle Dienste (wie die
  `.env`). Englisch ist Default und Fallback: fehlt ein Text in der gewählten
  Sprache, erscheint automatisch die englische Fassung; fehlt auch die, der
  Schlüsselname. Ein unbekanntes `CHARTS_LANG` (Tippfehler) fällt still auf
  Englisch zurück – kein Dienst stürzt deswegen ab.
- **Code-Kommentare werden bewusst nicht übersetzt** (sie richten sich an
  Entwickler, nicht an Nutzer).

#### Eine Sprache beitragen

1. Kopiere `lang/en.json` nach `lang/<code>.json` (z. B. `lang/it.json` für
   Italienisch – `<code>` ist ein beliebiger Kürzel, das du dann in
   `CHARTS_LANG` setzt).
2. Übersetze **die Werte** (die Texte rechts), **nicht die Schlüssel** (links).
3. Platzhalter unverändert lassen: `{name}`-Felder (Python-Dienste) bzw. `%s`
   (nur die `watchdog.*`-Schlüssel) müssen in Zahl und – bei `{name}` – Namen
   gleich bleiben wie in `en.json`. Keine geschweiften Klammern zusätzlich
   einbauen.
4. `CHARTS_LANG=<code>` setzen, Dienste neu starten. Fehlt ein Schlüssel in
   deiner Datei, erscheint dort die englische Fassung – du kannst also auch
   unvollständig anfangen.

Ein Test (`charts-sync/tests/test_i18n.py`) stellt sicher, dass alle
mitgelieferten Sprachdateien dieselben Schlüssel und Platzhalter haben. Tests
liegen in der privaten Entwicklungsarbeitskopie, nicht in öffentlichen Releases.

### Mitwirken & Issues

Beiträge sind willkommen. Bitte lies [CONTRIBUTING.md](CONTRIBUTING.md), bevor du
einen Pull Request öffnest – dort stehen die Sprache für Commits/Kommentare, die
i18n-Parität und wie du die Tests eines Dienstes ausführst. Einen Fehler
gefunden oder eine Idee? Öffne ein Issue im
[Issue-Tracker](../../issues) (eine Bug-Report-Vorlage ist hinterlegt). Für
**Sicherheitsprobleme** bitte **kein** öffentliches Issue öffnen – der private
Meldeweg steht in [SECURITY.md](SECURITY.md).

### Lizenz

MIT – siehe [LICENSE](LICENSE).
