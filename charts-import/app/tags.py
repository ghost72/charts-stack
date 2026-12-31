"""
Tag reading and target-path building.

Metadata sources in this order:
  1. Manifest from charts-download (CLEAN chart artist/title) - preferred.
     Also written into the file tags so Navidrome/charts-sync see correct
     values (instead of "Unknown Album").
  2. File tags (mutagen).
  3. Fallback to the file name.

Target path scheme: Music/<Artist>/<Album>/<Track>.<ext>.
"""

import contextlib
import json
import logging
import os
import re

from mutagen import File as MutagenFile

from . import config
from .i18n import t

logger = logging.getLogger(__name__)

DEFAULT_SINGLE_TRACK = "1"


# --- mtime preservation -----------------------------------------------------
# Navidrome derives a song's "date added" from the file mtime. Any content
# write into an existing library file (retag, cover embed, ReplayGain) rewrites
# the file and bumps the mtime, which would wrongly surface the song as
# "recently added". These helpers snapshot the mtime before such a write and
# restore it afterwards. Gated by config.PRESERVE_MTIME (default on).


def restore_mtime(path: str, times) -> None:
    """
    Restore (atime, mtime) onto path via os.utime. Never fatal - matches the
    service's fail-open style (a failed restore only means the file keeps its
    fresh mtime, the import still succeeds).
    """
    try:
        os.utime(path, times)
    except Exception:
        # Fail-open: a failed restore only means the file keeps its fresh
        # mtime. No new i18n string is introduced for this rare debug case.
        pass


@contextlib.contextmanager
def preserve_mtime(path: str):
    """
    Context manager that keeps a file's (atime, mtime) stable across a content
    write. On enter it snapshots the CURRENT (atime, mtime); on exit it restores
    exactly that value. A no-op when PRESERVE_MTIME is off or when the file does
    not exist on enter. Nesting is safe (an inner block restores the same
    snapshot the outer took).

    Key semantics: it restores whatever mtime the file had WHEN THE CONTEXT WAS
    ENTERED. A brand-new write therefore keeps its fresh download/copy mtime
    (the just-stamped value is snapshotted and restored) - it never invents an
    older timestamp. A deliberate in-place upgrade that must carry an OLD mtime
    is handled explicitly by the caller, not here.
    """
    times = None
    if config.PRESERVE_MTIME:
        try:
            st = os.stat(path)
            times = (st.st_atime, st.st_mtime)
        except OSError:
            times = None  # file not present on enter -> no-op
    try:
        yield
    finally:
        if times is not None:
            restore_mtime(path, times)

# --- Provenance/encoder tags removed from chart downloads ---
# These frames reveal the SOURCE (Soulseek uploader/release-group signatures
# like "eXenz", "PMEDIA", "www.t.me/...", the fre:ac ad comment) or the
# rip/encoder tool. They are removed on every manifest import so no provenance
# traces land in the library. Done deliberately via the full ID3 interface
# (NOT easy=True, which cannot delete COMM/TENC/TXXX reliably).
#
# IMPORTANT - WHAT IS DELETED:
#   COMM = comment (almost always an uploader/release-group signature) -> clear
#   TENC = encoded by, TSSE = encoder settings (rip tool) -> clear
#   WXXX/WCOM/WOAF/WPUB = URL frames (source links) -> clear
#   TOWN = file owner -> clear
#   TXXX = user-defined free-text frames: only deleted if the description name
#          is NOT on the protection list (see below).
#
# WHAT STAYS PROTECTED (NEVER touched) - content-valuable tags that in this
# library sit in TXXX: MusicBrainz IDs and ReplayGain values. These must on NO
# account be lost (metadata/loudness normalization).
#   TMED = original media type (rip source, e.g. "CD") -> clear
#   WOAR = official artist/performer URL (source link) -> clear
# Plus two value/owner-conditional frames handled separately in the strip loop:
#   TOAL = original album title: kept normally, but cleared when its value
#          carries a "(CD-Rip)" rip marker instead of a genuine album name.
#   WORS/TRSN/TRSO = internet-radio URL/name/owner, TIT1/TIT3/GRP1 = grouping/
#          subtitle (players render TIT3 as a title suffix) -> clear
#   TPUB/TCOP/TOPE = publisher/copyright/original artist: cleared only when the
#          value looks like a domain/URL stamp (see _looks_like_upload_stamp).
#   UFID = unique file identifier: cleared unless the owner is MusicBrainz
#          (the one content-valuable UFID), which is kept.
_PROVENANCE_FULL_PREFIXES = ("COMM", "TENC", "TSSE", "WXXX",
                             "WCOM", "WOAF", "WPUB", "TOWN", "TMED", "WOAR",
                             "WORS", "TRSN", "TRSO", "TIT1", "TIT3", "GRP1")
