"""
weather.py - current weather + short forecast.

Uses Open-Meteo (https://open-meteo.com): free, no account or API key, and
it is fine for personal use. Later, your own roof weather station can
override the "current" numbers: set WEATHER_STATION_URL to a URL on your
network that returns JSON like {"temp_f": 61.2, "humidity": 55, "wind_mph": 4}.
Anything the station gives us replaces the Open-Meteo value; the forecast
still comes from Open-Meteo.
"""

from datetime import datetime
from zoneinfo import ZoneInfo

import requests

from .config import settings

# Open-Meteo reports weather as a numeric "WMO code". Map to words + emoji.
WMO = {
    0: ("Clear", "☀️", "🌙"), 1: ("Mostly clear", "🌤️", "🌙"),
    2: ("Partly cloudy", "⛅", "☁️"), 3: ("Overcast", "☁️", "☁️"),
    45: ("Fog", "🌫️", "🌫️"), 48: ("Icy fog", "🌫️", "🌫️"),
    51: ("Light drizzle", "🌦️", "🌧️"), 53: ("Drizzle", "🌦️", "🌧️"),
    55: ("Heavy drizzle", "🌧️", "🌧️"),
    56: ("Freezing drizzle", "🌧️", "🌧️"), 57: ("Freezing drizzle", "🌧️", "🌧️"),
    61: ("Light rain", "🌦️", "🌧️"), 63: ("Rain", "🌧️", "🌧️"),
    65: ("Heavy rain", "🌧️", "🌧️"),
    66: ("Freezing rain", "🌧️", "🌧️"), 67: ("Freezing rain", "🌧️", "🌧️"),
    71: ("Light snow", "🌨️", "🌨️"), 73: ("Snow", "❄️", "❄️"),
    75: ("Heavy snow", "❄️", "❄️"), 77: ("Snow grains", "🌨️", "🌨️"),
    80: ("Showers", "🌦️", "🌧️"), 81: ("Showers", "🌧️", "🌧️"),
    82: ("Heavy showers", "🌧️", "🌧️"),
    85: ("Snow showers", "🌨️", "🌨️"), 86: ("Snow showers", "🌨️", "🌨️"),
    95: ("Thunderstorm", "⛈️", "⛈️"), 96: ("Thunderstorm, hail", "⛈️", "⛈️"),
    99: ("Thunderstorm, hail", "⛈️", "⛈️"),
}


def describe(code, is_day):
    """(words, emoji) for a WMO code, picking the day or night emoji."""
    words, day_icon, night_icon = WMO.get(code, ("Unknown", "❔", "❔"))
    return words, (day_icon if is_day else night_icon)


def fetch_weather():
    lat, lon = settings.weather.get("lat"), settings.weather.get("lon")
    if lat is None or lon is None:
        raise RuntimeError("weather lat/lon not set in foxdash.yaml")
    tz = ZoneInfo(settings.timezone)

    r = requests.get("https://api.open-meteo.com/v1/forecast", params={
        "latitude": lat, "longitude": lon,
        "current": "temperature_2m,apparent_temperature,weather_code,"
                   "wind_speed_10m,relative_humidity_2m,is_day",
        "hourly": "temperature_2m,precipitation_probability,weather_code,is_day",
        "daily": "temperature_2m_max,temperature_2m_min,"
                 "precipitation_probability_max",
        "temperature_unit": "fahrenheit", "wind_speed_unit": "mph",
        "timezone": settings.timezone, "forecast_days": 2,
    }, timeout=15)
    r.raise_for_status()
    j = r.json()

    cur = j["current"]
    words, icon = describe(cur["weather_code"], cur["is_day"])
    out = {
        "temp_f": round(cur["temperature_2m"]),
        "feels_f": round(cur["apparent_temperature"]),
        "humidity": cur.get("relative_humidity_2m"),
        "wind_mph": round(cur["wind_speed_10m"]),
        "summary": words, "icon": icon,
        "high_f": round(j["daily"]["temperature_2m_max"][0]),
        "low_f": round(j["daily"]["temperature_2m_min"][0]),
        "precip_max": j["daily"]["precipitation_probability_max"][0],
        "source": "open-meteo",
    }

    # Hourly list: keep the next 12 hours from "now".
    now = datetime.now(tz)
    hours = []
    h = j["hourly"]
    for i, t in enumerate(h["time"]):
        dt = datetime.fromisoformat(t).replace(tzinfo=tz)
        if dt.timestamp() < now.timestamp() - 1800:
            continue                  # skip hours already past
        w, ic = describe(h["weather_code"][i], h["is_day"][i])
        hours.append({"at": int(dt.timestamp()),
                      "temp_f": round(h["temperature_2m"][i]),
                      "precip": h["precipitation_probability"][i],
                      "icon": ic, "summary": w})
        if len(hours) >= 12:
            break
    out["hourly"] = hours

    _apply_station_override(out)
    return out


def _apply_station_override(out):
    """If a personal weather station URL is configured, trust it for the
    'right now' numbers. Failure here is non-fatal: we just keep Open-Meteo."""
    if not settings.station_url:
        return
    try:
        s = requests.get(settings.station_url, timeout=5).json()
        for ours, theirs in (("temp_f", "temp_f"), ("humidity", "humidity"),
                             ("wind_mph", "wind_mph")):
            if s.get(theirs) is not None:
                out[ours] = round(s[theirs])
        out["source"] = "weather station + open-meteo"
    except Exception:
        pass
