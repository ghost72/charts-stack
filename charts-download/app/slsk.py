"""
slskd integration: search, result selection and download enqueue.

Uses the `slskd-api` library (https://pypi.org/project/slskd-api/), which wraps
the slskd REST API. Per missing song:
  1. Start a search (search_text) and wait for it to complete.
  2. Fetch the results (search_responses) and pick the best matching
     MP3 >= MIN_BITRATE (matching + free slot + speed).
  3. Trigger the download via enqueue (in dry-run only return it, load nothing).

The selection deliberately considers ONLY MP3 >= MIN_BITRATE (default 256).
Other formats (FLAC, m4a, ...) are ignored.
"""

import logging
import time
import uuid
from urllib.parse import quote

import requests
import slskd_api

from . import config
from .i18n import t
from .matching import (
    artist_in_path, has_excluded_keyword, is_compilation, looks_like_dj_edit,
    match_score, normalize, requested_variant_matches,
)

logger = logging.getLogger(__name__)


class SlskdError(Exception):
    """Error communicating with slskd."""


class SlskdSearchRejected(SlskdError):
    """slskd rejected an individual search request."""


class SlskdEnqueueUncertain(SlskdError):
    """The response did not confirm whether the download is already in flight."""


def connect() -> "slskd_api.SlskdClient":
    """Builds the slskd client. Raises SlskdError on a missing key/host."""
    if not config.SLSKD_API_KEY:
        raise SlskdError(t("download.slsk.no_api_key"))
    try:
        client = slskd_api.SlskdClient(
            host=config.SLSKD_HOST,
            api_key=config.SLSKD_API_KEY,
            url_base=config.SLSKD_URL_BASE,
        )
        # Status fetch as a connection test.
        client.application.state()
        return client
    except Exception as e:
        raise SlskdError(t("download.slsk.connect_failed", error=e)) from e


# Known non-MP3 audio extensions we NEVER want to load (MP3 only).
_NON_MP3_EXTENSIONS = {
    "flac", "wav", "aiff", "aif", "alac", "ape", "wv", "dsf", "dff",
    "m4a", "aac", "ogg", "opus", "wma", "mp4", "m4b",
}


def _is_mp3(f: dict) -> bool:
    """
    True only if the file is unambiguously an MP3. Defensive:
    - The extension from the file name takes precedence (slskd does not always
      set 'extension' reliably - often empty even though the name contains
      .flac).
    - Every known non-MP3 extension is explicitly excluded.
    - True is only returned if the actual extension is 'mp3'.
    """
    import os

    name = (f.get("filename") or "").replace("\\", "/").lower()
    name_ext = os.path.splitext(name)[1].lstrip(".")
    field_ext = (f.get("extension") or "").lower().lstrip(".")

    # Determine the actual extension: file name first, otherwise the field.
    ext = name_ext or field_ext

    if ext in _NON_MP3_EXTENSIONS:
        return False
    return ext == "mp3"


def _wait_for_search_completion(client, search_id: str, seconds: float) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            state = client.searches.state(search_id)
            if not isinstance(state, dict):
                raise ValueError("Invalid search state")
        except (requests.RequestException, ValueError) as exc:
            logger.error(t("download.slsk.search_state_failed", id=search_id, error=exc))
            raise SlskdError(str(exc)) from exc
        # isComplete is persisted before slskd's final responses/endedAt update.
        if state.get("isComplete") and state.get("endedAt"):
            return True
        time.sleep(1)
    return False


