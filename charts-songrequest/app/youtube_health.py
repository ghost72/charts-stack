"""Persist the outcome of an actual YouTube operation for the dashboard."""

import json
import logging
import os
import tempfile
from datetime import datetime, timezone

from . import status

logger = logging.getLogger(__name__)


def record(operation: str, outcome: str) -> None:
    if operation not in {"fetch", "download"} or outcome not in {"ok", "error", "verification"}:
        raise ValueError("Invalid YouTube observation")
    name = f"youtube-songrequest-{operation}"
    path = os.path.join(status.STATUS_DIR, name + ".json")
    temp = None
    try:
        os.makedirs(status.STATUS_DIR, exist_ok=True)
        fd, temp = tempfile.mkstemp(prefix=".youtube-", dir=status.STATUS_DIR)
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump({"service": name, "status": outcome,
                       "last_run_end": datetime.now(timezone.utc).isoformat()}, file)
        os.replace(temp, path)
        temp = None
    except OSError as exc:
        logger.warning("Cannot save YouTube observation %s: %s", name, exc)
    finally:
        if temp is not None:
            try:
                os.unlink(temp)
            except OSError as exc:
                logger.warning("Cannot remove temporary YouTube observation %s: %s", temp, exc)


def error_outcome(error: Exception) -> str:
    message = str(error).lower()
    return "verification" if "sign in to confirm" in message and "bot" in message else "error"
