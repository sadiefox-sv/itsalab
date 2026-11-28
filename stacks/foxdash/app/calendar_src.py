"""
calendar_src.py - fetches your calendars and returns upcoming events.

How Proton access works (as of writing): in Proton Calendar you can make a
"Share via link" for a calendar. That gives a long URL that returns an .ics
file. Treat that URL like a PASSWORD - anyone with it can read the calendar.
Each link goes in an environment variable in .env, never in the code.

You can list SEVERAL calendars in foxdash.yaml. Each one is fetched and
cached on its own, so if one fails (Proton hiccup, expired link) the others
still show, and a calendar that worked a minute ago keeps showing its last
good events instead of vanishing.

Proton's link can lag behind your real calendar (up to ~8 hours), so brand
new events may take a while to show up.
"""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import hashlib
import logging

import requests

from .config import settings
from .ics import events_between
from .util import Cached

log = logging.getLogger("foxdash")

DAYS_AHEAD = 180      # how far into the future to look (about 6 months)
MAX_EVENTS = 100      # safety cap so the JSON stays small


def fetch_calendar(cal, index):
    """Download ONE calendar's .ics, expand it, return JSON-friendly events
    tagged with the calendar's name and colour."""
    if not cal["url"]:
        raise RuntimeError(f'link not set (environment variable {cal["env"] or "?"})')
    tz = ZoneInfo(settings.timezone)
    resp = requests.get(cal["url"], timeout=20)
    resp.raise_for_status()           # turn HTTP errors into exceptions

    now = datetime.now(tz)
    window_end = now + timedelta(days=DAYS_AHEAD)
    events = events_to_json(events_between(resp.text, now, window_end, tz))
    for e in events:
        e["calendar"] = cal["name"]
        e["color"] = cal["color"]
        # The same event id can exist in two calendars (e.g. a shared
        # invite), so mix the calendar number into the id.
        e["id"] = hashlib.sha1(f'{index}|{e["id"]}'.encode()).hexdigest()[:12]
    return events


class CalendarSet:
    """All configured calendars, merged into one sorted list.

    Offers the same .get() as util.Cached, returning the same envelope
    {"ok", "stale", "error", "data"}, so main.py treats it like any other
    data source.
    """

    def __init__(self, fetchers, ttl=600):
        # `fetchers` is a list of (calendar_dict, function_returning_events).
        self.sources = [(cal, Cached(f'calendar:{cal["name"]}', fn, ttl))
                        for cal, fn in fetchers]

    @classmethod
    def from_settings(cls):
        return cls([(cal, (lambda c=cal, i=i: fetch_calendar(c, i)))
                    for i, cal in enumerate(settings.calendars)])

    def get(self):
        events, errors, any_ok, stale = [], [], False, False
        for cal, src in self.sources:
            env = src.get()
            if env["ok"]:
                any_ok = True
                events += env["data"]
                stale = stale or env["stale"]
                if env["error"]:                  # worked before, failing now
                    errors.append(f'{cal["name"]}: {env["error"]}')
            else:
                errors.append(f'{cal["name"]}: {env["error"]}')
                stale = True                      # tell the screen something is off
        if not any_ok:
            return {"ok": False, "stale": False,
                    "error": "; ".join(errors), "data": None}
        events.sort(key=lambda e: (e["start"], e["title"]))
        return {"ok": True, "stale": stale,
                "error": "; ".join(errors) or None, "data": events[:MAX_EVENTS]}


def events_to_json(events):
    """Convert datetimes to plain epoch seconds (easy for the browser)."""
    return [{
        "id": e["id"],
        "title": e["title"],
        "location": e["location"],
        "description": e["description"],
        "all_day": e["all_day"],
        "start": int(e["start"].timestamp()),
        "end": int(e["end"].timestamp()),
        "bring": extract_bring_list(e["description"]),
    } for e in events]


def extract_bring_list(description):
    """Pull a 'things to bring' list out of the event notes.

    Recognised patterns (case-insensitive), so you can write notes naturally:
        Bring: ID, insurance card
        Bring insurance card
        Bring:
        - ID
        - insurance card
    Returns a list of short strings.
    """
    items = []
    lines = [ln.strip() for ln in description.splitlines()]
    collecting = False                # True while reading a bullet list
    for ln in lines:
        low = ln.lower()
        if low.startswith(("bring", "pack", "take with")):
            collecting = False
            # Text after "Bring:" if there is a colon, otherwise after the
            # first word ("Bring insurance card" -> "insurance card").
            if ":" in ln:
                rest = ln.split(":", 1)[1].strip()
            else:
                rest = ln.split(" ", 1)[1].strip() if " " in ln else ""
            if rest:
                items += [p.strip() for p in rest.split(",") if p.strip()]
            else:
                collecting = True     # "Bring:" alone: bullets follow
        elif collecting and ln[:1] in "-*•":
            items.append(ln.lstrip("-*• ").strip())
        elif collecting and ln:
            collecting = False        # a non-bullet line ends the list
    return items