def _run_search(client, query: str) -> str | None:
    """
    Starts a search and waits for completion. Returns the search ID.
    Raises SlskdError on a connection/API error (so the caller can tell a real
    non-find from a failure).
    """
    for attempt in range(2):
        search_id = str(uuid.uuid1())
        try:
            client.searches.search_text(
                searchText=query,
                id=search_id,
                searchTimeout=config.SEARCH_TIMEOUT_MS,
                minimumResponseFileCount=1,
            )
            break
        except requests.HTTPError as e:
            if e.response is not None and e.response.status_code == 400:
                logger.error(t("download.slsk.search_failed", query=query, error=e))
                raise SlskdSearchRejected(str(e)) from e
            if attempt == 0 and e.response is not None and e.response.status_code == 409:
                logger.warning(t("download.slsk.search_login_wait", query=query))
                try:
                    for check in range(6):
                        server = client.server.state()
                        if not isinstance(server, dict) or not isinstance(server.get("isLoggedIn"), bool):
                            raise ValueError("Invalid slskd server state")
                        if server["isLoggedIn"]:
                            break
                        if check < 5:
                            time.sleep(2)
                    else:
                        raise ValueError("Soulseek login did not recover within 10 seconds")
                except (requests.RequestException, ValueError) as state_error:
                    logger.error(t("download.slsk.search_failed", query=query, error=state_error))
                    raise SlskdError(str(state_error)) from state_error
                continue
            logger.error(t("download.slsk.search_failed", query=query, error=e))
            raise SlskdError(str(e)) from e
        except Exception as e:
            logger.error(t("download.slsk.search_failed", query=query, error=e))
            raise SlskdError(str(e)) from e

    if not _wait_for_search_completion(client, search_id, config.SEARCH_WAIT_SECONDS):
        logger.warning(t("download.slsk.search_timeout", query=query, id=search_id))
        try:
            if not client.searches.stop(search_id):
                raise ValueError("Search stop was not accepted")
        except (requests.RequestException, ValueError) as exc:
            logger.error(t("download.slsk.search_state_failed", id=search_id, error=exc))
            raise SlskdError(str(exc)) from exc
        if not _wait_for_search_completion(client, search_id, 5):
            message = t("download.slsk.search_unfinished", query=query, id=search_id)
            logger.error(message)
            raise SlskdError(message)
    return search_id


def _rank_candidates(responses: list[dict], query_norm: str, require_artist: str = "",
                     blocked_users: set[str] | None = None, requested: str = ""):
    """
    Scores all search responses and returns a quality-sorted list of matching
    MP3 candidates (>= MIN_BITRATE).

    Returns: list of (username, file_dict, score), best result first.
    Selection criteria (weighted in this order):
      - file is MP3 and bitRate >= MIN_BITRATE
      - match score against "artist title" >= MATCH_THRESHOLD
      - free upload slot (if REQUIRE_FREE_SLOT)
      - prioritization: singles/albums BEFORE compilations (compilations are
        NOT discarded, only sorted to the back - so you still get them if there
        is nothing else).
      - then: highest score, then highest bitrate, then fastest upload

    require_artist: if set (title-only fallback), the artist name MUST appear
    in the file path. Guards against cover versions when only the title was
    searched for.
    """
    candidates = []
    for resp in responses or []:
        username = resp.get("username")
        has_slot = resp.get("hasFreeUploadSlot", False)
        speed = resp.get("uploadSpeed", 0)
        if config.REQUIRE_FREE_SLOT and not has_slot:
            continue
        # Skip a provider that already delivered a bad/upsampled file for THIS
        # song (flagged by charts-import) - otherwise the same junk would end up
        # at the top again on the re-search.
        if blocked_users and username in blocked_users:
            logger.debug(t("download.slsk.provider_blocked", user=username))
            continue
        for f in resp.get("files", []):
            if f.get("isLocked"):
                continue
            if not _is_mp3(f):
                continue
            bitrate = f.get("bitRate", 0) or 0
            if bitrate < config.MIN_BITRATE:
                continue
            filename = f.get("filename", "")
            bad = has_excluded_keyword(filename, config.EXCLUDE_KEYWORDS, requested)
            if bad:
                logger.debug(t("download.slsk.rejected_keyword", keyword=bad, filename=filename))
                continue
            if not requested_variant_matches(filename, requested, config.EXCLUDE_KEYWORDS):
                continue
            # DJ pool edit (ends in a BPM number)? Discard, we want originals.
            if looks_like_dj_edit(filename, requested):
                logger.debug(t("download.slsk.rejected_dj_edit", filename=filename))
                continue
            # Title-only fallback: artist MUST be in the path (cover guard).
            if require_artist and not artist_in_path(require_artist, filename):
                logger.debug(t("download.slsk.rejected_artist_not_in_path",
                               artist=require_artist, filename=filename))
                continue
            score = match_score(query_norm, filename)
            if score < config.MATCH_THRESHOLD:
                continue
            # 1 = single/album (preferred), 0 = compilation (lower priority).
            not_compilation = 0 if is_compilation(filename, requested) else 1
            # With REJECT_COMPILATIONS: do not even allow compilation hits as a
            # candidate. The song then stays "missing" until a real single/album
            # version shows up (no sampler tracks in the library).
            if config.REJECT_COMPILATIONS and not not_compilation:
                logger.debug(t("download.slsk.rejected_compilation", filename=filename))
                continue
            candidates.append((not_compilation, score, bitrate, speed, username, f))

    if not candidates:
        return []

    # Order: non-compilation first, then score, bitrate, upload speed.
    candidates.sort(key=lambda c: (c[0], c[1], c[2], c[3]), reverse=True)
    return [(username, f, score) for _nc, score, _br, _sp, username, f in candidates]


