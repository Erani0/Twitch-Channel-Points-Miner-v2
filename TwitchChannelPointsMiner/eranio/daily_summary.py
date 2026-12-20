"""Day figures for the daily overview (#MINER-NOTIFY1).

Points are counted where the miner books them (``Streamer.update_history``,
wrapped in ``watchdog.install``), per day and kind.  The numbers live in the
statistics database (document ``daily_points``, file in ``json`` mode).

Shown in two places, both only for the signed in owner: the dashboard card
(``/daily_summary``, 403 for guests) and a Gotify message once a day.
"""

import logging
import os
import threading
import time
from datetime import datetime, timedelta, timezone

from TwitchChannelPointsMiner.eranio import analytics_store

logger = logging.getLogger(__name__)

DOC_NAME = "daily_points"
FILE_NAME = "daily_points_eranio.json"
KEEP_DAYS = 45
DEFAULT_ZONE = "Europe/Berlin"
DEFAULT_TIME = "08:00"
KINDS = ("watch", "claim", "streak", "raid", "other")
REASON_KIND = {"WATCH": "watch", "CLAIM": "claim", "WATCH_STREAK": "streak", "RAID": "raid"}
LABELS = {
    "watch": "Zuschauen",
    "claim": "Bonus",
    "streak": "Watch-Streak",
    "raid": "Raid",
    "other": "Sonstiges",
}
EVENT_KEYS = ("rescued", "broken", "failed", "lost")


class DailyState:
    def __init__(self):
        self.lock = threading.Lock()
        self.reset()

    def reset(self):
        self.days = {}
        self.sent_day = None
        self.sent_week = None
        self.loaded = False
        self.dirty = False
        self.saved_at = 0.0


STATE = DailyState()


# -- time ----------------------------------------------------------------------
def zone():
    try:
        from zoneinfo import ZoneInfo

        return ZoneInfo(DEFAULT_ZONE)
    except Exception:
        return datetime.now().astimezone().tzinfo or timezone.utc


def day_of(timestamp, tz=None):
    return datetime.fromtimestamp(timestamp, tz or zone()).strftime("%Y-%m-%d")


def shift_day(day, delta):
    value = datetime.strptime(day, "%Y-%m-%d") + timedelta(days=delta)
    return value.strftime("%Y-%m-%d")


def valid_time(text):
    try:
        hour, minute = str(text).split(":")
        return 0 <= int(hour) <= 23 and 0 <= int(minute) <= 59 and len(minute) == 2
    except ValueError:
        return False


# -- storage -------------------------------------------------------------------
def _path():
    from TwitchChannelPointsMiner.classes.Settings import Settings

    folder = getattr(Settings, "analytics_path", None)
    return os.path.join(folder, FILE_NAME) if folder else None


def _empty_day():
    day = {kind: 0 for kind in KINDS}
    day.update(watch_count=0, streak_count=0, drops=0, badges=[])
    day.update({f"event_{key}": 0 for key in EVENT_KEYS})
    return day


def _day(key):
    entry = STATE.days.get(key)
    if entry is None:
        entry = STATE.days[key] = _empty_day()
    return entry


def load():
    with STATE.lock:
        if STATE.loaded:
            return
        STATE.loaded = True
    try:
        data = analytics_store.read_doc(DOC_NAME, _path(), None)
    except Exception:
        logger.debug("Tageszahlen nicht gelesen", exc_info=True)
        return
    if not isinstance(data, dict):
        return
    with STATE.lock:
        for key, value in (data.get("days") or {}).items():
            if isinstance(value, dict):
                merged = _empty_day()
                merged.update(value)
                STATE.days[key] = merged
        sent = data.get("sent_day")
        STATE.sent_day = sent if isinstance(sent, str) else None
        week = data.get("sent_week")
        STATE.sent_week = week if isinstance(week, str) else None


def save(force=False, now=None):
    now = time.time() if now is None else now
    with STATE.lock:
        if not STATE.dirty and not force:
            return False
        cutoff = shift_day(day_of(now), -KEEP_DAYS)
        for key in [k for k in STATE.days if k < cutoff]:
            del STATE.days[key]
        value = {
            "days": {k: dict(v) for k, v in STATE.days.items()},
            "sent_day": STATE.sent_day,
            "sent_week": STATE.sent_week,
        }
        STATE.dirty = False
        STATE.saved_at = now
    try:
        analytics_store.write_doc(DOC_NAME, _path(), value)
    except Exception:
        logger.debug("Tageszahlen nicht gespeichert", exc_info=True)
        return False
    return True


