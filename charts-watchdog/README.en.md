> 🇬🇧 English version. Deutsche Version: [README.md](README.md)

# charts-watchdog

**Raw keys such as `watchdog.notify.recovered_title` in a push?**
The central DE/EN/FR files contain recovery messages. Check the actual mounted
NAS files: an old script or language-file version is a possible cause, not a
diagnosis proven by a screenshot. Copy the current `watch.sh` and `lang/`, then
recreate the watchdog to reopen a file bind mount updated by file replacement:

```sh
cd /volume1/docker-ghost/charts-stack &&
docker compose up -d --force-recreate --no-deps charts-watchdog
```

Build the custom image on the first migration or after Dockerfile changes:

```sh
docker compose build charts-watchdog &&
docker compose up -d --force-recreate --no-deps charts-watchdog
```

Later script or language-file changes only require recreation. Stop alerts
during an intentional prolonged service stop are expected monitoring, not
necessarily a new fault.

Silent guard for the charts-stack: watches all containers and sends a Pushover
message when one fails – and an all-clear when it recovers. No UI; the custom
image adds `curl` and CA certificates to `docker:28-cli`.

Counterpart to [`charts-dashboard`](../charts-dashboard) (status UI to look at);
the watchdog **actively** notifies you when something is wrong.

## Manual push test

Always explicitly select exactly one registered test device; replace
`YOUR_TEST_DEVICE` with its device name. Do not send test messages to normal
alarm recipients or change the production `.env` for this:

```sh
docker exec -e PUSHOVER_DEVICE=YOUR_TEST_DEVICE charts-watchdog sh -c 'WATCHDOG_LIB_ONLY=1 . /watch.sh; notify "Charts-Test" "Watchdog HTTPS Test"'
```

The recipient override affects only this test process. Unknown devices never
fall back to a broadcast; existing device validation remains active.

---

## What gets reported

Per container, only on a state **change**:

- **unhealthy** – the healthcheck trips (e.g. slskd no longer logged in to the
  Soulseek server).
- **restart loop** (`restarting`) – a container won't come up.
- **stopped** (`exited`/`dead`) – unexpectedly terminated and stays that way.
- **recovery** – back to "running", all-clear.

## External/dependent services

On top of the containers, the watchdog periodically checks the **reachability of
the external services** the stack depends on – using the corresponding
endpoints from the [`charts-dashboard`](../charts-dashboard):

- **slskd** – `/api/v0/server` reports logged in (`isLoggedIn`).
- **Lidarr** – `/api/v1/system/status` responds (only if `LIDARR_URL` +
  `LIDARR_API_KEY` are set, otherwise not monitored).
- **ListenBrainz** – `validate-token` responds at all (HTTP 400 counts as
  reachable too).
- **Deezer** – chart endpoint returns HTTP 200 with no error object.
- **Last.fm** – chart endpoint returns HTTP 200 without an error (only with
  `LASTFM_API_KEY`, otherwise not monitored).
- **Apple Music Charts** – public most-played feed for `APPLE_CHARTS_COUNTRY`
  (default `ch`), separate from the iTunes search endpoint. Only checked with
  `APPLE_CHARTS_ENABLED=1`; otherwise no request or alarm. Requires HTTP 200
  and feed/result/artist/title fields. This is a basic text sanity check;
  sync and dashboard perform full JSON/track validation.
- **iTunes** – search endpoint reachable; being **throttled** (HTTP 429/403)
  deliberately counts as reachable, **not** as an outage.

If a service is unreachable **continuously** for longer than
`WATCH_EXTERNAL_DEBOUNCE_SECONDS` (default `600` = **10 min**), you get **one**
Pushover message – plus an all-clear once it recovers. Short transient timeouts
**never** trigger an immediate message (same debounce/cooldown logic as the
containers, just with its own state namespace so the external slskd check does
not collide with the slskd **container**).

**Pushover** is checked as well, but **deliberately never reported via
Pushover** – reporting a Pushover outage through Pushover would be circular. An
outage or invalid credentials therefore only go to the **container log**, never
as a push.

HTTPS requests use `curl` with certificate verification. A TLS or CA failure
is never retried insecurely: the service check reports a connection failure;
Pushover messages may not be delivered and send failures are logged. HTTP
connections to internal services such as slskd remain available.