def _pick_best(responses: list[dict], query_norm: str, require_artist: str = ""):
    """Best single hit (username, file_dict, score) or None. Wrapper around
    _rank_candidates for callers that only need exactly one hit."""
    ranked = _rank_candidates(responses, query_norm, require_artist)
    if not ranked:
        return None
    username, f, score = ranked[0]
    if is_compilation(f.get("filename", "")):
        logger.info(t("download.slsk.only_compilation"))
    return username, f, score


def _search_and_collect(client, query: str) -> list[dict]:
    """Runs a search and returns the responses. Raises SlskdError."""
    search_id = _run_search(client, query)  # may raise SlskdError
    if not search_id:
        return []
    try:
        return client.searches.search_responses(search_id) or []
    except Exception as e:
        logger.error(t("download.slsk.responses_failed", query=query, error=e))
        raise SlskdError(str(e)) from e
    finally:
        try:
            if not client.searches.delete(search_id):
                logger.warning(t("download.slsk.search_cleanup_failed", id=search_id,
                                 error="Deletion was not accepted"))
        except requests.RequestException as exc:
            logger.warning(t("download.slsk.search_cleanup_failed", id=search_id, error=exc))


def find_candidates(client, artist: str, title: str,
                    blocked_users: set[str] | None = None) -> list[tuple[str, dict, float]]:
    """
    Searches the song and returns ALL matching hits as a quality-sorted list
    [(username, file, score), ...] (best first) or [].

    Purpose: the caller can trigger the candidates for download in order, in
    case the best provider (Soulseek peer) is currently offline / rejects the
    upload (retry across multiple providers).

    blocked_users: providers (Soulseek users) that already delivered a
    bad/upsampled file for EXACTLY THIS song (flagged by charts-import). Are
    filtered out of the hits so the same junk is not loaded again.

    Two-stage (like find_download):
      1. Search with "Artist Title".
      2. If stage 1 yields nothing: fallback with ONLY the title (with a strict
         artist check so no cover version is loaded).

    Raises SlskdError on a connection/API error.
    """
    query = f"{artist} {title}".strip()
    query_norm = normalize(query)

    # Stage 1: artist + title
    responses = _search_and_collect(client, query)
    ranked = _rank_candidates(responses, query_norm, blocked_users=blocked_users,
                              requested=query)
    if ranked:
        return ranked

    # Stage 2: fallback with only the title (with a strict artist check).
    title_query = title.strip()
    if normalize(title_query) == query_norm:
        return []  # artist was empty/identical, no extra attempt needed
    if not any(len(term) > 1 and not term.startswith("-")
               for term in title_query.split(" ")):
        logger.warning(t("download.slsk.invalid_title_fallback", title=title_query))
        return []
    logger.info(t("download.slsk.title_only_fallback", title=title_query))
    responses = _search_and_collect(client, title_query)
    return _rank_candidates(responses, query_norm, require_artist=artist,
                            blocked_users=blocked_users, requested=query)


