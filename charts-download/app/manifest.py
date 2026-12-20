"""
Manifest for handing the clean chart metadata over to charts-import.

Problem: slskd downloads often have bad or missing tags. charts-import would
then file them as "Unknown Artist/Unknown Album", and charts-sync cannot match
them against the charts.

Solution: at download time charts-download knows the REAL chart artist and
title. This mapping is written here into a shared JSON file (in the /charts
folder that charts-import also sees). The key is the basename of the downloaded
file - it is preserved no matter how slskd nests the path. charts-import looks
it up there and tags the file cleanly.

Format:
{
  "entries": {
    "golden.mp3": {"artist": "HUNTR/X", "title": "Golden", "album": "Golden",
                   "sources": ["charts", "hitparade"], "source": "charts"},
    ...
  }
}

"sources" is the list of playlist labels (from the missing files, e.g.
"charts", "mundart", "80er-90er", "hitparade") a song belongs to, so
charts-import can show EVERY origin in its import message. The first entry is
the primary source. For backward compatibility a single "source" string (the
primary label) is ALSO written, and readers must handle both shapes: prefer
"sources" (list) when present, else fall back to the single "source" string.
Older entries with only "source" (or neither) are fine.
"""

import json
import logging
import os

from . import config
from .i18n import t

logger = logging.getLogger(__name__)


def _load(path: str, *, strict: bool = False) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict) and "entries" in data:
            if strict and not isinstance(data["entries"], dict):
                raise OSError("Invalid manifest entries")
            return data
        if strict:
            raise OSError("Invalid manifest structure")
    except FileNotFoundError:
        pass
    except (json.JSONDecodeError, OSError) as exc:
        if strict:
            raise OSError(f"Cannot read manifest: {exc}") from exc
    return {"entries": {}}


def _save(path: str, data: dict) -> bool:
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
        return True
    except OSError as e:
        logger.error(t("download.manifest.save_failed", error=e))
        return False


def _basename_key(filename: str) -> str:
    """Normalized key: bare file name, lowercased."""
    base = os.path.basename(filename.replace("\\", "/"))
    return base.lower()


def record(filename: str, artist: str, title: str, sources=None,
           *, youtube_id: str = "") -> bool:
    """
    Record the clean chart metadata for the downloaded file. Album is set to
    the title (chart songs are singles) so charts-import does not fall back to
    "Unknown Album".

    sources = playlist label(s) (e.g. "charts", "mundart", "flashback") a song
    belongs to, so charts-import can show EVERY origin in its import message.
    Accepts a list[str] (preferred) or a single string (wrapped) or None.

    Written on disk as "sources" (JSON array) AND, for backward compatibility
    with any reader that only knows the old single-string field, as "source"
    (the first / primary label). Both are omitted when no label is given.
    """
    if sources is None:
        sources = []
    elif isinstance(sources, str):
        sources = [sources] if sources else []
    else:
        # Deduplicate while keeping first-seen order; drop empty labels.
        seen: set[str] = set()
        cleaned: list[str] = []
        for s in sources:
            if s and s not in seen:
                seen.add(s)
                cleaned.append(s)
        sources = cleaned

    data = _load(config.MANIFEST_FILE, strict=bool(youtube_id))
    entry = {
        "artist": artist,
        "title": title,
        "album": title,
    }
    if sources:
        entry["sources"] = list(sources)
        entry["source"] = sources[0]  # primary label, backward-compat
    if youtube_id:
        entry["youtube_id"] = youtube_id
        entry["source_url"] = f"https://www.youtube.com/watch?v={youtube_id}"
    data["entries"][_basename_key(filename)] = entry
    return _save(config.MANIFEST_FILE, data)
