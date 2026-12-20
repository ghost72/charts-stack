> 🇬🇧 English version. Deutsche Version: [README.md](README.md)

# charts-digest

Sends a daily **Pushover summary** of the songs sorted into the library in the
last 24 h – grouped by source (current charts, Swiss Music, FLASHBACK FM,
Energy, manually requested …).

A pure notification/report service of the `charts-*` family (like
[`charts-watchdog`](../charts-watchdog) and [`charts-dashboard`](../charts-dashboard)) –
it touches **no** audio files and downloads nothing.

## How it works

```
charts-import  ──writes one line per sorted-in song──►  .charts-imported-log.jsonl
                                                                │
charts-digest  ──reads log, filters to 24 h, groups────────────┘
      │
      ▼
  Pushover: "🎉 N new songs in your library" (by source)
```

1. `charts-import` writes one line to the import log
   (`.charts-imported-log.jsonl` in the state folder) for **every** sorted-in
   song: `{ts, source, artist, title}`. Successful YouTube imports also include
   `youtube_mode` (`manual` or `automatic`).
2. `charts-digest` waits until the target time (default **09:00**), reads the
   log, filters to the look-back window (default **24 h** = yesterday) and
   groups the songs by source.
3. It sends a formatted Pushover message with an emoji per source. If nothing
   is new, it stays silent by default (no "0 songs" spam).
4. Afterwards the log is rewritten compactly (entries older than
   `LOG_RETENTION_DAYS` are dropped) so it does not grow unbounded.

**Trustworthy data basis:** the service does **not** guess from file timestamps
(mtime) or titles – it uses only what `charts-import` actually recorded on
import (correct source, canonical name). Later retagging/cover backfill
therefore does not distort the summary.

## Trigger manually (any time)

Independently of the daily schedule, the summary can be triggered immediately
(sends an honest reply even with 0 new songs):

```bash
docker exec charts-digest python -m app.main --now
```

## Pushover message layout

When attributable YouTube imports occur in the look-back window, two totals
precede the song details: **YouTube manual: N** and **YouTube automatic: N**,
including `0` for the other mode. These count successful imports, not downloads,
attempts or quarantined files. As before, artist/title pairs are counted once
within each origin group; mode totals add these group counts.
Existing origin groups and their counting stay intact.
Both totals remain visible when song details are shortened.

The updated `charts-import` records the mode from the manifest. Legacy records
with precisely `source=youtube` remain manual. Older combined sources without
the mode field are **not** retrospectively classified as automatic: playlist
and channel names can themselves contain `+youtube`. Update **Import and Digest**
for complete future totals; Download and Songrequest require no changes.
Existing logs are not rewritten. Invalid mode fields produce a warning and are
excluded from the mode totals.

Download, import and digest use identical readable origin labels, such as
**FLASHBACK FM + Weihnachten-Pop**. This means both lists requested the same
song, not that the playlists were merged. Supplied Energy channel labels are
preserved; a song from several channels appears once with every name. Legacy
records without channel origins remain **Energy**. The heading counts **origin
groups**, not independent providers; combined sources form a separate group.
Stored source records are not rewritten and completed playlist membership is
not claimed.

When present, the source overview is separated from the period and count by a
blank line.

Scene names from the import log are preserved, such as **🎸 Mundart-Pop**.
A song shared by multiple scenes appears once under the combined source.
Special characters in these names are escaped for HTML. Existing older logs
are not rewritten.
Earlier `Mundart:` sources also use a guitar and omit the fixed prefix.
Single old `Mundart:` and new `Playlist:` sources with the same scene name
are grouped in the report, with duplicate songs counted once in that group.
Combined sources remain separate groups; the import log is not changed for this.
The legacy technical source `.charts-scene-missing` displays as
**🎸 Scene top tracks** without inventing a missing scene assignment.
The main `mundart` source keeps its Swiss flag.

The first lines of the message are an **overview** with every source and its song count, largest first, one source per line (e.g. `⚡ Energy · 59`, `🙋 Manually requested · 12`, `📤 Manual upload · 8`; no separator line, a blank line precedes the first source block). Overview layout (same rule in every service): with one item it is omitted (the block below carries the numbers), with two items it is one line joined with ` · `, with three or more it is one item per line. So no source is lost even when the detail list below is shortened. Groups that no longer fit are summarised in the final "… and N more" line instead of being dropped silently. `DIGEST_MAX_PER_SOURCE` keeps its meaning (per-source cap with its own note). The text always fits Pushover's 1024-character limit (measured the way Pushover receives it, HTML-escaped). If the list is too long, it is cut only between whole entries and closes with one explicit "… and N more" line; the header and the overview line are never cut.

