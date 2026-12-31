"""
charts-hitparade - main service.

Fetches the Swiss Hitparade from hitparade.ch weekly (on Sundays), matches it
against the library and writes a playlist (.m3u) + a missing file for
charts-download per chart. Plain HTTP fetch, no headless browser.

Flow per run (per configured chart):
  1. Fetch chart list from hitparade.ch (hitparade.fetch_chart).
  2. Match each song against the library (library.find_match).
  3. Hits -> playlist (.m3u), missing ones -> missing file (charts-download).

Monitoring: If hitparade.ch returns 0 songs (page rebuilt/blocked) or is
unreachable, the run is reported as status=error -> dashboard tile orange/red +
Pushover. This way a broken scraper stands out immediately.

Position in the chain (like charts-sync):
  charts-hitparade (hitparade.m3u + missing-hitparade.txt)
  -> charts-download (fetches the missing ones) -> charts-import -> Navidrome
"""

import logging
import os
import time
from datetime import date, datetime

from . import (
    admin_missing_report, chart_cache, config, hitparade, library, notify,
    notify_budget, playlist, presence, song_mappings, status,
    user_notifications,
)
from .i18n import t

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("charts-hitparade")


def _match_all(lib, songs):
    """Match a chart list against the library. -> (matched, missing)."""
    matched = []
    missing = []
    for pos, artist, title in songs:
        mapped = song_mappings.find_current(config.CHARTS_DIR, config.MUSIC_DIR, artist, title)
        if mapped:
            matched.append((pos, artist, title, mapped))
            continue
        track, _score = lib.find_match(artist, title, config.MATCH_THRESHOLD)
        if track:
            matched.append((pos, artist, title, track.path))
            continue
        # Presence guard: an existing library copy (incl. a compilation-named or
        # Lidarr "(YYYY)" album folder that find_match skipped under
        # IGNORE_COMPILATIONS) counts as present, so the song is NOT re-queued
        # for download. Route it into `matched` with the existing path so it
        # still lands in the .m3u (the write dedups by path). Mirrors
        # charts-songrequest's find_existing; runs only on the missing path,
        # find_match is untouched.
        existing = presence.find_existing(config.MUSIC_DIR, artist, title)
        if existing is not None:
            matched.append((pos, artist, title, existing))
            continue
        missing.append((pos, artist, title))
    return matched, missing


