import os
from pathlib import Path
import tempfile


def _mode_paths(directory: str) -> tuple[Path, Path]:
    root = Path(directory)
    return root / ".charts-notification-mode", root / ".charts-admin-missing-mode"


def read_mode(directory: str) -> str:
    path, missing_report_path = _mode_paths(directory)
    try:
        mode = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return "all"
    if mode not in ("all", "important"):
        raise ValueError("Invalid notification mode")
    if mode == "important":
        try:
            missing_report = missing_report_path.read_text(encoding="utf-8").strip()
        except FileNotFoundError:
            return mode
        if missing_report != "enabled":
            raise ValueError("Invalid admin missing-report setting")
        return "missing"
    return mode


def _write_value(path: Path, value: str, prefix: str) -> None:
    fd, temporary = tempfile.mkstemp(prefix=prefix, dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            file.write(value + "\n")
            file.flush()
            os.fsync(file.fileno())
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def write_mode(directory: str, mode: str) -> None:
    if mode not in ("all", "important", "missing"):
        raise ValueError("Invalid notification mode")
    path, missing_report_path = _mode_paths(directory)
    stored_mode = "important" if mode == "missing" else mode
    if mode != "missing":
        try:
            missing_report_path.unlink()
        except FileNotFoundError:
            pass
    _write_value(path, stored_mode, ".notification-mode-")
    if mode == "missing":
        _write_value(missing_report_path, "enabled", ".admin-missing-mode-")
