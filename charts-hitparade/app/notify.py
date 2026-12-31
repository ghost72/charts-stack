"""
Optional Pushover notification.

Only becomes active when PUSHOVER_TOKEN and PUSHOVER_USER are set.
Deliberately kept lean (identical setup to the jellyfin-webhook).
"""

import logging
import time

import httpx

from . import config
from .notification_mode import service_notifications_enabled
from .i18n import t

logger = logging.getLogger(__name__)

_pushover_devices_cache: set[str] | None = None
_pushover_devices_ts = 0.0


def _valid_pushover_devices(client: httpx.Client) -> set[str] | None:
    global _pushover_devices_cache, _pushover_devices_ts
    now = time.time()
    if (_pushover_devices_cache is not None
            and now - _pushover_devices_ts < config.PUSHOVER_DEVICES_TTL):
        return _pushover_devices_cache
    try:
        resp = client.post(
            "https://api.pushover.net/1/users/validate.json",
            data={"token": config.PUSHOVER_TOKEN, "user": config.PUSHOVER_USER})
        if resp.status_code == 200:
            payload = resp.json()
            devices = payload.get("devices") if isinstance(payload, dict) else None
            if (isinstance(devices, list) and payload.get("status") == 1
                    and all(isinstance(d, str) for d in devices)):
                _pushover_devices_cache = set(devices)
                _pushover_devices_ts = now
                return _pushover_devices_cache
        logger.warning(t("notify.devices.load_failed", status=resp.status_code))
    except (httpx.HTTPError, ValueError) as error:
        logger.warning(t("notify.devices.unreachable", error=error))
    return None

# Pushover sends with html=1 and interprets < > & as HTML. Song titles/names
# with these characters (e.g. "<", "&") would break the display. So escape &,
# <, > and only restore the formatting tags we deliberately use.
_ALLOWED_TAGS = ["b", "i", "u"]


def _escape_html_keep_tags(text: str) -> str:
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    for tag in _ALLOWED_TAGS:
        text = text.replace(f"&lt;{tag}&gt;", f"<{tag}>")
        text = text.replace(f"&lt;/{tag}&gt;", f"</{tag}>")
    return text


def send(title: str, message: str) -> None:
    """Send a Pushover message if configured."""
    if not service_notifications_enabled():
        return
    _send(title, message, config.PUSHOVER_DEVICE)


def send_users(title: str, message: str) -> None:
    """Send a user notification independently of the service-message mode."""
    _send(title, message, config.PUSHOVER_DEVICE_HITPARADE_USERS)


def send_admin_missing(title: str, message: str) -> None:
    """Send only to the existing watchdog admin devices."""
    _send(title, message, config.PUSHOVER_DEVICE_WATCHDOG,
          enabled=config.PUSHOVER_WATCHDOG_ENABLED)


def _send(title: str, message: str, recipients: str,
          *, enabled: bool | None = None) -> None:
    if not (config.PUSHOVER_ENABLED if enabled is None else enabled):
        return
    if not config.PUSHOVER_TOKEN or not config.PUSHOVER_USER:
        return

    payload = {
        "token": config.PUSHOVER_TOKEN,
        "user": config.PUSHOVER_USER,
        "title": title,
        "message": _escape_html_keep_tags(message),
        "html": 1,
    }
    # Only send the sound if set - otherwise the account default (no sound field).
    if config.PUSHOVER_SOUND:
        payload["sound"] = config.PUSHOVER_SOUND
    # PUSHOVER_DEVICE may be a comma-separated list of device names. The
    # Pushover API accepts only ONE device name per request in the device
    # field, so send a separate message per device. All devices belong to the
    # same Pushover account. Empty means no delivery.
    devices = list(dict.fromkeys(d.strip() for d in recipients.split(",") if d.strip()))
    if not devices:
        logger.info(t("notify.devices.empty", title=title))
        return

    try:
        with httpx.Client(timeout=15.0) as client:
            valid = _valid_pushover_devices(client)
            if valid is None:
                logger.error(t("notify.devices.validation_failed", title=title))
                return
            dropped = [d for d in devices if d not in valid]
            if dropped:
                logger.warning(t("notify.devices.unknown_skipped", devices=", ".join(dropped)))
            devices = [d for d in devices if d in valid]
            if not devices:
                logger.error(t("notify.devices.none_valid", devices=", ".join(dropped), title=title))
                return
            for dev in devices:
                data = dict(payload)
                if dev:
                    data["device"] = dev
                resp = client.post("https://api.pushover.net/1/messages.json", data=data)
                target = dev or t("notify.target.all_devices")
                if resp.status_code == 200:
                    logger.info(t("notify.sent", title=title, target=target))
                else:
                    logger.error(t("notify.send_failed",
                                   status=resp.status_code, target=target, error=resp.text))
    except (httpx.HTTPError, ValueError) as e:
        logger.error(t("notify.exception", error=e))
