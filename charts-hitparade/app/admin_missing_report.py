"""Daily admin-only snapshot of the open Hits and Hitparade lists."""

import json
import logging
import os
import re
from datetime import date, datetime

from . import config, notify, notify_budget
from .i18n import t

logger = logging.getLogger(__name__)
_STATE_FILE = ".charts-admin-missing-report.json"
_LISTS = ("missing.txt", "missing-hitparade.txt")
_ROW = re.compile(r"^\s*(\d+)\.\s+(.+)$")


def _read_state() -> str:
    path = os.path.join(config.CHARTS_DIR, _STATE_FILE)
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        return ""
    if not isinstance(data, dict) or not isinstance(data.get("sent_date"), str):
        raise ValueError("invalid admin missing-report state")
    saved = data["sent_date"]
    if date.fromisoformat(saved).isoformat() != saved:
        raise ValueError("invalid admin missing-report date")
    return saved


def _write_state(sent_date: str) -> None:
    os.makedirs(config.CHARTS_DIR, exist_ok=True)
    path = os.path.join(config.CHARTS_DIR, _STATE_FILE)
    temporary = path + ".tmp"
    with open(temporary, "w", encoding="utf-8") as fh:
        json.dump({"sent_date": sent_date}, fh)
    os.replace(temporary, path)


def _read_rows(filename: str) -> list[str] | None:
    try:
        with open(os.path.join(config.CHARTS_DIR, filename), encoding="utf-8") as fh:
            rows = []
            for line in fh:
                match = _ROW.match(line)
                if match:
                    rows.append(notify_budget.hard_cut(
                        f"♪ #{match.group(1)} {match.group(2).strip()}", 220))
            return rows
    except (OSError, UnicodeError) as error:
        logger.debug("Skipping daily admin report; cannot read %s: %s", filename, error)
        return None


def _message(charts_hits: list[str], hitparade: list[str], today: date) -> str:
    head = [
        t("hitparade.admin_missing.header", date=today.strftime("%d.%m.%Y")),
        t("hitparade.admin_missing.counts",
          charts_hits=len(charts_hits), hitparade=len(hitparade)),
    ]
    blocks = []
    for label_key, rows in (
            ("hitparade.admin_missing.charts_hits", charts_hits),
            ("hitparade.admin_missing.hitparade", hitparade)):
        if rows:
            blocks.append(notify_budget.Block(
                header=["", f"<b>{t(label_key, count=len(rows))}</b>"],
                entries=[notify_budget.Entry([row]) for row in rows]))
    return notify_budget.fit_message(
        head, blocks, [], more=lambda count: t("notify.more", count=count))


def _mode_enabled() -> bool:
    mode_path = os.path.join(config.CHARTS_DIR, ".charts-notification-mode")
    report_path = os.path.join(config.CHARTS_DIR, ".charts-admin-missing-mode")
    try:
        with open(mode_path, encoding="utf-8") as fh:
            mode = fh.read().strip()
        with open(report_path, encoding="utf-8") as fh:
            report_mode = fh.read().strip()
    except FileNotFoundError:
        return False
    except (OSError, UnicodeError) as error:
        logger.error("Cannot read daily admin missing-report setting: %s", error)
        return False
    return mode == "important" and report_mode == "enabled"


def send_daily(now: datetime | None = None) -> bool:
    """Send at most once per day, only in the dedicated missing-report mode."""
    now = now or datetime.now()
    if (not _mode_enabled()
            or not config.PUSHOVER_WATCHDOG_ENABLED
            or not config.PUSHOVER_TOKEN or not config.PUSHOVER_USER
            or not config.PUSHOVER_DEVICE_WATCHDOG):
        return False
    if (now.hour, now.minute) < (
            config.ADMIN_MISSING_REPORT_HOUR, config.ADMIN_MISSING_REPORT_MINUTE):
        return False
    today = now.date().isoformat()
    try:
        if _read_state() >= today:
            return False
    except (OSError, ValueError) as error:
        logger.error("Cannot read daily admin missing-report state: %s", error)
        return False

    charts_hits = _read_rows(_LISTS[0])
    hitparade = _read_rows(_LISTS[1])
    if charts_hits is None or hitparade is None:
        return False
    if not charts_hits and not hitparade:
        return False
    message = _message(charts_hits, hitparade, now.date())
    try:
        _write_state(today)
    except OSError as error:
        logger.error("Cannot save daily admin missing-report state: %s", error)
        return False
    notify.send_admin_missing(t("hitparade.admin_missing.title"), message)
    return True