# TXXX descriptions (the part after "TXXX:") that are PROTECTED (case-insensitive,
# checked as a substring): everything around MusicBrainz and ReplayGain, plus
# the charts-stack provenance marker (TXXX:CHARTS_SOURCE) that records a song's
# origin (e.g. "youtube") so the metadata backfill can tell an untrusted
# YouTube year apart from a trustworthy one. The marker must survive every
# provenance strip (import, backfill, year-only writes), exactly like the
# MusicBrainz/ReplayGain TXXX frames.
_TXXX_PROTECTED_SUBSTR = ("musicbrainz", "replaygain", "charts_source",
                          "charts_album_src")

# Description of the durable provenance marker frame (TXXX:CHARTS_SOURCE). Kept
# as a module constant so the stamp, the backfill (clear-after-correct) and the
# tests all refer to the same name.
CHARTS_SOURCE_DESC = "CHARTS_SOURCE"

# Description of the durable ALBUM provenance marker frame
# (TXXX:CHARTS_ALBUM_SRC). Stamped whenever the resolver/backfill SETS an album,
# with value "resolver". Mirrors CHARTS_SOURCE exactly: whitelisted against the
# provenance strip (see _TXXX_PROTECTED_SUBSTR above) so it survives every
# write, and read by the --recorrect-albums mode to tell a stack-written album
# (eligible for re-correction) from a user's hand-curated album (never touched).
CHARTS_ALBUM_SRC_DESC = "CHARTS_ALBUM_SRC"


def _is_protected_txxx(frame_key: str) -> bool:
    """True if a TXXX frame is protected (MusicBrainz/ReplayGain)."""
    ks = str(frame_key)
    if not ks.upper().startswith("TXXX"):
        return False
    desc = ks.split(":", 1)[1].lower() if ":" in ks else ""
    return any(sub in desc for sub in _TXXX_PROTECTED_SUBSTR)


def _is_cdrip_toal(frame) -> bool:
    """
    True if a TOAL frame's text contains a '(CD-Rip)'/'cd-rip' marker (provenance
    from a CD rip), which must be stripped. A genuine original-album TOAL returns
    False and is kept. Fail-open to False (keep) on an unreadable value.
    """
    try:
        text = " ".join(str(x) for x in (getattr(frame, "text", None) or []))
    except Exception:
        return False
    return "cd-rip" in text.lower()


def _is_musicbrainz_ufid(frame) -> bool:
    """
    True if a UFID frame's owner is MusicBrainz (owner contains
    'musicbrainz.org'), the one content-valuable UFID that must be kept. Any
    other / unreadable owner is treated as non-MusicBrainz (deleted).
    """
    try:
        owner = str(getattr(frame, "owner", "") or "")
    except Exception:
        return False
    return "musicbrainz.org" in owner.lower()


# Frames that are removed ONLY when their value looks like an upload-site /
# domain stamp (e.g. "fordjonly.com"). Real label / copyright / original-artist
# text in these frames is legitimate content and is kept. Exact 4-character
# frame IDs only - never a short prefix such as "TIT"/"TP" (startswith matching
# would delete TIT2 title / TPE1 artist).
_PROVENANCE_VALUE_FRAMES = ("TPUB", "TCOP", "TOPE")
_UPLOAD_STAMP_RE = re.compile(
    r"https?://|www\.|\bt\.me/|(?<!\w)@\w|[a-z0-9-]+\.[a-z]{2,}\b",
    re.IGNORECASE)


def _looks_like_upload_stamp(frame) -> bool:
    """
    True if a text frame's value looks like a domain/URL/upload-site stamp
    ("fordjonly.com", "www.example.net", "http://...", "t.me/...",
    "something.ru", "@handle"). Real label/copyright text such as
    "Universal Music", "℗ 2020 Sony Music Entertainment" or "Warner Records
    Inc." returns False. Fail-open to False (keep) on an unreadable value.
    """
    try:
        text = " ".join(str(x) for x in (getattr(frame, "text", None) or []))
    except Exception:
        return False
    return bool(_UPLOAD_STAMP_RE.search(text))


