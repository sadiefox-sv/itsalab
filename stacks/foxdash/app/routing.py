"""
routing.py - "how do I get to my event?"

Two ways to answer, tried in this order:

 1. OpenTripPlanner (OTP) - a trip-planner server that knows every NYC
    route and can combine subway, bus and walking, using the MTA realtime
    feeds for delays. Used when OTP_URL is set. It runs on docker-host.
 2. FIXED ROUTES - routes you describe yourself in config/foxdash.yaml
    ("take the C from Times Sq to Chambers St, 22 minutes"). We combine them
    with the LIVE arrival times we already fetched. Single-ride only, but
    it needs no extra server, and it is the automatic fallback if OTP is
    down.

Both return the same shape (an "itinerary" dict) so the screen doesn't care
which one produced it.

Which DESTINATION an event means is decided in two steps:
  1. Match words from your destination list (config/foxdash.yaml ->
     destinations -> aliases) against the event's location and title.
  2. Otherwise, IF you switched on address lookup (GEOCODER_URL), turn the
     event's address into coordinates. This is off by default, so no event
     address leaves your network unless you choose it (see geocode.py).
Addresses found this way have no fixed route, so they need OpenTripPlanner.
"""

import time
from datetime import datetime
from zoneinfo import ZoneInfo

import requests

from .config import settings
from . import geocode

BUFFER_SEC = 3 * 60      # aim to arrive this long before the event starts


def match_destination(event):
    """Return a destination dict for an event, or None.

    A named place from your yaml wins. Otherwise, if address lookup is
    switched on, the event's location is geocoded. Geocoded destinations
    have id=None because no fixed route can exist for an arbitrary address.
    """
    location = event.get("location", "")
    haystack = f'{location} {event.get("title", "")}'.lower()
    for dest in settings.destinations:
        names = [dest.get("name", "")] + list(dest.get("aliases", []))
        if any(n and n.lower() in haystack for n in names):
            return dest
    found = geocode.geocode(location)         # None if off / remote / not found
    if found:
        return {"id": None, "name": found["label"], "geocoded": True,
                "lat": found["lat"], "lon": found["lon"]}
    return None


# ---------------------------------------------------------------------
# Fixed routes
# ---------------------------------------------------------------------

def _arrivals_for_step(step, subway, bus):
    """The live arrivals that a route step could board.

    A step may name a specific `station` (subway) or `stop` (bus), by name or
    id, when you have several; otherwise every configured one is searched.
    """
    out = []
    if step["kind"] == "subway" and subway:
        for st in subway.get("stations", []):
            want = step.get("station")
            if want and want not in (st["station"], st["stop_id"]):
                continue
            for d in st["directions"]:
                if d["dir"] == step.get("direction"):
                    out += [t for t in d["trains"] if t["line"] == step["line"]]
    elif step["kind"] == "bus" and bus:
        for stop in bus.get("stops", []):
            want = step.get("stop")
            if want and want not in (stop["stop"], stop["stop_id"]):
                continue
            out += [b for b in stop["buses"] if b["line"] == step["line"]]
    return out


def fixed_route(dest, arrive_by, now, subway, bus):
    """Build the best itinerary from the yaml routes + live arrivals.

    arrive_by: epoch seconds the user must be there, or None for "ASAP".
    """
    best = None
    for route in settings.fixed_routes:
        if route.get("destination") != dest.get("id"):
            continue
        step = route["steps"][0]          # v1: one ride per fixed route
        walk_to = route.get("walk_to_min", 5) * 60
        walk_from = route.get("walk_from_min", 5) * 60
        ride = step["ride_min"] * 60

        # Trains/buses we can still catch (we need time to walk to the stop).
        catchable = [a for a in _arrivals_for_step(step, subway, bus)
                     if a["at"] >= now + walk_to]
        catchable.sort(key=lambda a: a["at"])

        chosen, estimated = None, False
        if catchable:
            if arrive_by:
                # Latest vehicle that still gets us there on time.
                ok = [a for a in catchable
                      if a["at"] + ride + walk_from <= arrive_by - BUFFER_SEC]
                chosen = ok[-1] if ok else catchable[0]
            else:
                chosen = catchable[0]
        # If the event is further away than our live data reaches, we can't
        # name a specific vehicle - give a time-based estimate instead.
        if arrive_by and (not catchable or
                          arrive_by - BUFFER_SEC - ride - walk_from > catchable[-1]["at"] + 600):
            estimated = True
            # Vehicle departure that would just make it, plus an assumed
            # 6 minute wait at the stop (we have no live data this far out).
            dep = arrive_by - BUFFER_SEC - ride - walk_from
            chosen = {"at": dep, "line": step["line"], "delay_min": None,
                      "wait": 6 * 60}

        if chosen is None:
            continue

        dep = chosen["at"]
        arrive = dep + ride + walk_from
        # Minutes past the event start we would arrive (0 if on time).
        late_min = max(0, round((arrive - arrive_by) / 60)) if arrive_by else 0
        # Door-out time: walk to the stop, plus any assumed wait.
        leave_by = dep - walk_to - chosen.get("wait", 0)
        verb = "Take the"
        legs = [
            {"mode": "walk", "text": f'Walk to {step.get("board", "the stop")}',
             "start": leave_by, "end": dep - chosen.get("wait", 0)},
            {"mode": step["kind"], "line": step["line"],
             "text": f'{verb} {step["line"]} to {step.get("alight", dest["name"])}',
             "from": step.get("board", ""), "to": step.get("alight", ""),
             "start": dep, "end": dep + ride,
             "delay_min": chosen.get("delay_min")},
            {"mode": "walk", "text": f'Walk to {dest["name"]}',
             "start": dep + ride, "end": arrive},
        ]
        itin = {"source": "fixed", "estimated": estimated,
                "leave_by": leave_by, "depart": leave_by,
                "arrive": arrive, "late_min": late_min, "legs": legs}
        # Prefer on-time options, then the latest departure (most slack).
        score = (late_min == 0, itin["leave_by"] if late_min == 0 else -arrive)
        if best is None or score > best[0]:
            best = (score, itin)
    return best[1] if best else None


