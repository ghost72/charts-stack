"""Read missing-list snapshots and the download state for the config UI."""

import glob
import json
import os
import re
import unicodedata
from datetime import datetime

from . import config, song_mappings

_LINE = re.compile(r"^\s*\d+\.\s+(.*?)\s+-\s+(.*?)\s*$")
_SAMPLER_ARTISTS = {"various", "various artists", "va", "v a", "verschiedene interpreten"}
_NOISE = [
    r"\(feat\.?.*?\)", r"\[feat\.?.*?\]", r"\(ft\.?.*?\)", r"\[ft\.?.*?\]",
    r"\(with.*?\)", r"\(remaster.*?\)", r"\[remaster.*?\]",
    r"\(.*?version\)", r"\(.*?edit\)", r"\(official.*?\)", r"\(lyric.*?\)",
    r"\(audio\)", r"\(video\)",
]


def _normalize(text: str) -> str:
    text = text.lower()
    for pattern in _NOISE:
        text = re.sub(pattern, " ", text)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.replace("&", " and ")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", text)).strip()


def _download_key(artist: str, title: str) -> str:
    return f"{_normalize(artist)}|{_normalize(title)}"


def _download_state() -> dict:
    path = os.environ.get("DOWNLOAD_STATE_FILE", "/charts/.charts-download-state.json")
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict) or not all(isinstance(data.get(k, {}), dict)
                                             for k in ("requested", "failed")):
        raise ValueError("Invalid download state")
    return data


def list_songs() -> dict:
    root = config.ARTIST_DATA_DIR
    files = set(glob.glob(os.path.join(root, "missing*.txt")))
    configured = os.environ.get("MISSING_FILES", "/charts/missing.txt").split(";")
    unavailable = []
    active_paths = set()
    for path in configured:
        path = path.strip()
        if path.startswith("/charts/"):
            path = os.path.join(root, path.removeprefix("/charts/"))
        if path and os.path.isfile(path):
            files.add(path)
            active_paths.add(os.path.realpath(path))
        elif path:
            unavailable.append(path)
    scene_path = os.path.join(root, ".charts-scene-missing.txt")
    if os.path.isfile(scene_path):
        files.add(scene_path)
        active_paths.add(os.path.realpath(scene_path))
    mappings = song_mappings.load(root)
    state = _download_state()
    excluded = [_normalize(name) for name in os.environ.get("EXCLUDE_ARTISTS", "").split(",")
                if _normalize(name)]
    results: dict[str, dict] = {}
    for path in sorted(files):
        source = os.path.basename(path)
        name = os.path.splitext(source)[0]
        name = "charts" if name == "missing" else name.removeprefix("missing-")
        observed = datetime.fromtimestamp(os.stat(path).st_mtime).strftime("%Y-%m-%d %H:%M")
        display_source = f"{name} ({observed})"
        sources = [display_source]
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                marker = next((p for p in ("#SCENES:", "#ENERGY_CHANNELS:") if line.startswith(p)), None)
                if marker:
                    labels = json.loads(line[len(marker):].strip())
                    if (not isinstance(labels, list) or not labels
                            or any(not isinstance(label, str) or not label.strip()
                                   or any(ord(char) < 32 for char in label)
                                   or (marker == "#SCENES:" and len(label.strip()) > 80)
                                   for label in labels)):
                        raise ValueError(f"Invalid source labels in {source}")
                    sources = ([f"Playlist: {label.strip()} ({observed})" for label in labels]
                               if marker == "#SCENES:" else
                               [display_source, *(f"Energy: {label.strip()} ({observed})" for label in labels)])
                    continue
                match = _LINE.match(line)
                if not match:
                    if not line.lstrip().startswith("#"):
                        sources = [display_source]
                    continue
                artist, title = (part.strip() for part in match.groups())
                if not artist or not title:
                    sources = [display_source]
                    continue
                artist_key = _normalize(artist)
                if (artist_key in _SAMPLER_ARTISTS
                        or re.match(r"^(?:bravo hits|kuschelrock)(?:\s|$)", artist_key)):
                    sources = [display_source]
                    continue
                k = song_mappings.key(artist, title)
                status_key = _download_key(artist, title)
                status = ("requested" if status_key in state.get("requested", {})
                          else "failed" if status_key in state.get("failed", {})
                          else "open")
                item = results.setdefault(k, {"artist": artist, "title": title,
                                               "sources": [], "status": status, "active": False})
                item["active"] = item["active"] or os.path.realpath(path) in active_paths
                item["excluded"] = any(f" {name} " in f" {_normalize(artist)} "
                                       for name in excluded)
                mapping = mappings.get(k)
                if mapping:
                    item["audio_path"] = song_mappings.resolve(config.MUSIC_DIR, mapping["path"])
                    item["mapped"] = item["audio_path"] is not None
                for label in sources:
                    if label not in item["sources"]:
                        item["sources"].append(label)
                sources = [display_source]
    saved = []
    for item in mappings.values():
        mapped = dict(item)
        mapped["audio_path"] = song_mappings.resolve(config.MUSIC_DIR, item["path"])
        mapped["available"] = mapped["audio_path"] is not None
        saved.append(mapped)
    return {"songs": list(results.values()), "mappings": saved, "unavailable": unavailable}
