"""
geocode.py - turns an event's address into coordinates (lat, lon).

WHY THIS EXISTS: to plan a route to "123 Main St, New York" the trip
planner needs a latitude and longitude. Looking an address up means asking a
"geocoder".

PRIVACY - read this: this file is OFF unless you set GEOCODER_URL in .env.
  * GEOCODER_URL=https://nominatim.openstreetmap.org
        The free public OpenStreetMap service. Easy, but it means the text of
        your event addresses is sent to a third party.
  * GEOCODER_URL=http://nominatim:8080
        Your OWN Nominatim container (docker compose --profile geocoder).
        Nothing leaves your network. Heavy first-time setup.
To limit exposure we only look up events that are coming up soon, we skip
online-meeting "locations", and every answer is saved on disk so each
address is only ever looked up ONCE.

The public service asks for at most 1 request per second and an identifying
User-Agent; we respect both.
"""

import json
import logging
import os
import re
import threading
import time

import requests

from .config import settings

log = logging.getLogger("foxdash")

# Where answers are remembered between restarts (a Docker volume at /data).
DATA_DIR = os.environ.get("FOXDASH_DATA", "/data")
CACHE_FILE = os.path.join(DATA_DIR, "geocode.json")

MISS_RETRY_SEC = 24 * 3600     # retry an address we could not find after a day
FAIL_BACKOFF_SEC = 60          # after a network error, don't try again for a minute

_lock = threading.Lock()       # one lookup at a time (also keeps us under 1/sec)
_cache = None                  # loaded lazily from disk
_last_request = 0.0
_blocked_until = 0.0

# Event "locations" that are really online meetings, not places.
REMOTE_WORDS = ("zoom", "meet.google", "google meet", "gmeet", "teams.microsoft",
                "microsoft teams", "ms teams", "webex", "gotomeeting", "skype",
                "facetime", "hangouts", "discord", "huddle", "jitsi",
                "virtual", "online", "remote", "phone call", "conference call",
                "dial-in", "call")


def looks_remote(location):
    """True for locations like 'https://zoom.us/j/123' or 'Zoom'."""
    low = location.lower()
    if low.startswith(("http://", "https://")):
        return True
    return any(re.search(rf"\b{re.escape(w)}\b", low) for w in REMOTE_WORDS)


def _key(text):
    """Normalise so 'Foo  St' and 'foo st' share one cache entry."""
    return " ".join(text.lower().split())


def _load():
    global _cache
    if _cache is None:
        try:
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                _cache = json.load(f)
        except (OSError, ValueError):
            _cache = {}
    return _cache


def _save():
    """Best effort: if the folder isn't writable we just keep it in memory."""
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        tmp = CACHE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(_cache, f)
        os.replace(tmp, CACHE_FILE)       # atomic: never leaves a half-written file
    except OSError as e:
        log.warning("could not save geocode cache: %s", e)


def geocode(location):
    """Return {"lat", "lon", "label"} for an address, or None if not found.

    Returns None immediately (no network) when geocoding is switched off.
    """
    global _last_request, _blocked_until
    base = settings.geocoder_url
    location = (location or "").strip()
    if not base or not location or looks_remote(location):
        return None

    key = _key(location)
    with _lock:
        cache = _load()
        hit = cache.get(key)
        if hit:
            if not hit.get("miss"):
                return {k: hit[k] for k in ("lat", "lon", "label")}
            if time.time() - hit["t"] < MISS_RETRY_SEC:
                return None                # recently failed to find: don't re-ask
        if time.time() < _blocked_until:
            return None                    # network trouble: back off

        # Be polite to the public server: at most one request per second.
        if "openstreetmap.org" in base:
            wait = 1.1 - (time.time() - _last_request)
            if wait > 0:
                time.sleep(wait)

        # Prefer results near home (a hint, not a hard limit).
        params = {"q": location.replace("\n", ", "), "format": "jsonv2",
                  "limit": 1, "countrycodes": "us"}
        home = settings.home
        if home.get("lat") is not None and home.get("lon") is not None:
            d = 0.6   # degrees, roughly 65 km
            params["viewbox"] = (f'{home["lon"] - d},{home["lat"] + d},'
                                 f'{home["lon"] + d},{home["lat"] - d}')
        try:
            _last_request = time.time()
            r = requests.get(base.rstrip("/") + "/search", params=params, timeout=10,
                             headers={"User-Agent": "foxdash-personal-dashboard/1.0"})
            r.raise_for_status()
            results = r.json()
        except Exception as e:             # noqa: BLE001
            _blocked_until = time.time() + FAIL_BACKOFF_SEC
            log.warning("geocoder request failed: %s", type(e).__name__)
            return None

        if not results:
            cache[key] = {"miss": True, "t": time.time()}
            _save()
            return None
        res = results[0]
        # A short human label: the first three comma-separated parts.
        label = ", ".join(res.get("display_name", location).split(", ")[:3])
        found = {"lat": float(res["lat"]), "lon": float(res["lon"]), "label": label}
        cache[key] = {**found, "t": time.time()}
        _save()
        return found