def run_once() -> dict:
    """
    Run one Hitparade run (all configured charts).
    Returns: counter dict for the dashboard. Re-raises an exception on a source
    error (-> _guarded_run reports status=error).
    """
    logger.info(t("hitparade.run.start", charts=", ".join(config.HITPARADE_CHARTS)))
    lib = library.build_index(config.MUSIC_DIR)
    day = hitparade.latest_sunday()

    total_songs = 0
    total_matched = 0
    total_missing = 0
    results = []
    errors = []        # real scraper errors (0 songs) -> red
    unavailable = []   # hitparade.ch temporarily down (5xx) -> yellow/idle
    # Parsed chart lists of THIS run, for the resync cache. Only charts that
    # fetched successfully are collected; failed ones are skipped so a bad run
    # cannot wipe a previously good cache (see the load+merge+save below).
    parsed: dict[str, list] = {}

    for chart in config.HITPARADE_CHARTS:
        meta = config.CHART_META.get(chart)
        if not meta:
            logger.warning(t("hitparade.run.unknown_chart", chart=chart))
            continue
        try:
            songs = hitparade.fetch_chart(
                chart, day,
                timeout_s=config.FETCH_TIMEOUT_SECONDS,
                retries=config.FETCH_RETRIES,
            )
        except hitparade.HitparadeUnavailable as e:
            # hitparade.ch temporarily unreachable (5xx/timeout) - this is
            # THEIR problem, not a scraper defect. Record separately so it is
            # handled more leniently (idle/yellow, no alarm).
            logger.warning(t("hitparade.run.chart_unavailable", chart=chart, error=e))
            unavailable.append(f"{chart}: {e}")
            continue
        except hitparade.HitparadeError as e:
            # Page answers but 0 songs -> scraper broken -> hard error.
            logger.error(t("hitparade.run.chart_failed", chart=chart, error=e))
            errors.append(f"{chart}: {e}")
            continue

        matched, missing = _match_all(lib, songs)
        playlist.write_playlist(matched, meta["playlist"], meta["title"])
        playlist.write_missing(missing, meta["missing"])
        # Cache the raw parsed chart list (NOT the matched tuples) so the resync
        # trigger can re-match it against a fresh library scan without fetching.
        parsed[chart] = songs

        logger.info(t("hitparade.run.chart_done", chart=chart, songs=len(songs),
                      matched=len(matched), missing=len(missing)))
        total_songs += len(songs)
        total_matched += len(matched)
        total_missing += len(missing)
        results.append({"chart": chart, "title": meta["title"],
                        "total": len(songs), "matched": len(matched),
                        "missing": len(missing),
                        # Pass through the full missing list (pos, artist,
                        # title) for the Pushover listing (like charts-sync).
                        "missing_songs": missing})
        if datetime.now().weekday() == config.RUN_WEEKDAY:
            user_notifications.send_new_entries(chart, day, songs, missing)

    # Update the resync chart cache. Merge onto the previous cache so a chart
    # that failed to fetch this run keeps its last good entry (full-file atomic
    # save would otherwise drop it). Skip entirely when nothing fetched.
    if parsed:
        try:
            merged = chart_cache.load()
            merged.update(parsed)
            chart_cache.save(merged)
        except OSError as e:
            # Non-fatal: the playlist is already written; only the trigger
            # optimisation is lost until the next successful run.
            logger.warning(t("hitparade.chart_cache.write_failed", error=e))

    _notify(results)

    # Real scraper error (0 songs despite a response) -> hard error (red).
    if errors and not results:
        raise hitparade.HitparadeError("; ".join(errors))
    # Partial error (one chart ok, one broken) also visible as an error.
    if errors:
        logger.warning(t("hitparade.run.partial_failed", errors="; ".join(errors)))

    # NO real error, but all sources only temporarily unreachable (5xx/timeout)
    # and nothing loaded -> signal as UNAVAILABLE so _guarded_run sets the
    # status to idle (yellow, no alarm) instead of red.
    if unavailable and not results and not errors:
        raise hitparade.HitparadeUnavailable("; ".join(unavailable))
    if unavailable:
        logger.warning(t("hitparade.run.partial_unavailable", errors="; ".join(unavailable)))

    logger.info(t("hitparade.run.done"))
    return {
        "charts": len(results),
        "songs": total_songs,
        "matched": total_matched,
        "missing": total_missing,
        "_error_note": "; ".join(errors) if errors else "",
    }


def run_resync() -> dict:
    """
    Re-match the CACHED chart against a fresh library scan and re-render the
    playlists. No network fetch (the chart list is reused from the last
    scheduled run). Returns the same counter shape as run_once().

    Silent by design: it does NOT send Pushover (the trigger can fire up to
    hourly; the weekly run keeps the push summary). The no-cache path returns
    all-zero counters.
    """
    logger.info(t("hitparade.resync.requested"))
    cached = chart_cache.load()
    if not cached:
        logger.info(t("hitparade.resync.no_cache"))
        return {"charts": 0, "songs": 0, "matched": 0, "missing": 0}

    lib = library.build_index(config.MUSIC_DIR)
    charts = songs_total = matched_total = missing_total = 0
    for chart, songs in cached.items():          # stored (chart-position) order
        meta = config.CHART_META.get(chart)
        if not meta:
            continue
        matched, missing = _match_all(lib, songs)
        playlist.write_playlist(matched, meta["playlist"], meta["title"])
        playlist.write_missing(missing, meta["missing"])
        charts += 1
        songs_total += len(songs)
        matched_total += len(matched)
        missing_total += len(missing)
    logger.info(t("hitparade.resync.done",
                  matched=matched_total, missing=missing_total))
    return {"charts": charts, "songs": songs_total,
            "matched": matched_total, "missing": missing_total}


