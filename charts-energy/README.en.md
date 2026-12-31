> 🇬🇧 English version. Deutsche Version: [README.md](README.md)

# charts-energy

The global charts-config notification mode can also mute Energy errors; see
[stack Pushover settings](../README.md#pushover-getrennte-empfänger--separate-recipients).

Global song mappings from [charts-config](../charts-config) apply to OWN and
LIBRARY matching; FEED tracks are matched by charts-sync. Invalid targets fall
back to normal matching.

Library matching distinguishes explicitly bracketed remixes from the original
and other remixes; other spellings are not reliably covered.

Set `PUSHOVER_DEVICE_ENERGY` in the central `.env` to comma-separated account
device names. Empty means no notification; there is no global fallback.
Device validation must succeed before delivery.

Polls the Swiss **NRJ / energy.ch** webradio channels for their currently
playing track (via the Icecast **ICY** in-stream metadata on the Infomaniak
stream hosts), accumulates the observed spins, matches them against your library
and feeds the missing ones into the existing
[`charts-download`](../charts-download) pipeline – same mechanics as
[`charts-hitparade`](../charts-hitparade), just a different source.

There is **no** usable JSON API; the ICY metadata block is the only path.
The service ships
**disabled by default** (`ENERGY_ENABLED=0`, empty channel list) so a fresh
clone never polls Icecast unexpectedly.

---

## Energy Xmas for genre playlists

Optionally, `charts-sync` can use tracks observed on Energy Xmas as a genre
playlist source. This requires updated versions of both `charts-config` and
`charts-sync`, an enabled Energy service, and a writable shared `CHARTS_DIR`.

1. Set `ENERGY_ENABLED=1`. Add this entry to the **existing** channel JSON
   list; keep all existing channels and use the necessary JSON commas:

   ```json
   {"slug":"energyxmas","mode":"feed","theme":"genre-xmas","enabled":true}
   ```

   If `ENERGY_CHANNELS_FILE` is set, that file takes precedence. With the
   supplied Compose mount, `/config/energy-channels.json` corresponds to
   `charts-energy/energy-channels.json` on the host. Otherwise add the entry
   to the existing `ENERGY_CHANNELS` JSON list in the central `.env`. Never
   copy examples over existing files.
2. From the project directory, if using the mounted channel file, validate
   the JSON and recreate the Energy container only after validation succeeds:

   ```bash
   docker compose run --rm --no-deps --entrypoint python charts-energy -m json.tool /config/energy-channels.json > /dev/null && echo "JSON valid"
   ```

   ```bash
   docker compose up -d --force-recreate --no-deps charts-energy
   ```

   Also recreate the container after changing `ENERGY_CHANNELS`. Other channels
   and persistent data remain in place.
3. In charts-config, create or edit a **Genre playlist**, add `Energy Xmas` as
   a source and save. Configuring the feed alone does not add it to a playlist.

Check from the project directory:

```bash
docker compose logs --since 30m --tail 200 charts-energy
docker compose logs --since 30m --tail 200 charts-sync
```

Energy collects only observed radio tracks, not a complete catalogue or separate
Christmas Pop/Rock/Classical channels. The handoff file
`state/.charts-energy-feed-genre-xmas.json` appears only when an Energy run
writes tracks for that theme after a successful poll. Non-empty feeds refresh
on every poll independently of library/year matching; feed-only matching skips
the library scan. Polling and ICY requests can still take time. Config only saves source
rules; it neither fetches a radio feed nor creates an empty substitute. With
zero observed tracks, an existing handoff is preserved and no new one is
invented. A start with the expected channel count does not prove a successful
Xmas fetch. If the feed is missing, empty, invalid or older than
`ENERGY_FEED_MAX_AGE_HOURS` (default 48 hours), Sync reports an error, preserves
an existing mixed playlist, does not create a new one and produces no new
download requests for that rule in that run. Other successful rules continue.
For empty feeds or stream problems, inspect Energy logs and the next Sync run.
Following a successful download and import, missing tracks can appear in the
M3U on a subsequent sync.
The **first** non-empty publication of a theme requests Sync through the shared
`RESYNC_SIGNAL` (default `.resync-requested` in `CHARTS_DIR`). Energy and Sync must
see the same signal file. Routine polls do not request full Sync scans. New
signals arriving during a Sync run survive for its next run; the current scan
is not interrupted.
A subsequent library failure still reports an Energy error even if the feed
was written successfully.

### Polling and matching run separately

The polling thread owns state and feeds. One additional worker serializes
library matching, own playlists and liveness checks. No new job is queued while
it is busy. Polling continues; its own ICY network requests can still delay it,
but long library scans and MusicBrainz lookups no longer block it.
An explicitly empty first `StreamTitle` triggers a separate background read
for any active channel, with at most one per channel. It waits up to five
minutes for a later title (an ongoing read can take up to the read timeout
longer) without holding up other channels, consuming stream
bandwidth while waiting. The polling thread collects the result on its next
pass and remains the only writer of state and feeds.
An empty metadata block also starts the bounded background read. A title with
an unambiguous broadcast timestamp older than one hour is not saved as a
current observation: the log warns and the background reader waits for fresh
data. Missing or ambiguous timestamps retain the existing title/deduplication
behaviour. A frozen upstream station cannot be repaired locally; titles are
never invented or taken from a different station.

Source alerts show readable station names, slugs and the last newly recorded
time. An accepted Energy error push sets `error_notification_owner` in its
status; the updated Watchdog does not duplicate that status alert. Container
and connection alerts remain active. If the Energy push fails, Watchdog status
monitoring remains the fallback. Update both services. Messages stay within
Pushover's size limit.

The worker reads a state snapshot and never republishes feeds. New Library/OWN
observations enter the next match pass; feeds are available after the poll.
Health/status writers do not run concurrently. Push counts describe the match
snapshot and can be older than the live feed. Liveness may wait until the
current match completes. Poll write failures are logged and propagated rather
than reported as successfully persisted spins.

## Three integration modes per channel

Energy Xmas can optionally supply a genre playlist using FEED mode and the
`genre-xmas` theme. Add the channel to the existing list without replacing it;
select the source separately in charts-config. Only observed radio tracks are
collected.

- **OWN (own playlist)** – e.g. Pop/Hits/Love: charts-energy writes its own
  `energy-<slug>.m3u` + `missing-energy-<slug>.txt`, exactly like hitparade. The
  playlist name **must** sit in the reserved `energy-*.m3u` namespace (names are
  lowercased/normalized; any non-`energy-` name is refused). That way an OWN
  channel can never collide with a curated charts-sync playlist. Two writers
  never target the same `.m3u` (nor the same missing file). To write into an
  existing/shared playlist always use `feed`, never `own`.
  Existing OWN M3Us can individually opt in to stable artist separation under
  **Artists & scenes → Artist mixing** in charts-config. It is off by default
  and applies on the next successful Energy match; feed and library modes are
  unchanged.
- **FEED (into an existing theme)** – e.g. Mundart: charts-energy writes **no**
  playlist of its own but a **handoff file per theme**
  (`.charts-energy-feed-<theme>.json`). [`charts-sync`](../charts-sync) reads it
  as an additional feed of an existing theme – so there stays **exactly one**
  `mundart.m3u` (written by charts-sync). Energy tracks are deduped there against
  the Deezer/Last.fm sources and merged **after** them (position priority stays
  with the curated charts).
- **LIBRARY (download-only, no playlist)** – e.g. decades (80s/90s):
  charts-energy writes **no** `.m3u`; like [`charts-flashback`](../charts-flashback)
  it only tops up the **shared library**: per run a shared missing file
  (`missing-energy-library.txt`, fetched by charts-download) and – for each
  **missing** song – a release year into the **shared year map**
  (`.charts-flashback-years.json`, read by charts-import). The year never
  appears in the path/filename, only as a tag – so the song shows up in the
  right decade via the **Navidrome Smart Playlists (NSP)**. The **decade** is
  reliable (from the slug `energy80s` → 1980s + clamp); the exact year is best
  effort via MusicBrainz.
  Missing songs are deduplicated across channels and interleaved by channel
  before writing the shared file, rather than putting an entire channel ahead
  of the next. With observations from every active library channel, a match
  with no missing tracks clears the old missing list; unobserved channels are
  not treated as proof that the backlog is clear.
  - **Library match tolerates a trailing `(subtitle)`** (match-key only): the
    on-disk title may carry a descriptive parenthetical the radio stream drops,
    so a short stream title still matches an owned file whose canonical title
    has a subtitle – e.g. the stream's *"Against All Odds"* matches the owned
    *"Against All Odds (Take a Look at Me Now)"*. Numeric/part tails like
    `(Part 2)` stay distinct and are **not** folded.

## How the data is fetched (no headless browser, no API)

Per channel the Infomaniak stream is opened with the header `Icy-MetaData: 1`,
one metadata block is read and the connection is closed. An empty
`StreamTitle` triggers the bounded background read described above. The
`StreamTitle` is split into artist/title on **U+02D7 `˗`** (MODIFIER LETTER
MINUS SIGN, **not** the ASCII hyphen); only `type=music` entries are kept (ads/
jingles dropped). Dedupe per spin is by `startedAt`+`plId`. The ICY read uses
the stdlib (`http.client`/`ssl`, normal TLS verification) – **no** new
dependency.

A missed/empty block (between two songs, a metadata-less host) is a quiet
`None`; a transient read error produces a WARN line. A channel that stops
producing can trigger a service error at the health threshold.

## Discover channels

```bash
docker compose run --rm charts-energy python -m app.discover          # list
docker compose run --rm charts-energy python -m app.discover --probe energypop
```

`--list` prints the confirmed slugs (display | slug | genre); `--probe <slug>`
checks a guessed slug (HTTP 200 + an `icy-name` header ⇒ a real channel).
Both the CLI probe and daily liveness check read only the HTTP headers and
immediately close the stream without reading audio. A normal, fully buffered
GET against a continuous radio stream would indefinitely block that probe;
a read timeout only limits pauses between incoming data chunks. The probe
therefore remains restricted to HTTP headers.

> **Honest limitation (liveness re-check, G2):** the daily liveness check
> (`ENERGY_LIVENESS_*`) only re-validates the **already-known** slugs from
> `discover.py::CONFIRMED_CHANNELS` and surfaces their state as a live/offline
> badge in charts-config. It **cannot** auto-discover brand-new Energy channels
> – the energy.ch directory is JS-rendered. A genuinely new channel must still
> be added **by hand** in `CONFIRMED_CHANNELS` (and the charts-config mirror).
> There is deliberately no speculative "slug guesser". The alarm only fires for
> a channel that WAS live and has stayed gone past the threshold.

## Pushover message layout

The normal Energy status is sent **at most once per 24 hours**, at the first
eligible match after the interval, not at a fixed time. The first match after
installing this rule may send immediately. The time of successful delivery is
stored in `CHARTS_DIR/.charts-energy-notify-time` and survives restarts.
Delivery counts as successful when Pushover accepts at least one device;
problems with other devices are logged. If none succeeds, the next match
retries. An unreadable timestamp suspends normal status notifications and logs
an error; if saving after delivery fails, the limit remains in memory only until
restart.

Matching, missing lists and dashboard updates continue at their configured
interval; a changed missing count does not trigger an extra status message.
Error and recovery notifications keep their existing separate rules and are
not suppressed by the 24-hour limit.

Direct OWN/LIBRARY download lists carry per-song channel names in
`#ENERGY_CHANNELS:` JSON comments. LIBRARY keeps its shared queue, ordering,
deduplication and year map; a song observed in several channels retains all names
without extra downloads. Download, import and digest display these origins
consistently. Older transfers/import logs get no invented channel assignment.
FEED retains its existing thematic route through named sync playlists.

The overview shows the number of enabled channels: feed channels with name,
theme and count of entries read from the radio stream, own channels, and a
grouped list of library channels. Library and own playlists retain their match totals, followed by
missing songs. Channels with zero observed tracks are included; zero alone does
not establish that a channel is offline. Many or long names may be truncated
with "…". The message stays within Pushover's
1024-character limit (HTML-escaped). Song lists are cut only between whole
entries; omitted missing tracks are reported in an "… and N more" line.

The feed count is stored stream entries per channel; a song may occur more
than once. It is not a download count or the deduplicated count in a combined
theme handoff. A feed does not confirm that charts-sync consumed it
or added it to a playlist. Themes such as `mundart` and
`charts` are Energy handoffs; Apple and Deezer appear in the source overview
of the respective charts-sync message. Feed-only runs do not claim a
library match. The library missing count is a current library-match snapshot,
not the number of active transfers. It may rise as channels observe new tracks and
fall only after a later match sees the imported files.

In **library mode**, repeated spins of the same normalized artist/title across
channels are counted and written to the shared missing file only once. The
"N more" tail counts only omitted missing songs; already-present library songs
do not inflate the download backlog.

## Configuration (central `.env`)

| Variable | Default | Purpose |
| --- | --- | --- |
| `ENERGY_ENABLED` | `0` (**off**) | On/off switch. `false` = pause the service: the container keeps running, no polling/playlist – status **`idle`** (grey in the dashboard, **not** an error). Tolerant parser (`true`/`1`/`yes`/`on` resp. `false`/`0`/`no`/`off`). |
| `ENERGY_CHANNELS` | *(empty)* | Channel list as **JSON** (single line). Each entry: `slug`, optional `title`, `enabled`, `mode` (`own`/`feed`/`library`), for `own` optional `playlist`/`missing` (namespace `energy-*.m3u`), for `feed` the `theme`, for `library` optional `decade` (overrides the slug decade). |
| `ENERGY_CHANNELS_FILE` | *(empty)* | Path to a multi-line JSON file – takes priority over `ENERGY_CHANNELS`. |
| `ENERGY_POLL_SECONDS` | `90` | Poll interval per channel (60–120 s recommended). |
| `ENERGY_MATCH_INTERVAL_MINUTES` | `30` | How often matching + output runs (expensive library scan, hence decoupled from the poll). |
| `RESYNC_SIGNAL` | `CHARTS_DIR/.resync-requested` | Shared charts-sync request on the first non-empty theme feed; Energy/Sync must point to the same file. Routine polls do not set it. |
| `ENERGY_TRACK_RETENTION_DAYS` | `30` | Spins older than X days fall out of the buffer. |
| `ENERGY_MAX_TRACKS_PER_CHANNEL` | `500` | Per-channel cap (keep the newest). |
| `MATCH_THRESHOLD` | `87` | match threshold (like charts-sync). |
| `ARTIST_MIN_SCORE` | `60` | artist minimum score. |
| `IGNORE_COMPILATIONS` | `1` | Ignore compilation tracks when matching. A presence guard still suppresses a re-download (library AND own mode) whenever a copy already exists under `<Artist>/`, even inside a compilation-named folder (`Greatest Hits`) or a Lidarr `(YYYY)` album. The year-folder exception applies only to `Greatest Hits`; genuine samplers (`Various Artists`, `Bravo Hits`, etc.) stay filtered even with a year. Equal match scores prefer the non-compilation release, then an artist album with a year, including with `0`. Existing music files are preserved; own playlists switch to the newly selected path on the next matching run. |
| `MB_ENABLED` | `1` | **library mode:** MusicBrainz year resolution on/off (for the decade NSPs). |
| `MB_USER_AGENT_ENERGY` | `charts-energy/1.0 (self-hosted)` | User-Agent for the MusicBrainz lookup (MB requires a meaningful UA). |
| `MB_RATE_SLEEP` | `1.1` | Sleep (s) before each MB request (~1 req/s, polite to MusicBrainz). |
| `MB_SCORE_MIN` | `90` | Minimum MB recording score for a hit to count. |
| `ENERGY_LIBRARY_MISSING_FILE` | `missing-energy-library.txt` | **library mode:** ONE shared missing file for all library channels. Append it to `MISSING_FILES`. |
| `ENERGY_DEAD_RUNS_THRESHOLD` | `48` | **Source-health (G1):** a previously producing channel counts as dead after this many runs with no new spin (~30 min/run → 48 ≈ 24 h of silence). |
| `ENERGY_CANARY_DEAD_RUNS_THRESHOLD` | `4` | **Source-health (G1):** format canary – fires when this many runs in a row produce **no** valid spin from any active channel (≈ 2 h → a separator/type break in the ICY feed). |
| `ENERGY_LIVENESS_INTERVAL_HOURS` | `24` | **Liveness (G2):** interval (h) of the daily re-probe of the known channel list. |
| `ENERGY_LIVENESS_ON_START` | `1` | **Liveness (G2):** additionally probe once at start (`0` = off). |
| `ENERGY_LIVENESS_DEAD_PROBES_THRESHOLD` | `3` | **Liveness (G2):** alarm after this many consecutive dead probes of a channel that was once live (3 daily probes ≈ 3 days gone). |
| `ENERGY_HEALTH_FILE` | `.charts-energy-health.json` | Sidecar health file (detector bookkeeping, **not** the dashboard payload) in `CHARTS_DIR`, loaded fail-open. |
| `PUSHOVER_SOUND` | `falling` | Notification sound for this service. Empty = account default. |

> Each `library` channel may carry an optional `decade` override in the JSON
> (e.g. `"decade":"1980"`); without it the decade is derived from the slug
> `energy80s` → `1980`. A non-decade slug (e.g. `energypop`) yields "no decade":
> then only the MusicBrainz year, otherwise no year tag at all.

The state (`.charts-energy-state.json`) and the FEED handoff files
(`.charts-energy-feed-<theme>.json`) live in `CHARTS_DIR`.

## Turning it on

Set `ENERGY_ENABLED=1` and add a channel list. Two examples:

**Mundart top-up (FEED) – fills the existing `mundart.m3u`:**

```dotenv
ENERGY_CHANNELS=[{"slug":"energymadeinswitzerland","mode":"feed","theme":"mundart","enabled":true}]
```

> Note: the Swiss channel is **"Energy Made In Switzerland"**
> (`energymadeinswitzerland`) – there is no channel literally named "Mundart".
> It is slightly broader than pure Mundart (also Swiss acts in other languages),
> which makes it well suited to **top up** the Deezer Mundart list.

**Pop as its own playlist (OWN):**

```dotenv
ENERGY_CHANNELS=[{"slug":"energypop","title":"Energy Pop 🎶","mode":"own","playlist":"energy-pop.m3u","enabled":true}]
```

For an **OWN** channel, append its generated missing file to `MISSING_FILES`
(one line in the `.env`) so charts-download fetches it:

```dotenv
MISSING_FILES=/charts/missing.txt;/charts/missing-energy-pop.txt
```

> The shipped `MISSING_FILES` default stays `"/charts/missing.txt"`. FEED
> channels produce **no** `missing-energy-*` file of their own – their missing
> songs go into the theme's missing file (e.g. `missing-mundart.txt`, written by
> charts-sync).

