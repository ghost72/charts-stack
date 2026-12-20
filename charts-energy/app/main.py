"""
charts-energy - main service.

Polls the Swiss NRJ (energy.ch) webradio channels for their now-playing track
via the Icecast ICY in-stream metadata, accumulates the observed spins, matches
them against the library and feeds the missing ones into the existing
charts-download -> charts-import -> Navidrome pipeline.

Two decoupled cadences:
  - POLL (ENERGY_POLL_SECONDS, ~90 s): per enabled channel read an ICY block
    and accumulate into the state buffer. An empty title triggers a bounded
    background read without delaying the other channels.
  - MATCH (ENERGY_MATCH_INTERVAL_MINUTES, ~30 min): one library index build,
    then per channel either write an OWN playlist + missing file, or (FEED mode)
    write the per-theme handoff file charts-sync consumes.

Three integration modes per channel:
  - OWN:     energy-<slug>.m3u + missing-energy-<slug>.txt (like charts-hitparade).
  - FEED:    a per-theme handoff JSON; charts-sync reads it as an extra feed of
             an existing theme (so there stays exactly one mundart.m3u).
  - LIBRARY: download-only (NO .m3u), like charts-flashback: tops up the shared
             library and records a release year (shared year map) so the song
             shows up in the right decade via the Navidrome Smart Playlists.

When disabled (ENERGY_ENABLED=0) the container keeps running but does no
polling/matching/output and writes status "idle" (gray tile, not an error).
"""

import logging
import math
import os
import tempfile
import time
from concurrent.futures import Executor, Future, ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from itertools import zip_longest

from . import (config, discover, feed, health, icy, library, notify,
               notify_budget, playlist,
               playlist_library, presence, song_mappings, state, status)
from . import year as year_mod
from .i18n import t

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("charts-energy")
_last_status_sent = 0.0
_STATUS_NOTIFY_INTERVAL = 24 * 60 * 60


def poll_once(fallbacks: "_EmptyTitleReaders | None" = None) -> int:
    """
    One poll pass over all active channels: read the current ICY track per
    channel and accumulate it into the state buffer.

    Returns the number of NEW tracks added this pass. ICY misses are transient
    (logged once at WARNING) and never raise.
    """
    channels = config.active_channels()
    if not channels:
        return 0

    st = state.load()
    new_count = 0
    for channel in channels:
        try:
            if fallbacks is None:
                track = icy.read_now_playing(channel.slug)
            else:
                track = fallbacks.read(channel.slug)
        except icy.IcyReadError as e:
            # Transient per-channel miss (between songs / briefly unreachable).
            logger.warning(t("energy.icy.read_failed", slug=channel.slug, error=e))
            continue
        if track is None:
            continue
        if state.record_spin(st, channel.slug, track):
            new_count += 1

    state.trim(st)
    try:
        state.save(st)
    except OSError as e:
        logger.error(t("energy.poll.write_failed", error=e))
        raise
    _feed_results(st)
    return new_count


class _EmptyTitleReaders:
    """Keep long reads separate from the polling and matching threads."""

    def __init__(self, executor: Executor):
        self.executor = executor
        self.pending: dict[str, Future[icy.IcyTrack | None]] = {}

    def read(self, slug: str) -> icy.IcyTrack | None:
        future = self.pending.get(slug)
        if future is not None:
            if not future.done():
                return None
            del self.pending[slug]
            return future.result()

        def start_reader() -> None:
            self.pending[slug] = self.executor.submit(
                icy.read_now_playing, slug, wait_empty_seconds=300)

        return icy.read_now_playing(slug, on_empty=start_reader)


def _feed_results(st: dict, publish: bool = True) -> list[dict]:
    themes: dict[str, list[list[dict]]] = {}
    for channel in config.active_channels():
        if channel.mode == "feed":
            themes.setdefault(channel.theme, []).append(state.tracks_for(st, channel.slug))
    results = []
    for theme, track_lists in themes.items():
        if not any(track_lists):
            if publish:
                logger.info(t("energy.feed.skipped", theme=theme))
            continue
        if publish:
            first_publication = not os.path.exists(feed._feed_path(theme))
            feed.write(theme, track_lists)
            if first_publication:
                try:
                    with open(config.RESYNC_SIGNAL, "w", encoding="utf-8") as fh:
                        fh.write("resync")
                except OSError as error:
                    logger.error(t("energy.feed.sync_failed", error=error))
                    raise
                logger.info(t("energy.feed.sync_requested", theme=theme))
        results.append({"theme": theme, "count": len(feed.merge_tracks(track_lists))})
    return results


