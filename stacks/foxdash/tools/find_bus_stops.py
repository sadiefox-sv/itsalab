#!/usr/bin/env python3
"""
find_bus_stops.py - find the Bus Time stop id for a bus stop near a point.

Usage:
    MTA_BUSTIME_KEY=yourkey python3 tools/find_bus_stops.py 40.7580 -73.9855
    (latitude then longitude; copying "40.7580, -73.9855" from a map app works too)

Prints every bus stop within roughly 300 m, with its id, name, which way it
faces, and the routes that serve it. Pick the stop that lists M7 and faces
the direction you want, then put its id (it looks like MTA_400007) in
config/foxdash.yaml under bus.stop_id.

Run it on a machine with normal internet access (e.g. docker-host).
NOTE: written from the Bus Time / OneBusAway documentation, not yet run
against the live service, so tell me if the output looks wrong.
"""

import os
import sys

import requests

URL = "https://bustime.mta.info/api/where/stops-for-location.json"


def parse_coords(args):
    """Accept '40.76 -73.99', '40.76, -73.99' or '40.76,-73.99'.
    Map apps copy coordinates with a comma, so we just treat commas as spaces."""
    parts = " ".join(args).replace(",", " ").split()
    if len(parts) != 2:
        raise ValueError("need exactly two numbers: latitude then longitude")
    return float(parts[0]), float(parts[1])


def main():
    key = os.environ.get("MTA_BUSTIME_KEY", "")
    try:
        lat, lon = parse_coords(sys.argv[1:])
    except ValueError:
        print(__doc__)
        sys.exit(1)
    if not key:
        print("MTA_BUSTIME_KEY is not set.\n")
        print(__doc__)
        sys.exit(1)
    try:
        r = requests.get(URL, params={"lat": lat, "lon": lon, "latSpan": 0.005,
                                      "lonSpan": 0.005, "key": key}, timeout=20)
        r.raise_for_status()
    except requests.RequestException as e:
        # Print the problem WITHOUT the URL, because the URL contains your key.
        status = getattr(e.response, "status_code", "no response")
        print(f"Request failed ({type(e).__name__}, HTTP {status}).")
        sys.exit(1)
    data = r.json()["data"]
    # The service returns the stops under "stops" (older docs say "list"),
    # and each stop carries its routes as small objects with a shortName.
    stops = data.get("stops") or data.get("list") or []
    if not stops:
        print("No stops found near that point.")
    for stop in stops:
        routes = ", ".join(rt.get("shortName", rt.get("id", "?"))
                           for rt in stop.get("routes", []))
        print(f'{stop["id"]:12} {stop.get("direction", "?"):3} '
              f'{stop["name"]:40} routes: {routes}')

if __name__ == "__main__":
    main()
