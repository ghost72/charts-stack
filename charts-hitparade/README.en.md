> 🇬🇧 English version. Deutsche Version: [README.md](README.md)

# charts-hitparade

Global song mappings from [charts-config](../charts-config) take precedence
on the next playlist match; invalid targets fall back to normal matching.

Library matching distinguishes bracketed remixes from the original; see the
[Sync README](../charts-sync/README.en.md) for details.

Set `PUSHOVER_DEVICE_HITPARADE` in the central `.env` to comma-separated account
device names. Empty means no notification; there is no global fallback.
Device validation must succeed before delivery.

Fetches the **official Swiss charts** from [hitparade.ch](https://hitparade.ch)
weekly (Sundays) – the singles Top 100 –, matches them against your library and
writes a `hitparade.m3u` playlist plus a `missing-hitparade.txt` list that
[`charts-download`](../charts-download) then fetches.

A fifth chart source next to [`charts-sync`](../charts-sync) (Deezer/Last.fm) –
same mechanics, just a different source: the official IFPI Switzerland chart.

---

## What it does

- **Sunday 20:00** by default (configurable via `HITPARADE_WEEKDAY`/`HITPARADE_HOUR`):
  fetches the current Top 100 from hitparade.ch.
- Matches each song against the library (same logic as charts-sync: fuzzy match,
  `IGNORE_COMPILATIONS`).
- **Hits** → `hitparade.m3u` (Navidrome playlist).
- **Missing** → `missing-hitparade.txt` → charts-download fetches the findable
  ones.

The playlist is a **snapshot of the current week** (exactly the 100 songs of the
week, rewritten every Sunday). Songs that drop out disappear from the playlist,
but the downloaded files stay in the library (findable via Navidrome "Recently
Added" and under the artist).

## How the data is fetched (no headless browser)

hitparade.ch serves the Top 100 as **HTML** – provided you send a real browser
`User-Agent` (without a UA you only get an empty placeholder). Each chart entry
is `<div class="chart_title"><a ...><b>ARTIST</b><br>TITLE</a></div>` in the
HTML; artist/title are read from there. A simple HTTP request is enough, **no**
headless browser, **no** API. The response is decoded using the HTTP charset;
httpx defaults to UTF-8 when none is declared. This preserves umlauts and
accents in UTF-8 responses.

### Why only the Top 100 (`singles`) and not the CH-Artist charts

hitparade.ch also has a "CH Artists" list (`singles-ch`). But that one is loaded
**via JavaScript/AJAX** – the HTML contains 0 songs. It is not retrievable with
the plain HTTP method (it would need a headless browser, which would needlessly
bloat the lean stack). That's acceptable: the currently successful Swiss acts
appear in the Top 100 anyway. `HITPARADE_CHARTS=singles-ch` is therefore not
recommended (would permanently report an error because 0 songs).

## Monitoring

With `RUN_ON_START=1`, a Sunday-night startup also requests the dated page for
the latest Sunday. HTTP 404 may mean that edition has not been published yet;
this remains a hypothesis until the source is checked later. The previous
week is not silently substituted as the current edition. A failed startup does
not consume the scheduled daily slot. The NAS schedule follows its existing
`.env`, not necessarily the 20:00 default. If the scheduled run also fails,
inspect its logs and the dated source page.

If hitparade.ch returns **0 songs** (page rebuilt/blocked), the service reports
`status=error` → the dashboard tile turns red/orange. If hitparade.ch is
temporarily **unreachable** (5xx/timeout), the run reports `idle` (not a scraper
defect, it recovers on its own). In **both** failure cases a Pushover message is
sent so a missed run is noticed — the watchdog only sees container state, not a
failed run inside a still-running container.

A failed run does **not** consume the day's scheduled slot: the weekly run-gate
is only stamped on a genuine success, so a run that hit a transient fetch error
(including a `RUN_ON_START` run right after a container restart) is retried at
the next scheduler check the same day instead of waiting a whole week.

This retry applies on the configured weekday **at or after the configured
time**. A failed early startup is not fetched again at every check before that
window. The stored run status changes only through an actual run or cache
resync; `next_run` is updated independently. The dashboard's HTTP probe is
separate (default cache 120 seconds): yellow means "source reachable, new run
pending", not "dated edition imported".

## Pushover message layout

Below the header an **overview** shows every chart with its present/missing counts (`Chart ✅n ⬇n`). Overview layout (same rule in every service): with one item it is omitted (the block below carries the numbers), with two items it is one line joined with ` · `, with three or more it is one item per line. With a single chart there is no overview: the chart's own block header (`89 present, 11 missing (of 100)`) is the only place with the numbers. So later charts stay visible even if the first chart has a long missing list. The failure alert is cut on its escaped length as well. The text always fits Pushover's 1024-character limit (measured the way Pushover receives it, HTML-escaped). If the list is too long, it is cut only between whole entries and closes with one explicit "… and N more" line; the header and the overview line are never cut.

## Configuration (central `.env`)

| Variable | Default | Purpose |
| --- | --- | --- |
| `HITPARADE_ENABLED` | `true` | On/off switch (`true`/`false`). `false` = pause the service: the container keeps running, no fetch, no playlist – status **`idle`** (grey in the dashboard, **not** an error). Tolerant parser (`true`/`1`/`yes`/`on` resp. `false`/`0`/`no`/`off`). |
| `HITPARADE_CHARTS` | `singles` | which charts (comma-separated) |
| `HITPARADE_WEEKDAY` | `6` | weekday (0=Mon … 6=Sun) |
| `HITPARADE_HOUR` / `HITPARADE_MINUTE` | `20` / `0` | run time |
| `HITPARADE_RESYNC_CHECK_SECONDS` | `60` | How often the loop checks between the Sunday runs whether `charts-import` triggered a **resync** (just a file check, cheap). When a signal is present and a hitparade-relevant song was imported, `hitparade.m3u` is re-rendered immediately from the cached chart (without re-fetching hitparade.ch; the Sunday run stays unchanged). The signal file `.hitparade-resync-requested` and the chart cache `.charts-hitparade-chart.json` live in `CHARTS_DIR`. |
| `MATCH_THRESHOLD` | `87` | match threshold (like charts-sync) |
| `ARTIST_MIN_SCORE` | `60` | artist minimum score |
| `IGNORE_COMPILATIONS` | `1` | ignore compilation tracks when matching |
| `PUSHOVER_SOUND` | `falling` | Notification sound for this service. Valid Pushover sounds: `pushover, magic, cosmic, intermission, bike, bugle, cashregister, classical, falling, gamelan, incoming, mechanical, pianobar, siren, spacealarm, tugboat, alien, climb, persistent, echo, updown, none` (= silent), `vibrate`. Empty = account default. Overridable via `PUSHOVER_SOUND_HITPARADE` in `compose.yml`. |

**Important:** `missing-hitparade.txt` must be in the `MISSING_FILES` variable of
the `.env` so charts-download fetches the missing songs (already pre-filled in
`.env.example`).

## Presence guard (no re-download of songs that only survive in compilations)

Before a song is written to `missing-hitparade.txt`, a **presence guard**
(`presence.py`, byte-identical across sync / energy / flashback / recommend /
hitparade) checks whether the song already exists anywhere under
`Music/<Artist>/` – regardless of album folder and **ignoring** the compilation
filter. If it does, the song still lands in the playlist (via the existing path)
but is not re-downloaded. The year-folder exception applies only to
`Greatest Hits`; `Various Artists` and `Bravo Hits` remain compilations even
with `(YYYY)` in their path. Equal match scores prefer the non-compilation
release, then an artist album with a year. This also applies with
`IGNORE_COMPILATIONS=0`. No files are deleted; the playlist link is selected
again on the next run/cached resync.

> A repo-root parity test (`tests/test_shared_helper_parity.py`) now enforces
> that these duplicated helpers (`presence.py`, `_title_key`, `_artist_key`,
> `_looks_like_compilation`, …) stay behaviourally identical across all
> services, so a future edit to one copy that drifts from the others fails the
> test.