def _notify(results: list[dict]) -> None:
    """Pushover message with the Hitparade results (only on change)."""
    if not results:
        return
    total_matched = sum(r["matched"] for r in results)
    total_missing = sum(r["missing"] for r in results)

    # Pushover title = service emoji + service name (like all other charts
    # services). The playlist name with its emojis appears as a bold header per
    # playlist in the body - identical to the Navidrome display name.
    push_title = t("hitparade.notify.title", service="charts-hitparade")

    # Overview line (head, never cut): every chart with its present/missing
    # counts, in chart order, so a long song list can never hide chart 2+.
    parts = [t("notify.overview.channel", title=r["title"],
               matched=r["matched"], missing=r["missing"]) for r in results]
    compact = [f"✅{r['matched']} ⬇{r['missing']}" for r in results]
    overview = notify_budget.overview_line(parts, compact)
    # The trailing colon of the head line introduces the overview below it. With
    # a single chart the overview is omitted, so the plain variant (no colon)
    # is used and nothing dangles.
    head_key = ("hitparade.notify.summary_header" if overview
                else "hitparade.notify.summary_header_plain")
    head = [t(head_key, matched=total_matched, missing=total_missing)]
    if overview:
        head.append(overview)
    head.append("")

    Block, Entry = notify_budget.Block, notify_budget.Entry
    blocks = []
    limit = config.NOTIFY_MISSING_LIMIT
    for idx, r in enumerate(results):
        # The chart header is a weight-0 info entry (separator blank line
        # between charts); song lines follow as one entry each.
        top = ["", f"<b>{r['title']}</b>"] if idx else [f"<b>{r['title']}</b>"]
        entries = [Entry(top + [t("hitparade.notify.chart_line",
                                  matched=r["matched"], missing=r["missing"],
                                  total=r["total"])], weight=0)]
        # List missing songs (like charts-sync) so you can see directly from
        # your phone what will be fetched. Quantity limited via
        # NOTIFY_MISSING_LIMIT (0 = only the count, no song list).
        missing_songs = r.get("missing_songs") or []
        hidden, cap_note = 0, ""
        if missing_songs and limit > 0:
            for i, (pos, artist, title) in enumerate(missing_songs[:limit]):
                line = t("notify.song_entry", pos=pos, artist=artist, title=title)
                # Blank line before the song list (readability).
                entries.append(Entry(["", line] if i == 0 else [line]))
            if len(missing_songs) > limit:
                hidden = len(missing_songs) - limit
                cap_note = t("notify.missing.more", count=hidden)
        blocks.append(Block(entries=entries, hidden=hidden, cap_note=cap_note))
    message = notify_budget.fit_message(
        head, blocks, [], more=lambda n: t("notify.more", count=n))
    # NOTIFY_ONLY_ON_CHANGE is not checked in notify.send itself - the
    # scheduler only runs 1x/week anyway, so one message per run is fine.
    notify.send(push_title, message)


def _notify_run_failed(reason: str) -> None:
    """Pushover alert when a scheduled run failed to produce a playlist.

    The watchdog only sees container state (running/exited/unhealthy), so a
    running container whose weekly run failed internally (hitparade.ch 5xx,
    scraper error) is otherwise silent. This sends one honest failure message
    so a missed weekly run is noticed. Best-effort: never raises.
    """
    try:
        push_title = t("hitparade.notify.title", service="charts-hitparade")
        message = t("hitparade.notify.run_failed", error=reason)
        # The reason may contain & < > (escaped by notify.send): cut on the
        # escaped length so Pushover never receives an over-limit message.
        notify.send(push_title, notify_budget.hard_cut(message))
    except Exception as e:  # pragma: no cover - notification must never break a run
        logger.debug("run-failed notification could not be sent: %s", e)


def _next_run_dt(now: datetime) -> datetime:
    """Next scheduled run time (for the dashboard display)."""
    import datetime as _dt
    # Days until the configured weekday
    days_ahead = (config.RUN_WEEKDAY - now.weekday()) % 7
    candidate = now.replace(hour=config.RUN_HOUR, minute=config.RUN_MINUTE,
                            second=0, microsecond=0) + _dt.timedelta(days=days_ahead)
    if candidate <= now:
        candidate += _dt.timedelta(days=7)
    return candidate


def _next_run_iso() -> str:
    """Next scheduled run as local ISO time with timezone offset."""
    return _next_run_dt(datetime.now()).astimezone().strftime("%Y-%m-%dT%H:%M:%S%z")


