# foxdash backend

Runs on **docker-host** (Docker). It collects weather, your Proton calendar, MTA
train and bus arrivals, and trip routes, then serves one touch-friendly web
page. The Pi Zero 2 W only displays that page.

```
Pi (Chromium kiosk) --http--> docker-host:8080  --> Open-Meteo (weather)
                                            --> Proton share link (.ics)
                                            --> MTA subway feeds + Bus Time
                                            --> OpenTripPlanner (optional)
```

## Quick start (mock data, nothing to configure)

```bash
cp .env.example .env          # FOXDASH_MOCK=1 is already set
docker compose up -d --build
# open http://docker-host:8080/ in a browser: you should see the dashboard
```

## Going live, step by step

1. **Find your subway stop id.** `python3 tools/find_stops.py times`, then
   put the id (no N/S letter) in `config/foxdash.yaml` -> `subway.stop_id`.
   The file currently has `127` as an *unverified guess*. Also check the
   `directions` labels (N = which way at your station).
2. **Bus stop.** Request a free key at the MTA Bus Time developer page, put it
   in `.env` as `MTA_BUSTIME_KEY`. Stop id = `MTA_` + the 6-digit code on the
   stop sign at 42 St/7 Av, set as `bus.stop_id` in the yaml.
3. **Calendar.** Proton Calendar -> settings -> your calendar -> *Share via
   link* (pick the option that includes event details). Paste into `.env` as
   `PROTON_ICS_URL`. Treat it as a password. Proton may lag up to ~8 hours.
   In event notes, write `Bring: ID, insurance card` (or `Bring:` followed by
   `- item` lines) and the screen turns it into a tick-box checklist.
4. **Places you go.** Edit `destinations` and `fixed_routes` in the yaml. An
   event gets a route if its location or title contains one of a
   destination's names/aliases. The two examples there are placeholders.
5. Set `FOXDASH_MOCK=0` in `.env`, then `docker compose up -d --build`.
6. **Trip planner (optional).** See `otp/README.md`, add the data files, set
   `OTP_URL=http://otp:8080` in `.env`, and run with `--profile otp`. If OTP
   is off or down the dashboard automatically uses the fixed routes.
7. **Point the Pi at it:** re-run the Pi setup script with
   `sudo DASH_URL="http://192.0.2.10:8080/" bash foxdash-pi-setup.sh`
   (or edit the URL in `/etc/systemd/system/foxdash-kiosk.service`).
   If you use a port other than 8080, set `HOST_PORT` in `.env` and use that port in the URL.

## Several calendars, stations, stops and routes

All three are lists in `config/foxdash.yaml` (see `config/foxdash.example.yaml`
for the format):

- **Calendars:** add an entry under `calendars:` per calendar, each naming the
  `.env` variable that holds its share link (e.g. `PROTON_ICS_WORK`). Events
  get a coloured bar per calendar, and the calendar's name shows when you have
  more than one. A calendar that fails (expired link) doesn't hide the others.
- **Subway:** list stations under `subway: stops:`. With one station the home
  screen shows big rows; with several it shows two stations compactly and the
  full list on the detail screen.
- **Bus:** list stops under `bus: stops:`, and every route that matters in
  that stop's `lines`. Rows are grouped by route with the next few arrivals.
- The old single-station / single-stop format in the yaml still works.

## Routes to any address (opt-in)

Without regular destinations the route has to come from each event's address.
That needs two things:

1. **OpenTripPlanner** (see `otp/README.md`). Fixed routes only work for named
   places, never for arbitrary addresses.
2. **An address lookup (geocoder)** so the address becomes coordinates. It is
   **off** until you set `GEOCODER_URL` in `.env`:
   - `https://nominatim.openstreetmap.org`: easy, but the address text of
     upcoming events is sent to OpenStreetMap's servers.
   - `http://nominatim:8080`: your own server (`--profile geocoder`), so
     nothing leaves home. First start downloads the map and builds a database
     (an hour or more, ~20GB). This container is **untested**.

   Either way: the next event that has a location is planned however far away it
   is (the calendar looks about 6 months ahead, and at most 6 events with a
   location are tried per refresh), online-meeting
   "locations" (Zoom, Meet, Teams, links) are skipped, and each address is
   looked up once and remembered on disk. The route panel shows the address
   the map matched so you can spot a wrong match.

## What is and isn't verified

| Part | Status |
|---|---|
| UI at 1024x600, all screens, tap navigation | Screenshot-tested in mock mode |
| Calendar parsing (repeats, exceptions, edits, time zones, DST, all-day) | Unit-tested |
| Fixed-route logic, destination matching | Unit-tested |
| Several calendars / stations / bus stops (merging, failure isolation) | Unit-tested, screenshot-tested |
| Address lookup logic (cache, privacy filter, opt-in) | Unit-tested with a fake server; **not run against real Nominatim** |
| MTA train + bus parsing | Tested with fake/sample data only, **not against the live feeds** |
| Open-Meteo weather, Proton download, OpenTripPlanner queries | **Written but untested** (my sandbox can't reach those sites) |
| Docker build, OTP config | **Untested** |

Expect small fixes on first real run. Check `docker logs foxdash` - failed
sources are logged, and the screen shows "unavailable" or "old" markers
instead of going blank.

## Tests

```bash
FOXDASH_MOCK=1 python3 -m unittest tests.test_logic -v
```

## Security notes

- `.env` holds secrets; keep it out of git and backups you share.
- Container runs as non-root, read-only, all capabilities dropped.
- The dashboard has **no login**. Set `BIND_ADDR` to docker-host's LAN IP and allow
  port 8080 only from the Pi (ufw), or put it behind Nginx Proxy Manager.
- Event locations are matched against your own destination list; nothing is
  sent to an online geocoder.
