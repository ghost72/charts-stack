> 🇬🇧 English version. Deutsche Version: [README.md](README.md)

# charts-dashboard

Status web UI for the charts-stack. Shows at a glance whether all services are
running, whether the connections are healthy, and what each service processed
last.

Monitoring service of the `charts-*` family, together with
[`charts-watchdog`](../charts-watchdog) (Pushover alerts without a UI).

---

## Layout

The YouTube tile groups the last real attempts under **Manual** (video details
and download) and **Automatic** (search and processing), with each outcome
highlighted separately. Red means a failure within
24 hours, yellow incomplete or older observations, grey no observation; green
requires four recent successes. The tile border can therefore be red even when
some attempts succeeded. Timestamps identify old observations. A
successful search does not guarantee a match or import, and processing may
fail because of quality or local storage. No extra YouTube probe or automatic
verification is performed. Observations require updated Songrequest and
Download services.

Tiles remain fully opaque when grey or expanded. Inputs and login use the
dark theme with visible keyboard focus.

For an enabled Hitparade source with an old `idle` run status, the dashboard
also considers the current HTTP probe: red when unreachable, yellow when
reachable but a new run is still pending. Disabled remains grey; container
failures take precedence. The previous run status, message and timestamp are
not rewritten. The probe is cached for 120 seconds by default, independently
of the weekly run. It checks the general chart page, not publication of the
specific dated edition.

Hitparade failure messages omit source and HTTP-documentation URLs in the tile.
Chart, edition date and HTTP code or timeout remain visible; full diagnostic
messages stay unchanged in status data and logs. Long words wrap inside
expanded details.

The services are shown as a **data flow** – at a glance you see what flows
where, what runs automatically and what is started manually. **slskd** sits at
the centre as the hub every download passes through.

![charts-dashboard – flow of services, connections and storage](docs/dashboard-flow.svg)

- **Sources** (scheduled) produce download lists: `charts-sync`,
  `charts-hitparade`, `charts-recommend`. `charts-songrequest` is the **manual**
  entry point (marked "MANUAL" on its tile).
- **Fetch:** `charts-download` (from the download lists) and `charts-upgrade`
  (library scan for poor quality) trigger downloads via **slskd**.
- **Import:** `charts-import` files the downloaded songs, tagged, into the
  library → **Navidrome** (external target, drawn as a green pill).
- **Monitoring & report:** `charts-watchdog`, `charts-dashboard`,
  `charts-digest` (daily Pushover summary) and `charts-config` (snippet/config
  UI) sit on the right in their own "monitoring & report" zone (not in the data
  flow), as stacked tiles with even spacing.

> **A service box is missing?** Services that write **no** status file
> (`charts-watchdog`, `charts-dashboard`) are only shown if they are listed in
> the `WATCH_CONTAINERS` variable (central `.env`). If a box does not appear,
> check there first – the `.env` overrides the code default.

Each service tile compactly shows a status light, "what → where" and **when it
last ran / when next**; a click/tap expands the full details (container state,
last run, cumulative totals, and for `charts-upgrade` the scan progress).
`slskd` is expanded by default as the central component. The tiles can be
**dragged freely** with the mouse on desktop or by touch on a wide-screen touch
device (e.g. an iPad) (the connection lines follow); a reload restores the
default arrangement.

## What it shows

