"""Weekly new-entry notifications, separate from operational messages."""

import json
import logging
import os
from datetime import date, timedelta

from . import config, hitparade, notify, notify_budget
from .i18n import t

logger = logging.getLogger(__name__)
_STATE_FILE = ".charts-hitparade-user-notifications.json"


def _load_state() -> dict[str, str]:
    path = os.path.join(config.CHARTS_DIR, _STATE_FILE)
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict) or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in data.items()):
        raise ValueError("invalid notification state")
    for value in data.values():
        if date.fromisoformat(value).isoformat() != value:
            raise ValueError("invalid notification date")
    return data


def _save_state(state: dict[str, str]) -> None:
    os.makedirs(config.CHARTS_DIR, exist_ok=True)
    path = os.path.join(config.CHARTS_DIR, _STATE_FILE)
    temporary = path + ".tmp"
    with open(temporary, "w", encoding="utf-8") as fh:
        json.dump(state, fh, ensure_ascii=False)
    os.replace(temporary, path)


def _messages(entries: list[tuple[int, str, str, bool]]) -> list[str]:
    header = t("hitparade.users.header")
    legend = t("hitparade.users.missing")

    def render(lines: list[str], has_missing: bool) -> str:
        return "\n".join(lines + (["", legend] if has_missing else []))

    messages = []
    lines = [header]
    has_missing = False
    for pos, artist, title, missing in entries:
        line = t("notify.song_entry", pos=pos, artist=artist, title=title)
        suffix = " *" if missing else ""
        if missing:
            line = line.rstrip()
        if notify_budget.measure([render(lines + [line + suffix],
                                         has_missing or missing)]) > notify_budget.LIMIT:
            if len(lines) > 1:
                messages.append(render(lines, has_missing))
                lines = [header]
                has_missing = False
            overhead = notify_budget.measure(
                [render([header, ""], missing)])
            remaining = notify_budget.LIMIT - overhead - len(suffix)
            line = notify_budget.hard_cut(line, remaining)
        lines.append(line + suffix)
        has_missing = has_missing or missing
    if len(lines) > 1:
        messages.append(render(lines, has_missing))
    return messages


def send_new_entries(chart: str, day: date, songs: list, missing: list) -> None:
    """Compare with the dated previous chart and send once per chart/week."""
    if (not config.PUSHOVER_ENABLED or not config.PUSHOVER_TOKEN
            or not config.PUSHOVER_USER
            or not any(device.strip()
                       for device in config.PUSHOVER_DEVICE_HITPARADE_USERS.split(","))):
        return
    try:
        state = _load_state()
    except (OSError, ValueError) as error:
        logger.error("Cannot read hitparade user notification state: %s", error)
        return
    if state.get(chart, "") >= day.isoformat():
        return
    if chart == "singles" and len(songs) != 100:
        logger.warning("Cannot compare incomplete current singles chart: %d entries", len(songs))
        return
    try:
        previous = hitparade.fetch_chart(
            chart, day - timedelta(days=7),
            timeout_s=config.FETCH_TIMEOUT_SECONDS, retries=config.FETCH_RETRIES)
    except hitparade.HitparadeError as error:
        logger.warning("Cannot compare %s with previous week's chart: %s", chart, error)
        return
    if chart == "singles" and len(previous) != 100:
        logger.warning("Cannot compare incomplete previous singles chart: %d entries", len(previous))
        return
    old = {(artist.casefold().strip(), title.casefold().strip())
           for _, artist, title in previous}
    missing_positions = {pos for pos, _, _ in missing}
    entries = [(pos, artist, title, pos in missing_positions)
               for pos, artist, title in songs
               if (artist.casefold().strip(), title.casefold().strip()) not in old]
    messages = _messages(entries)
    state[chart] = day.isoformat()
    try:
        _save_state(state)
    except OSError as error:
        logger.error("Cannot save hitparade user notification state: %s", error)
        return
    for message in messages:
        notify.send_users(t("hitparade.users.title"), message)
