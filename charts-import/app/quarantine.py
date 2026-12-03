"""Conservative quarantine tracking and reversible cleanup."""

import json
import logging
import math
import os
import re
import shutil
import tempfile
import time
import unicodedata
import uuid
import wave

from mutagen import File as MutagenFile, MutagenError
from mutagen.flac import StreamInfo as FLACInfo
from mutagen.mp3 import MPEGInfo

from . import config, quality, tags
from .i18n import t

logger = logging.getLogger(__name__)
_INDEX_NAME = ".charts-quarantine-index.json"
_TRASH_NAME = "quarantine"
_TRASH_SUFFIX = ".trashinfo.json"


def _key(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def _identity(path: str) -> tuple[str, str] | None:
    entry = tags.manifest_lookup(path)
    if isinstance(entry, dict) and not re.search(r"\s\(\d+\)\.[^.]+$", os.path.basename(path)):
        artist, title = entry.get("artist"), entry.get("title")
        if isinstance(artist, str) and isinstance(title, str) and artist.strip() and title.strip():
            return artist.strip(), title.strip()
    try:
        audio = MutagenFile(path, easy=True)
        if audio is None:
            return None
        artist = tags._first_tag(audio, "albumartist", "artist", "TPE2", "TPE1")
        title = tags._first_tag(audio, "title", "TIT2")
        if artist and title and _key(artist) != "unknown artist":
            return artist, title
    except (OSError, ValueError, TypeError, MutagenError) as exc:
        logger.warning(t("import.quarantine.metadata_failed", path=path, error=exc))
    return None


def _good_library_file(path: str) -> bool:
    if config.MIN_BITRATE <= 0:
        logger.error(t("import.quarantine.invalid_bitrate"))
        return False
    try:
        audio = MutagenFile(path)
        if audio is None or audio.info is None:
            return False
        duration = getattr(audio.info, "length", 0) or 0
        if duration <= 0 or duration < config.MIN_DURATION_SECONDS:
            return False
        info = audio.info
        if isinstance(info, FLACInfo) or getattr(info, "codec", None) == "alac":
            return True
        if path.lower().endswith(".wav"):
            with wave.open(path, "rb") as wav:
                return wav.getcomptype() == "NONE"
        if not isinstance(info, MPEGInfo) or getattr(info, "layer", None) != 3:
            return False
        bitrate = int((getattr(info, "bitrate", 0) or 0) / 1000)
        if bitrate < config.MIN_BITRATE:
            return False
        if config.REJECT_UPSAMPLED and bitrate >= config.REJECT_UPSAMPLED_MIN_BITRATE:
            upsampled, measured, _ = quality.is_upsampled(
                path, bitrate, tolerance_khz=config.CUTOFF_TOLERANCE_KHZ,
                min_check_bitrate=config.REJECT_UPSAMPLED_MIN_BITRATE)
            return measured is not None and math.isfinite(measured) and measured > 0 and not upsampled
        return True
    except (OSError, ValueError, TypeError, wave.Error, MutagenError) as exc:
        logger.warning(t("import.quarantine.quality_failed", path=path, error=exc))
        return False


def _has_good_replacement(identity: tuple[str, str]) -> bool:
    artist, title = identity
    if not _key(artist) or not _key(title) or _key(artist) == "unknown artist":
        return False
    try:
        with os.scandir(config.MUSIC_DIR) as entries:
            dirs = [entry.path for entry in entries
                    if not entry.name.startswith(".") and entry.is_dir(follow_symlinks=False)
                    and _key(entry.name) == _key(artist)]
        if len(dirs) != 1:
            return False
        candidates = []
        def raise_walk_error(exc):
            raise exc

        for root, dirs_in_root, files in os.walk(dirs[0], followlinks=False, onerror=raise_walk_error):
            dirs_in_root[:] = [name for name in dirs_in_root
                               if not name.startswith(".") and not os.path.islink(os.path.join(root, name))]
            for name in files:
                path = os.path.join(root, name)
                if name.startswith(".") or os.path.islink(path):
                    continue
                if os.path.splitext(name)[1].lower() not in config.AUDIO_EXTENSIONS:
                    continue
                audio = MutagenFile(path, easy=True)
                if audio is None:
                    continue
                candidate_artist = tags._first_tag(audio, "albumartist", "artist", "TPE2", "TPE1")
                candidate_title = tags._first_tag(audio, "title", "TIT2")
                if candidate_artist and _key(candidate_artist) != _key(artist):
                    continue
                if candidate_title and _key(candidate_title) == _key(title):
                    candidates.append(path)
        return len(candidates) == 1 and _good_library_file(candidates[0])
    except (OSError, ValueError, TypeError, MutagenError) as exc:
        logger.warning(t("import.quarantine.match_failed", artist=artist, title=title, error=exc))
        return False


def _fingerprint(st: os.stat_result) -> list[int]:
    return [st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns]


def _load_index(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as file:
            data = json.load(file)
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("files"), dict):
        raise ValueError("invalid quarantine index")
    return data["files"]


def _write_index(path: str, entries: dict) -> None:
    fd, temp = tempfile.mkstemp(prefix=".charts-quarantine-", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump({"version": 1, "files": entries}, file, ensure_ascii=False)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def _move_to_trash(path: str, st: os.stat_result, now: float) -> bool:
    trash = os.path.join(config.MUSIC_DIR, ".charts-trash")
    root = os.path.join(trash, _TRASH_NAME)
    directory = record_path = destination = None
    try:
        if os.path.islink(trash) or os.path.islink(root):
            raise OSError("quarantine trash must not be a symbolic link")
        os.makedirs(root, exist_ok=True)
        if _fingerprint(os.stat(path, follow_symlinks=False)) != _fingerprint(st) or os.path.islink(path):
            raise OSError("quarantine file changed during cleanup")
        directory = os.path.join(root, f"{int(now)}-{uuid.uuid4().hex}")
        os.mkdir(directory)
        name = os.path.basename(path)
        record_path = os.path.join(directory, name + _TRASH_SUFFIX)
        destination = os.path.join(directory, name)
        with open(record_path, "x", encoding="utf-8") as file:
            json.dump({"version": 1, "name": name, "size": st.st_size, "mtime_ns": st.st_mtime_ns}, file)
        shutil.move(path, destination)
        return True
    except OSError as exc:
        logger.error(t("import.quarantine.trash_move_failed", path=path, error=exc))
        if directory and os.path.exists(path) and destination and not os.path.lexists(destination):
            try:
                if record_path and os.path.exists(record_path):
                    os.unlink(record_path)
                os.rmdir(directory)
            except OSError as cleanup_exc:
                logger.warning(t("import.cleanup.dir_not_removed", path=directory, error=cleanup_exc))
        return False


def cleanup_rejected(days: int) -> int:
    root = config.REJECTED_DIR
    if not os.path.isdir(root) or os.path.islink(root):
        return 0
    now = time.time()
    index_path = os.path.join(config.CHARTS_STATE_DIR, _INDEX_NAME)
    try:
        old = _load_index(index_path)
        files = []
        entries = {}
        with os.scandir(root) as iterator:
            for item in iterator:
                if (item.name.startswith(".") or not item.is_file(follow_symlinks=False)
                        or os.path.splitext(item.name)[1].lower() not in config.AUDIO_EXTENSIONS):
                    continue
                st = item.stat(follow_symlinks=False)
                fingerprint = _fingerprint(st)
                prior = old.get(item.name)
                first = prior.get("first_seen") if isinstance(prior, dict) else None
                if (not isinstance(first, (int, float)) or isinstance(first, bool)
                        or not math.isfinite(first)
                        or not isinstance(prior, dict) or prior.get("fingerprint") != fingerprint
                        or first < 0 or first > now):
                    first = now
                entries[item.name] = {"fingerprint": fingerprint, "first_seen": first}
                files.append((item.path, st, first))
        _write_index(index_path, entries)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        logger.error(t("import.quarantine.tracking_failed", error=exc))
        return 0

    removed = 0
    for path, st, first in files:
        expired = days > 0 and now - first >= days * 86400
        identity = None if expired else _identity(path)
        matched = identity is not None and _has_good_replacement(identity)
        if (matched or expired) and _move_to_trash(path, st, now):
            removed += 1
            reason = t("import.quarantine.reason_replaced" if matched else "import.quarantine.reason_expired")
            logger.info(t("import.quarantine.trash_moved", path=path, reason=reason))
    return removed


def cleanup_trash(days: int) -> int:
    if days <= 0:
        return 0
    trash = os.path.join(config.MUSIC_DIR, ".charts-trash")
    root = os.path.join(trash, _TRASH_NAME)
    if not os.path.isdir(root) or os.path.islink(root) or os.path.islink(trash):
        return 0
    cutoff = time.time() - days * 86400
    removed = 0
    try:
        with os.scandir(root) as entries:
            for entry in entries:
                match = re.fullmatch(r"(\d+)-[0-9a-f]{32}", entry.name)
                if not match or not entry.is_dir(follow_symlinks=False) or int(match.group(1)) > cutoff:
                    continue
                try:
                    with os.scandir(entry.path) as children:
                        records = [child.name for child in children
                                   if child.name.endswith(_TRASH_SUFFIX)
                                   and child.is_file(follow_symlinks=False)]
                    if len(records) != 1:
                        raise ValueError("missing or ambiguous trash record")
                    record_path = os.path.join(entry.path, records[0])
                    if os.path.islink(record_path):
                        raise ValueError("trash record is a symbolic link")
                    with open(record_path, encoding="utf-8") as file:
                        record = json.load(file)
                    name = record.get("name") if isinstance(record, dict) else None
                    if (not isinstance(record, dict) or record.get("version") != 1
                            or not isinstance(name, str) or name in {"", ".", ".."}
                            or os.path.basename(name) != name or name + _TRASH_SUFFIX != records[0]):
                        raise ValueError("invalid trash record")
                    path = os.path.join(entry.path, name)
                    if os.path.islink(path) or not os.path.isfile(path):
                        raise ValueError("trash file missing or symbolic link")
                    st = os.stat(path, follow_symlinks=False)
                    if st.st_size != record.get("size") or st.st_mtime_ns != record.get("mtime_ns"):
                        raise ValueError("trash file changed")
                    os.remove(path)
                    removed += 1
                    os.remove(record_path)
                    try:
                        os.rmdir(entry.path)
                    except OSError as exc:
                        logger.debug(t("import.cleanup.dir_not_removed", path=entry.path, error=exc))
                except (OSError, ValueError, json.JSONDecodeError) as exc:
                    logger.error(t("import.quarantine.trash_delete_failed", path=entry.path, error=exc))
    except OSError as exc:
        logger.error(t("import.quarantine.trash_scan_failed", path=root, error=exc))
    return removed
