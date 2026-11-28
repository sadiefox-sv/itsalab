"""
ics.py - a small reader for iCalendar (.ics) files.

Your Proton Calendar "share via link" gives a URL that returns an .ics file:
plain text made of blocks like

    BEGIN:VEVENT
    SUMMARY:Dentist
    DTSTART;TZID=America/New_York:20261020T093000
    DTEND;TZID=America/New_York:20261020T103000
    LOCATION:123 Main St
    DESCRIPTION:Bring insurance card\nBring: ID
    RRULE:FREQ=WEEKLY;BYDAY=TU
    END:VEVENT

The tricky part is REPEATING events (RRULE): the file stores one block that
means "every Tuesday", and we have to work out each real occurrence.
We use python-dateutil's `rrulestr` for that maths.

Public function:  events_between(ics_text, start, end, tz)
  -> list of dicts, one per occurrence that overlaps [start, end).
"""

import hashlib
import re
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from dateutil.rrule import rrulestr


# ---------------------------------------------------------------------
# Step 1: turn the raw text into a list of "properties" per event
# ---------------------------------------------------------------------

def _unfold(text):
    """ICS files wrap long lines: a line starting with a space or tab is
    the CONTINUATION of the previous line. Join them back together."""
    out = []
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if line[:1] in (" ", "\t") and out:
            out[-1] += line[1:]       # glue onto the previous line
        else:
            out.append(line)
    return out


def _split_prop(line):
    """Split 'NAME;PARAM=x;PARAM2=y:value' into (NAME, {params}, value).
    The first ':' that is not inside double quotes separates name from value."""
    in_quotes = False
    for i, ch in enumerate(line):
        if ch == '"':
            in_quotes = not in_quotes
        elif ch == ":" and not in_quotes:
            head, value = line[:i], line[i + 1:]
            break
    else:
        return None                   # no colon: not a property line
    parts = head.split(";")
    name = parts[0].upper()
    params = {}
    for p in parts[1:]:
        if "=" in p:
            k, v = p.split("=", 1)
            params[k.upper()] = v.strip('"')
    return name, params, value


def _unescape(text):
    """ICS escapes newlines/commas/semicolons with a backslash."""
    return (text.replace("\\n", "\n").replace("\\N", "\n")
                .replace("\\,", ",").replace("\\;", ";")
                .replace("\\\\", "\\"))


def _parse_dt(value, params, local_tz):
    """Turn an ICS date/time into (aware_datetime, is_all_day).

    Four shapes exist:
      20261020            all-day date            -> midnight local time
      20261020T093000Z    UTC time                -> UTC
      20261020T093000     "floating" local time   -> local_tz
      TZID=Some/Zone on the property              -> that zone
    """
    value = value.strip()
    if params.get("VALUE") == "DATE" or (len(value) == 8 and value.isdigit()):
        d = datetime.strptime(value[:8], "%Y%m%d")
        return d.replace(tzinfo=local_tz), True
    if value.endswith("Z"):
        dt = datetime.strptime(value, "%Y%m%dT%H%M%SZ")
        return dt.replace(tzinfo=timezone.utc), False
    dt = datetime.strptime(value[:15], "%Y%m%dT%H%M%S")
    tzid = params.get("TZID")
    tz = local_tz
    if tzid:
        try:
            tz = ZoneInfo(tzid)
        except Exception:             # unknown zone name: fall back to local
            tz = local_tz
    return dt.replace(tzinfo=tz), False


def _parse_duration(value):
    """'PT1H30M' -> timedelta. Only the common pieces are supported."""
    m = re.fullmatch(r"([+-])?P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?",
                     value.strip())
    if not m:
        return timedelta(0)
    sign = -1 if m.group(1) == "-" else 1
    w, d, h, mi, s = (int(x) if x else 0 for x in m.groups()[1:])
    return sign * timedelta(weeks=w, days=d, hours=h, minutes=mi, seconds=s)


