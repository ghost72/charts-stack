"""Read-only, manifest-scoped screening for possible clipped audio."""

import json
import logging
import os
import re
import subprocess
import tempfile
import time
from datetime import datetime, timezone

from . import config, library, notify, status
from .i18n import t
from .matching import normalize

logger = logging.getLogger(__name__)
REPORT_NAME = "sound-check.json"
CONFIRMED_FILE = "sound-check-confirmed.json"
_PEAK = re.compile(r"Peak level dB:\s*([-+\d.]+)")
_COUNT = re.compile(r"Peak count:\s*(\d+)")


def _atomic_write(path: str, data: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".sound-check-", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _load(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        return {"version": 1, "files": {}, "notified": {}, "last_push": 0}
    if (not isinstance(data, dict) or data.get("version") != 1
            or not isinstance(data.get("files"), dict)
            or not isinstance(data.get("notified"), dict)):
        raise ValueError(f"Invalid sound-check state: {path}")
    return data


def _manifest_keys() -> dict[tuple[str, str], dict[str, str]]:
    with open(config.MANIFEST_FILE, encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict) or not isinstance(data.get("entries"), dict):
        raise ValueError("Invalid charts manifest")
    keys = {}
    for item in data["entries"].values():
        if not isinstance(item, dict):
            raise ValueError("Invalid charts manifest entry")
        artist, title = item.get("artist"), item.get("title")
        if isinstance(artist, str) and isinstance(title, str):
            key = normalize(artist), normalize(title)
            if all(key):
                keys.setdefault(key, {"artist": artist, "title": title})
    return keys


def _confirmed() -> dict[str, str]:
    path = os.path.join(status.STATUS_DIR, CONFIRMED_FILE)
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        return {}
    if (not isinstance(data, dict) or data.get("version") != 1
            or not isinstance(data.get("files"), dict)
            or not all(isinstance(path, str) and isinstance(signature, str)
                       for path, signature in data["files"].items())):
        raise ValueError("Invalid sound check confirmations")
    return data["files"]


def _measure(path: str) -> tuple[float, int]:
    result = subprocess.run(
        ["ffmpeg", "-nostdin", "-hide_banner", "-i", path, "-map", "0:a:0",
         "-af", "aformat=sample_fmts=s16,astats=metadata=0:reset=0",
         "-f", "null", "-"],
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
        timeout=60, check=True,
    )
    # Each astats line has its own prefix; use the last overall values.
    peaks = _PEAK.findall(result.stderr)
    counts = _COUNT.findall(result.stderr)
    if not peaks or not counts or "Overall" not in result.stderr:
        raise ValueError("ffmpeg did not produce peak statistics")
    return float(peaks[-1]), int(counts[-1])


def _notification_message(count: int, checked: int, pending: int, errors: int) -> str:
    return "\n".join([
        f"<b>{t('upgrade.sound.heading')}</b>",
        "",
        t("upgrade.sound.new_suspects", count=count),
        t("upgrade.sound.progress", checked=checked, pending=pending, errors=errors),
        "",
        t("upgrade.sound.disclaimer"),
        t("upgrade.sound.location"),
    ])


def run() -> None:
    keys = _manifest_keys()
    if not os.path.isdir(config.MUSIC_DIR):
        raise OSError(f"Music directory unavailable: {config.MUSIC_DIR}")
    path = os.path.join(status.STATUS_DIR, REPORT_NAME)
    data = _load(path)
    previous = data["files"]
    current = {}
    checked = 0
    pending = 0
    pending_rows = []
    candidates = []
    matched = {}
    def walk_error(exc):
        raise exc

    music_root = os.path.realpath(config.MUSIC_DIR)
    for root, dirs, names in os.walk(config.MUSIC_DIR, onerror=walk_error):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in library._SKIP_DIR_NAMES]
        for name in sorted(names):
            full = os.path.join(root, name)
            if os.path.splitext(name)[1].lower() not in library.AUDIO_EXTENSIONS:
                continue
            if os.path.commonpath((music_root, os.path.realpath(full))) != music_root:
                logger.warning("Skipping audio outside music directory: %s", full)
                continue
            artist, title = library._read_artist_title(full)
            key = normalize(artist), normalize(title)
            if key not in keys:
                continue
            rel = os.path.relpath(full, config.MUSIC_DIR)
            matched.setdefault(key, []).append(rel)
            stat = os.stat(full)
            signature = f"{stat.st_mtime_ns}:{stat.st_size}"
            old = previous.get(rel)
            if isinstance(old, dict) and old.get("signature") == signature and "error" not in old:
                current[rel] = old
                continue
            candidates.append((bool(isinstance(old, dict) and "error" in old),
                               rel, full, signature, artist, title, old))
    started = time.monotonic()
    for failed_before, rel, full, signature, artist, title, old in sorted(candidates):
        if (checked >= max(1, config.MAX_SCAN_PER_RUN)
                or time.monotonic() - started >= 300):
            pending += 1
            pending_rows.append({"path": rel, "artist": artist, "title": title})
            if failed_before and old.get("signature") == signature:
                current[rel] = old
            continue
        checked += 1
        try:
            peak, count = _measure(full)
            after = os.stat(full)
            if signature != f"{after.st_mtime_ns}:{after.st_size}":
                raise OSError("File changed during sound analysis")
            current[rel] = {"signature": signature, "artist": artist, "title": title,
                            "peak_db": peak, "peak_count": count,
                            "suspect": peak >= -0.01 and count >= 100}
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            logger.warning("Sound check failed for %s: %s", rel, exc)
            current[rel] = {"signature": signature, "artist": artist, "title": title,
                            "error": str(exc)}
    errors = sum(1 for row in current.values() if "error" in row)
    missing_keys = keys.keys() - matched.keys()
    ambiguous_keys = [key for key, paths in matched.items() if len(paths) > 1]
    details = {
        "pending": pending_rows,
        "unmatched": [keys[key] for key in sorted(missing_keys)],
        "ambiguous": [{**keys[key], "paths": sorted(matched[key])}
                      for key in sorted(ambiguous_keys)],
    }
    data.update(files=current, generated_at=datetime.now(timezone.utc).isoformat(),
                pending=pending, errors=errors, unmatched=len(missing_keys),
                ambiguous=len(ambiguous_keys), details=details)
    _atomic_write(path, data)
    suspects = {p: row["signature"] for p, row in current.items() if row.get("suspect")}
    confirmed = _confirmed()
    changes = {p: sig for p, sig in suspects.items()
               if data["notified"].get(p) != sig and confirmed.get(p) != sig}
    if changes and time.time() - data.get("last_push", 0) >= 86400:
        message = _notification_message(len(changes), len(current) - errors, pending, errors)
        if notify.send(t("upgrade.notify.title_live"), message):
            data["notified"] = suspects
            data["last_push"] = time.time()
            _atomic_write(path, data)
