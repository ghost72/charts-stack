import logging
from pathlib import Path

MODE_FILE = Path("/charts/.charts-notification-mode")
logger = logging.getLogger(__name__)


def service_notifications_enabled() -> bool:
    try:
        mode = MODE_FILE.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return True
    except (OSError, UnicodeError) as exc:
        logger.error("Cannot read notification mode: %s", exc)
        return False
    if mode not in ("all", "important"):
        logger.error("Invalid notification mode: %r", mode)
        return False
    return mode == "all"