def _parse_events(text, local_tz):
    """Walk the file and collect every VEVENT block as a dict."""
    events, cur = [], None
    for line in _unfold(text):
        up = line.strip().upper()
        if up == "BEGIN:VEVENT":
            cur = {"exdates": []}
            continue
        if up == "END:VEVENT":
            if cur is not None and "start" in cur:
                events.append(cur)
            cur = None
            continue
        if cur is None:
            continue
        prop = _split_prop(line)
        if not prop:
            continue
        name, params, value = prop
        try:
            if name == "DTSTART":
                cur["start"], cur["all_day"] = _parse_dt(value, params, local_tz)
            elif name == "DTEND":
                cur["end"], _ = _parse_dt(value, params, local_tz)
            elif name == "DURATION":
                cur["duration"] = _parse_duration(value)
            elif name == "SUMMARY":
                cur["title"] = _unescape(value)
            elif name == "LOCATION":
                cur["location"] = _unescape(value)
            elif name == "DESCRIPTION":
                cur["description"] = _unescape(value)
            elif name == "UID":
                cur["uid"] = value
            elif name == "RRULE":
                cur["rrule"] = value
            elif name == "EXDATE":
                # may hold several comma-separated dates
                for v in value.split(","):
                    cur["exdates"].append(_parse_dt(v, params, local_tz)[0])
            elif name == "RECURRENCE-ID":
                cur["recurrence_id"] = _parse_dt(value, params, local_tz)[0]
            elif name == "STATUS":
                cur["status"] = value.upper()
        except ValueError:
            continue                  # one bad line shouldn't lose the event
    return events


# ---------------------------------------------------------------------
# Step 2: expand repeating events into real occurrences
# ---------------------------------------------------------------------

def _fix_until(rrule_text):
    """dateutil needs UNTIL to be a UTC date-time when the event start has
    a timezone. All-day events use UNTIL=20261231 (date only); convert it."""
    return re.sub(r"UNTIL=(\d{8})(?![T\d])", r"UNTIL=\1T235959Z", rrule_text)


def _event_length(ev):
    """How long one occurrence lasts."""
    if "end" in ev:
        return ev["end"] - ev["start"]
    if "duration" in ev:
        return ev["duration"]
    return timedelta(days=1) if ev.get("all_day") else timedelta(0)


def _make_id(uid, start):
    """A short stable id for one occurrence (uid + its start time)."""
    raw = f"{uid}|{start.astimezone(timezone.utc).isoformat()}"
    return hashlib.sha1(raw.encode()).hexdigest()[:12]


def events_between(ics_text, start, end, local_tz):
    """All event occurrences that overlap the window [start, end)."""
    raw = _parse_events(ics_text, local_tz)

    # Some occurrences of a repeating event are EDITED individually; those
    # appear as separate VEVENTs with a RECURRENCE-ID naming which
    # occurrence they replace. Index them so we can swap them in.
    overrides = {}
    for ev in raw:
        if "recurrence_id" in ev:
            key = (ev.get("uid"), ev["recurrence_id"].astimezone(timezone.utc))
            overrides[key] = ev

    out = []

    def add(ev, occ_start):
        if ev.get("status") == "CANCELLED":
            return
        length = _event_length(ev)
        occ_end = occ_start + length
        # keep it if it overlaps the window at all
        if occ_end <= start and not (length == timedelta(0) and occ_start >= start):
            return
        if occ_start >= end:
            return
        out.append({
            "id": _make_id(ev.get("uid", ev.get("title", "")), occ_start),
            "title": ev.get("title", "(no title)"),
            "location": ev.get("location", ""),
            "description": ev.get("description", ""),
            "all_day": bool(ev.get("all_day")),
            "start": occ_start,
            "end": occ_end,
        })

    for ev in raw:
        if "recurrence_id" in ev:
            continue                  # handled via the override index
        if "rrule" not in ev:
            add(ev, ev["start"])      # a plain one-off event
            continue
        # Repeating event: ask dateutil for occurrences. Look back by the
        # event length so one that is currently in progress still shows.
        try:
            rule = rrulestr(_fix_until(ev["rrule"]), dtstart=ev["start"])
            length = _event_length(ev)
            skip = {d.astimezone(timezone.utc) for d in ev["exdates"]}
            for occ in rule.between(start - length - timedelta(seconds=1),
                                    end, inc=True):
                occ_utc = occ.astimezone(timezone.utc)
                if occ_utc in skip:
                    continue
                over = overrides.get((ev.get("uid"), occ_utc))
                if over is not None:
                    add(over, over["start"])   # the edited version
                else:
                    add(ev, occ)
        except Exception:             # a weird rule shouldn't kill the list
            add(ev, ev["start"])

    out.sort(key=lambda e: e["start"])
    return out