def _channel_title(channel) -> str:
    if channel.title != channel.slug:
        return channel.title
    return next((name for name, slug, _ in discover.CONFIRMED_CHANNELS
                 if slug == channel.slug), channel.slug)


def _match_library_channel(channel, tracks: list[dict], lib, start_pos: int,
                           out_missing: list[tuple[int, str, str, str, bool, str]],
                           out_present: list[tuple[str, str, str]],
                           seen_tracks: set[str],
                           origins: "dict[str, list[str]] | None" = None) -> int:
    """
    Match one LIBRARY-mode channel against the library (no .m3u written).

    For each accumulated track (in the order state.tracks_for returns, currently
    first_seen DESCENDING): resolve a release year (year.resolve_year, clamped
    to the channel decade) and look it up in the library.
      - present -> appended to out_present as (artist, title, year); year is
        resolved only for the notify body, NEVER written to the year map.
      - missing -> appended to out_missing as the 6-tuple (pos, artist, title,
        year, is_fallback, decade), where pos is the running position across all
        library channels. is_fallback (from resolve_year) tells the year-map
        writer a decade midpoint from a real in-decade year; decade carries the
        channel "from" year so a midpoint can later be clamped.
    Returns the updated running position.
    """
    matched = 0
    missing = 0
    pos = start_pos
    for entry in tracks:
        artist = entry.get("artist", "")
        title = entry.get("title", "")
        track_key = f"{library.normalize(artist)}|{library.normalize(title)}"
        if origins is not None:
            names = origins.setdefault(track_key, [])
            name = _channel_title(channel)
            if name not in names:
                names.append(name)
        if artist and title and track_key in seen_tracks:
            continue
        if artist and title:
            seen_tracks.add(track_key)
        yr, is_fallback = year_mod.resolve_year(artist, title, channel.decade)
        track, _score = lib.find_match(artist, title, config.MATCH_THRESHOLD)
        # Presence guard: an existing library copy (incl. a compilation-named or
        # Lidarr "(YYYY)" album folder that find_match skipped under
        # IGNORE_COMPILATIONS) counts as present, so the song is NOT re-queued
        # for download and gets NO year-map entry. Mirrors charts-songrequest's
        # find_existing; runs only on the missing path, find_match is untouched.
        present = song_mappings.find_current(
            config.CHARTS_DIR, config.MUSIC_DIR, artist, title) is not None or track is not None or (
            presence.find_existing(config.MUSIC_DIR, artist, title) is not None)
        if present:
            out_present.append((artist, title, yr))
            matched += 1
        else:
            pos += 1
            out_missing.append((pos, artist, title, yr, is_fallback, channel.decade))
            missing += 1
    logger.info(t("energy.channel.library_done", slug=channel.slug,
                  matched=matched, missing=missing))
    return pos


