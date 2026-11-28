#!/usr/bin/env python3
"""
find_stops.py - look up MTA subway stop ids by name.

Usage:   python3 tools/find_stops.py times
Prints every station whose name contains the word, with its stop_id.
Put the id WITHOUT the N/S letter into config/foxdash.yaml (subway.stop_id).

Run this on a machine with normal internet access (e.g. docker-host).
It downloads the MTA's static timetable zip (a few MB) once.
"""

import csv
import io
import sys
import urllib.request
import zipfile

# The MTA's published static subway data (stops live in stops.txt).
URL = "https://rrgtfsfeeds.s3.amazonaws.com/gtfs_subway.zip"


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    needle = sys.argv[1].lower()
    data = urllib.request.urlopen(URL, timeout=60).read()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        with z.open("stops.txt") as f:
            rows = csv.DictReader(io.TextIOWrapper(f, "utf-8"))
            for r in rows:
                # Rows ending in N/S are the directional platforms; show the
                # parent station rows (no suffix) which is what we want.
                if needle in r["stop_name"].lower() and not r["stop_id"][-1] in "NS":
                    print(f'{r["stop_id"]:6} {r["stop_name"]:30} '
                          f'({r["stop_lat"]}, {r["stop_lon"]})')


if __name__ == "__main__":
    main()