# -- recording -------------------------------------------------------------------
def record_points(reason, earned, counter=1, now=None):
    if not isinstance(earned, (int, float)) or isinstance(earned, bool):
        return
    now = time.time() if now is None else now
    kind = REASON_KIND.get(str(reason), "other")
    with STATE.lock:
        entry = _day(day_of(now))
        entry[kind] += int(earned)
        if counter > 0 and kind == "watch":
            entry["watch_count"] += counter
        if counter > 0 and kind == "streak":
            entry["streak_count"] += counter
        STATE.dirty = True


def record_event(name, now=None):
    if name not in EVENT_KEYS:
        return
    now = time.time() if now is None else now
    with STATE.lock:
        _day(day_of(now))[f"event_{name}"] += 1
        STATE.dirty = True


def record_drop(now=None):
    now = time.time() if now is None else now
    with STATE.lock:
        _day(day_of(now))["drops"] += 1
        STATE.dirty = True


def record_badge(name, now=None):
    now = time.time() if now is None else now
    with STATE.lock:
        badges = _day(day_of(now))["badges"]
        if name not in badges and len(badges) < 50:
            badges.append(str(name))
        STATE.dirty = True


# -- reading ---------------------------------------------------------------------
def total_of(entry):
    return sum(int(entry.get(kind, 0) or 0) for kind in KINDS)


def week_start(key):
    """The Monday of the week of a day."""

    value = datetime.strptime(key, "%Y-%m-%d")
    return (value - timedelta(days=value.weekday())).strftime("%Y-%m-%d")


def days_between(first, last):
    keys = []
    key = first
    while key <= last:
        keys.append(key)
        key = shift_day(key, 1)
    return keys


def block(key, last=None, weekly=False):
    """The figures of one day, or of the days ``key`` to ``last`` summed."""

    keys = days_between(key, last) if last else [key]
    result = _empty_day()
    with STATE.lock:
        for one in keys:
            entry = STATE.days.get(one)
            if entry is None:
                continue
            for name, value in entry.items():
                if name == "badges":
                    for badge in value or []:
                        if badge not in result["badges"]:
                            result["badges"].append(badge)
                elif isinstance(value, (int, float)) and not isinstance(value, bool):
                    result[name] = result.get(name, 0) + value
    result["day"] = key
    result["last_day"] = last or key
    result["weekly"] = bool(weekly)
    result["total"] = total_of(result)
    return result


def average_same_weekday(key):
    """Average total of the last 4 same weekdays before ``key`` (only days
    that have numbers); ``None`` without any."""

    totals = []
    with STATE.lock:
        for weeks in range(1, 5):
            entry = STATE.days.get(shift_day(key, -7 * weeks))
            if entry is not None:
                totals.append(total_of(entry))
    if not totals:
        return None
    return sum(totals) / len(totals)


def average_previous_weeks(monday):
    """Average total of the 4 weeks before the week starting ``monday``
    (only weeks with numbers)."""

    totals = []
    for weeks in range(1, 5):
        first = shift_day(monday, -7 * weeks)
        with STATE.lock:
            present = any(
                shift_day(first, offset) in STATE.days for offset in range(7)
            )
        if present:
            totals.append(block(first, shift_day(first, 6))["total"])
    if not totals:
        return None
    return sum(totals) / len(totals)


def compare(entry):
    if entry.get("weekly"):
        average = average_previous_weeks(entry["day"])
    else:
        average = average_same_weekday(entry["day"])
    if average is None:
        return {"average": None, "percent": None}
    percent = None if average == 0 else round((entry["total"] - average) / average * 100)
    return {"average": round(average), "percent": percent}


def periods(now, period):
    """``((label, first, last), (label, first, last))`` of the current and
    the previous day or week."""

    today = day_of(now)
    if period == "week":
        monday = week_start(today)
        before = shift_day(monday, -7)
        return (
            ("Diese Woche (bisher)", monday, today),
            ("Letzte Woche", before, shift_day(monday, -1)),
        )
    yesterday = shift_day(today, -1)
    return (("Heute (bisher)", today, today), ("Gestern", yesterday, yesterday))