def run_match(publish_feeds: bool = True) -> dict:
    """
    One match + output run over the accumulated state.

    Direct runs publish non-empty FEED themes first. The scheduler's worker
    passes publish_feeds=False; only the polling thread writes those files.
    Builds the library index once if any OWN/LIBRARY channels are active:
      - OWN     mode: match the channel's accumulated tracks, write the .m3u and
        the missing file (synthetic positions by first_seen desc).
      - FEED    mode: gather the channel's tracks per theme for the handoff
        writer.
      - LIBRARY mode: match (no .m3u); collect missing songs + a resolved
        release year. Written once across all library channels: the single
        shared missing file + the shared year map (year map for MISSING only).
    FEED themes are written once per theme (merged across all channels sharing
    the theme). Returns a counter dict for the dashboard.
    """
    channels = config.active_channels()
    if not channels:
        # Enabled but no channels declared (or all disabled): nothing to do.
        logger.info(t("energy.config.no_channels"))
        return {"channels": 0, "tracks": 0, "matched": 0, "missing": 0,
                "library_missing": 0}
    logger.info(t("energy.run.start", channels=len(channels)))

    st = state.load()

    total_tracks = 0
    total_matched = 0
    total_missing = 0
    own_channels = 0
    results: list[dict] = []
    channel_results: list[dict] = []
    # LIBRARY-mode accumulators, shared across all library channels (one missing
    # file + the shared year map). 6-tuple (pos, artist, title, year,
    # is_fallback, decade) for the missing songs; 3-tuple (artist, title, year)
    # for the present ones.
    library_missing: list[tuple[int, str, str, str, bool, str]] = []
    library_missing_by_channel: list[list[tuple[int, str, str, str, bool, str]]] = []
    library_present: list[tuple[str, str, str]] = []
    library_seen_tracks: set[str] = set()
    library_origins: dict[str, list[str]] = {}
    library_channels_observed = True
    lib_pos = 0

    for channel in channels:
        tracks = state.tracks_for(st, channel.slug)
        total_tracks += len(tracks)
        channel_results.append({"title": _channel_title(channel),
                                "mode": channel.mode, "theme": channel.theme, "count": len(tracks)})

        if channel.mode == "feed":
            logger.info(t("energy.channel.done", slug=channel.slug,
                          tracks=len(tracks)))

    # Radio handoffs do not depend on the library or its potentially slow matching.
    feed_results = _feed_results(st, publish=publish_feeds)

    lib = (library.build_index(config.MUSIC_DIR)
           if any(channel.mode != "feed" for channel in channels) else None)

    for channel in channels:
        if channel.mode == "feed":
            continue
        assert lib is not None
        tracks = state.tracks_for(st, channel.slug)

        if channel.mode == "library":
            library_channels_observed = library_channels_observed and bool(tracks)
            first_missing = len(library_missing)
            lib_pos = _match_library_channel(
                channel, tracks, lib, lib_pos, library_missing, library_present,
                library_seen_tracks, library_origins)
            library_missing_by_channel.append(library_missing[first_missing:])
            continue

        # OWN mode: assign a synthetic chart position by recency (newest first).
        matched = []
        missing = []
        for pos, entry in enumerate(tracks, start=1):
            artist = entry.get("artist", "")
            title = entry.get("title", "")
            mapped = song_mappings.find_current(config.CHARTS_DIR, config.MUSIC_DIR, artist, title)
            if mapped:
                matched.append((pos, artist, title, mapped))
                continue
            track, _score = lib.find_match(artist, title, config.MATCH_THRESHOLD)
            if track:
                matched.append((pos, artist, title, track.path))
                continue
            # Presence guard (mirrors charts-songrequest's find_existing, no
            # compilation filter): an existing library copy - even in a
            # compilation-named or Lidarr "(YYYY)" album folder find_match
            # skipped - is a valid playlist entry, so route it into `matched`
            # instead of the missing list. Suppresses a re-download only;
            # find_match's return value (and its in_year_album tie-break) is
            # untouched.
            existing = presence.find_existing(config.MUSIC_DIR, artist, title)
            if existing is not None:
                matched.append((pos, artist, title, existing))
            else:
                missing.append((pos, artist, title))

        playlist.write_playlist(matched, channel.playlist, channel.title,
                                mix=channel.playlist in playlist.mixed_playlists())
        playlist.write_missing(missing, channel.missing, channels=[_channel_title(channel)])
        own_channels += 1
        total_matched += len(matched)
        total_missing += len(missing)
        results.append({
            "title": channel.title,
            "matched": len(matched),
            "missing": len(missing),
            "missing_songs": missing,
        })
        logger.info(t("energy.channel.done", slug=channel.slug, tracks=len(tracks)))

    # LIBRARY output: write the single shared missing file + the shared year map
    # ONCE across all library channels (year map for the MISSING list only).
    library_missing = [
        (pos, *song[1:])
        for pos, song in enumerate(
            (song for group in zip_longest(*library_missing_by_channel)
             for song in group if song is not None), start=1)
    ]
    library_results: dict | None = None
    if library_missing or library_present:
        if library_missing or library_channels_observed:
            playlist_library.write_missing(
                library_missing, config.LIBRARY_MISSING_FILE,
                channels={(artist, title): library_origins[
                    f"{library.normalize(artist)}|{library.normalize(title)}"]
                    for _pos, artist, title, *_rest in library_missing})
        playlist_library.write_year_map(library_missing)
        library_results = {
            "to_load": library_missing,
            "present": library_present,
        }

    _notify_daily(results, feed_results, library_results, channel_results)

    logger.info(t("energy.run.done"))
    return {
        "channels": len(channels),
        "tracks": total_tracks,
        "matched": total_matched,
        "missing": total_missing,
        "library_missing": len(library_missing),
    }