# Counter keys (literal, dashboard payload) -> i18n key for the readable label.
_COUNTER_LABEL_KEYS = {
    "charts": "hitparade.counter.charts",
    "songs": "hitparade.counter.songs",
    "matched": "hitparade.counter.matched",
    "missing": "hitparade.counter.missing",
}


def _guarded_run() -> bool:
    """Run run_once() and write the status.

    Returns True only when the run genuinely succeeded (status "ok"). A
    disabled service, a temporarily unreachable source (HitparadeUnavailable),
    a partial error, or any unexpected exception returns False so the caller
    does NOT stamp the weekly run-gate for a run that did not actually produce
    a playlist. This prevents a failed run (e.g. a RUN_ON_START run that hit a
    transient hitparade.ch 5xx) from burning the day's scheduled slot; the run
    is retried at the next scheduler check instead.
    """
    next_run = _next_run_iso()
    if not config.HITPARADE_ENABLED:
        # Disabled: container keeps running, but no fetch/playlist/Pushover.
        # Status idle (gray, not an error) instead of ok/error.
        status.start()
        status.finish("idle", t("hitparade.status.disabled"), {}, next_run)
        logger.info(t("hitparade.disabled_skip"))
        return False
    status.start()
    try:
        result = run_once() or {}
        error_note = result.pop("_error_note", "")
        counters = {k: v for k, v in result.items() if isinstance(v, (int, float))}
        # Readable status/dashboard line from the counters (translated label per
        # counter, no raw English counter keys).
        parts = [f"{v} {t(_COUNTER_LABEL_KEYS[k])}"
                 for k, v in counters.items() if k in _COUNTER_LABEL_KEYS and v]
        msg = ", ".join(parts) if parts else t("hitparade.status.nothing_to_do")
        if error_note:
            # Partial error: the run ran, but one source was broken -> mark as
            # an error so it stands out in the dashboard. Not a success: do not
            # stamp the gate (return False) so it is retried next check.
            status.finish("error",
                          t("hitparade.status.error_suffix", msg=msg, error=error_note),
                          counters, next_run)
            return False
        status.finish("ok", msg, counters, next_run)
        return True
    except hitparade.HitparadeUnavailable as e:
        # hitparade.ch temporarily unreachable (5xx/timeout) - NOT a scraper
        # defect. Idle (yellow/gray in the dashboard); no success -> do not
        # stamp the gate, so the next scheduler check retries the run today.
        logger.warning(t("hitparade.unavailable.warn", error=e))
        status.finish("idle", t("hitparade.status.source_unavailable", error=e),
                      {}, next_run)
        _notify_run_failed(t("hitparade.status.source_unavailable", error=e))
        return False
    except Exception as e:
        logger.exception(t("hitparade.run.error", error=e))
        status.finish("error", str(e), {}, next_run)
        _notify_run_failed(str(e))
        return False


def _guarded_resync() -> None:
    """Run run_resync() and update the status tile.

    Dedicated wrapper for the trigger (NOT _guarded_run): run_resync does no
    network fetch, so there is no HitparadeUnavailable/partial-error handling.
    next_run keeps pointing at the next weekly Sunday run (_next_run_iso), so
    the trigger never moves the schedule tile.
    """
    next_run = _next_run_iso()
    status.start()
    try:
        result = run_resync() or {}
        counters = {k: v for k, v in result.items() if isinstance(v, (int, float))}
        parts = [f"{v} {t(_COUNTER_LABEL_KEYS[k])}"
                 for k, v in counters.items() if k in _COUNTER_LABEL_KEYS and v]
        msg = ", ".join(parts) if parts else t("hitparade.status.nothing_to_do")
        status.finish("ok", msg, counters, next_run)
    except Exception as e:
        logger.exception(t("hitparade.run.error", error=e))
        status.finish("error", str(e), {}, next_run)


def _hitparade_resync_requested() -> bool:
    """True when charts-import has left a hitparade resync signal."""
    return os.path.exists(config.HITPARADE_RESYNC_SIGNAL)