def find_download(client, artist: str, title: str,
                  blocked_users: set[str] | None = None):
    """
    Searches the song and returns the best hit as (username, file, score) or
    None. Thin wrapper around find_candidates for callers that only need
    exactly one hit.
    """
    ranked = find_candidates(client, artist, title, blocked_users=blocked_users)
    return ranked[0] if ranked else None


def enqueue(client, username: str, file_dict: dict) -> bool:
    """Trigger a download, requiring slskd to confirm the requested file."""
    try:
        url = client.transfers.api_url + f"/transfers/downloads/{quote(username, safe='')}"
        response = client.transfers.session.post(url, json=[file_dict])
        response.raise_for_status()
    except requests.RequestException as e:
        logger.error(t("download.slsk.enqueue_failed", user=username,
                       filename=file_dict.get("filename"), error=e))
        return False
    try:
        result = response.json()
    except ValueError as e:
        raise SlskdEnqueueUncertain(t("download.slsk.enqueue_unconfirmed",
                                     user=username, filename=file_dict.get("filename"))) from e
    enqueued = result.get("enqueued") if isinstance(result, dict) else None
    failed = result.get("failed") if isinstance(result, dict) else None
    filename = file_dict.get("filename")
    if (response.status_code == 201 and isinstance(enqueued, list)
            and len(enqueued) == 1 and isinstance(enqueued[0], dict)
            and isinstance(failed, list) and not failed
            and isinstance(filename, str) and filename
            and enqueued[0].get("filename") == filename):
        return True
    raise SlskdEnqueueUncertain(t("download.slsk.enqueue_unconfirmed",
                                 user=username, filename=file_dict.get("filename")))


# slskd transfer states are composite strings, e.g.:
#   "Completed, Succeeded"  -> succeeded
#   "Completed, Errored"    -> error
#   "Completed, Aborted"    -> aborted
#   "Completed, TimedOut"   -> timeout
#   "Completed, Rejected"   -> rejected
#   "Completed, Cancelled"  -> cancelled
# A download counts as failed if it is finished ("Completed") but NOT
# "Succeeded". Running downloads (e.g. "InProgress", "Queued") are neither
# success nor failure - we leave them running.
_FAILED_MARKERS = ("aborted", "errored", "cancelled", "canceled",
                   "timedout", "rejected", "failed")


def _classify_state(state_str: str) -> str:
    """
    Classifies an slskd transfer state: 'succeeded', 'failed' or 'pending'.
    """
    s = (state_str or "").lower()
    if "succeeded" in s:
        return "succeeded"
    if "completed" in s and any(m in s for m in _FAILED_MARKERS):
        return "failed"
    if any(m in s for m in _FAILED_MARKERS):
        return "failed"
    return "pending"


def _all_downloads(client) -> list[dict]:
    """Fetches all downloads (incl. removed) as a flat TransferedFile list."""
    files: list[dict] = []
    try:
        transfers = client.transfers.get_all_downloads(includeRemoved=False)
    except Exception as e:
        logger.error(t("download.slsk.downloads_list_failed", error=e))
        return files
    for user in transfers or []:
        username = user.get("username")
        for directory in user.get("directories", []) or []:
            for f in directory.get("files", []) or []:
                f = dict(f)
                f.setdefault("username", username)
                files.append(f)
    return files