If many long origin names make the full overview exceed 360 characters, the compact Digest overview still shows **one origin per line** (emoji and count), rather than squeezing everything into a single line that wraps on a phone.

## Configuration (central `.env`)

| Variable | Default | Meaning |
|----------|---------|---------|
| `DIGEST_HOUR` | `9` | Hour (local time) of the daily message. |
| `DIGEST_MINUTE` | `0` | Minute of the daily message. |
| `DIGEST_WINDOW_HOURS` | `24` | Look-back window in hours (24 = since yesterday same time). |
| `DIGEST_MAX_PER_SOURCE` | `100` | Safety cap per source; the real limit is Pushover's 1024-char message size (long titles are shortened at the end). Rest shown as "… and N more". |
| `DIGEST_NOTIFY_WHEN_EMPTY` | `0` | Send a message even with 0 new songs (`1`) or stay silent (`0`). |
| `DIGEST_LOG_RETENTION_DAYS` | `7` | Import-log entries older than this many days are dropped on each run. |
| `DIGEST_RUN_ON_START` | `0` | Send a summary immediately on container start (for testing only). |
| `PUSHOVER_TOKEN` / `PUSHOVER_USER` | – | Pushover access (without it the service stays silent, log only). |
| `PUSHOVER_DEVICE_DIGEST` | – | Central `.env` device recipients, comma-separated. Empty = no notification. No global fallback; device validation must succeed. |
| `PUSHOVER_SOUND` | `magic` | Notification sound for the daily summary. Valid Pushover sounds: `pushover, magic, cosmic, intermission, bike, bugle, cashregister, classical, falling, gamelan, incoming, mechanical, pianobar, siren, spacealarm, tugboat, alien, climb, persistent, echo, updown, none` (= silent), `vibrate`. Empty = account default. Overridable via `PUSHOVER_SOUND_DIGEST` in `compose.yml`. |

> **Setting up Pushover (optional).** Notifications are entirely optional —
> without `PUSHOVER_TOKEN`/`PUSHOVER_USER` the service keeps running silently
> (log only). If you want them, you need **two** values from your Pushover
> account ([pushover.net](https://pushover.net)):
> 1. `PUSHOVER_USER` — your personal **user key** (shown at the top of the
>    dashboard after login).
> 2. `PUSHOVER_TOKEN` — the **API token of your own Application**, created once
>    via "Create an Application/API Token".
>
> The **sender name** shown on your phone is the **name of that Application** —
> changeable only in the Pushover web UI (edit the Application), not via any
> variable in this repo. Rename the app and new messages arrive under the new
> name; already-delivered ones keep the old. **Tip:** name the Application
> `charts-stack` when you create it.

## Container

| Container | Purpose |
|-----------|---------|
| `charts-digest` | Scheduler loop: waits until the target time, sends the summary. No web server. |

Reuses the same copied building blocks as the sibling services
(`notify.py`/`status.py`) – no runtime dependency.

## Data & paths

| Host path | Purpose |
|-----------|---------|
| `charts-stack/state` | Import log (`.charts-imported-log.jsonl`) + status (`.charts-status/`) |

**No** music folder is mounted – the service only reads the log.

## Operation

```bash
docker compose up -d --build charts-digest   # build + start
docker logs -f charts-digest                  # watch scheduler/runs
docker exec charts-digest python -m app.main --now   # send immediately
```

The service appears on the **charts-dashboard** in the monitoring zone (status,
last run, next scheduled run, cumulative summaries).

A failed daily run does **not** consume the day's slot: the once-per-day gate is
stamped only on a genuine success, so a run that failed (e.g. a Pushover/network
error) is retried at the next poll the same day instead of being silently lost
until tomorrow. On a failed run a Pushover alert is sent as well — the watchdog
only sees container state, not a failed run inside a still-running container.

## Legal note

Pure notification service – it neither downloads nor modifies content. See the
main [README](../README.md) for the legal framework of the whole stack.