def _clear_hitparade_resync_signal() -> None:
    """Remove the hitparade resync signal after a run (idempotent)."""
    try:
        os.remove(config.HITPARADE_RESYNC_SIGNAL)
    except FileNotFoundError:
        pass
    except OSError as e:
        logger.debug(t("hitparade.resync.clear_failed", error=e))


def main() -> None:
    status.init("charts-hitparade")
    logger.info(t(
        "hitparade.scheduler.started",
        enabled=t("hitparade.state.yes") if config.HITPARADE_ENABLED
        else t("hitparade.state.no"),
        charts=", ".join(config.HITPARADE_CHARTS),
        weekday=config.RUN_WEEKDAY,
        hour=config.RUN_HOUR, minute=config.RUN_MINUTE,
        library=config.MUSIC_DIR, playlist_dir=config.PLAYLIST_DIR,
    ))

    # Set next_run current immediately at startup (otherwise the dashboard
    # shows no / an old value until the first run).
    status.set_next_run(_next_run_iso())

    start_run_ok = False
    if config.RUN_ON_START:
        # Only stamp the weekly gate if the start-up run actually succeeded.
        # A failed run (e.g. a transient hitparade.ch 5xx) must NOT burn today's
        # scheduled slot - it will be retried at the next scheduler check.
        start_run_ok = _guarded_run()
        if start_run_ok:
            status.set_last_fired(date.today().isoformat())
        _clear_hitparade_resync_signal()  # clear a signal set during the run

    admin_missing_report.send_daily()

    # Sleep the shorter of the weekly check and the resync probe so a signal is
    # seen within ~HITPARADE_RESYNC_CHECK_SECONDS; keep the existing 30s floor.
    check = max(30, min(config.CHECK_INTERVAL_SECONDS,
                        config.HITPARADE_RESYNC_CHECK_SECONDS))
    # Seed last_run_day from the persisted last-fired date so a restart inside
    # the due window (same weekday, past RUN_HOUR) after the weekly run does not
    # re-fire. Fall back to the in-memory value only when nothing is persisted
    # (first-ever start / cleared status): today ONLY if the start-up run just
    # SUCCEEDED (start_run_ok, which also stamped), else None (never fired) so a
    # failed start-up run leaves the slot open for a retry at the next check.
    _persisted = status.get_last_fired()  # "YYYY-MM-DD" or ""
    try:
        last_run_day: date | None = (
            date.fromisoformat(_persisted) if _persisted
            else (date.today() if start_run_ok else None))
    except ValueError:
        logger.debug("ignoring malformed last_fired_local_date %r", _persisted)
        last_run_day = date.today() if start_run_ok else None

    while True:
        time.sleep(check)
        now = datetime.now()
        admin_missing_report.send_daily(now)
        # Keep next_run current at EVERY check so the dashboard display never
        # shows "overdue" just because the last run was longer ago.
        # set_next_run touches ONLY next_run, not the status - so an
        # idle/disabled set by _guarded_run is preserved.
        status.set_next_run(_next_run_iso())

        # Resync trigger (independent of the weekly window): when charts-import
        # left a signal, re-render from the cached chart. When disabled, do no
        # work but still clear a stray signal so it does not accumulate.
        if _hitparade_resync_requested():
            if config.HITPARADE_ENABLED:
                logger.info(t("hitparade.scheduler.triggered",
                              trigger=t("hitparade.scheduler.trigger.resync")))
                _guarded_resync()
            _clear_hitparade_resync_signal()

        # Run window: correct weekday, hour reached, not yet run today.
        due = (now.weekday() == config.RUN_WEEKDAY
               and now.hour >= config.RUN_HOUR
               and (now.hour > config.RUN_HOUR or now.minute >= config.RUN_MINUTE)
               and last_run_day != now.date())
        if due:
            logger.info(t("hitparade.scheduler.due",
                          hour=config.RUN_HOUR, minute=config.RUN_MINUTE))
            # Only stamp the gate on a genuine success. A failed run (source
            # 5xx/error) leaves last_run_day unchanged, so the next check within
            # today's window retries it instead of waiting a whole week.
            if _guarded_run():
                last_run_day = now.date()
                status.set_last_fired(now.date().isoformat())  # persist the gate


if __name__ == "__main__":
    main()
