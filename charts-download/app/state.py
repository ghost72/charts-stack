"""
Persistent state: which songs have already been requested/loaded.

Prevents the same song from being searched and loaded again on every run.
Stored as JSON, the key is "normalized_artist|normalized_title".
"""

import json
import logging
import os
import time

from . import config
from .i18n import t
from .matching import normalize

logger = logging.getLogger(__name__)


def _key(artist: str, title: str) -> str:
    return f"{normalize(artist)}|{normalize(title)}"


def _seed_order(orders: dict, keys) -> None:
    last = max(orders.values(), default=0)
    for key in keys:
        if key not in orders:
            last += 1
            orders[key] = last


def seed_search_order(state: dict, entries: list[tuple]) -> None:
    orders = state.setdefault("search_order", {})
    _seed_order(orders, (_key(artist, title) for _, artist, title, _ in entries))


def search_order(state: dict, artist: str, title: str) -> int:
    return state.get("search_order", {}).get(_key(artist, title), 0)


def mark_search(state: dict, artist: str, title: str) -> None:
    orders = state.setdefault("search_order", {})
    orders[_key(artist, title)] = max(orders.values(), default=0) + 1


def prune_search_order(state: dict, entries: list[tuple]) -> None:
    orders = state.get("search_order")
    if orders is not None:
        active = {_key(artist, title) for _, artist, title, _ in entries}
        state["search_order"] = {key: value for key, value in orders.items() if key in active}


def seed_source_search_order(state: dict, sources: list[str]) -> None:
    orders = state.setdefault("source_search_order", {})
    active = set(sources)
    state["source_search_order"] = {key: value for key, value in orders.items() if key in active}
    _seed_order(state["source_search_order"], sources)


def source_search_order(state: dict, source: str) -> int:
    return state.get("source_search_order", {}).get(source, 0)


def mark_source_search(state: dict, source: str) -> None:
    orders = state.setdefault("source_search_order", {})
    orders[source] = max(orders.values(), default=0) + 1


def energy_search_order(state: dict, artist: str, title: str) -> int:
    return state.get("energy_search_order", {}).get(_key(artist, title), 0)


def mark_energy_search(state: dict, artist: str, title: str) -> None:
    orders = state.setdefault("energy_search_order", {})
    orders[_key(artist, title)] = max(orders.values(), default=0) + 1


def prune_energy_search_order(state: dict, entries: list[tuple]) -> None:
    orders = state.get("energy_search_order")
    if orders is not None:
        active = {_key(artist, title) for _, artist, title, _ in entries}
        state["energy_search_order"] = {
            key: value for key, value in orders.items() if key in active
        }


def enqueue_failure_order(state: dict, artist: str, title: str) -> int:
    value = state.get("enqueue_failure_order", {}).get(_key(artist, title), 0)
    return value if isinstance(value, int) and value > 0 else 0


def mark_enqueue_failure(state: dict, artist: str, title: str) -> None:
    orders = state.setdefault("enqueue_failure_order", {})
    orders[_key(artist, title)] = max(
        (value for value in orders.values() if isinstance(value, int) and value > 0),
        default=0,
    ) + 1


def clear_enqueue_failure(state: dict, artist: str, title: str) -> None:
    state.get("enqueue_failure_order", {}).pop(_key(artist, title), None)


def prune_enqueue_failures(state: dict, entries: list[tuple]) -> None:
    orders = state.get("enqueue_failure_order")
    if orders is not None:
        active = {_key(artist, title) for _, artist, title, _ in entries}
        state["enqueue_failure_order"] = {
            key: value for key, value in orders.items() if key in active
        }


def load() -> dict:
    """Loads the state. Empty dict if the file is missing/invalid."""
    try:
        with open(config.STATE_FILE, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict) and "requested" in data:
            data.setdefault("failed", {})
            data.setdefault("blocked_providers", {})
            return data
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        pass
    return {"requested": {}, "failed": {}, "blocked_providers": {}}


def save(state: dict) -> bool:
    """Writes the state atomically."""
    try:
        os.makedirs(os.path.dirname(config.STATE_FILE), exist_ok=True)
        tmp = config.STATE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(state, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, config.STATE_FILE)
        return True
    except OSError as e:
        logger.error(t("download.state.save_failed", error=e))
        return False


def already_requested(state: dict, artist: str, title: str) -> bool:
    return _key(artist, title) in state.get("requested", {})


def mark_requested(state: dict, artist: str, title: str,
                   username: str, filename: str) -> None:
    """
    Records a requested download incl. slskd reference (username + filename),
    so a later run can track the download status and release failures.
    """
    state.setdefault("requested", {})[_key(artist, title)] = {
        "artist": artist,
        "title": title,
        "username": username,
        "filename": filename,
    }


def clear_requested(state: dict, artist: str, title: str) -> None:
    """Removes an entry so the song is searched/loaded again."""
    state.get("requested", {}).pop(_key(artist, title), None)


# --- Failed searches (cooldown) ---
# A song that was searched for but not found in sufficient quality is recorded
# with a timestamp and skipped for SEARCH_COOLDOWN_HOURS. This keeps
# permanently unfindable songs (e.g. many Mundart titles) from blocking the
# MAX_PER_RUN quota on EVERY run so the findable songs get through. After the
# cooldown expires the search is retried (in case someone now shares a good
# version).

def mark_failed(state: dict, artist: str, title: str) -> None:
    """Records an unsuccessful search with the current timestamp."""
    state.setdefault("failed", {})[_key(artist, title)] = {
        "artist": artist,
        "title": title,
        "ts": int(time.time()),
    }


def in_cooldown(state: dict, artist: str, title: str, cooldown_hours: int) -> bool:
    """
    True if the song was recently (within cooldown_hours) searched without
    success and should therefore be skipped. cooldown_hours <= 0 = no cooldown
    (always search again).
    """
    if cooldown_hours <= 0:
        return False
    entry = state.get("failed", {}).get(_key(artist, title))
    if not entry:
        return False
    age = time.time() - entry.get("ts", 0)
    return age < cooldown_hours * 3600


def clear_failed(state: dict, artist: str, title: str) -> None:
    """Removes a failed-attempt entry (e.g. after a successful download)."""
    state.get("failed", {}).pop(_key(artist, title), None)


# --- Per-song provider block list ---
# charts-import remembers (via blocked_providers in the state) which Soulseek
# provider delivered a bad/upsampled file for a given song. This combination
# (song, username) is skipped on the next search - so the same junk is not
# loaded endlessly from the same provider. Deliberately PER SONG (not global):
# the same provider may have a good file for other songs. The block expires
# after BLOCK_TTL_DAYS so a provider that has since replaced its file gets
# another chance.

def blocked_providers_for(state: dict, artist: str, title: str,
                          ttl_days: int) -> set[str]:
    """
    Returns the currently (not yet expired) blocked provider names for this
    song. Expired entries (older than ttl_days) are removed from the state at
    the same time (lazy cleanup). ttl_days <= 0 -> never expire.
    """
    key = _key(artist, title)
    song_block = state.get("blocked_providers", {}).get(key)
    if not isinstance(song_block, dict) or not song_block:
        return set()

    if ttl_days and ttl_days > 0:
        cutoff = time.time() - ttl_days * 86400
        expired = [user for user, ts in song_block.items()
                   if not isinstance(ts, (int, float)) or ts < cutoff]
        for user in expired:
            song_block.pop(user, None)
        if not song_block:
            # Remove the whole song entry if no block is active anymore.
            state.get("blocked_providers", {}).pop(key, None)

    return set(song_block.keys())
