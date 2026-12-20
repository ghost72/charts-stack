"""
Configuration for the charts-download service.
All values are read from environment variables (see .env.example).
"""

import logging
import os

logger = logging.getLogger(__name__)


def _get_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, str(default)))
    except (TypeError, ValueError):
        return default


def _get_bool(name: str, default: bool) -> bool:
    return os.environ.get(name, "1" if default else "0") == "1"


def _quality_tolerance() -> float:
    import math
    value = float(os.environ.get("CUTOFF_TOLERANCE_KHZ", "2.0"))
    if not math.isfinite(value) or value < 0:
        raise ValueError("CUTOFF_TOLERANCE_KHZ must be finite and non-negative")
    return value


# --- slskd API ---
# Base URL of the slskd instance (usually the container name in the Docker net).
SLSKD_HOST = os.environ.get("SLSKD_HOST", "http://slskd:5030")
# API key from slskd.yml (web.authentication.api_keys). Role: readwrite.
SLSKD_API_KEY = os.environ.get("SLSKD_API_KEY", "").strip()
# url_base, in case slskd runs under a sub-path (default "/").
SLSKD_URL_BASE = os.environ.get("SLSKD_URL_BASE", "/").strip()

# --- Source: missing.txt ---
# The missing list(s) written by charts-sync. Multiple files (semicolon-
# separated) can be given, e.g. global and Switzerland charts.
MISSING_FILES = [
    p.strip() for p in os.environ.get(
        "MISSING_FILES", "/charts/missing.txt"
    ).split(";") if p.strip()
]
ENERGY_LIBRARY_MISSING_FILE = os.environ.get(
    "ENERGY_LIBRARY_MISSING_FILE", "missing-energy-library.txt"
) or "missing-energy-library.txt"

# --- Selection criteria ---
# Minimum MP3 bitrate in kbps. Results below are discarded.
# (By choice: only MP3 >= 256; FLAC/other formats are ignored.)
MIN_BITRATE = _get_int("MIN_BITRATE", 256)

YOUTUBE_FALLBACK = _get_bool("YOUTUBE_FALLBACK", False)
YOUTUBE_MAX_DURATION_SECONDS = _get_int("YOUTUBE_MAX_DURATION_SECONDS", 900)
DOWNLOADS_DIR = os.environ.get("DOWNLOADS_DIR", "/downloads")
MIN_DURATION_SECONDS = _get_int("MIN_DURATION_SECONDS", 90)
CUTOFF_TOLERANCE_KHZ = _quality_tolerance() if YOUTUBE_FALLBACK else 2.0
# Same filename gate as charts-import; automatic YouTube has no override.
_DEFAULT_REJECT_KEYWORDS = [
    "lyrics", "lyric video", "official video", "official audio", "music video",
    "visualizer", "video edit",
    "acapella", "a capella", "instrumental", "karaoke",
    "remix", "mashup", "bootleg", "flip", "rework", "vip mix",
    "extended mix", "club mix", "radio mix", "dance mix", "club intro",
    "live", "cover", "tribute", "unplugged",
    "sped up", "spedup", "slowed", "reverb", "nightcore", "8d", "8d audio",
    "snippet", "teaser", "preview", "loop",
    "break in", "clean short edit", "clean radio edit",
]
_reject_kw_env = os.environ.get("REJECT_KEYWORDS", "").strip()
if _reject_kw_env.lower() in ("off", "none"):
    REJECT_KEYWORDS = []
elif _reject_kw_env:
    REJECT_KEYWORDS = [k.strip() for k in _reject_kw_env.split(",") if k.strip()]
else:
    REJECT_KEYWORDS = _DEFAULT_REJECT_KEYWORDS

# Similarity threshold 0-100 for matching search results against
# "Artist - Title". Higher = stricter. 80 is a good starting point.
MATCH_THRESHOLD = _get_int("MATCH_THRESHOLD", 80)