### Decades (80s/90s) – download-only via LIBRARY

Decades no longer need a playlist of their own: the decade channels run in
**LIBRARY** mode, top up the shared library and get a release year per song (as
a tag, **not** in the file/folder name). The decade display is handled by the
**Navidrome Smart Playlists**, which filter by year. Just append the one shared
library missing file to `MISSING_FILES`:

```dotenv
# Decades (download-only -> NSP, no playlist).
ENERGY_CHANNELS=[{"slug":"energy80s","mode":"library","enabled":true},{"slug":"energy90s","mode":"library","enabled":true}]
MISSING_FILES=/charts/missing.txt;/charts/missing-energy-library.txt
```

> The **decade** is reliable (from the slug + clamp); the exact year is best
> effort via MusicBrainz – which is exactly what the decade NSP needs. A
> per-channel `decade` override is possible (e.g. `"decade":"1980"`).

### Combined config (several channels, all modes at once)

The modes mix freely – all in **one** `ENERGY_CHANNELS` line. A realistic
example: Mundart **and** Hits each as `feed` into the existing playlists
`mundart.m3u`/`charts.m3u`, the decades as `library`:

```dotenv
ENERGY_ENABLED=1
ENERGY_CHANNELS=[{"slug":"energymadeinswitzerland","mode":"feed","theme":"mundart","enabled":true},{"slug":"energyhits","mode":"feed","theme":"charts","enabled":true},{"slug":"energy80s","mode":"library","enabled":true},{"slug":"energy90s","mode":"library","enabled":true}]
# library channels need the shared missing file in MISSING_FILES:
MISSING_FILES=/charts/missing.txt;/charts/missing-mundart.txt;/charts/missing-energy-library.txt
```

