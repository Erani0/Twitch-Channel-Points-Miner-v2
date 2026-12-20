"""Message "new badge available" (#MINER-BADGE2).

Looks, once a minute from the watchdog thread, at the campaign views the drop
module already holds (``drops.STATE.views``: drop campaigns and quests) and
reports every badge reward the first time it is seen as obtainable.  No request
is made here, nothing runs in the minute watcher.

- Global badge: campaign of a game or a Twitch wide quest.  Channel badge:
  quest or drop campaign bound to channels (the channel names are given).
- Condition: minutes to watch (with game or channel), subscription needed,
  gifted subscriptions (count), bits, purchase, event; otherwise "Bedingung
  unbekannt".  Free or not makes no difference, everything is reported.
- Every badge is reported once.  The seen keys are kept in a file
  (``logs/.state/eranio_badges_seen.<account>.json``) and survive restarts.
  The very first look only remembers the stock and reports nothing.
"""

import json
import logging
import os
import re
import threading
from datetime import datetime, timezone

from TwitchChannelPointsMiner.eranio import notify

logger = logging.getLogger(__name__)

KIND = "badge_new"
MAX_PER_PASS = 10
CHANNELS_SHOWN = 3
PLACEHOLDER_GAMES = ("Quest", "Unbekannt")
KEYWORDS = (
    ("Bits/Cheer", re.compile(r"\b(bits?|cheer\w*)\b", re.IGNORECASE)),
    ("Kauf", re.compile(r"\b(kauf\w*|purchase\w*|buy|bought|bundle|shop)\b", re.IGNORECASE)),
    (
        "Event/Teilnahme",
        re.compile(r"\b(event|teilnahme|teilnehm\w*|participat\w*|attend\w*|raffle|con)\b", re.IGNORECASE),
    ),
)


class BadgeNewsState:
    def __init__(self):
        self.lock = threading.Lock()
        self.reset()

    def reset(self):
        self.path = None
        self.known = None  # None = nothing remembered yet (first look)


STATE = BadgeNewsState()


# -- storage ------------------------------------------------------------------
def configure(path=None):
    with STATE.lock:
        STATE.path = path
        STATE.known = None
    _load()


def _load():
    if not STATE.path:
        return
    try:
        with open(STATE.path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError, TypeError):
        return
    keys = data.get("known") if isinstance(data, dict) else None
    if isinstance(keys, list):
        with STATE.lock:
            STATE.known = {str(key) for key in keys}


def _save():
    if not STATE.path:
        return
    try:
        os.makedirs(os.path.dirname(STATE.path) or ".", exist_ok=True)
        temp = STATE.path + ".tmp"
        with open(temp, "w", encoding="utf-8") as handle:
            json.dump({"known": sorted(STATE.known or [])}, handle)
        os.replace(temp, STATE.path)
    except OSError:
        logger.debug("Abzeichen-Merkliste nicht gespeichert", exc_info=True)


# -- recognition -----------------------------------------------------------------
def channel_names(view):
    return [str(login) for login in (getattr(view, "channel_logins", None) or []) if login]


def is_channel_badge(view):
    return bool(getattr(view, "quest_channel", False) or getattr(view, "channels", None))


def badge_drops(view):
    """Open rewards of the view that are badges (as Twitch types them, or named
    by the badge list)."""

    open_drops = list(view.open_drops())
    typed = [drop for drop in open_drops if getattr(drop, "badge", False)]
    if typed:
        return typed
    return open_drops if getattr(view, "catalog_badge", False) else []


def condition_of(view, drop):
    subs = int(getattr(drop, "subs_required", 0) or 0)
    if subs > 1:
        return f"Abo verschenken ({subs})"
    if subs == 1 or getattr(drop, "requires_subscription", False):
        return "Abo nötig"
    minutes = int(getattr(drop, "minutes_required", 0) or 0)
    if minutes > 0:
        return f"{minutes} Min. zuschauen"
    text = " ".join(
        str(value or "")
        for value in (getattr(drop, "name", None), getattr(drop, "benefit", None), view.name)
    )
    for label, pattern in KEYWORDS:
        if pattern.search(text):
            return label
    return "Bedingung unbekannt"