def check_download_states(client, requested: dict) -> tuple[list[str], list[tuple[str, dict]]]:
    """
    Checks the current slskd status for the downloads recorded in the state.

    Returns:
      - failed_keys: list of state keys whose download failed (should be
        removed from the state and loaded again).
      - to_cleanup: list of (username, file_dict) of the failed slskd transfers
        that should be cleaned up in slskd.
    """
    downloads = _all_downloads(client)
    if not downloads:
        return [], []

    # Index: (username, filename) -> state
    index: dict[tuple[str, str], str] = {}
    raw: dict[tuple[str, str], dict] = {}
    for f in downloads:
        key = (f.get("username"), f.get("filename"))
        index[key] = f.get("state", "")
        raw[key] = f

    failed_keys: list[str] = []
    to_cleanup: list[tuple[str, dict]] = []

    for state_key, entry in requested.items():
        if not isinstance(entry, dict):
            continue  # old format without username/filename -> not checkable
        username = entry.get("username")
        filename = entry.get("filename")
        if not username or not filename:
            continue
        dl_state = index.get((username, filename))
        if dl_state is None:
            continue  # download (no longer) known -> leave it alone
        if _classify_state(dl_state) == "failed":
            logger.info(t("download.slsk.failed_detected", state=dl_state,
                          artist=entry.get("artist"), title=entry.get("title")))
            failed_keys.append(state_key)
            to_cleanup.append((username, raw[(username, filename)]))

    return failed_keys, to_cleanup


def cleanup_failed(client, to_cleanup: list[tuple[str, dict]]) -> None:
    """Removes failed downloads in slskd (to keep the list clean)."""
    for username, f in to_cleanup:
        try:
            client.transfers.cancel_download(
                username=username, id=f.get("id"), remove=True
            )
        except Exception as e:
            logger.debug(t("download.slsk.cleanup_failed", error=e))


def _parse_requested_at(value: str) -> float | None:
    """
    Parse slskd's ISO 'requestedAt' timestamp into a UTC unix timestamp.
    slskd emits values like '2026-10-02T19:13:32.1720171' (sometimes with a
    trailing 'Z', sometimes with sub-second digits beyond microseconds). Be
    liberal: trim to microseconds, treat a naive value as UTC. Returns None if
    it cannot be parsed (then the transfer is treated as "no age known").
    """
    if not value:
        return None
    from datetime import datetime, timezone
    s = value.strip()
    s = s[:-1] if s.endswith("Z") else s
    # Trim fractional seconds to 6 digits (datetime cannot do 7).
    if "." in s:
        head, frac = s.split(".", 1)
        s = head + "." + frac[:6]
    for fmt in ("%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S"):
        try:
            dt = datetime.strptime(s, fmt).replace(tzinfo=timezone.utc)
            return dt.timestamp()
        except ValueError:
            continue
    return None


def cleanup_stale_downloads(client, stale_hours: int, now: float | None = None) -> int:
    """
    Housekeeping for slskd's download list, run once per charts-download pass.
    Cancels + removes transfers that are dead weight, INDEPENDENT of whether
    they still map to a song in the state:

      - FAILED transfers (Completed + Errored/TimedOut/Rejected/Cancelled/
        Aborted): removed regardless of age.
      - STUCK transfers: a peer accepted the request but never sent a byte
        (bytesTransferred == 0, not succeeded, typically "Queued, Remotely")
        AND the request is older than stale_hours. Recent/fresh queued
        transfers are left alone so a just-started download is never killed.

    Succeeded and actively-progressing transfers are never touched. Returns the
    number of transfers removed. Never raises (housekeeping must not break a
    run).
    """
    import time as _time
    now = _time.time() if now is None else now
    cutoff = now - stale_hours * 3600
    removed = 0
    for f in _all_downloads(client):
        state = f.get("state", "")
        cls = _classify_state(state)
        if cls == "succeeded":
            continue
        is_failed = cls == "failed"
        bytes_done = f.get("bytesTransferred", 0) or 0
        is_stuck = False
        if not is_failed and bytes_done == 0:
            # 0 bytes and not failed -> only kill if provably old enough.
            ts = _parse_requested_at(f.get("requestedAt", ""))
            if ts is not None and ts < cutoff:
                is_stuck = True
        if not (is_failed or is_stuck):
            continue
        try:
            client.transfers.cancel_download(
                username=f.get("username"), id=f.get("id"), remove=True)
            removed += 1
            logger.info(t("download.slsk.stale_removed",
                          state=state, filename=f.get("filename", "?")))
        except Exception as e:
            logger.debug(t("download.slsk.cleanup_failed", error=e))
    if removed:
        logger.info(t("download.slsk.stale_summary", count=removed, hours=stale_hours))
    return removed
