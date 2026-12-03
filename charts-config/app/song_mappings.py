"""Persistent, explicit aliases from source songs to library files."""

import fcntl
import json
import logging
import os
import stat
import tempfile
import unicodedata
from contextlib import contextmanager
from functools import lru_cache


FILENAME = ".charts-song-mappings.json"
_AUDIO = {".mp3", ".flac", ".m4a", ".aac", ".ogg", ".opus", ".wav", ".wma", ".aif", ".aiff"}
logger = logging.getLogger(__name__)


def key(artist: str, title: str) -> str:
    def clean(value: str) -> str:
        return " ".join(unicodedata.normalize("NFKC", value).casefold().split())

    return json.dumps([clean(artist), clean(title)], ensure_ascii=False, separators=(",", ":"))


def load(charts_dir: str) -> dict:
    path = os.path.join(charts_dir, FILENAME)
    try:
        stat = os.stat(path)
    except FileNotFoundError:
        return {}
    return dict(_load_cached(path, stat.st_ino, stat.st_mtime_ns, stat.st_size))


@lru_cache(maxsize=32)
def _load_cached(path: str, inode: int, modified: int, size: int) -> dict:
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("songs"), dict):
        raise ValueError(f"Invalid song mappings: {path}")
    songs = data["songs"]
    for k, item in songs.items():
        if (not isinstance(item, dict)
                or not all(isinstance(item.get(field), str) and item[field]
                           for field in ("artist", "title", "path"))
                or k != key(item["artist"], item["title"])):
            raise ValueError(f"Invalid song mapping entry: {path}")
    return songs


def resolve(music_dir: str, relative_path: str) -> str | None:
    if not relative_path or os.path.isabs(relative_path):
        return None
    root = os.path.realpath(music_dir)
    path = os.path.realpath(os.path.join(root, relative_path))
    if not path.startswith(root + os.sep):
        return None
    if os.path.splitext(path)[1].lower() not in _AUDIO:
        return None
    if any(part.startswith(".") for part in os.path.relpath(path, root).split(os.sep)):
        return None
    try:
        if not stat.S_ISREG(os.stat(path).st_mode):
            return None
    except (FileNotFoundError, NotADirectoryError):
        return None
    return path


def find(songs: dict, music_dir: str, artist: str, title: str) -> str | None:
    entry = songs.get(key(artist, title))
    if not entry:
        return None
    path = resolve(music_dir, entry["path"])
    if path is None:
        logger.warning("Mapped library file is unavailable for %s - %s: %s",
                       artist, title, entry["path"])
    return path


def find_current(charts_dir: str, music_dir: str, artist: str, title: str) -> str | None:
    return find(load(charts_dir), music_dir, artist, title)


@contextmanager
def _lock(charts_dir: str):
    os.makedirs(charts_dir, exist_ok=True)
    with open(os.path.join(charts_dir, FILENAME + ".lock"), "a", encoding="utf-8") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def update(charts_dir: str, artist: str, title: str, path: str | None) -> None:
    if not artist.strip() or not title.strip():
        raise ValueError("Artist and title must not be empty")
    with _lock(charts_dir):
        songs = load(charts_dir)
        if path is None:
            songs.pop(key(artist, title), None)
        else:
            songs[key(artist, title)] = {"artist": artist.strip(), "title": title.strip(), "path": path}
        fd, tmp = tempfile.mkstemp(prefix=".song-mappings-", dir=charts_dir)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"version": 1, "songs": songs}, handle, ensure_ascii=False, indent=2)
            os.replace(tmp, os.path.join(charts_dir, FILENAME))
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