## Service status errors (third state machine)

On top of the container states and the external services, the watchdog also
watches whether a service reports an **error** itself: when a service writes
`status="error"` into its `<service>.json` (the same status files the
[`charts-dashboard`](../charts-dashboard) reads), you get a Pushover message –
plus an all-clear once the service stably reports `ok` or `idle` again.
`running` and missing or unreadable status values are neutral: an existing
alarm stays open until a run succeeds or the service reports `idle`.
This surfaces, for example, a failed chart source or a broken Energy ICY feed
even while the container itself happily keeps "running".
When an updated Energy or Sync service confirms accepted delivery through
`error_notification_owner` matching its service name, it owns its error/recovery pair;
Watchdog does not send a second status push. Without that acknowledgement,
status monitoring remains active. Container and external connection alerts
are unaffected.

In watchdog-only mode the watchdog also handles status errors previously
owned by a service. An error already reported by the watchdog stays with it
until recovery, even if the mode changes back to all. Not every internal error
produces a watched status; see
[stack Pushover settings](../README.md#pushover-getrennte-empfänger--separate-recipients).

This **third state machine** is purely additive – the container and the
external-services machines are untouched. It reuses the same debounce/recovery/
cooldown logic as the containers (a status error is a real problem) but a
separate **marker namespace** (`st-…`) so it does not collide with the other two
machines. For it, `compose.yml` mounts the status directory **read-only** into
the container (`./state` → `/charts:ro`, including `.charts-status/`)
– the same host source the dashboard and charts-energy use.

- `WATCH_STATUS_ENABLED` (default `1`) toggles the whole status loop on/off
  (`0` = skipped).
- `WATCH_STATUS_DIR` (default `/charts/.charts-status`) is the directory of the
  `<service>.json` status files inside the container.
- `WATCH_STATUS_SERVICES` is the space-separated list of service names (the
  `<service>.json` basenames) to watch; the default is the ten status-writing
  services.

## What the messages look like

The Pushover messages follow the same emoji-rich style as the other services
(no longer the plain `OK:`/`Problem:` wording of old):

- **Recovery:** title with `✅` (e.g. `✅ charts-dashboard back online`), body
  with `🎉`.
- **Container down:** `🚨 <service> down`.
- **External dependency unreachable:** `📡 <service> not reachable`.
- **Service reports `status=error`:** for example,
  `⚠️ charts-sync: Permission problem`. Explicit errors are classified as
  permission problems, exhausted disk space, a read-only filesystem, or an
  unavailable file/directory. Other errors remain **Service error**, rather
  than treating every failure as a broken source. The body shows the
  **readable service error message**, including the affected path, on its
  own line – the raw `HTTPConnectionPool(...) / Max retries exceeded …`
  urllib3/requests dump is trimmed so the push does not become a wall of text
  (long messages are capped near 160 characters). Quotes and backslashes are
  retained; line breaks become spaces. Missing error details produce an explicit
  request to check the service log.

Only the status file's `message` is read, not entire container logs or
tracebacks. The watchdog does not change permissions. Categories describe the
reported error, not a proven root cause; a permission error still requires
checking the user, mounts and permissions.
Deploy by copying `charts-watchdog/watch.sh` and central `lang/` files, then
**recreate** the watchdog with the command above. After the initial image
build, script or language-file changes need no additional build; other
services do not need restarting. Do not deliberately break a production service
to test it.

All visible texts live in `lang/{en,de,fr}.json` (see "Language") – the
emojis/wording are kept there, the code contains no hardcoded messages.

## No notification spam

Per problem episode there is guaranteed to be **one** problem message and **one**
all-clear while the watchdog retains its state. Its markers are stored in the
container and start fresh when it is recreated:

- **Debounce:** a problem is only reported once it persists for
  `WATCH_DEBOUNCE_POLLS` polls in a row (against short start/restart blips on
  deploy).
- **Stable recovery:** the all-clear only comes after `WATCH_RECOVER_POLLS` OK
  polls in a row. A flapping app (ok/problem/ok/…) never reaches the threshold →
  no all-clear → no repeated problem message either.
- **Cooldown:** after a problem message it stays quiet for
  `WATCH_COOLDOWN_SECONDS` for that app – no matter how often it flaps.

## Configuration (central `.env`)

| Variable | Default | Purpose |
| --- | --- | --- |
| `WATCH_CONTAINERS` | all stack containers | space-separated list |
| `WATCH_INTERVAL_SECONDS` | `30` | poll interval |
| `WATCH_DEBOUNCE_POLLS` | `2` | polls before a problem is reported |
| `WATCH_TRANSIENT_DEBOUNCE_POLLS` | `8` | polls a transient state (created/starting/restarting) must persist before it counts as stuck (debounces brief restarts) |
| `WATCH_RECOVER_POLLS` | `3` | OK polls before the all-clear |
| `WATCH_COOLDOWN_SECONDS` | `1800` | quiet period after a message (per app) |
| `WATCH_EXTERNAL_DEBOUNCE_SECONDS` | `600` | seconds continuously unreachable before a message (external services, default 10 min) |
| `WATCH_STATUS_ENABLED` | `1` | status-error machine on/off (`0` = skipped) |
| `WATCH_STATUS_DIR` | `/charts/.charts-status` | directory of the `<service>.json` status files (new ro mount) |
| `WATCH_STATUS_SERVICES` | ten status services | space-separated service names whose `status="error"` is reported |
| `SLSKD_HOST` / `SLSKD_API_KEY` | `http://slskd:5030` / – | slskd check (`/api/v0/server`) |
| `LIDARR_URL` / `LIDARR_API_KEY` | *(empty)* | optional – Lidarr monitored only with both set |
| `LASTFM_API_KEY` | *(empty)* | optional – Last.fm monitored only with a key |
| `APPLE_CHARTS_ENABLED` | `0` | Optional Apple chart check using the same outage/recovery logic |
| `APPLE_CHARTS_COUNTRY` | `ch` | Country code to monitor; match the Apple feed |
| `PUSHOVER_TOKEN` / `PUSHOVER_USER` | – | without these only logs, no message |
| `PUSHOVER_DEVICE_WATCHDOG` | *(empty)* | Alarm recipients in the central `.env`, comma-separated. Empty = no alarms! No global fallback; failed device validation prevents delivery. |
| `PUSHOVER_SOUND` | `siren` | Notification sound for the watchdog alerts. Valid Pushover sounds: `pushover, magic, cosmic, intermission, bike, bugle, cashregister, classical, falling, gamelan, incoming, mechanical, pianobar, siren, spacealarm, tugboat, alien, climb, persistent, echo, updown, none` (= silent), `vibrate`. Empty = account default. Overridable via `PUSHOVER_SOUND_WATCHDOG` in `compose.yml`. |
| `PUSHOVER_DEVICES_TTL` | `3600` | Optional: cache duration (seconds) for the account device list used for filtering. |

## How it works

The `watch.sh` script queries each container's status + health. It modifies
**nothing** on other containers – it only reads and sends a Pushover message when
needed.

Access to the Docker engine does **not** go directly through the socket but
**read-only** through the `charts-docker-proxy`
(`DOCKER_HOST=unix:///run/docker-proxy/docker.sock`). The watchdog therefore runs as an
**unprivileged user** (youruser), not as root – only the small proxy touches the
socket, and it only allows read requests.

The proxy has no network or TCP listener. Only proxy, watchdog and dashboard
share the socket volume, mounted read-only in the clients. The socket has mode
`0660` and group `PGID` (default 100). Both clients retain their application
network for slskd and external checks. Inspect responses may contain secrets;
both clients remain trusted. Build and test the new proxy image before switching,
then recreate all three services.

## Language

The user-facing watchdog texts (Pushover messages, state descriptions, log
lines) follow `CHARTS_LANG` – empty = English, `de`/`fr` available – from the
central `charts-stack/lang/` set (the same files the Python services use;
mounted read-only at `/lang`). If the language file is missing, the watchdog
degrades cleanly to English or the key name and keeps running.

Deliberately **not** translated are the internal state words (`running-healthy`,
`ok`, `problem`, `transient`, …) and the proper names of the external services
(slskd, Lidarr, ListenBrainz, Deezer, Last.fm, Apple Music, iTunes) – they are technical
markers or product names, not display text.