def strip_provenance_tags(path: str) -> bool:
    """
    Removes provenance/encoder frames (COMM/TENC/TSSE/WXXX/... + non-protected
    TXXX) from an audio file, leaving all content tags untouched - in
    particular TXXX:MusicBrainz* and TXXX:*replaygain*. Lossless (metadata only,
    no re-encoding). Returns True if something was actually removed (then the
    file was re-saved), otherwise False. Errors are not fatal (log + False).
    """
    # Use the ID3 tag view directly (only the tag block, NOT the audio) - more
    # robust than MutagenFile(), which parses the MPEG frames and would fail on
    # slightly broken files with "can't sync to MPEG frame".
    try:
        from mutagen.id3 import ID3, ID3NoHeaderError
        try:
            tags = ID3(path)
        except ID3NoHeaderError:
            return False  # no ID3 block -> nothing to remove
        to_delete = []
        for k in list(tags.keys()):
            ku = str(k).upper()
            if ku.startswith("TXXX"):
                # TXXX only if NOT protected (MusicBrainz/ReplayGain stay).
                if not _is_protected_txxx(k):
                    to_delete.append(k)
            elif ku.startswith("TOAL"):
                # Original-album frame: delete ONLY when it carries a "(CD-Rip)"
                # rip marker (provenance), keep a genuine original-album title.
                if _is_cdrip_toal(tags.get(k)):
                    to_delete.append(k)
            elif ku.startswith("UFID"):
                # Unique file id: keep the MusicBrainz one (content-valuable),
                # delete every other owner (provenance / rip-tool fingerprint).
                if not _is_musicbrainz_ufid(tags.get(k)):
                    to_delete.append(k)
            elif ku.startswith(_PROVENANCE_VALUE_FRAMES):
                # Publisher/copyright/original artist: delete ONLY when the
                # value is a domain/URL-like upload-site stamp.
                if _looks_like_upload_stamp(tags.get(k)):
                    to_delete.append(k)
            elif ku.startswith(_PROVENANCE_FULL_PREFIXES):
                to_delete.append(k)
        if not to_delete:
            return False
        for k in to_delete:
            try:
                del tags[k]
            except Exception:
                pass
        with preserve_mtime(path):
            tags.save(path)
        return True
    except Exception as e:
        logger.warning(t("import.tags.strip_failed", path=path, error=e))
        return False

# Manifest cache (loading once per process per run is enough, but we read it
# lazily here and cache it simply).
_manifest_cache: dict | None = None