For every `feed` theme the **other side** in `charts-sync/charts.json` must
carry the same `theme` value (see `charts-sync/charts.json.example`): in the
`mundart.m3u` block `{ "service": "energy", "theme": "mundart" }`, in the
`charts.m3u` block `{ "service": "energy", "theme": "charts" }`. Producer
(`.env`) and consumer (`charts.json`) must be **byte-identical** on the `theme`
– a typo looks like "Energy contributed nothing," not like an error.

### Config from a file instead of env (recommended for several channels)

Instead of the single-line `ENERGY_CHANNELS` variable, the channel list can be
loaded from a readable, multi-line file – the exact analogue of `CHARTS_FILE`
for charts-sync. Set `ENERGY_CHANNELS_FILE=/config/energy-channels.json` in your
`.env` and create `charts-energy/energy-channels.json` (template:
[`energy-channels.json.example`](energy-channels.json.example)). The file is
mounted read-only to `/config/energy-channels.json` and takes **priority** over
the single-line `ENERGY_CHANNELS`. Priority: `ENERGY_CHANNELS_FILE` >
`ENERGY_CHANNELS` > default (empty). This is the recommended route when you
configure several channels.

## Monitoring

Missed ICY reads are transient (one WARN line, carry on). Only when the
**match/output run** itself throws does the service report `status=error`
(dashboard tile red + Pushover). Disabled = `idle` (grey tile).