def target_of(view, drop):
    """What has to be watched: the game, the quest category or the channels."""

    if getattr(drop, "minutes_required", 0) and not getattr(drop, "requires_subscription", False):
        if is_channel_badge(view):
            return None
        game = str(getattr(view, "game_name", "") or "")
        if game and game not in PLACEHOLDER_GAMES:
            return game
        slugs = list(getattr(view, "quest_slugs", None) or [])
        return ", ".join(slugs[:2]) or None
    return None


def candidates(views):
    """``[{key, name, image, channel, channels, condition, target, until}]``"""

    found = []
    seen = set()
    for view in views or []:
        try:
            if view.end_at is not None and view.end_at < _now(view.end_at):
                continue
            for drop in badge_drops(view):
                key = f"{view.id}:{drop.id}"
                if key in seen:
                    continue
                seen.add(key)
                channel = is_channel_badge(view)
                found.append(
                    {
                        "key": key,
                        "name": str(drop.benefit or drop.name or view.name or "Abzeichen"),
                        "image": getattr(drop, "image", None) or None,
                        "channel": channel,
                        "channels": channel_names(view) if channel else [],
                        "condition": condition_of(view, drop),
                        "target": target_of(view, drop),
                        "until": view.end_at,
                    }
                )
        except Exception:
            logger.debug("Abzeichen-Erkennung fehlgeschlagen", exc_info=True)
    return found


def _now(sample):
    return datetime.now(timezone.utc) if getattr(sample, "tzinfo", None) else datetime.now(timezone.utc).replace(tzinfo=None)


# -- text --------------------------------------------------------------------------
def message_text(item, markdown=False):
    esc = notify.md_escape if markdown else str
    scope = "Kanal-Abzeichen" if item["channel"] else "Globales Abzeichen"
    lines = [f"{scope}: {esc(item['name'])}"]
    if item["channel"]:
        names = item["channels"]
        if names:
            text = ", ".join(names[:CHANNELS_SHOWN])
            if len(names) > CHANNELS_SHOWN:
                text += f" und {len(names) - CHANNELS_SHOWN} weitere"
        else:
            text = "bestimmte Kanäle"
        lines.append(f"Kanal: {esc(text)}")
    condition = esc(item["condition"])
    if item.get("target"):
        condition += f" ({esc(item['target'])})"
    lines.append(f"Bedingung: {condition}")
    if item.get("until") is not None:
        from TwitchChannelPointsMiner.eranio import drops

        until = item["until"]
        if getattr(until, "tzinfo", None):
            until = until.astimezone(timezone.utc).replace(tzinfo=None)
        lines.append(f"Bis: {drops.local_text(until)} (Europe/Berlin)")
    return "\n".join(lines)


def notify_item(item):
    image = item.get("image")
    return notify.emit(
        KIND,
        message_text(item, markdown=bool(image)),
        dedupe=f"badge_new:{item['key']}",
        image=image,
    )


# -- the look ------------------------------------------------------------------------
def check(views=None):
    """One pass.  Returns the badges reported.  The first pass with campaigns
    only remembers the stock."""

    if views is None:
        from TwitchChannelPointsMiner.eranio import drops

        views = list(getattr(drops.STATE, "views", None) or [])
    if not views:
        return []
    items = candidates(views)
    with STATE.lock:
        if STATE.known is None:
            STATE.known = {item["key"] for item in items}
            fresh = []
        else:
            fresh = [item for item in items if item["key"] not in STATE.known]
            STATE.known |= {item["key"] for item in items}
    _save()
    for item in fresh[:MAX_PER_PASS]:
        notify_item(item)
    return fresh
