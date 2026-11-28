"""
mock.py - invented data for testing the screen without the internet.

Turn it on with FOXDASH_MOCK=1. Every time is built relative to "now" so
the countdowns and the "leave by" logic always look alive.
The people, places and notes here are made up.
"""

import time

# Demo places and routes. In mock mode these replace the ones in
# foxdash.yaml, so your real config is never needed to try the screens.
DESTINATIONS = [
    {"id": "work", "name": "Work", "aliases": ["office", "DOWNTOWN"],
     "lat": 40.7128, "lon": -74.0060},
]
FIXED_ROUTES = [
    {"destination": "work", "walk_to_min": 6, "walk_from_min": 5,
     "steps": [{"kind": "subway", "line": "C", "direction": "N",
                "board": "Times Sq-42 St", "alight": "Chambers St",
                "ride_min": 24}]},
]


def weather():
    now = int(time.time())
    hourly = []
    # a gentle temperature curve with rain arriving in the evening
    temps = [58, 59, 60, 60, 58, 56, 54, 53, 52, 51, 50, 50]
    rain = [5, 5, 10, 10, 20, 40, 60, 70, 60, 40, 20, 10]
    icons = ["⛅", "⛅", "☁️", "☁️", "🌦️", "🌧️", "🌧️", "🌧️", "🌦️", "☁️", "☁️", "🌙"]
    for i in range(12):
        hourly.append({"at": now - now % 3600 + 3600 * (i + 1),
                       "temp_f": temps[i], "precip": rain[i],
                       "icon": icons[i], "summary": "Cloudy"})
    return {"temp_f": 58, "feels_f": 55, "humidity": 62, "wind_mph": 9,
            "summary": "Partly cloudy", "icon": "⛅", "high_f": 61, "low_f": 49,
            "precip_max": 70, "hourly": hourly, "source": "mock"}


def events():
    now = int(time.time())
    m = 60
    return [
        {"id": "m1", "title": "Design review", "location": "Office, Jay St",
         "description": "Bring: laptop, charger, sketchbook\nPresent the wall display mockups.",
         "all_day": False, "start": now + 55 * m, "end": now + 115 * m,
         "bring": ["laptop", "charger", "sketchbook"], "calendar": "Work", "color": "#5aa9ff"},
        {"id": "m2", "title": "Dentist", "location": "DOWNTOWN",
         "description": "Cleaning.\nBring:\n- ID\n- insurance card\n- list of questions\nArrive 10 min early to fill out forms.",
         "all_day": False, "start": now + 26 * 3600, "end": now + 27 * 3600,
         "bring": ["ID", "insurance card", "list of questions"], "calendar": "Personal", "color": "#ff8a3d"},
        {"id": "m3", "title": "Trash & recycling out", "location": "",
         "description": "", "all_day": True, "start": now + 30 * 3600,
         "end": now + 54 * 3600, "bring": [], "calendar": "Personal", "color": "#ff8a3d"},
        {"id": "m4", "title": "Soldering night", "location": "Hackerspace",
         "description": "Bring the Labrador breakout and flux pen.",
         "all_day": False, "start": now + 52 * 3600, "end": now + 55 * 3600,
         "bring": ["Labrador breakout", "flux pen"], "calendar": "Personal", "color": "#ff8a3d"},
    ]


def subway():
    now = int(time.time())
    m = 60

    def t(line, mins, d, delay=None):
        return {"line": line, "dir": d, "at": now + int(mins * m), "delay_min": delay}
    return {"stations": [
        {"station": "Times Sq-42 St", "stop_id": "127", "directions": [
            {"dir": "N", "label": "Manhattan", "trains": [
                t("C", 4, "N"), t("A", 9, "N"), t("C", 13, "N", 3),
                t("C", 22, "N"), t("A", 27, "N"), t("C", 31, "N")]},
            {"dir": "S", "label": "Downtown", "trains": [
                t("C", 2, "S"), t("C", 11, "S"), t("A", 15, "S"),
                t("C", 20, "S"), t("C", 29, "S"), t("A", 33, "S")]}]},
        # 34 St-Penn Station: one station name, three stop ids (one per set of
        # platforms), so it appears as three entries that share a heading.
        {"station": "34 St-Penn Station", "stop_id": "128", "directions": [
            {"dir": "N", "label": "Manhattan", "trains": [
                t("A", 5, "N"), t("C", 12, "N"), t("A", 19, "N")]},
            {"dir": "S", "label": "Downtown", "trains": [
                t("C", 7, "S"), t("A", 14, "S"), t("C", 22, "S")]}]},
        {"station": "34 St-Penn Station", "stop_id": "R17", "directions": [
            {"dir": "N", "label": "Jamaica Ctr", "trains": [
                t("J", 3, "N"), t("Z", 10, "N"), t("J", 17, "N")]},
            {"dir": "S", "label": "Broad St", "trains": [
                t("J", 6, "S"), t("J", 15, "S"), t("Z", 21, "S")]}]},
        {"station": "34 St-Penn Station", "stop_id": "D17", "directions": [
            {"dir": "N", "label": "8 Av", "trains": [
                t("L", 4, "N"), t("L", 11, "N"), t("L", 18, "N")]},
            {"dir": "S", "label": "Canarsie", "trains": [
                t("L", 2, "S"), t("L", 9, "S"), t("L", 16, "S")]}]},
    ], "alerts": [{"lines": ["C"], "text":
                   "Some C trains are running with delays while we fix a signal problem at 34 St-Penn Station."}]}


def bus():
    now = int(time.time())
    m = 60

    def b(line, dest, mins, away):
        return {"line": line, "dest": dest, "at": now + mins * m, "away": away}
    return {"stops": [
        # The same names as a real setup: opposite directions are separate stops.
        {"stop": "Thomas S Boyland St / Atlantic Av", "stop_id": "MTA_400005", "buses": [
            b("B7", "KINGS PLAZA", 6, "3 stops away"), b("B7", "KINGS PLAZA", 21, "1.4 miles away")]},
        {"stop": "Thomas S Boyland St / Fulton St", "stop_id": "MTA_400006", "buses": [
            b("B7", "KINGS PLAZA", 8, "4 stops away"), b("B7", "KINGS PLAZA", 24, "2.0 miles away")]},
        {"stop": "W 42 St / 7 Av", "stop_id": "MTA_400001", "buses": [
            b("M7", "WILLIAMSBURG BRIDGE PLAZA", 3, "4 stops away"),
            b("M7", "WILLIAMSBURG BRIDGE PLAZA", 11, "1.2 miles away")]},
        {"stop": "W 42 St / 7 Av", "stop_id": "MTA_400002", "buses": [
            b("M7", "CANARSIE", 5, "2 stops away"), b("M7", "CANARSIE", 16, "1.5 miles away")]},
        {"stop": "W 34 St / 7 Av", "stop_id": "MTA_400003", "buses": [
            b("M20", "DOWNTOWN", 4, "2 stops away"), b("M20", "DOWNTOWN", 14, "1.1 miles away")]},
        {"stop": "W 34 St / 7 Av", "stop_id": "MTA_400004", "buses": [
            b("M20", "BROADWAY JUNCTION", 9, "5 stops away"), b("M20", "BROADWAY JUNCTION", 19, "1.9 miles away")]},
    ]}
