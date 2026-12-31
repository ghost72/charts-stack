"""
Optional Pushover notification.
COPY from charts-download. Only active if PUSHOVER_TOKEN and PUSHOVER_USER are
set.
"""

import logging
import time

import httpx

from . import config
from .notification_mode import service_notifications_enabled
from .i18n import t

logger = logging.getLogger(__name__)

# Cache of the valid Pushover device names (loaded from the account). See
# _valid_pushover_devices(). TTL so newly added devices eventually become
# visible without making a validate call on every message.
_pushover_devices_cache: "set[str] | None" = None
_pushover_devices_ts: float = 0.0


def _valid_pushover_devices(client: httpx.Client):
    """Returns the valid device names of the Pushover account (cached).

    IMPORTANT – the reason for this function: Pushover does NOT reject a request
    with an UNKNOWN/disabled `device` name, but instead delivers it to ALL
    devices of the account. So if a dead device name (e.g. a disabled device) is
    in the list, every device gets, in addition to its targeted message, the
    "to all" broadcast -> double push for every recipient. That is why we filter
    before sending against the account's real device list (users/validate.json
    returns it in the `devices` field).

    Return valid names or None; failed validation suppresses delivery."""
    global _pushover_devices_cache, _pushover_devices_ts
    now = time.time()
    if _pushover_devices_cache is not None and (now - _pushover_devices_ts) < config.PUSHOVER_DEVICES_TTL:
        return _pushover_devices_cache
    try:
        resp = client.post(
            "https://api.pushover.net/1/users/validate.json",
            data={"token": config.PUSHOVER_TOKEN, "user": config.PUSHOVER_USER},
        )
        if resp.status_code == 200:
            payload = resp.json()
            devs = payload.get("devices") if isinstance(payload, dict) else None
            if (isinstance(devs, list) and payload.get("status") == 1
                    and all(isinstance(d, str) for d in devs)):
                _pushover_devices_cache = set(devs)
                _pushover_devices_ts = now
                return _pushover_devices_cache
        logger.warning(t("notify.devices.load_failed", status=resp.status_code))
    except (httpx.HTTPError, ValueError) as e:
        logger.warning(t("notify.devices.unreachable", error=e))
    return None

# Pushover sends with html=1 and interprets < > & as HTML. So escape &, <, >
# and restore only the formatting tags we deliberately use.
_ALLOWED_TAGS = ["b", "i", "u"]


def _escape_html_keep_tags(text: str) -> str:
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    for tag in _ALLOWED_TAGS:
        text = text.replace(f"&lt;{tag}&gt;", f"<{tag}>")
        text = text.replace(f"&lt;/{tag}&gt;", f"</{tag}>")
    return text


def send(title: str, message: str) -> bool:
    if not service_notifications_enabled():
        return False
    if not config.PUSHOVER_ENABLED:
        return False
    if not config.PUSHOVER_TOKEN or not config.PUSHOVER_USER:
        return False

    payload = {
        "token": config.PUSHOVER_TOKEN,
        "user": config.PUSHOVER_USER,
        "title": title,
        "message": _escape_html_keep_tags(message),
        "html": 1,
    }
    # Only send the sound if set - otherwise account default (no sound field).
    if config.PUSHOVER_SOUND:
        payload["sound"] = config.PUSHOVER_SOUND
    # PUSHOVER_DEVICE may be a comma-separated list of device names. The
    # Pushover API accepts only ONE device name per request in the device
    # field, so send a separate message per device. All devices belong to the
    # same Pushover account. Empty means no delivery.
    # Split/strip the comma-separated list, remove duplicates (keep order).
    requested = []
    seen = set()
    for d in config.PUSHOVER_DEVICE.split(","):
        d = d.strip()
        if d and d not in seen:
            seen.add(d)
            requested.append(d)

    if not requested:
        logger.info(t("notify.devices.empty", title=title))
        return False

    success = False
    try:
        with httpx.Client(timeout=15.0) as client:
            # Filter against the account's real device list (prevents Pushover's
            # "unknown name -> to all" fallback). Only filter if concrete
            # devices are requested AND the list could be fetched.
            if requested:
                valid = _valid_pushover_devices(client)
                if valid is None:
                    logger.error(t("notify.devices.validation_failed", title=title))
                    return False
                if valid is not None:
                    dropped = [d for d in requested if d not in valid]
                    if dropped:
                        logger.warning(t("notify.devices.unknown_skipped",
                                         devices=", ".join(dropped)))
                    requested = [d for d in requested if d in valid]
                    if not requested:
                        # All requested devices invalid: do NOT send without a
                        # device (that would go to all) – rather send nothing.
                        logger.error(t("notify.devices.none_valid",
                                       devices=", ".join(dropped), title=title))
                        return False

            devices = requested
            for dev in devices:
                data = dict(payload)
                if dev:
                    data["device"] = dev
                resp = client.post("https://api.pushover.net/1/messages.json", data=data)
                target = dev or t("notify.target.all_devices")
                body = resp.json() if resp.status_code == 200 else {}
                if isinstance(body, dict) and body.get("status") == 1:
                    success = True
                    logger.info(t("notify.sent", title=title, target=target))
                else:
                    logger.error(t("notify.send_failed",
                                   status=resp.status_code, target=target, error=resp.text))
        return success
    except (httpx.HTTPError, ValueError) as e:
        logger.error(t("notify.exception", error=e))
        return success