# Exclude keywords: files whose name contains one of these words are discarded
# unless the keyword is already present in the requested artist or title.
#
# Values in .env / the environment:
#   - unset OR empty            -> built-in default list (recommended)
#   - "off" / "none"            -> filter completely OFF
#   - "word1,word2,..."         -> custom list (replaces the default list)
from .matching import DEFAULT_EXCLUDE_KEYWORDS

_exclude_env = os.environ.get("EXCLUDE_KEYWORDS", "").strip()
if _exclude_env.lower() in ("off", "none"):
    EXCLUDE_KEYWORDS = []
elif _exclude_env:
    EXCLUDE_KEYWORDS = [k.strip() for k in _exclude_env.split(",") if k.strip()]
else:
    EXCLUDE_KEYWORDS = DEFAULT_EXCLUDE_KEYWORDS

# Globally excluded artists: songs by these artists are NEVER loaded (no matter
# which chart source/missing file). Complements the playlist-specific
# "exclude_artists" in charts-sync: while that one only prevents the playlist
# reference, THIS list makes sure the song is never downloaded and placed in
# the library at all. For artists you generally do not want in the collection
# (e.g. Mundart Schlager like Trauffer, which the APIs wrongly classify as
# "Pop").
# Values: comma-separated ("Trauffer,Nemo") OR empty (no exclusion).
# Comparison is case-insensitive and also matches feat. combinations.
EXCLUDE_ARTISTS = [
    a.strip() for a in os.environ.get("EXCLUDE_ARTISTS", "").split(",")
    if a.strip()
]

# Reject compilation/sampler hits entirely (1) instead of only treating them as
# lower priority (0). With 1 a song is NOT loaded if only compilation rips are
# available (e.g. "Bravo Hits", "Top 100", "Various Artists ...") - it then
# stays "missing" until a real single/album version shows up. This keeps the
# library clean (only real singles/albums, no sampler tracks). With 0 (old
# behavior) the compilation is taken if there is nothing better. Compilation
# detection is a path heuristic (is_compilation), not a reliable signal.
REJECT_COMPILATIONS = _get_bool("REJECT_COMPILATIONS", False)

# --- Volume control / safety ---
# How many songs are downloaded (or, in dry-run, planned) at most per run,
# ACROSS ALL sources combined (hard cap on total searches per run).
# Deliberately conservative so things do not all kick off at once.
MAX_PER_RUN = _get_int("MAX_PER_RUN", 40)

# How many songs are searched per SOURCE (playlist / missing file) per run.
# Fairness cap: without it a long, hard-to-find source (e.g. the Mundart list
# with 100+ exotic Swiss-dialect titles Soulseek rarely has) fills every one of
# the MAX_PER_RUN slots and permanently starves the easily-findable chart
# songs. With a per-source budget each source gets its own quota, so chart
# songs are always attempted even when another source has a huge backlog.
# Applied round-robin across sources until each hits its budget or the global
# MAX_PER_RUN cap is reached.
# 0 = no per-source limit (old behavior: a single combined MAX_PER_RUN list).
MAX_PER_SOURCE = _get_int("MAX_PER_SOURCE", 10)

# DRY_RUN=1: NOTHING is downloaded. It only logs/notifies what WOULD be loaded
#   (to check the matching quality). DEFAULT.
# DRY_RUN=0: downloads are actually triggered via the slskd API.
DRY_RUN = _get_bool("DRY_RUN", True)

# --- Search ---
# Timeout of a single slskd search in ms.
SEARCH_TIMEOUT_MS = _get_int("SEARCH_TIMEOUT_MS", 15000)
# How long (seconds) at most to wait for a search to complete.
SEARCH_WAIT_SECONDS = _get_int("SEARCH_WAIT_SECONDS", 25)
# Only consider users with a free upload slot (faster downloads).
REQUIRE_FREE_SLOT = _get_bool("REQUIRE_FREE_SLOT", True)