- **Connections:** an overview of all external/dependent services with a
  consistent colour semantic – **green** = reachable/valid, **red** = configured
  but unreachable/invalid, **grey** = not configured, **yellow** = reachable but
  limited (e.g. iTunes throttled). The tiles are grouped into **three labelled
  role groups**:
  - **Local services** – your own infrastructure: slskd (logged in to the
    Soulseek server? active downloads) and Lidarr.
  - **Chart sources** – where the charts/songs come from: Deezer, Last.fm,
    **FLASHBACK FM** (GraphQL live check of the LastPlayed query: a dead
    persisted-query hash → red tile → signal "refresh `FLASHBACK_HASH`"; without
    a hash grey/muted) and **Energy (NRJ)** (⚡, live ICY reachability of the
    Swiss NRJ Icecast stream that [`charts-energy`](../charts-energy) reads).
    **Swiss Hitparade** checks the current singles page
    (`https://hitparade.ch/charts/singles`), not the nonexistent `/charts`
    index. The tile shows reachability, not the success of the last weekly
    run; that result is shown in the service tile.
    **Apple Music Charts** has its own tile, separate from iTunes:
    `APPLE_CHARTS_ENABLED=1` enables the public most-played feed live check
    for `APPLE_CHARTS_COUNTRY` (default `ch`). HTTP errors, empty results or
    invalid tracks turn it red; when disabled it stays grey with no request.
  - **Helper services** – metadata/recommendation helpers, not chart sources:
    **MusicBrainz** (🏷, live reachability of the metadata/year-lookup helper),
    iTunes (covers), Pushover and **ListenBrainz** (it provides recommendations,
    not charts, so it sits here rather than under chart sources).
  - **Not configured:** slskd, Lidarr, Last.fm, Apple Music Charts, FLASHBACK FM,
    Energy, Swiss Hitparade, MusicBrainz and Pushover consistently show a grey
    **"not configured"** status when required credentials/URLs are missing or
    their live check is disabled. An additional reason such as "no API key"
    appears at most once. Unconfigured connections are not probed; slskd also
    hides connection/download counters. Public services requiring no credentials
    (Deezer, ListenBrainz, iTunes) retain their live status. Failed MusicBrainz
    and iTunes checks are red too; their optional role does not change the
    connectivity colour. Yellow is reserved for reachable but throttled iTunes
    responses. An external-check timeout does not prove a container stopped.
    ListenBrainz accepts the expected HTTP 400 from token validation without a
    token; HTTP 503/other failed responses no longer produce a false green.
    Transport failures show status and diagnosis separately, for example
    "not reachable" and "Error: ReadTimeout", without repeating the status text.

  One glance shows every possible connection and its live state.
- **Services:** per container the Docker state (running / healthy / stopped) in
  processing-chain order, plus the **exact run stats**: when the last run was,
  whether it succeeded, what it processed (e.g. "6 imported, 2 skipped") and the
  cumulative totals. The "next run" label deliberately shows **hours AND minutes**
  in the 1–24 h range (e.g. "in 1 h 50 min"), so 1h50 is not misleadingly shown
  as "in 1 h"; an overdue run is honestly labelled "overdue".
- **Storage & inventory:** file count/size of the charts share and the quarantine.

The page refreshes automatically (default: 15 s after the previous check
finishes). Requests from the same browser tab do not overlap.
Initial loading shows a dark progress card with an explanation and elapsed
time instead of a blank view; the status dot is amber while checking.
Live text for each check group shows **waiting → checking → checked**, together
with the completed-group count. Messages come from actual collection, not an
animation timer. **Checked** means finished, not necessarily reachable or
healthy; the subsequent status tiles show the outcome.
Containers, slskd, Lidarr, external sources, storage and in-progress data are
checked as independent groups in parallel. Individual WAN checks may still
take time. Status collection does not block the web server's event loop.
After two minutes the browser aborts the request, displays an error and retries.
Existing data stays visible if a refresh fails, with a red refresh indicator.
The UI uses the authenticated NDJSON stream `/api/status/stream`;
`/api/status` remains compatible as a complete JSON response. Reverse proxies
must not buffer streaming responses, or intermediate messages will arrive late.

The dashboard is a **pure status monitor**: it shows state, connections and run
stats, nothing more. The source finder and the Energy-channel browser that used
to live here moved to the sibling service **[`charts-config`](../charts-config)**
(own web UI on port 5058). The dashboard still renders a **charts-config tile**
in the monitoring zone so you can see at a glance whether that service is up.

## Where the data comes from

- **Container state:** read-only through the `charts-docker-proxy` (`inspect`),
  **not** directly via the Docker socket.
- **slskd / Lidarr:** direct API query (`/api/v0/server` and `system/status`).
- **External live checks:** cheap pings against ListenBrainz, Deezer, Last.fm,
  optional Apple Music Charts, iTunes, Pushover and FLASHBACK FM – cached (default 120 s, decoupled from the
  15 s poll). ListenBrainz/Deezer/Last.fm/Apple Music **heal** a stored `error` of the related
  service: if the source is live-reachable, the service tile turns **yellow**
  ("running again") instead of hard **red**. FLASHBACK FM is checked via its
  GraphQL LastPlayed query and heals `charts-flashback` the same way; a dead
  persisted-query hash turns the tile red (signal: refresh `FLASHBACK_HASH`),
  without a hash it stays grey. iTunes (covers) and Pushover are info-only and
  heal **no** service red. Pushover now checks its credentials with a real
  `validate` call (consumes no message budget) instead of only showing a
  configured flag. Last.fm needs an API key – without one the tile stays grey
  (not red).
  This live display does not retroactively make the failed run successful:
  the service must complete another successful run to update its stored run
  status and allow the corresponding watchdog all-clear.
