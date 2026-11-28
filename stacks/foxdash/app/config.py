"""
config.py - reads ALL settings in one place.

Two sources of settings:
  1. config/foxdash.yaml  - things that are NOT secret: your stations, bus
     stops, calendar names. Safe to look at and edit.
  2. Environment variables (the .env file) - things that ARE secret or that
     differ per machine: the calendar share links, the Bus Time API key.
     Never commit the .env file anywhere public.

Every other file does `from .config import settings` and reads values
off that one object, so there is exactly one place to change things.

The yaml accepts BOTH the new "list" style (several stations, stops or
calendars) and the old single-item style, so older config files keep working.
"""

import os
import yaml  # PyYAML: turns the .yaml text file into Python dicts/lists


def _env(name, default=""):
    """Read an environment variable, returning `default` if it is unset.
    .strip() removes accidental spaces/newlines from copy-pasted secrets."""
    return os.environ.get(name, default).strip()


def _stop_list(section, inherit=()):
    """Return a list of stops from a yaml section.

    New style:   subway:
                   stops:
                     - {station_name: A, stop_id: 127, ...}
                     - {station_name: B, ...}
    Old style:   subway:
                   station_name: A
                   stop_id: 127
    `inherit` names settings that may be written once at the section level
    (e.g. bus.agency_prefix) and are copied into every stop that lacks them.
    """
    if not section:
        return []
    if isinstance(section.get("stops"), list):
        stops = section["stops"]
    elif section.get("stop_id"):
        stops = [section]                 # old single-stop style
    else:
        stops = []
    out = []
    for s in stops:
        s = dict(s)                       # copy so we don't alter the original
        for key in inherit:
            if key in section and key not in s:
                s[key] = section[key]
        out.append(s)
    return out


# Colours given to calendars that don't choose their own.
DEFAULT_COLORS = ["#ff8a3d", "#5aa9ff", "#7bd88f", "#d28cff", "#ffd166"]


class Settings:
    def __init__(self):
        # ---- where the yaml file lives -------------------------------
        # FOXDASH_CONFIG lets Docker point at a mounted file; the default
        # is the config/ folder next to the app/ folder.
        here = os.path.dirname(os.path.abspath(__file__))
        default_path = os.path.join(here, "..", "config", "foxdash.yaml")
        self.config_path = _env("FOXDASH_CONFIG", default_path)
        with open(self.config_path, "r", encoding="utf-8") as f:
            y = yaml.safe_load(f) or {}   # `or {}` handles an empty file
        self.yaml = y

        # ---- mock mode ------------------------------------------------
        # With FOXDASH_MOCK=1 the backend invents realistic data instead of
        # calling the internet. Great for testing the screen layout.
        self.mock = _env("FOXDASH_MOCK", "0") == "1"

        # ---- general --------------------------------------------------
        self.timezone = y.get("timezone", "America/New_York")
        self.home = y.get("home", {})
        # Weather location falls back to home if not given separately.
        self.weather = y.get("weather", {}) or {}
        self.weather.setdefault("lat", self.home.get("lat"))
        self.weather.setdefault("lon", self.home.get("lon"))
        self.night = y.get("night", {"start": "23:00", "end": "06:00"})

        # ---- transit: any number of subway stations and bus stops -----
        self.subway_stops = _stop_list(y.get("subway"))
        self.bus_stops = _stop_list(y.get("bus"), inherit=("agency_prefix",))

        # ---- calendars: any number, each with its own secret link ------
        # In the yaml a calendar names the ENVIRONMENT VARIABLE that holds
        # its share link (url_env), so the secret link never sits in the
        # yaml file. If no calendars are listed, fall back to the single
        # PROTON_ICS_URL variable like before.
        raw = y.get("calendars") or [{"name": "Calendar", "url_env": "PROTON_ICS_URL"}]
        self.calendars = []
        for i, c in enumerate(raw):
            env_name = c.get("url_env", "")
            self.calendars.append({
                "name": c.get("name", f"Calendar {i + 1}"),
                "color": c.get("color", DEFAULT_COLORS[i % len(DEFAULT_COLORS)]),
                "env": env_name,
                "url": _env(env_name) if env_name else "",
            })

        # ---- routing --------------------------------------------------
        self.destinations = y.get("destinations", []) or []
        self.fixed_routes = y.get("fixed_routes", []) or []
        # Where OpenTripPlanner lives. Empty = don't use OTP, use only the
        # fixed routes from the yaml.
        self.otp_url = _env("OTP_URL", "")
        # Address lookup (turns an event's address into coordinates).
        # Empty = OFF, so no event address ever leaves your network.
        self.geocoder_url = _env("GEOCODER_URL", "")

        # ---- secrets (from the environment / .env) ---------------------
        self.bustime_key = _env("MTA_BUSTIME_KEY")
        # Optional: URL on your own weather station that returns JSON.
        self.station_url = _env("WEATHER_STATION_URL")

        # Mock mode brings its own demo places so the screens look alive
        # without touching your real config.
        if self.mock:
            from . import mock
            self.destinations = mock.DESTINATIONS
            self.fixed_routes = mock.FIXED_ROUTES


# One shared instance that every module imports.
settings = Settings()
