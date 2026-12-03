"""
Optional Pushover notification.

Only becomes active if PUSHOVER_TOKEN and PUSHOVER_USER are set.
COPY from charts-import (no runtime dependency between the services).
"""

import logging
import time

import httpx

from . import config
from .i18n import t

logger = logging.getLogger(__name__)

_pushover_devices_cache: "set[str] | None" = None
_pushover_devices_ts: float = 0.0


def _valid_pushover_devices(client: httpx.Client):
    """Returns the valid device names of the Pushover account (cached).

    Reason: Pushover does not discard a request with an UNKNOWN device name but
    delivers it to ALL devices -> double push. So filter against the real device
    list before sending. Return valid names or None; failed validation suppresses delivery."""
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


_ALLOWED_TAGS = ["b", "i", "u"]


def _escape_html_keep_tags(text: str) -> str:
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    for tag in _ALLOWED_TAGS:
        text = text.replace(f"&lt;{tag}&gt;", f"<{tag}>")
        text = text.replace(f"&lt;/{tag}&gt;", f"</{tag}>")
    return text


def send(title: str, message: str, device: "str | None" = None) -> None:
    """Sends a Pushover message if configured."""
    if not config.PUSHOVER_ENABLED:
        return
    if not config.PUSHOVER_TOKEN or not config.PUSHOVER_USER:
        logger.info(t("notify.not_configured", title=title))
        return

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
    device_src = config.PUSHOVER_DEVICE if device is None else device
    allowed = {d.strip() for d in config.PUSHOVER_DEVICE.split(",") if d.strip()}
    requested = []
    seen = set()
    for d in device_src.split(","):
        d = d.strip()
        if d and d not in seen and d in allowed:
            seen.add(d)
            requested.append(d)

    if not requested:
        logger.info(t("notify.devices.empty", title=title))
        return

    try:
        with httpx.Client(timeout=15.0) as client:
            if requested:
                valid = _valid_pushover_devices(client)
                if valid is None:
                    logger.error(t("notify.devices.validation_failed", title=title))
                    return
                if valid is not None:
                    dropped = [d for d in requested if d not in valid]
                    if dropped:
                        logger.warning(t("notify.devices.unknown_skipped",
                                         devices=", ".join(dropped)))
                    requested = [d for d in requested if d in valid]
                    if not requested:
                        logger.error(t("notify.devices.none_valid",
                                       devices=", ".join(dropped), title=title))
                        return

            devices = requested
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