- **Run stats:** each charts service writes a small JSON file to
  `state/.charts-status/<service>.json` at the end of a run. The dashboard only
  reads these files – no log parsing, no runtime coupling to the services.

## Login

The dashboard has its **own** login, separate from charts-songrequest (it shows
internal state):

- `DASHBOARD_USERNAME` (default `admin`) + `DASHBOARD_PASSWORD`.
- If `DASHBOARD_PASSWORD` is empty, it falls back to the shared
  `APP_USERS`/`APP_PASSWORD`.

Without a valid login the service refuses to start (the page may be exposed).

## Configuration (central `.env`)

| Variable | Default | Purpose |
| --- | --- | --- |
| `DASHBOARD_PORT` | `5057` | host port of the web UI |
| `DASHBOARD_REFRESH_SECONDS` | `15` | auto-refresh interval |
| `CHARTS_LANG` | – (empty = English) | language for the UI **and** logs (`de`/`fr` available) – one stack-wide switch, no in-UI toggle |
| `DASHBOARD_DONATE` | `1` | discreet donate footer (PayPal/Revolut); `0`/`false`/`no` hides it |
| `DASHBOARD_USERNAME` | `admin` | dashboard username |
| `DASHBOARD_PASSWORD` | – | password (empty = fall back to `APP_USERS`) |
| `SLSKD_API_KEY` | – | for slskd status (required in the stack) |
| `LIDARR_URL` / `LIDARR_API_KEY` | – | optional, for the Lidarr check |
| `LASTFM_API_KEY` | – | optional, for the Last.fm live check (empty = tile grey) |
| `APPLE_CHARTS_ENABLED` | `0` | Monitor Apple Music charts; does not itself enable a sync feed |
| `APPLE_CHARTS_COUNTRY` | `ch` | Country to monitor; match the desired Apple feed |
| `PUSHOVER_TOKEN` / `PUSHOVER_USER` | – | optional, for the Pushover `validate` check |
| `ENERGY_ENABLED` | `0` | existing charts-energy flag – `0` mutes the Energy (NRJ) tile ("not in use") instead of pinging it |
| `MB_ENABLED` | `1` | existing stack-wide flag – `0` mutes the MusicBrainz tile ("not in use") instead of pinging it |
| `DASHBOARD_EXTERNAL_TTL` | `120` | cache TTL of the external live checks (seconds) |
| `WATCH_CONTAINERS` | all charts services | which containers are shown – services **without** a status file (e.g. `charts-watchdog`, `charts-dashboard`) only appear if listed here |

## Access

On the LAN directly via `http://<host>:5057`. For external access put it behind a
reverse proxy (e.g. `status.your-domain.tld` → `http://<host>:5057`, no WebSocket
needed) and use **HTTPS** – the login uses a session cookie.

## Security

- Runs as an **unprivileged user** (youruser, `PUID:PGID`), **not** as root.
- **No** direct Docker socket access: container states are queried **read-only**
  only through the `charts-docker-proxy`
  (`DOCKER_HOST=unix:///run/docker-proxy/docker.sock`). The proxy only allows read
  requests – starting/stopping/exec of containers is blocked.
- The proxy has no network or TCP listener. Only proxy, dashboard and watchdog
  share the socket volume, mounted read-only in the clients. The socket has
  mode `0660` and group `PGID` (default 100). The dashboard retains its application
  network. Inspect responses may contain secrets; both monitoring clients remain
  trusted API readers. Build and test the new proxy image before switching, then
  recreate all three services.
- Mounts Charts/Music **read-only**.

## Language & donations

- The dashboard follows the stack-wide `CHARTS_LANG` (empty = English; `de`/`fr`
  available). One switch for the whole stack, no in-UI toggle – change the
  language by editing the `.env` and restarting the container (no rebuild; the
  language files come read-only from the `/lang` mount).
- A discreet **donate footer** (PayPal/Revolut) is on by default and can be
  turned off with `DASHBOARD_DONATE=0`.
- Note: the two donate URLs live in **two** places – the footer in
  `app/static/index.html` (via `_DONATE_FOOTER` in `app/main.py`) and
  `.github/FUNDING.yml` (GitHub reads that file statically). They are
  **intentionally independent** – if a handle changes, update both.
