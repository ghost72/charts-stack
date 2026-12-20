"""Standalone copy of the importer's frequency-cutoff analyzer."""

import logging
import shutil
import subprocess

from .i18n import t

logger = logging.getLogger(__name__)

_EXPECTED_CUTOFF_BY_BITRATE = [
    (320, 19.0),
    (256, 18.0),
    (192, 17.0),
    (160, 15.5),
    (128, 15.0),
    (0, 0.0),
]
_NOISE_FLOOR_DB = -80.0
_BAND_CONTENT_RATIO = 0.5
_BAND_SIZE = 50
_CHUNK_SECONDS = 2
_MAX_DECODE_SECONDS = 60


def available() -> bool:
    if shutil.which("ffmpeg") is None:
        return False
    try:
        import numpy
        return True
    except ImportError:
        return False


def _expected_cutoff_khz(bitrate_kbps: int) -> float:
    for min_br, cutoff in _EXPECTED_CUTOFF_BY_BITRATE:
        if bitrate_kbps >= min_br:
            return cutoff
    return 0.0


def _sample_rate(path: str) -> int | None:
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "a:0",
             "-show_entries", "stream=sample_rate",
             "-of", "default=noprint_wrappers=1:nokey=1", path],
            capture_output=True, text=True, timeout=30,
        ).stdout.strip()
        return int(out) if out else None
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None


def measure_cutoff_khz(path: str, timeout: int = 120) -> float | None:
    if not available():
        return None
    try:
        import numpy as np
    except ImportError:
        return None
    sr = _sample_rate(path)
    if not sr or sr <= 0:
        return None
    try:
        proc = subprocess.run(
            ["ffmpeg", "-v", "error", "-t", str(_MAX_DECODE_SECONDS),
             "-i", path, "-ac", "1", "-f", "f32le", "-"],
            capture_output=True, timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        logger.debug(t("import.quality.decode_failed", path=path, error=e))
        return None
    if proc.returncode != 0 or not proc.stdout:
        return None
    audio = np.frombuffer(proc.stdout, dtype=np.float32)
    if audio.size == 0:
        return None
    chunk_size = sr * _CHUNK_SECONDS
    bin_res = sr / chunk_size
    max_cutoff_hz = 0.0
    for i in range(0, len(audio), chunk_size):
        chunk = audio[i:i + chunk_size]
        if len(chunk) < chunk_size:
            break
        windowed = chunk * np.hanning(len(chunk))
        spectrum = np.abs(np.fft.rfft(windowed))
        peak = spectrum.max()
        if peak == 0:
            continue
        spectrum_db = 20 * np.log10(spectrum / peak + 1e-12)
        n = len(spectrum_db)
        for j in range(n, _BAND_SIZE, -1):
            band = spectrum_db[j - _BAND_SIZE:j]
            if (band > _NOISE_FLOOR_DB).mean() >= _BAND_CONTENT_RATIO:
                cutoff_hz = (j - 1) * bin_res
                if cutoff_hz > max_cutoff_hz:
                    max_cutoff_hz = cutoff_hz
                break
    if max_cutoff_hz <= 0:
        return None
    return round(max_cutoff_hz / 1000.0, 2)


def is_upsampled(path: str, claimed_bitrate_kbps: int,
                 tolerance_khz: float = 2.0,
                 min_check_bitrate: int = 192) -> tuple[bool, float | None, float]:
    expected = _expected_cutoff_khz(claimed_bitrate_kbps)
    if claimed_bitrate_kbps < min_check_bitrate or expected <= 0:
        return False, None, expected
    measured = measure_cutoff_khz(path)
    if measured is None:
        return False, None, expected
    upsampled = measured < (expected - tolerance_khz)
    return upsampled, measured, expected