# ---------------------------------------------------------------------
# OpenTripPlanner
# ---------------------------------------------------------------------

# OTP 2.x "GTFS GraphQL" query: ask for itineraries arriving by a time.
OTP_QUERY = """
query($from: InputCoordinates!, $to: InputCoordinates!,
      $date: String!, $time: String!, $arriveBy: Boolean!) {
  plan(from: $from, to: $to, date: $date, time: $time,
       arriveBy: $arriveBy, numItineraries: 3) {
    itineraries {
      startTime endTime
      legs {
        mode startTime endTime realTime departureDelay
        from { name } to { name }
        route { shortName }
        headsign
      }
    }
  }
}
"""


def otp_route(dest, arrive_by, now):
    """Ask OpenTripPlanner. Raises on any problem (caller falls back)."""
    home = settings.home
    tz = ZoneInfo(settings.timezone)
    when = datetime.fromtimestamp(arrive_by or now, tz)
    resp = requests.post(settings.otp_url.rstrip("/") + "/otp/gtfs/v1", json={
        "query": OTP_QUERY,
        "variables": {
            "from": {"lat": home["lat"], "lon": home["lon"]},
            "to": {"lat": dest["lat"], "lon": dest["lon"]},
            "date": when.strftime("%Y-%m-%d"),
            "time": when.strftime("%H:%M"),
            "arriveBy": bool(arrive_by),
        }}, timeout=20)
    resp.raise_for_status()
    itins = resp.json()["data"]["plan"]["itineraries"]
    if not itins:
        return None

    # Choose the itinerary that arrives on time and leaves latest.
    def end(i): return i["endTime"] / 1000
    def start(i): return i["startTime"] / 1000
    if arrive_by:
        ok = [i for i in itins if end(i) <= arrive_by - BUFFER_SEC + 60]
        pick = max(ok, key=start) if ok else min(itins, key=end)
    else:
        pick = min(itins, key=end)

    legs = []
    for lg in pick["legs"]:
        mode = lg["mode"].lower()          # WALK, SUBWAY, BUS, RAIL...
        line = (lg.get("route") or {}).get("shortName", "")
        if mode == "walk":
            # OpenTripPlanner calls the end of the last walk "Destination"
            # (we only gave it coordinates), so use the real place's name.
            to_name = lg["to"]["name"]
            if to_name in ("Destination", "Origin", ""):
                to_name = dest["name"] if to_name != "Origin" else "your start"
            text = f'Walk to {to_name}'
        else:
            toward = f' toward {lg["headsign"]}' if lg.get("headsign") else ""
            text = f'Take the {line}{toward}'
        legs.append({"mode": mode, "line": line, "text": text,
                     "from": lg["from"]["name"], "to": lg["to"]["name"],
                     "start": lg["startTime"] / 1000, "end": lg["endTime"] / 1000,
                     "delay_min": round((lg.get("departureDelay") or 0) / 60)
                     if lg.get("realTime") else None})
    arrive = end(pick)
    return {"source": "otp", "estimated": False,
            "leave_by": start(pick), "depart": start(pick), "arrive": arrive,
            "late_min": max(0, round((arrive - arrive_by) / 60)) if arrive_by else 0,
            "legs": legs}


def plan_trip(event, subway, bus):
    """Public entry point: best itinerary for an event, or an explanation
    of why there isn't one. Always returns a dict."""
    dest = match_destination(event)
    if dest is None:
        if not event.get("location"):
            reason = "This event has no location."
        elif not settings.geocoder_url:
            reason = ("I can't look up addresses yet. Turn on GEOCODER_URL, or add "
                      "the place to destinations in foxdash.yaml.")
        else:
            reason = "I couldn't find that address on the map."
        return {"ok": False, "reason": reason}
    now = int(time.time())
    arrive_by = event["start"]
    itin, note = None, None

    if settings.otp_url:
        try:
            itin = otp_route(dest, arrive_by, now)
        except Exception as e:             # noqa: BLE001
            note = f"OpenTripPlanner unavailable ({type(e).__name__}); using fixed route."
    if itin is None and dest.get("id"):
        itin = fixed_route(dest, arrive_by, now, subway, bus)
    if itin is None:
        reason = note or "No route found for this destination."
        if dest.get("geocoded") and not settings.otp_url:
            reason = "Routes to addresses need OpenTripPlanner (set OTP_URL)."
        return {"ok": False, "destination": dest["name"], "reason": reason}
    return {"ok": True, "destination": dest["name"], "note": note, **itin}
