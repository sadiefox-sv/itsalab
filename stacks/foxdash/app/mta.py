"""
mta.py - live NYC subway and bus arrivals.

SUBWAY: the MTA publishes "GTFS-realtime" feeds: binary files (protobuf)
that list every train's upcoming stops and predicted times. One feed covers
a GROUP of lines (A/C/E share one). No API key is needed for these.
  - Stop ids look like "127N" / "127S": a station code plus a direction
    letter (N = northbound/uptown, S = southbound/downtown). You find your
    station's code with tools/find_stops.py.

BUS: the MTA "Bus Time" SIRI API needs a free key (set MTA_BUSTIME_KEY).
You ask it about one stop and it returns the next buses with predicted
arrival times.

Every function returns plain dicts using EPOCH SECONDS for times, so the
browser can do its own countdowns without asking the server each second.
"""

import logging
import time

import requests

from .config import settings

FEED_BASE = "https://api-endpoint.mta.info/Dataservice/mtagtfsfeeds/"

# Which feed file each subway line lives in.
LINE_TO_FEED = {
    **{l: "nyct%2Fgtfs-ace" for l in "ACEH"},
    **{l: "nyct%2Fgtfs-bdfm" for l in "BDFM"},
    "G": "nyct%2Fgtfs-g",
    **{l: "nyct%2Fgtfs-jz" for l in "JZ"},
    **{l: "nyct%2Fgtfs-nqrw" for l in "NQRW"},
    "L": "nyct%2Fgtfs-l",
    **{l: "nyct%2Fgtfs" for l in "1234567S"},
    "SI": "nyct%2Fgtfs-si",
}
ALERTS_FEED = "camsys%2Fsubway-alerts"

log = logging.getLogger("foxdash")

MAX_PER_DIRECTION = 6      # how many upcoming trains to keep per direction


def _load_feed(feed_name):
    """Download and decode one GTFS-realtime feed."""
    # Imported here (not at the top) so the rest of the app still runs on a
    # machine that doesn't have the package, e.g. while testing in mock mode.
    from google.transit import gtfs_realtime_pb2

    resp = requests.get(FEED_BASE + feed_name, timeout=15)
    resp.raise_for_status()
    feed = gtfs_realtime_pb2.FeedMessage()
    feed.ParseFromString(resp.content)    # bytes -> structured object
    return feed


def arrivals_from_feed(feed, stop_base, lines, now):
    """Pull our station's upcoming trains out of a decoded feed.

    Separate from the download so it can be tested with fake data.
    `feed.entity` is a list; each entity may hold a `trip_update` (a train
    and its predicted stop times).
    """
    results = []
    for ent in feed.entity:
        if not ent.HasField("trip_update"):
            continue
        tu = ent.trip_update
        line = tu.trip.route_id
        if lines and line not in lines:
            continue
        for stu in tu.stop_time_update:
            # stop ids: our station code + "N" or "S"
            if not (stu.stop_id.startswith(stop_base) and len(stu.stop_id) == len(stop_base) + 1):
                continue
            direction = stu.stop_id[-1]
            t = 0
            delay = None
            if stu.HasField("arrival") and stu.arrival.time:
                t = stu.arrival.time
                if stu.arrival.HasField("delay"):
                    delay = round(stu.arrival.delay / 60)
            elif stu.HasField("departure") and stu.departure.time:
                t = stu.departure.time
            if t and t >= now - 30:       # ignore trains already gone
                results.append({"line": line, "dir": direction, "at": int(t),
                                "delay_min": delay})
    return results


def fetch_subway():
    """Arrivals for EVERY configured subway station.

    Returns {"stations": [ {station, stop_id, directions:[...]} ... ],
             "alerts": [...]}.
    One station failing (e.g. a wrong stop id) doesn't hide the others; it
    just carries an "error" note. Each feed file is downloaded only once even
    if several stations use it.
    """
    stops = settings.subway_stops
    if not stops:
        raise RuntimeError("no subway stations set (subway: in foxdash.yaml)")
    now = int(time.time())

    feeds = {}                        # feed name -> decoded feed or the error

    def get_feed(name):
        if name not in feeds:
            try:
                feeds[name] = _load_feed(name)
            except Exception as e:    # noqa: BLE001 - remember and re-raise per station
                feeds[name] = e
        if isinstance(feeds[name], Exception):
            raise feeds[name]
        return feeds[name]

    stations, all_lines, failures = [], set(), 0
    for s in stops:
        base = s.get("stop_id", "")
        lines = [str(l) for l in s.get("lines", [])]
        all_lines |= set(lines)
        labels = s.get("directions", {"N": "Northbound", "S": "Southbound"})
        entry = {"station": s.get("station_name", base), "stop_id": base}
        try:
            if not base:
                raise RuntimeError("stop_id not set")
            arrivals = []
            for name in sorted({LINE_TO_FEED[l] for l in lines if l in LINE_TO_FEED}):
                arrivals += arrivals_from_feed(get_feed(name), base, lines, now)
            arrivals.sort(key=lambda a: a["at"])
            # Group by direction and keep the next few of each.
            by_dir = {}
            for a in arrivals:
                by_dir.setdefault(a["dir"], [])
                if len(by_dir[a["dir"]]) < MAX_PER_DIRECTION:
                    by_dir[a["dir"]].append(a)
            entry["directions"] = [{"dir": d, "label": labels.get(d, d),
                                    "trains": by_dir.get(d, [])} for d in ("N", "S")]
        except Exception as e:        # noqa: BLE001
            failures += 1
            entry["directions"] = []
            entry["error"] = f"{type(e).__name__}: {e}"
        stations.append(entry)

    if failures == len(stations):     # nothing worked at all: report failure
        raise RuntimeError("; ".join(f'{x["station"]}: {x["error"]}' for x in stations))
    return {"stations": stations,
            "alerts": _fetch_alerts(sorted(all_lines), now)}