def _library_song_line(artist: str, title: str, yr: str) -> str:
    """One library song line, with the resolved year when available (no #pos)."""
    if yr:
        return t("energy.notify.library_song_entry",
                 artist=artist, title=title, year=yr)
    return t("energy.notify.library_song_entry_no_year",
             artist=artist, title=title)


def _overview(parts: list[str], compact: list[str]) -> str:
    if len(parts) == 1:
        text = (parts[0] if notify_budget.measure(parts) <= notify_budget.OVERVIEW_MAX
                else compact[0])
    else:
        text = notify_budget.overview_line(parts, compact, sep="\n")
        if notify_budget.measure([text]) > notify_budget.OVERVIEW_MAX:
            text = notify_budget.overview_line(compact, compact, sep="\n")
    return notify_budget.hard_cut(text, notify_budget.OVERVIEW_MAX)


def _notify_daily(results: list[dict], feed_results: list[dict] | None,
                  library_results: dict | None, channel_results: list[dict]) -> None:
    global _last_status_sent
    if not results and not feed_results and not library_results:
        return
    path = os.path.join(config.CHARTS_DIR, ".charts-energy-notify-time")
    try:
        with open(path, encoding="utf-8") as fh:
            previous = float(fh.read().strip())
        if not math.isfinite(previous) or previous <= 0:
            raise ValueError("invalid timestamp")
    except FileNotFoundError:
        previous = 0.0
    except (OSError, ValueError, UnicodeError) as error:
        logger.error(t("energy.notify.daily_state_read_failed", path=path, error=error))
        return
    if time.time() - max(previous, _last_status_sent) < _STATUS_NOTIFY_INTERVAL:
        return
    if not _notify(results, feed_results, library_results, channel_results):
        return
    _last_status_sent = time.time()
    tmp = ""
    try:
        os.makedirs(config.CHARTS_DIR, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=config.CHARTS_DIR, prefix=".charts-energy-notify-", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(str(_last_status_sent))
        os.replace(tmp, path)
    except OSError as error:
        logger.error(t("energy.notify.daily_state_write_failed", path=path, error=error))
        if tmp and os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError as cleanup_error:
                logger.warning(t("energy.notify.daily_state_write_failed",
                                 path=tmp, error=cleanup_error))


def _notify(results: list[dict], feed_results: list[dict] | None = None,
            library_results: dict | None = None,
            channel_results: list[dict] | None = None) -> bool:
    """Pushover message with the OWN match results + FEED summary + LIBRARY."""
    feed_results = feed_results or []
    if not results and not feed_results and not library_results:
        return False
    lib = library_results or {}
    push_title = t("energy.notify.title", service="charts-energy")
    to_load = lib.get("to_load") or []
    present = lib.get("present") or []

    head = []
    if library_results:
        head.extend([t("energy.notify.library_overview_header"),
                     t("energy.notify.library_done",
                       matched=len(present), missing=len(to_load))])
    if results:
        if head:
            head.append("")
        head.extend([
            t("energy.notify.own_overview_header"),
            _overview(
                [t("notify.overview.channel", title=r["title"],
                   matched=r["matched"], missing=r["missing"]) for r in results],
                [f"✅{r['matched']} ⬇{r['missing']}" for r in results]),
        ])
    if channel_results:
        if head:
            head.append("")
        lines = []
        library_channels = [row["title"] for row in channel_results if row["mode"] == "library"]
        for row in channel_results:
            if row["mode"] == "feed":
                lines.append(t("energy.notify.channel_feed", title=row["title"],
                               theme=row["theme"], count=row["count"]))
            elif row["mode"] == "own":
                lines.append(t("energy.notify.channel_own", title=row["title"]))
        if library_channels:
            lines.append(t("energy.notify.channel_library", titles=", ".join(library_channels)))
        head.extend([t("energy.notify.channels_header", count=len(channel_results)),
                     _overview(lines, lines)])
    elif feed_results:
        if head:
            head.append("")
        head.extend([
            t("energy.notify.feed_overview_header"),
            _overview(
                [t("energy.notify.feed_overview_item",
                   theme=fr["theme"], count=fr["count"]) for fr in feed_results],
                [f"📻 {fr['count']}" for fr in feed_results]),
        ])

    Block, Entry = notify_budget.Block, notify_budget.Entry
    blocks = []
    limit = config.NOTIFY_MISSING_LIMIT
    for r in results:
        missing_songs = r.get("missing_songs") or []
        hidden, cap_note = 0, ""
        if missing_songs and limit > 0:
            entries = [Entry([t("notify.song_entry", pos=pos, artist=artist,
                                title=title)])
                       for pos, artist, title in missing_songs[:limit]]
            if len(missing_songs) > limit:
                hidden = len(missing_songs) - limit
                cap_note = t("notify.missing.more", count=hidden)
            blocks.append(Block(entries=entries,
                                header=["", f"<b>{r['title']}</b>"],
                                hidden=hidden, cap_note=cap_note))
    if library_results:
        if to_load:
            shown = to_load[:limit] if limit > 0 else to_load
            hidden = len(to_load) - limit if limit > 0 and len(to_load) > limit else 0
            blocks.append(Block(
                entries=[Entry([_library_song_line(artist, title, yr)])
                         for _pos, artist, title, yr, *_rest in shown],
                header=["", t("energy.notify.library_missing_list")],
                hidden=hidden,
                cap_note=t("notify.missing.more", count=hidden) if hidden else ""))
        if present:
            blocks.append(Block(
                entries=[Entry([_library_song_line(artist, title, yr)], weight=0)
                         for artist, title, yr in present],
                header=["", t("energy.notify.library_present_list")]))

    message = notify_budget.fit_message(
        head, blocks, [], more=lambda n: t("notify.more", count=n))
    return notify.send(push_title, message)


def _next_match_dt(now: datetime) -> datetime:
    """Next scheduled match+output time (for the dashboard display)."""
    return now + timedelta(minutes=config.ENERGY_MATCH_INTERVAL_MINUTES)


def _next_match_iso(base: datetime | None = None) -> str:
    """Next scheduled match as local ISO time with timezone offset."""
    return _next_match_dt(base or datetime.now()).astimezone().strftime("%Y-%m-%dT%H:%M:%S%z")


# Counter keys (literal, dashboard payload) -> i18n key for the readable label.
_COUNTER_LABEL_KEYS = {
    "channels": "energy.counter.channels",
    "tracks": "energy.counter.tracks",
    "matched": "energy.counter.matched",
    "missing": "energy.counter.missing",
    "library_missing": "energy.counter.library_missing",
}


def _prev_status() -> str:
    """
    Read the status of the PREVIOUS run from the status JSON (before
    status.start() sets it to 'running'). Serves the state-change-gated alarm:
    this way it can be detected whether the last run was already an error. We
    read the file via the status module (same file/path) but do not create an
    additional state file. If the file is missing, the run counts as 'ok' (no
    previous error). Copied verbatim from charts-recommend.
    """
    data = status._read()
    val = data.get("status")
    return val if isinstance(val, str) else "ok"


def _last_run_end_prev() -> datetime:
    """
    Read the previous run's end from the status JSON (before status.start()).

    Parsed with datetime.fromisoformat into an aware datetime. Absent or
    unparsable (fresh deploy, status reset, health reset) -> datetime.min made
    UTC-aware, so the first run marks every active channel as "produced" and no
    dead/canary counter ever increments on a cold start (the safe direction).
    """
    raw = status._read().get("last_run_end")
    if isinstance(raw, str) and raw:
        try:
            parsed = datetime.fromisoformat(raw)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed
        except (TypeError, ValueError):
            pass
    return datetime.min.replace(tzinfo=timezone.utc)


def _alert_structural(message: str, was_error_before: bool) -> bool:
    """
    Pushover alarm on a structural break - only on state change, when
    NOTIFY_ONLY_ON_CHANGE is set, so the persisting outage does not re-alarm on
    every run. Without PUSHOVER_* notify.send() is a no-op anyway. Mirrors
    charts-recommend's _alert_fetch_error.
    """
    if config.NOTIFY_ONLY_ON_CHANGE and was_error_before:
        logger.info(t("energy.alert.still_failing"))
        return True
    paragraphs = message.split("\n\n")
    footer = t("energy.alert.structural_body", message="").strip()
    body = notify_budget.fit_message(
        [notify_budget.hard_cut(paragraphs[0], notify_budget.OVERVIEW_MAX)],
        [notify_budget.Block(entries=[
            notify_budget.Entry([""] + paragraph.splitlines()) for paragraph in paragraphs[1:]])],
        ["", footer], more=lambda n: t("notify.more", count=n))
    return notify.send(t("energy.alert.structural_title"), body)


def _update_channel_health(health_map: dict, last_run_end_prev: datetime,
                           st: dict) -> dict[str, bool]:
    """
    Update the G1a per-channel producing counters for the ACTIVE channels and
    return the per-channel produced_now map.

    For every active channel compute produced_now from the newest accumulated
    first_seen (state.tracks_for is sorted first_seen DESC, so element 0 is the
    newest). Then reset dead_runs for channels NOT active this run and PRUNE the
    channels map against the CONFIG slug set ({c.slug for c in config.CHANNELS})
    - NOT discover.CONFIRMED_CHANNELS - so a re-enabled channel never inherits a
    near-threshold counter and a non-CONFIRMED config slug is never silently
    pruned.
    """
    active = config.active_channels()
    active_slugs = {c.slug for c in active}
    per_channel_produced: dict[str, bool] = {}
    for channel in active:
        tracks = state.tracks_for(st, channel.slug)
        newest = None
        if tracks:
            newest = state._parse(tracks[0].get("first_seen", ""))
        per_channel_produced[channel.slug] = health.produced_now(
            newest, last_run_end_prev)
        records = health_map.setdefault("channels", {})
        rec = records.get(channel.slug)
        if not isinstance(rec, dict):
            rec = {}
            records[channel.slug] = rec
        rec["last_new_spin"] = newest.isoformat() if newest is not None else ""

    # Reset dead_runs for channels absent from the active set (frozen while
    # disabled); keep ever_produced as a historical fact.
    channels_map = health_map.setdefault("channels", {})
    for slug, rec in channels_map.items():
        if slug not in active_slugs and isinstance(rec, dict):
            rec["dead_runs"] = 0

    # Prune entries for slugs no longer present in the current CONFIG set.
    config_slugs = {c.slug for c in config.CHANNELS}
    for slug in list(channels_map.keys()):
        if slug not in config_slugs:
            del channels_map[slug]

    return per_channel_produced


def _structural_reason_msg(reasons: list[str], health_map: dict) -> str:
    """Build the readable status/alarm reason line from the verdict kinds."""
    channels_map = health_map.get("channels", {})
    parts: list[str] = []
    def label(slug: str) -> str:
        channel = next((c for c in config.CHANNELS if c.slug == slug), None)
        name = _channel_title(channel) if channel else next(
            (name for name, known, _ in discover.CONFIRMED_CHANNELS if known == slug), slug)
        name = f"{name} ({slug})" if name != slug else slug
        rec = channels_map.get(slug, {})
        newest = state._parse(rec.get("last_new_spin", "")) if isinstance(rec, dict) else None
        last_seen = t("energy.alert.last_observed",
                      date=newest.astimezone().strftime("%d.%m.%Y %H:%M %Z")) if newest else ""
        return "\n".join(part for part in (f"🎧 {name}", last_seen) if part)

    if "canary" in reasons:
        parts.append(t("energy.alert.structural_canary",
                       runs=config.ENERGY_CANARY_DEAD_RUNS_THRESHOLD,
                       slugs="\n\n".join(label(c.slug) for c in config.active_channels())))
    if "channels" in reasons:
        dead = [slug for slug, rec in channels_map.items()
                if isinstance(rec, dict)
                and rec.get("dead_runs", 0) >= config.ENERGY_DEAD_RUNS_THRESHOLD]
        parts.append(t("energy.alert.structural_channels",
                       count=len(dead), runs=config.ENERGY_DEAD_RUNS_THRESHOLD,
                       slugs="\n\n".join(label(slug) for slug in sorted(dead))))
    return "\n\n".join(parts)


def _guarded_run(publish_feeds: bool = True) -> None:
    """Run run_match(), evaluate the structural-break verdict, write status."""
    next_run = _next_match_iso()
    if not config.ENERGY_ENABLED:
        # Disabled: container keeps running, but no polling/matching/output and
        # NO health bookkeeping. Status idle (gray, not an error).
        status.start()
        status.finish("idle", t("energy.status.disabled"), {}, next_run)
        logger.info(t("energy.disabled_skip"))
        return

    # Read prev status + previous run end BEFORE start() flips status to running.
    prev_status = _prev_status()
    owned_error = status._read().get("error_notification_owner") == "charts-energy"
    last_run_end_prev = _last_run_end_prev()
    status.start()
    try:
        result = run_match(publish_feeds=publish_feeds) or {}
        counters = {k: v for k, v in result.items() if isinstance(v, (int, float))}

        # Structural-break evaluation (FIXED order, design G1 §Evaluation order):
        # load health -> per active channel update producing counters -> THEN
        # evaluate the canary against the just-updated flags -> build reasons.
        st = state.load()
        health_map = health.load()
        per_channel_produced = _update_channel_health(
            health_map, last_run_end_prev, st)
        reasons = health._evaluate_health(
            health_map, per_channel_produced,
            config.ENERGY_DEAD_RUNS_THRESHOLD,
            config.ENERGY_CANARY_DEAD_RUNS_THRESHOLD)
        try:
            health.save(health_map)
        except OSError as e:
            # Keep the in-memory verdict for this run; retry next run.
            logger.warning(t("energy.health.write_failed", error=e))

        if reasons:
            reason = _structural_reason_msg(reasons, health_map)
            delivered = _alert_structural(reason, prev_status == "error" and owned_error)
            status.finish("error",
                          t("energy.status.structural_error", reason=reason),
                          counters, next_run,
                          error_notification_owner="charts-energy" if delivered else "")
            return

        parts = [f"{v} {t(_COUNTER_LABEL_KEYS[k])}"
                 for k, v in counters.items() if k in _COUNTER_LABEL_KEYS and v]
        msg = ", ".join(parts) if parts else t("energy.status.nothing_to_do")
        status.finish("ok", msg, counters, next_run)
        if prev_status == "error" and owned_error:
            notify.send(t("energy.notify.title", service="charts-energy"),
                        t("energy.notify.structural_recovered"))
    except Exception as e:
        logger.exception(t("energy.run.error", error=e))
        delivered = _alert_structural(str(e), prev_status == "error" and owned_error)
        status.finish("error", str(e), {}, next_run,
                      error_notification_owner="charts-energy" if delivered else "")


def run_liveness() -> None:
    """
    Daily liveness re-check (G2) over discover.CONFIRMED_CHANNELS (all 22,
    regional included).

    Per slug: alive = discover.probe_result(slug). Update the health liveness
    map (ever_alive/dead_probes) keyed by CONFIRMED_CHANNELS slugs - an
    INDEPENDENT key universe from the G1a channels map. Write the current
    live/dead verdict to the status JSON (status.set_liveness) so charts-config
    can surface stale channels. Alarm (state-change-gated on the health
    liveness.alarm_active flag) when a previously-live channel reaches the
    dead-probes threshold; recover once when all previously-dead channels are
    live again.

    HONEST limitation: this re-checks KNOWN slugs only; it cannot auto-discover
    new channels (the directory is JS-rendered). A genuinely new channel needs a
    manual addition to CONFIRMED_CHANNELS.
    """
    slugs = [slug for _display, slug, _genre in discover.CONFIRMED_CHANNELS]
    logger.info(t("energy.liveness.start", count=len(slugs)))

    health_map = health.load()
    liveness = health_map.setdefault("liveness", {})
    prev_alarm = bool(liveness.get("alarm_active"))

    current: dict[str, str] = {}
    live_count = 0
    for slug in slugs:
        alive = discover.probe_result(slug)
        current[slug] = "live" if alive else "dead"
        if alive:
            live_count += 1
        rec = liveness.get(slug)
        if not isinstance(rec, dict):
            rec = {"ever_alive": False, "dead_probes": 0}
            liveness[slug] = rec
        rec.setdefault("ever_alive", False)
        rec.setdefault("dead_probes", 0)
        if alive:
            rec["ever_alive"] = True
            rec["dead_probes"] = 0
        elif rec["ever_alive"]:
            rec["dead_probes"] += 1
        # A slug that was never alive in our probing history is not alarmed.

    # Alarm gating on the own alarm_active flag (not status.json's run status):
    # dead = a previously-live slug that crossed the dead-probes threshold.
    dead_slugs = sorted(
        slug for slug, rec in liveness.items()
        if isinstance(rec, dict)
        and rec.get("dead_probes", 0) >= config.ENERGY_LIVENESS_DEAD_PROBES_THRESHOLD)
    now_alarm = bool(dead_slugs)
    liveness["alarm_active"] = now_alarm

    try:
        health.save(health_map)
    except OSError as e:
        logger.warning(t("energy.health.write_failed", error=e))

    # Surface the current verdict for charts-config (never raises).
    status.set_liveness(current)

    dead_count = len(slugs) - live_count
    logger.info(t("energy.liveness.done", live=live_count, dead=dead_count))

    if now_alarm and not prev_alarm:
        _alert_structural(
            t("energy.alert.channel_dead", count=len(dead_slugs),
              probes=config.ENERGY_LIVENESS_DEAD_PROBES_THRESHOLD,
              slugs=", ".join(dead_slugs)),
            was_error_before=False)
    elif prev_alarm and not now_alarm:
        notify.send(t("energy.notify.title", service="charts-energy"),
                    t("energy.notify.liveness_recovered"))


def main() -> None:
    status.init("charts-energy")
    logger.info(t(
        "energy.scheduler.started",
        enabled=t("energy.state.yes") if config.ENERGY_ENABLED
        else t("energy.state.no"),
        channels=len(config.CHANNELS),
        poll=config.ENERGY_POLL_SECONDS,
        interval=config.ENERGY_MATCH_INTERVAL_MINUTES,
        library=config.MUSIC_DIR, playlist_dir=config.PLAYLIST_DIR,
    ))

    # Set next_run current immediately at startup (otherwise the dashboard shows
    # no / an old value until the first run).
    status.set_next_run(_next_match_iso())

    # Publish the parsed channel set (slug/mode/enabled) for the dashboard to
    # read the ACTUAL running config. Written once per process (channels are
    # static) and regardless of ENERGY_ENABLED.
    status.set_channels([{"slug": c.slug, "mode": c.mode, "enabled": c.enabled}
                         for c in config.CHANNELS])

    poll_sleep = max(30, config.ENERGY_POLL_SECONDS)
    match_interval = timedelta(minutes=config.ENERGY_MATCH_INTERVAL_MINUTES)
    last_match = datetime.now()
    liveness_interval = timedelta(hours=config.ENERGY_LIVENESS_INTERVAL_HOURS)
    last_liveness = datetime.now()
    initial_liveness = config.RUN_ON_START and config.ENERGY_LIVENESS_ON_START

    # Poll owns state/feeds. One worker serializes matching, health and status
    # writes; no backlog is submitted while it is busy.
    with ThreadPoolExecutor(max_workers=1, thread_name_prefix="energy-match") as executor, \
            ThreadPoolExecutor(max_workers=max(1, len(config.active_channels())),
                               thread_name_prefix="energy-empty-title") as read_executor:
        fallbacks = _EmptyTitleReaders(read_executor)
        pending: Future[None] | None = None
        if config.ENERGY_ENABLED and config.RUN_ON_START:
            poll_once(fallbacks)
            pending = executor.submit(_guarded_run, False)
        elif config.RUN_ON_START:
            _guarded_run()

        while True:
            time.sleep(poll_sleep)
            now = datetime.now()
            if not config.ENERGY_ENABLED:
                _guarded_run()
                continue

            poll_once(fallbacks)
            if pending is not None:
                if not pending.done():
                    continue
                pending.result()
                pending = None

            status.set_next_run(_next_match_iso(last_match))
            if initial_liveness or now - last_liveness >= liveness_interval:
                pending = executor.submit(run_liveness)
                initial_liveness = False
                last_liveness = now
            elif now - last_match >= match_interval:
                pending = executor.submit(_guarded_run, False)
                last_match = now


if __name__ == "__main__":
    main()