def summary(now=None, period="day", current_streaks=None):
    """The figures of the current and the previous day or week with the
    comparison.  Pure data."""

    now = time.time() if now is None else now
    period = "week" if period == "week" else "day"
    result = {"period": period, "labels": dict(LABELS)}
    for name, (label, first, last) in zip(("aktuell", "vorher"), periods(now, period)):
        entry = block(first, last, weekly=period == "week")
        entry["label"] = label
        entry["vergleich"] = compare(entry)
        result[name] = entry
    if current_streaks is not None:
        result["streaks_aktuell"] = current_streaks
    return result


def german_date(day, short=False):
    """``2026-12-19`` -> ``19.12.2026`` (``19.12.`` when short)."""

    value = datetime.strptime(day, "%Y-%m-%d")
    return value.strftime("%d.%m.") if short else value.strftime("%d.%m.%Y")


def _fmt(number):
    return f"{int(number):,}".replace(",", ".")


def message_text(entry):
    """The text of the daily or weekly message for one block."""

    weekly = bool(entry.get("weekly"))
    head = (
        f"Woche {german_date(entry['day'], True)} bis {german_date(entry['last_day'])}"
        if weekly
        else german_date(entry["day"])
    )
    lines = [f"Punkte {head}: {_fmt(entry['total'])}"]
    parts = [f"{LABELS[kind]} {_fmt(entry[kind])}" for kind in KINDS if entry.get(kind)]
    if parts:
        lines.append(", ".join(parts))
    comparison = entry.get("vergleich") or compare(entry)
    if comparison["average"] is not None:
        text = (
            "Schnitt der letzten 4 Wochen: " if weekly else "Schnitt der letzten 4 gleichen Wochentage: "
        ) + _fmt(comparison["average"])
        if comparison["percent"] is not None:
            text += f" ({comparison['percent']:+d} %)"
        lines.append(text)
    lines.append(
        f"Streak-Gutschriften: {entry.get('streak_count', 0)}, "
        f"Serien gerettet: {entry.get('event_rescued', 0)}, "
        f"abgebrochen: {entry.get('event_broken', 0)}, "
        f"verloren: {entry.get('event_lost', 0)}"
    )
    badges = entry.get("badges") or []
    lines.append(
        f"Neue Abzeichen: {', '.join(badges) if badges else 'keine'}; "
        f"Drops gutgeschrieben: {entry.get('drops', 0)}"
    )
    return "\n".join(lines)


# -- the daily message -------------------------------------------------------------
def send_time():
    from TwitchChannelPointsMiner.eranio import dashboard

    value = dashboard.text_option("gotify_daily_time")
    return value if value and valid_time(value) else DEFAULT_TIME


def due(now=None):
    """The day to report (yesterday) when the message is due, else None."""

    now = time.time() if now is None else now
    moment = datetime.fromtimestamp(now, zone())
    hour, minute = (int(part) for part in send_time().split(":"))
    if (moment.hour, moment.minute) < (hour, minute):
        return None
    today = moment.strftime("%Y-%m-%d")
    with STATE.lock:
        if STATE.sent_day == today:
            return None
    return shift_day(today, -1)


def send_weekly(now=None):
    """Mondays at the set time: the message of the week before, once."""

    from TwitchChannelPointsMiner.eranio import notify

    now = time.time() if now is None else now
    moment = datetime.fromtimestamp(now, zone())
    hour, minute = (int(part) for part in send_time().split(":"))
    if moment.weekday() != 0 or (moment.hour, moment.minute) < (hour, minute):
        return False
    monday = moment.strftime("%Y-%m-%d")
    with STATE.lock:
        if STATE.sent_week == monday:
            return False
        STATE.sent_week = monday
        STATE.dirty = True
    first = shift_day(monday, -7)
    entry = block(first, shift_day(monday, -1), weekly=True)
    entry["vergleich"] = compare(entry)
    return notify.emit("weekly", message_text(entry), key=f"weekly|{monday}", title=f"Wochenübersicht {german_date(first, True)} bis {german_date(shift_day(monday, -1))}")


def send_daily(now=None):
    """Sends the message of yesterday once per day.  True when queued."""

    from TwitchChannelPointsMiner.eranio import notify

    now = time.time() if now is None else now
    key = due(now)
    if key is None:
        return False
    today = shift_day(key, 1)
    with STATE.lock:
        STATE.sent_day = today
        STATE.dirty = True
    entry = block(key)
    entry["vergleich"] = compare(entry)
    return notify.emit("daily", message_text(entry), key=f"daily|{key}", title=f"Tagesübersicht {german_date(key)}")