def _load_manifest() -> dict:
    """Loads the charts-download manifest (basename -> metadata)."""
    global _manifest_cache
    if _manifest_cache is not None:
        return _manifest_cache
    entries = {}
    try:
        with open(config.MANIFEST_FILE, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            entries = data.get("entries", {})
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        entries = {}
    _manifest_cache = entries
    return entries


def reload_manifest() -> None:
    """Forces a reload of the manifest (at the start of every run)."""
    global _manifest_cache
    _manifest_cache = None


def _manifest_lookup(path: str) -> dict | None:
    """
    Finds the clean metadata for a file by its basename.
    Tolerates slskd-typical numeric suffixes (e.g.
    'Stargazing_639241038209671901.mp3') so the same file from different
    providers finds the same manifest entry.
    """
    entries = _load_manifest()
    base = os.path.basename(path.replace("\\", "/")).lower()
    # 1. exact hit
    if base in entries:
        return entries[base]
    # 2. without the slskd suffix before the extension: 'name_639....mp3' -> 'name.mp3'
    stripped = re.sub(r"_\d{6,}(\.[a-z0-9]+)$", r"\1", base)
    if stripped != base and stripped in entries:
        return entries[stripped]
    return None


def manifest_lookup(path: str) -> dict | None:
    """Public access to a file's manifest entry (or None)."""
    return _manifest_lookup(path)


def manifest_sources(entry: dict | None) -> list[str]:
    """
    Reads the playlist label(s) a song belongs to from its manifest entry.

    Backward compatible: prefers the new "sources" list (written by newer
    charts-download), falls back to the single "source" string for old entries,
    and returns [] when neither is present. Empty/blank labels are dropped.
    """
    if not entry:
        return []
    raw = entry.get("sources")
    if isinstance(raw, list) and raw:
        return [s for s in raw if s]
    single = entry.get("source")
    return [single] if single else []

# Characters that cause problems in file/folder names on most file systems.
# They are replaced with underscores.
_INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def _clean_component(value: str, fallback: str) -> str:
    """Cleans a single path component (folder or file name)."""
    value = (value or "").strip()
    if not value:
        value = fallback
    # Replace invalid characters, collapse multiple spaces, remove trailing
    # dots/spaces (Windows/SMB compatibility).
    value = _INVALID_CHARS.sub("_", value)
    value = re.sub(r"\s+", " ", value).strip()
    value = value.rstrip(". ")
    return value or fallback


def _first_tag(audio, *keys) -> str:
    """Returns the first present tag value from a list of possible keys."""
    for key in keys:
        try:
            value = audio.get(key)
        except Exception:
            value = None
        if not value:
            continue
        # mutagen returns lists or strings depending on the format.
        if isinstance(value, list):
            value = value[0] if value else ""
        text = str(value).strip()
        if text:
            return text
    return ""


def read_metadata(path: str) -> tuple[str, str, str, bool]:
    """
    Returns (artist, album, title, from_manifest).

    Order:
      1. Manifest (clean chart metadata from charts-download) -> preferred.
      2. File tags (mutagen).
      3. Fallback to the file name / "Unknown ...".

    from_manifest=True signals that the values come from the manifest and
    should therefore also be written into the file tags.
    """
    filename = os.path.splitext(os.path.basename(path))[0]

    # 1. Prefer the manifest. IMPORTANT: return the ORIGINAL values (for the
    # tags), not the path-cleaned ones - otherwise e.g. "HUNTR/X" would be
    # stored as the tag "HUNTR_X" and charts-sync could not match it. The path
    # cleaning happens only in build_target_path.
    m = _manifest_lookup(path)
    if m and m.get("artist") and m.get("title"):
        artist = (m.get("artist") or "").strip() or "Unknown Artist"
        title = (m.get("title") or "").strip() or filename
        album = (m.get("album") or m.get("title") or "").strip() or title
        return artist, album, title, True

    # 2. File tags
    artist = album = title = ""
    try:
        audio = MutagenFile(path, easy=True)
        if audio is not None:
            artist = _first_tag(audio, "albumartist", "artist")
            album = _first_tag(audio, "album")
            title = _first_tag(audio, "title")
    except Exception as e:
        logger.warning(t("import.tags.read_failed", path=path, error=e))

    # 3. Fallback
    artist = _clean_component(artist, "Unknown Artist")
    album = _clean_component(album, "Unknown Album")
    title = _clean_component(title, filename)
    return artist, album, title, False


def read_existing_year_album(path: str) -> tuple[str, str]:
    """
    Reads (year, album) from an existing library file's tags (date/originaldate
    and album), fail-open to ("", ""). Used by the charts-upgrade replace path
    to capture the OLD file's metadata BEFORE it is trashed, so a missed fresh
    lookup never leaves the replacement worse than before.
    """
    try:
        audio = MutagenFile(path, easy=True)
        if audio is None:
            return "", ""
        year = _first_tag(audio, "date", "originaldate")
        # Keep only a plausible leading 4-digit year.
        y = year[:4] if year[:4].isdigit() else ""
        album = _first_tag(audio, "album")
        return y, album
    except Exception:
        return "", ""


def normalize_track(value) -> str:
    """Return a positive leading track number as text, or an empty string."""
    if not value:
        return ""
    head = str(value).split("/", 1)[0].strip()
    match = re.match(r"\d+", head)
    if not match:
        return ""
    number = int(match.group(0))
    return str(number) if number > 0 else ""


def read_track(path: str) -> int:
    """
    Read the current track number from a library file as a positive int, or 0
    when there is none / it is not a positive number. Fail-open to 0. A
    "tracknumber" like "3/12" or "3" with a positive leading integer counts as
    present; absent / "0" / non-numeric counts as missing. Used by the metadata
    backfill's missing-field check.
    """
    try:
        audio = MutagenFile(path, easy=True)
        if audio is None:
            return 0
        raw = _first_tag(audio, "tracknumber")
        if not raw:
            return 0
        return int(normalize_track(raw) or "0")
    except Exception:
        return 0


def read_charts_source(path: str) -> str:
    """
    Read the durable TXXX:CHARTS_SOURCE provenance marker from a file (e.g.
    "youtube"), or "" when it is absent/unreadable. Uses the raw ID3 view
    because the easy interface cannot read an arbitrary TXXX frame. Fail-open.
    """
    try:
        from mutagen.id3 import ID3, ID3NoHeaderError
        try:
            id3 = ID3(path)
        except ID3NoHeaderError:
            return ""
        frame = id3.get(f"TXXX:{CHARTS_SOURCE_DESC}")
        if frame is None:
            return ""
        texts = getattr(frame, "text", None) or []
        return str(texts[0]).strip() if texts else ""
    except Exception:
        return ""


def stamp_charts_source(path: str, source: str) -> None:
    """
    Stamp the durable TXXX:CHARTS_SOURCE=<source> provenance marker onto a file,
    mtime-preserving. Uses the raw ID3 interface (the easy interface cannot
    write an arbitrary TXXX). Fail-open: a write error only means the marker is
    missing, never an exception into the caller. No-op for an empty source.
    """
    if not source:
        return
    try:
        from mutagen.id3 import ID3, ID3NoHeaderError, TXXX
        with preserve_mtime(path):
            try:
                id3 = ID3(path)
            except ID3NoHeaderError:
                id3 = ID3()
            id3.setall(f"TXXX:{CHARTS_SOURCE_DESC}",
                       [TXXX(encoding=3, desc=CHARTS_SOURCE_DESC, text=[source])])
            id3.save(path)
    except Exception as e:
        logger.debug(t("import.tags.marker_stamp_failed", path=path, error=e))


def clear_charts_source(path: str) -> None:
    """
    Remove the TXXX:CHARTS_SOURCE marker from a file, mtime-preserving. Used by
    the metadata backfill to "graduate" a YouTube file after its wrong year was
    corrected, so it is not reprocessed forever. Fail-open; no-op when absent.
    """
    try:
        from mutagen.id3 import ID3, ID3NoHeaderError
        with preserve_mtime(path):
            try:
                id3 = ID3(path)
            except ID3NoHeaderError:
                return
            key = f"TXXX:{CHARTS_SOURCE_DESC}"
            if id3.get(key) is None:
                return
            id3.delall(key)
            id3.save(path)
    except Exception as e:
        logger.debug(t("import.tags.marker_clear_failed", path=path, error=e))


def clear_charts_album_src(path: str) -> None:
    """
    Remove the TXXX:CHARTS_ALBUM_SRC marker from a file, mtime-preserving.
    Mirrors clear_charts_source exactly. Used by the Manual Tag Editor's save
    path to drop the stack-written album provenance marker when a user takes
    over the album by hand, so it is no longer eligible for re-correction.
    Fail-open; no-op when absent.
    """
    try:
        from mutagen.id3 import ID3, ID3NoHeaderError
        with preserve_mtime(path):
            try:
                id3 = ID3(path)
            except ID3NoHeaderError:
                return
            key = f"TXXX:{CHARTS_ALBUM_SRC_DESC}"
            if id3.get(key) is None:
                return
            id3.delall(key)
            id3.save(path)
    except Exception as e:
        logger.debug(t("import.tags.marker_clear_failed", path=path, error=e))


def read_charts_album_src(path: str) -> str:
    """
    Read the durable TXXX:CHARTS_ALBUM_SRC provenance marker from a file (e.g.
    "resolver"), or "" when it is absent/unreadable. Mirrors read_charts_source
    exactly. Used by --recorrect-albums to tell a stack-written album (eligible
    for re-correction) from a user's curated album (no marker -> never touched).
    Fail-open.
    """
    try:
        from mutagen.id3 import ID3, ID3NoHeaderError
        try:
            id3 = ID3(path)
        except ID3NoHeaderError:
            return ""
        frame = id3.get(f"TXXX:{CHARTS_ALBUM_SRC_DESC}")
        if frame is None:
            return ""
        texts = getattr(frame, "text", None) or []
        return str(texts[0]).strip() if texts else ""
    except Exception:
        return ""


def stamp_charts_album_src(path: str, source: str) -> None:
    """
    Stamp the durable TXXX:CHARTS_ALBUM_SRC=<source> provenance marker onto a
    file, mtime-preserving. Mirrors stamp_charts_source exactly (raw ID3; the
    easy interface cannot write an arbitrary TXXX). Fail-open: a write error
    only means the marker is missing, never an exception into the caller. No-op
    for an empty source.
    """
    if not source:
        return
    try:
        from mutagen.id3 import ID3, ID3NoHeaderError, TXXX
        with preserve_mtime(path):
            try:
                id3 = ID3(path)
            except ID3NoHeaderError:
                id3 = ID3()
            id3.setall(f"TXXX:{CHARTS_ALBUM_SRC_DESC}",
                       [TXXX(encoding=3, desc=CHARTS_ALBUM_SRC_DESC, text=[source])])
            id3.save(path)
    except Exception as e:
        logger.debug(t("import.tags.marker_stamp_failed", path=path, error=e))


def write_tags(path: str, artist: str, title: str, album: str,
               year=None, album_year=None, track=None, source="") -> None:
    """
    Writes artist/title/album into the file tags (only for manifest hits).
    Errors are logged but not propagated - the import should succeed even if
    the tag writing fails.

    year = optional release year (e.g. "1987"). If set, it is written as
    date/originaldate tags so the decade smart playlists in Navidrome assign the
    song to the right decade. If year is missing (None/""), any EXISTING
    date/originaldate are actively CLEARED (uniform no-year contract across all
    sources - a stale embedded date must not masquerade as a release year). The
    clear is a no-op when the keys are absent.

    album_year = optional album release year. It is NOT persisted to any tag
    here (it is only a fallback year source resolved by the importer, Decision
    6); the kwarg is accepted so callers can pass it and ignored in the write.

    track = optional track number (e.g. "3"). Written as the tracknumber tag
    only when a non-empty value is given; absent otherwise.

    source = optional import-source label. When it equals "youtube" a durable
    TXXX:CHARTS_SOURCE=youtube provenance marker is stamped on the file (inside
    the same mtime-preserving block, before the provenance strip, which keeps
    it via the whitelist) so the metadata backfill can later tell this YouTube
    year apart from a trustworthy one. Any other / empty value stamps nothing.
    """
    _ = album_year  # accepted for a uniform caller API; not written (Decision 6)
    # Preserve the mtime the file had on entry (fresh copy mtime for a new
    # import, or the original for a retouch) across both the easy-save and the
    # internal strip_provenance_tags save, so a retag never changes "date
    # added" in Navidrome.
    with preserve_mtime(path):
        try:
            audio = MutagenFile(path, easy=True)
            if audio is None:
                logger.debug(t("import.tags.not_writable", path=path))
                return
            audio["artist"] = artist
            audio["albumartist"] = artist
            audio["title"] = title
            audio["album"] = album
            if year:
                audio["date"] = str(year)
                audio["originaldate"] = str(year)
            else:
                # Uniform no-year clear: remove any stale embedded date so it
                # cannot be mistaken for a release year. No-op when absent.
                audio.pop("date", None)
                audio.pop("originaldate", None)
            if track:
                audio["tracknumber"] = str(track)
            audio.save()
            # Stamp the durable YouTube provenance marker (raw ID3, the easy
            # interface above cannot write a TXXX). Inside the SAME
            # preserve_mtime block and BEFORE strip_provenance_tags, which keeps
            # it via the _TXXX_PROTECTED_SUBSTR whitelist.
            if source == "youtube":
                try:
                    from mutagen.id3 import ID3, ID3NoHeaderError, TXXX
                    try:
                        id3 = ID3(path)
                    except ID3NoHeaderError:
                        id3 = ID3()
                    id3.setall(
                        f"TXXX:{CHARTS_SOURCE_DESC}",
                        [TXXX(encoding=3, desc=CHARTS_SOURCE_DESC,
                              text=["youtube"])])
                    id3.save(path)
                except Exception as e:
                    logger.debug(t("import.tags.marker_stamp_failed",
                                   path=path, error=e))
        except Exception as e:
            logger.warning(t("import.tags.write_failed", path=path, error=e))
        # Remove provenance/encoder frames (fre:ac comment, TENC/TSSE/TXXX ...)
        # so no source traces land in the library. Separate, after the
        # easy-save, because the easy mode cannot delete these frames.
        strip_provenance_tags(path)


def canonical_artist(music_dir: str, artist: str) -> str | None:
    """
    Returns the CANONICAL artist spelling = the real basename of an
    already-present artist folder under music_dir (searched CASE-INSENSITIVELY),
    or None if the artist does not exist yet.

    Reason: manifest/tag values can carry a different casing (e.g. an old 'rod
    stewart' manifest entry) while the library already keeps the artist as 'Rod
    Stewart'. Without this resolution a second folder 'rod stewart' would arise
    on case-sensitive file systems (ext4). This applies to ALL services that use
    charts-import (songrequest, sync, download) - not only for manual requests.
    """
    safe_artist = _clean_component(artist, "")
    if not safe_artist or not music_dir or not os.path.isdir(music_dir):
        return None
    # 1. Exact folder present -> get the real basename from the FS (not the
    #    constructed path, which on case-insensitive FS mirrors the input).
    target = safe_artist.lower()
    try:
        for name in os.listdir(music_dir):
            if name.lower() == target and os.path.isdir(os.path.join(music_dir, name)):
                return name
    except OSError:
        pass
    return None


def _looks_uppercase(artist: str, title: str) -> bool:
    """
    True if the artist OR title is 'suspiciously UPPERCASE' (at least one
    letter, fully uppercase, longer than 3 characters). Short real acronyms like
    'U2', 'ABBA', 'INXS' should NOT trigger if the rest is clean - hence the
    length threshold and the OR logic only as a suspicion gate (the actual
    decision is made by the Deezer validation).
    """
    for s in (artist, title):
        s = (s or "").strip()
        if s and len(s) > 3 and any(c.isalpha() for c in s) and s == s.upper():
            return True
    return False


def _canonicalize(artist: str, title: str) -> tuple[str, str]:
    """
    Resolves the canonical (mixed-case) spelling via Deezer. Lazy import of the
    deezer module so tags.py stays importable without httpx/network and an error
    never blocks the import (fallback: unchanged raw values).
    """
    try:
        from . import deezer
        return deezer.resolve_canonical(artist, title)
    except Exception as e:  # import/runtime error never fatal
        logger.debug(t("import.tags.canonicalize_skipped", artist=artist,
                       title=title, error=e))
        return artist, title


def build_target_path(music_dir: str, path: str) -> tuple[str, tuple]:
    """
    Builds the target path Music/<Artist>/<Album>/<Track>.<ext>.

    Returns: (target_path, (artist, title, album, from_manifest)) - the
    metadata is returned too so the importer can set the tags in the (copied)
    file on manifest hits.
    """
    artist, album, title, from_manifest = read_metadata(path)
    ext = os.path.splitext(path)[1].lower()
    # DEEZER CANONICALIZATION (last resort): if the manifest name is still
    # UPPERCASE/suspicious (a flashback raw value that slipped through), resolve
    # the official mixed-case spelling via Deezer - BEFORE path/tags are built.
    # Only for manifest hits and only on UPPERCASE suspicion (saves API load;
    # clean names stay untouched). If Deezer returns no safe hit, the raw value
    # stays (unresolved_upper=True -> the importer reports it via Pushover for
    # manual review but imports anyway).
    unresolved_upper = False
    if from_manifest and _looks_uppercase(artist, title):
        new_artist, new_title = _canonicalize(artist, title)
        if (new_artist, new_title) != (artist, title):
            artist, title = new_artist, new_title
            # Album was = title for chart singles -> carry it along if it
            # matched the old title (otherwise leave the album unchanged).
            if _looks_uppercase("", album) or album.lower() == title.lower():
                album = new_title
        else:
            unresolved_upper = True
    # Enforce the CANONICAL artist spelling: if the artist already exists (in
    # whatever casing), take its real folder name - for the path AND the tag.
    # Prevents duplicates like 'rod stewart' next to 'Rod Stewart' and makes the
    # established spelling win, no matter what the manifest/tags say.
    canon = canonical_artist(music_dir, artist)
    if canon:
        artist = canon
    # Clean the path components (file-system-safe), tags keep the original.
    safe_artist = _clean_component(artist, "Unknown Artist")
    safe_album = _clean_component(album, "Unknown Album")
    track_name = _clean_component(title, "track") + ext
    target = os.path.join(music_dir, safe_artist, safe_album, track_name)
    return target, (artist, title, album, from_manifest, unresolved_upper)