def _fetch_alerts(lines, now):
    """Active service alerts that mention our lines. Never raises: alerts
    are a nice-to-have and shouldn't break the arrivals display."""
    try:
        feed = _load_feed(ALERTS_FEED)
    except Exception:
        return []
    out = []
    for ent in feed.entity:
        if not ent.HasField("alert"):
            continue
        al = ent.alert
        affected = {ie.route_id for ie in al.informed_entity if ie.route_id}
        if not affected & set(lines):
            continue
        # active_period empty means "always"; otherwise must contain now
        ok = not al.active_period or any(
            (p.start or 0) <= now <= (p.end or 2**62) for p in al.active_period)
        if not ok:
            continue
        text = ""
        for tr in al.header_text.translation:
            if tr.language in ("en", ""):
                text = tr.text
                break
        if text:
            out.append({"lines": sorted(affected & set(lines)), "text": text})
    return out[:5]


# ---------------------------------------------------------------------
# Buses
# ---------------------------------------------------------------------

BUSTIME_URL = "https://bustime.mta.info/api/siri/stop-monitoring.json"


def parse_bus_json(j, now):
    """Turn a SIRI stop-monitoring response into our simple list.
    Separate function so it can be tested with a saved sample."""
    out = []
    try:
        deliveries = j["Siri"]["ServiceDelivery"]["StopMonitoringDelivery"]
        visits = deliveries[0].get("MonitoredStopVisit", [])
    except (KeyError, IndexError, TypeError):
        return out
    from datetime import datetime
    for v in visits:
        mvj = v["MonitoredVehicleJourney"]
        call = mvj.get("MonitoredCall", {})
        eta = call.get("ExpectedArrivalTime") or call.get("ExpectedDepartureTime")
        if not eta:
            continue
        at = int(datetime.fromisoformat(eta).timestamp())
        line = mvj.get("PublishedLineName", "")
        if isinstance(line, list):      # newer API versions return a list
            line = line[0] if line else ""
        dest = mvj.get("DestinationName", "")
        if isinstance(dest, list):
            dest = dest[0] if dest else ""
        dist = call.get("Extensions", {}).get("Distances", {})
        out.append({"line": line, "dest": dest, "at": at,
                    "away": dist.get("PresentableDistance", "")})
    out.sort(key=lambda b: b["at"])
    return [b for b in out if b["at"] >= now - 30]


def fetch_bus():
    """Next buses for EVERY configured stop, and every route listed for it.

    Returns {"stops": [ {stop, stop_id, buses:[...]} ... ]}.
    A stop that fails carries an "error" note; the others still show.
    """
    stops = settings.bus_stops
    if not stops:
        raise RuntimeError("no bus stops set (bus: in foxdash.yaml)")
    if not settings.bustime_key:
        raise RuntimeError("MTA_BUSTIME_KEY not set")
    now = int(time.time())

    out, failures = [], 0
    for b in stops:
        stop = b.get("stop_id", "")
        entry = {"stop": b.get("stop_name", stop), "stop_id": stop, "buses": []}
        try:
            if not stop:
                raise RuntimeError("stop_id not set")
            prefix = b.get("agency_prefix", "MTA NYCT")
            # One request per route at this stop (a stop can serve several).
            for line in b.get("lines", []):
                r = requests.get(BUSTIME_URL, params={
                    "key": settings.bustime_key,
                    "OperatorRef": "MTA",
                    "MonitoringRef": stop,
                    "LineRef": f"{prefix}_{line}",
                }, timeout=15)
                r.raise_for_status()
                entry["buses"] += parse_bus_json(r.json(), now)
            entry["buses"].sort(key=lambda x: x["at"])
            entry["buses"] = entry["buses"][:12]
        except Exception as e:        # noqa: BLE001
            failures += 1
            # Don't include the URL: it contains the API key.
            entry["error"] = f"{type(e).__name__}"
            log.warning("bus stop %s failed: %s", stop, type(e).__name__)
        out.append(entry)

    if failures == len(out):
        raise RuntimeError("; ".join(f'{x["stop"]}: {x["error"]}' for x in out))
    return {"stops": out}