# Cooldown (hours) for unsuccessful searches. A song that was searched for but
# not found in sufficient quality is skipped for this many hours. Prevents
# permanently unfindable songs (e.g. many Mundart titles) from blocking the
# MAX_PER_RUN quota on EVERY run and never letting the findable songs through.
# After it expires the search is retried.
# 0 = no cooldown (search again every run, old behavior).
SEARCH_COOLDOWN_HOURS = _get_int("SEARCH_COOLDOWN_HOURS", 24)

# Expiry (days) of the per-song provider block list. charts-import remembers
# which Soulseek provider delivered a bad/upsampled file for a song (state:
# blocked_providers). That provider is skipped for EXACTLY THIS song for that
# long. After expiry it gets another chance (it may have replaced its file with
# a better one in the meantime).
# 0 = never expire (blocked permanently until removed manually).
BLOCK_TTL_DAYS = _get_int("BLOCK_TTL_DAYS", 30)

# --- Stale transfer cleanup (slskd housekeeping) ---
# Every run charts-download also tidies up slskd's download list so dead
# transfers do not pile up: failed ones (Errored/TimedOut/Rejected/...) and
# "stuck" ones (a peer accepted the request but never sent a byte -
# "Queued, Remotely" at 0 bytes) that are older than STALE_DOWNLOAD_HOURS.
# This is independent of the per-song state requeue (_requeue_failed): it
# removes orphaned slskd transfers regardless of whether they still map to a
# song in the state. STALE_CLEANUP=0 disables it.
STALE_CLEANUP = _get_bool("STALE_CLEANUP", True)
# How old (hours, by slskd's requestedAt) a 0-byte stuck transfer must be
# before it is cancelled. Fresh/recent queued transfers are left alone so a
# just-started download is never killed. Failed transfers are removed
# regardless of age.
STALE_DOWNLOAD_HOURS = _get_int("STALE_DOWNLOAD_HOURS", 6)

# --- Scheduler ---
INTERVAL_MINUTES = _get_int("INTERVAL_MINUTES", 60)
RUN_ON_START = _get_bool("RUN_ON_START", True)

# --- State ---
# File that records already-requested songs (no duplicate downloads).
STATE_FILE = os.environ.get("STATE_FILE", "/charts/.charts-download-state.json")
CHARTS_DIR = os.environ.get("CHARTS_DIR", "/charts")
MUSIC_DIR = os.environ.get("MUSIC_DIR", "/music/Music")

# --- Manifest ---
# File that stores the clean chart metadata (artist/title) per download.
# charts-import reads it and tags the file correctly instead of adopting the
# bad slskd tags. MUST sit in the same (shared) folder that charts-import sees
# as /charts.
MANIFEST_FILE = os.environ.get("MANIFEST_FILE", "/charts/.charts-manifest.json")

# --- Pushover (optional) ---
PUSHOVER_TOKEN = os.environ.get("PUSHOVER_TOKEN", "").strip()
PUSHOVER_USER = os.environ.get("PUSHOVER_USER", "").strip()
# Mute Pushover globally for this service (without deleting token/user).
PUSHOVER_ENABLED = os.environ.get("PUSHOVER_ENABLED", "1") == "1"
PUSHOVER_DEVICE = os.environ.get("PUSHOVER_DEVICE", "").strip()
# Cache duration (seconds) for the device list fetched from the Pushover
# account. The PUSHOVER_DEVICE list is filtered against it before sending, so
# an invalid/disabled device name does not trigger Pushover's "send to all"
# fallback (double push). Default 3600s = 1h.
PUSHOVER_DEVICES_TTL = _get_int("PUSHOVER_DEVICES_TTL", 3600)
# Pushover notification sound. Empty = account default (no sound field in the
# request). Default for charts-download: "falling".
PUSHOVER_SOUND = os.environ.get("PUSHOVER_SOUND", "falling").strip()
