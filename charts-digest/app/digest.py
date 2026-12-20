"""
Collection and grouping logic for the daily summary.

Reads the import log kept by charts-import (JSON Lines, one line per filed
song: {ts, source, artist, title, optional youtube_mode}), filters to the
look-back window (default 24 h) and groups by source. In the process it trims the log to
LOG_RETENTION_DAYS (rewrite compactly) so it does not grow unbounded.

Trustworthy: the data basis is what charts-import actually wrote at import time
(correct source, canonical name) - NO mtime/title heuristic that would be
distorted by cover backfill/retag.
"""

import json
import logging
import os
import time
from datetime import datetime, timedelta
from html import escape

from . import config, notify_budget
from .i18n import t
from .source_labels import SOURCE_LABELS as _SOURCE_LABELS, label_for

logger = logging.getLogger(__name__)

def _parse_ts(s: str) -> float | None:
    """ISO-8601 (with TZ offset) -> Unix time. None on parse error."""
    if not s:
        return None
    try:
        return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S%z").timestamp()
    except ValueError:
        # Fallback: without offset (should not happen, but stay robust).
        try:
            return datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S").timestamp()
        except ValueError:
            return None


def _read_log() -> list[dict]:
    """Reads all log lines (robust against broken lines)."""
    path = config.IMPORT_LOG_FILE
    out = []
    try:
        with open(path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                    if isinstance(rec, dict):
                        out.append(rec)
                except json.JSONDecodeError:
                    continue
    except (FileNotFoundError, OSError):
        pass
    return out


def _prune_log(records: list[dict]) -> None:
    """
    Rewrites the log compactly and discards entries older than
    LOG_RETENTION_DAYS. Keeps the log small without data loss for the window.
    Errors are not fatal (log only).
    """
    cutoff = time.time() - config.LOG_RETENTION_DAYS * 86400
    kept = [r for r in records
            if (_parse_ts(r.get("ts", "")) or 0) >= cutoff]
    if len(kept) == len(records):
        return  # nothing to trim
    path = config.IMPORT_LOG_FILE
    try:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            for r in kept:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        os.replace(tmp, path)
        logger.info(t("digest.log.pruned", before=len(records), after=len(kept),
                      days=config.LOG_RETENTION_DAYS))
    except OSError as e:
        logger.debug(t("digest.log.prune_failed", error=e))


def collect() -> "tuple[dict[str, list[dict]], int]":
    """
    Collects the imports in the look-back window, grouped by source.
    Return: ({source: [entry, ...]}, total count). Trims the log.
    """
    records = _read_log()
    cutoff = time.time() - config.DIGEST_WINDOW_HOURS * 3600
    groups: dict[str, list[dict]] = {}
    total = 0
    for r in records:
        ts = _parse_ts(r.get("ts", ""))
        if ts is None or ts < cutoff:
            continue
        src = (r.get("source") or "").strip()
        if src.startswith("Mundart: ") and "+" not in src:
            src = "Playlist: " + src.removeprefix("Mundart: ")
        groups.setdefault(src, []).append(r)
        total += 1
    # Clean up (after reading, so the window was complete).
    _prune_log(records)
    return groups, total


def _dedup(entries: list[dict]) -> list[tuple[str, str]]:
    """(artist, title) pairs, duplicates removed, order preserved."""
    out = []
    seen = set()
    for e in entries:
        a = (e.get("artist") or "").strip()
        t = (e.get("title") or "").strip()
        key = f"{a.lower()}|{t.lower()}"
        if key in seen:
            continue
        seen.add(key)
        out.append((a, t))
    return out


def _youtube_counts(groups: dict[str, list[dict]]) -> tuple[int, int]:
    manual_total = automatic_total = 0
    for source, entries in groups.items():
        manual, automatic = [], []
        for entry in entries:
            mode = entry.get("youtube_mode")
            if "youtube_mode" in entry:
                if mode not in ("manual", "automatic"):
                    logger.warning(t("digest.log.invalid_youtube_mode", mode=mode))
                    continue
            elif source == "youtube":
                # Legacy manual imports used precisely this source. Do not
                # infer automatic imports from '+' inside playlist names.
                mode = "manual"
            if mode == "manual":
                manual.append(entry)
            elif mode == "automatic":
                automatic.append(entry)
        manual_total += len(_dedup(manual))
        automatic_total += len(_dedup(automatic))
    return manual_total, automatic_total


def _shorten_title(title: str, max_len: int) -> str:
    """Shortens a long title at the END: "start…".

    Goal: shorter lines so more songs fit the Pushover character budget. The
    artist is NEVER shortened - only the title. The START of the title is kept
    (cut at a word boundary so not mid-word), followed by "…". Artist + title
    start are enough to recognize the song.
    max_len <= 0 or short title -> returned unchanged.
    """
    t = title.strip()
    if max_len <= 0 or len(t) <= max_len:
        return t
    ell = "…"
    keep = max_len - len(ell)          # characters for the start
    head = t[:keep]
    # Cut at the last word boundary if not too much is lost that way (otherwise
    # - e.g. a single very long word - hard at keep).
    space = head.rfind(" ")
    if space >= keep // 2:
        head = head[:space]
    return head.rstrip() + ell


def build_message(groups: dict, total: int) -> "tuple[str, str, int]":
    """
    Builds (title, message, unique_total) for Pushover. Groups sorted by size;
    per group up to MAX_PER_SOURCE songs, rest as '... and N more'.
    """
    yesterday = (datetime.now() - timedelta(hours=config.DIGEST_WINDOW_HOURS)
                 ).strftime("%d.%m.")
    today = datetime.now().strftime("%d.%m.")

    # deduplicate and count per source
    per_source = []
    unique_total = 0
    for src, entries in groups.items():
        pairs = _dedup(entries)
        if pairs:
            per_source.append((src, pairs))
            unique_total += len(pairs)
    # Largest group first; ties in canonical _SOURCE_LABELS order, unknown
    # sources last and alphabetical. The overview line uses the same order.
    labels = list(_SOURCE_LABELS)

    def _rank(src: str) -> "tuple[int, str]":
        return (labels.index(src) if src in _SOURCE_LABELS else len(labels), src)

    per_source.sort(key=lambda x: (-len(x[1]), *_rank(x[0])))

    # Title with song count; subtle variation in the emoji depending on yield.
    if unique_total >= 20:
        head_emoji = "🚀"
    elif unique_total >= 5:
        head_emoji = "🎉"
    else:
        head_emoji = "🎶"
    title = t("digest.notify.title", emoji=head_emoji, count=unique_total)

    # Overview with EVERY source and its count, so the counts survive even when
    # the detail list below is cut by the Pushover budget. Layout (one source:
    # omitted, 2: one line, 3+: one per line) is decided by overview_line. No
    # separator line: the blank line before each group header is enough.
    parts, compact = [], []
    for src, pairs in per_source:
        emoji, label = label_for(src)
        parts.append(t("digest.notify.overview_item", emoji=emoji, label=label,
                       count=len(pairs)))
        compact.append(f"{emoji} {len(pairs)}")
    head = [t("digest.notify.header_period", period_from=yesterday, period_to=today),
            t("digest.notify.header_count", count=unique_total,
              sources=len(per_source))]
    compact_overview = (len(parts) >= 3
                        and len("\n".join(parts)) > notify_budget.OVERVIEW_MAX)
    overview = notify_budget.overview_line(
        parts, compact, sep="\n" if compact_overview else " · ")
    if overview:
        head.extend(["", overview])
    manual, automatic = _youtube_counts(groups)
    if manual or automatic:
        head.extend([
            "",
            t("digest.notify.youtube_manual", count=manual),
            t("digest.notify.youtube_automatic", count=automatic),
        ])
    footer = ["", t("digest.notify.footer")]

    # One block per source. The budget cuts only between whole songs; the
    # per-source cap (MAX_PER_SOURCE) keeps its own "... and N more" note.
    blocks = []
    for src, pairs in per_source:
        emoji, label = label_for(src)
        shown = pairs[:config.MAX_PER_SOURCE]
        rest = len(pairs) - len(shown)
        # Artist stays full, only the title is shortened at the end if needed
        # ("start…"). Compact line format (no indentation) saves space.
        entries = [
            notify_budget.Entry([t(
                "digest.notify.song", artist=a,
                title=_shorten_title(title_txt, config.TITLE_MAX_LEN))])
            for a, title_txt in shown
        ]
        blocks.append(notify_budget.Block(
            entries=entries,
            header=["", t("digest.notify.group_header", emoji=emoji,
                          label=label, count=len(pairs))],
            hidden=rest,
            cap_note=t("digest.notify.more", count=rest) if rest else ""))

    message = notify_budget.fit_message(
        head, blocks, footer,
        more=lambda n: t("digest.notify.more", count=n),
        limit=config.PUSHOVER_MESSAGE_LIMIT)
    return title, message, unique_total
