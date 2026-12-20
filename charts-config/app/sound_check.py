"""Persist user confirmations independently of the upgrade report."""

import fcntl
import json
import os
import stat
import tempfile

from . import config, editor

CONFIRMED_FILE = "sound-check-confirmed.json"


class ConfirmationConflict(ValueError):
    pass


def peak_band(row: dict) -> str:
    count = row.get("peak_count")
    if type(count) is not int or count < 100:
        return "unknown"
    if count < 1000:
        return "few"
    if count < 10000:
        return "more"
    return "many"


def load_report() -> dict:
    with open(os.path.join(config.STATUS_DIR, "sound-check.json"), encoding="utf-8") as fh:
        data = json.load(fh)
    if (not isinstance(data, dict) or data.get("version") != 1
            or not isinstance(data.get("files"), dict)
            or not isinstance(data.get("generated_at"), str)
            or not all(isinstance(data.get(key), int)
                       for key in ("pending", "errors", "unmatched", "ambiguous"))):
        raise ValueError("Invalid sound check report")
    return data


def load_confirmed() -> dict[str, str]:
    path = os.path.join(config.STATUS_DIR, CONFIRMED_FILE)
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


def confirm(path: str, signature: str) -> None:
    if not path or os.path.isabs(path) or os.path.normpath(path) != path:
        raise ConfirmationConflict("Invalid sound check path")
    os.makedirs(config.STATUS_DIR, exist_ok=True)
    with open(os.path.join(config.STATUS_DIR, CONFIRMED_FILE + ".lock"), "a", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            report = load_report()
            row = report["files"].get(path)
            if (not isinstance(row, dict) or row.get("suspect") is not True
                    or "error" in row or not signature or row.get("signature") != signature):
                raise ConfirmationConflict("Sound check result has changed")
            real = editor._guarded_realpath(os.path.join(config.MUSIC_DIR, path))
            try:
                st = os.stat(real)
            except FileNotFoundError as exc:
                raise ConfirmationConflict("Audio file is unavailable") from exc
            if not stat.S_ISREG(st.st_mode) or signature != f"{st.st_mtime_ns}:{st.st_size}":
                raise ConfirmationConflict("Audio file has changed")
            confirmed = load_confirmed()
            confirmed[path] = signature
            fd, tmp = tempfile.mkstemp(prefix=".sound-confirmed-", dir=config.STATUS_DIR)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    json.dump({"version": 1, "files": confirmed}, fh, ensure_ascii=False)
                os.replace(tmp, os.path.join(config.STATUS_DIR, CONFIRMED_FILE))
            finally:
                if os.path.exists(tmp):
                    os.unlink(tmp)
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)
