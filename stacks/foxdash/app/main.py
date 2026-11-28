"""
main.py - the web server. Start it with:

    uvicorn app.main:app --host 0.0.0.0 --port 8080

It does two jobs:
  1. GET /api/dashboard  -> one JSON blob with everything the screen shows.
  2. Serves the web page itself (the files in app/static/).

The Pi's Chromium just opens http://docker-host:8080/ and the page keeps
asking /api/dashboard every 20 seconds.
"""

import logging
import os
import time

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from . import calendar_src, mock, mta, routing, weather
from .config import settings
from .util import Cached

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("foxdash")

# ---------------------------------------------------------------------
# Data sources, each wrapped in a cache (see util.Cached).
# The number is "how many seconds to reuse an answer".
#   weather    10 min  - changes slowly
#   events     10 min  - Proton's link lags anyway
#   subway     20 sec  - trains move fast
#   bus        20 sec
# In mock mode we swap the real fetch functions for the invented ones.
# ---------------------------------------------------------------------
if settings.mock:
    log.info("MOCK MODE: using invented data")
    sources = {
        "weather": Cached("weather", mock.weather, 600),
        "events": Cached("events", mock.events, 600),
        "subway": Cached("subway", mock.subway, 20),
        "bus": Cached("bus", mock.bus, 20),
    }
else:
    sources = {
        "weather": Cached("weather", weather.fetch_weather, 600),
        # CalendarSet fetches and caches each calendar separately and merges them.
        "events": calendar_src.CalendarSet.from_settings(),
        "subway": Cached("subway", mta.fetch_subway, 20),
        "bus": Cached("bus", mta.fetch_bus, 20),
    }

# Trips are planned for the next event that has a place, however far away.
# Events soon get a fresh plan every 20 s (live arrivals matter); events
# further out change rarely, so their plan is reused for 5 minutes.
SOON_SEC = 36 * 3600
MAX_PLACE_TRIES = 6   # how many events with a location to try per request
_trip_cache = {}   # event id -> (time computed, result)  so we don't re-plan every poll


def _trip_for_next_event(events_env, subway_env, bus_env):
    """Plan the trip for the first upcoming timed event that we can find a
    destination for, however far away it is. Returns None if there is none."""
    if not events_env["ok"]:
        return None
    now = time.time()
    tries = 0
    for ev in events_env["data"]:
        if ev["all_day"] or ev["end"] < now:
            continue
        # Events with no location can't be routed; skip them for free.
        if not ev.get("location"):
            continue
        # Each event with a location may need an address lookup. Failed
        # lookups are cached, but cap the tries so a calendar full of
        # unroutable events can't slow down a request.
        tries += 1
        if tries > MAX_PLACE_TRIES:
            break
        if routing.match_destination(ev) is None:
            continue
        ttl = 20 if ev["start"] < now + SOON_SEC else 300
        cached = _trip_cache.get(ev["id"])
        if cached and now - cached[0] < ttl:
            return {"event_id": ev["id"], **cached[1]}
        trip = routing.plan_trip(
            ev,
            subway_env["data"] if subway_env["ok"] else None,
            bus_env["data"] if bus_env["ok"] else None)
        _trip_cache[ev["id"]] = (now, trip)
        return {"event_id": ev["id"], **trip}
    return None


def build_dashboard():
    """Gather everything into one dict (runs in a worker thread because
    the fetches are slow, blocking network calls)."""
    env = {name: src.get() for name, src in sources.items()}
    trip = None
    try:
        trip = _trip_for_next_event(env["events"], env["subway"], env["bus"])
    except Exception as e:                       # noqa: BLE001
        log.exception("trip planning failed")
        trip = {"ok": False, "reason": f"Trip planning error: {e}"}
    return {
        "now": int(time.time()),
        "tz": settings.timezone,
        "night": settings.night,
        "mock": settings.mock,
        **env,
        "trip": trip,
    }


async def dashboard(request):
    data = await run_in_threadpool(build_dashboard)
    return JSONResponse(data, headers={"Cache-Control": "no-store"})


async def health(request):
    return JSONResponse({"ok": True})


STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")

app = Starlette(routes=[
    Route("/api/dashboard", dashboard),
    Route("/api/health", health),
    # Everything else is the web page. html=True serves index.html for "/".
    Mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static"),
])
