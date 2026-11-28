"""
Tests for the logic that can't be checked by looking at the screen.
Run with:   python3 -m unittest tests.test_logic -v
"""
import time
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace as NS
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")

# A small calendar exercising the awkward cases.
ICS = """BEGIN:VCALENDAR
BEGIN:VEVENT
UID:weekly@x
SUMMARY:Standup
DTSTART;TZID=America/New_York:20261006T093000
DTEND;TZID=America/New_York:20261006T100000
RRULE:FREQ=WEEKLY;BYDAY=TU
EXDATE;TZID=America/New_York:20261020T093000
END:VEVENT
BEGIN:VEVENT
UID:weekly@x
RECURRENCE-ID;TZID=America/New_York:20261027T093000
SUMMARY:Standup (moved)
DTSTART;TZID=America/New_York:20261027T140000
DTEND;TZID=America/New_York:20261027T143000
END:VEVENT
BEGIN:VEVENT
UID:dentist@x
SUMMARY:Dentist
DTSTART:20261021T140000Z
DTEND:20261021T150000Z
LOCATION:123 Main St\\, New York
DESCRIPTION:Cleaning.\\nBring:\\n- ID\\n- insurance card\\nArrive early
END:VEVENT
BEGIN:VEVENT
UID:allday@x
SUMMARY:Trash day
DTSTART;VALUE=DATE:20261022
DTEND;VALUE=DATE:20261023
END:VEVENT
BEGIN:VEVENT
UID:longline@x
SUMMARY:Folded title
 continues here
DTSTART:20261023T120000Z
DTEND:20261023T130000Z
STATUS:CANCELLED
END:VEVENT
END:VCALENDAR
"""


class IcsTests(unittest.TestCase):
    def setUp(self):
        from app.ics import events_between
        start = datetime(2026, 10, 15, 0, 0, tzinfo=NY)
        self.evs = events_between(ICS, start, start + timedelta(days=21), NY)

    def titles(self):
        return [(e["title"], e["start"].astimezone(NY).strftime("%m-%d %H:%M")) for e in self.evs]

    def test_weekly_with_exdate_and_override(self):
        t = self.titles()
        # 10-20 excluded; 10-27 replaced by the moved one; 11-03 normal
        self.assertNotIn(("Standup", "10-20 09:30"), t)
        self.assertNotIn(("Standup", "10-27 09:30"), t)
        self.assertIn(("Standup (moved)", "10-27 14:00"), t)
        self.assertIn(("Standup", "11-03 09:30"), t)

    def test_utc_times_convert_to_local(self):
        d = [e for e in self.evs if e["title"] == "Dentist"][0]
        self.assertEqual(d["start"].astimezone(NY).strftime("%H:%M"), "10:00")  # EDT = UTC-4
        self.assertEqual(d["location"], "123 Main St, New York")               # \, unescaped

    def test_all_day_and_cancelled(self):
        self.assertTrue([e for e in self.evs if e["title"] == "Trash day"][0]["all_day"])
        self.assertFalse([e for e in self.evs if "Folded" in e["title"]])        # cancelled hidden

    def test_dst_keeps_wall_clock(self):
        # The series starts Oct 6 (EDT). DST ends Nov 1 2026, so the Nov 3
        # occurrence (EST) must STILL be 09:30 local, not shifted an hour.
        t = self.titles()
        self.assertIn(("Standup", "11-03 09:30"), t)

    def test_bring_list(self):
        from app.calendar_src import extract_bring_list
        self.assertEqual(extract_bring_list("Cleaning.\nBring:\n- ID\n- insurance card\nArrive early"),
                         ["ID", "insurance card"])
        self.assertEqual(extract_bring_list("Bring: laptop, charger"), ["laptop", "charger"])
        self.assertEqual(extract_bring_list("Bring umbrella"), ["umbrella"])
        self.assertEqual(extract_bring_list("Just a note"), [])


class RoutingTests(unittest.TestCase):
    def setUp(self):
        from app import routing
        from app.config import settings
        self.r, self.s = routing, settings
        self.now = int(time.time())
        m = 60
        self.subway = {"stations": [{"station": "Times Sq-42 St", "stop_id": "127", "directions": [
            {"dir": "N", "label": "M", "trains": [
                {"line": "C", "dir": "N", "at": self.now + x * m, "delay_min": None}
                for x in (4, 13, 22, 31, 40)]},
            {"dir": "S", "label": "E", "trains": []}]}]}
        self.dest = [d for d in settings.destinations if d["id"] == "work"][0]
        # work route: walk_to 6, ride 24, walk_from 5

    def test_picks_latest_train_that_still_arrives_on_time(self):
        m = 60
        # Must arrive by now+60min. Train at +22 arrives +22+24+5=51 (ok, buffer 3 -> need <=57).
        # Train at +31 arrives +60 -> too late. So choose +22.
        it = self.r.fixed_route(self.dest, self.now + 60 * m, self.now, self.subway, None)
        self.assertEqual(it["depart"] + 6 * m, self.now + 22 * m)
        self.assertEqual(it["late_min"], 0)

    def test_reports_lateness_if_nothing_works(self):
        m = 60
        # Must arrive in 20 min: impossible. Take earliest catchable (+13: need >= now+6 -> 13 since +4<6).
        it = self.r.fixed_route(self.dest, self.now + 20 * m, self.now, self.subway, None)
        self.assertGreater(it["late_min"], 0)
        self.assertEqual(it["depart"] + 6 * m, self.now + 13 * m)

    def test_far_future_gives_estimate(self):
        it = self.r.fixed_route(self.dest, self.now + 5 * 3600, self.now, self.subway, None)
        self.assertTrue(it["estimated"])
        self.assertEqual(it["late_min"], 0)
        # door-out = arrive_by - buffer(3) - ride(24) - walk_from(5) - wait(6) - walk_to(6)
        self.assertEqual(it["leave_by"], self.now + 5 * 3600 - (3 + 24 + 5 + 6 + 6) * 60)

    def test_destination_matching(self):
        self.assertEqual(self.r.match_destination({"title": "x", "location": "The Office"})["id"], "work")
        self.assertIsNone(self.r.match_destination({"title": "Lunch", "location": "Cafe"}))
        self.assertEqual(self.r.plan_trip({"title": "Lunch", "location": "Cafe", "start": self.now + 999}, None, None)["ok"], False)


class MultiSourceTests(unittest.TestCase):
    """Several stations / stops / calendars."""

    def test_stop_list_accepts_old_and_new_style(self):
        from app.config import _stop_list
        old = {"station_name": "A", "stop_id": "127", "lines": ["C"]}
        self.assertEqual([s["stop_id"] for s in _stop_list(old)], ["127"])
        new = {"stops": [{"stop_id": "127"}, {"stop_id": "239"}]}
        self.assertEqual([s["stop_id"] for s in _stop_list(new)], ["127", "239"])
        self.assertEqual(_stop_list({}), [])
        self.assertEqual(_stop_list(None), [])
        # section-level agency_prefix is inherited by each stop
        bus = {"agency_prefix": "MTA NYCT", "stops": [{"stop_id": "X"}, {"stop_id": "Y", "agency_prefix": "MTABC"}]}
        got = _stop_list(bus, inherit=("agency_prefix",))
        self.assertEqual([g["agency_prefix"] for g in got], ["MTA NYCT", "MTABC"])

    def test_calendarset_merges_and_isolates_failures(self):
        from app.calendar_src import CalendarSet
        a = {"name": "Personal", "color": "#111"}
        b = {"name": "Work", "color": "#222"}
        c = {"name": "Broken", "color": "#333"}
        def ok(title, start):
            return lambda: [{"id": title, "title": title, "start": start, "end": start + 60,
                             "all_day": False, "location": "", "description": "", "bring": []}]
        def boom():
            raise RuntimeError("expired link")
        cs = CalendarSet([(a, ok("later", 200)), (b, ok("sooner", 100)), (c, boom)])
        env = cs.get()
        self.assertTrue(env["ok"])
        self.assertEqual([e["title"] for e in env["data"]], ["sooner", "later"])  # merged + sorted
        self.assertTrue(env["stale"])                       # one calendar is failing
        self.assertIn("Broken", env["error"])
        # all failing -> not ok
        self.assertFalse(CalendarSet([(c, boom)]).get()["ok"])

    def test_fetch_subway_multiple_stations(self):
        from app import mta
        from app.config import settings
        now = int(time.time())
        def arr(line, d, mins):
            return {"line": line, "dir": d, "at": now + mins * 60, "delay_min": None}
        data = {"127": [arr("C", "N", 3)], "239": [arr("4", "S", 5)]}
        saved = (settings.subway_stops, mta._load_feed, mta.arrivals_from_feed, mta._fetch_alerts)
        loads = []
        try:
            settings.subway_stops = [
                {"station_name": "Times Sq-42 St", "stop_id": "127", "lines": ["A", "C"]},
                {"station_name": "Utica Av", "stop_id": "239", "lines": ["3", "4"]},
                {"station_name": "Bad", "stop_id": "", "lines": ["C"]}]
            mta._load_feed = lambda name: loads.append(name) or name
            mta.arrivals_from_feed = lambda feed, base, lines, now: data.get(base, [])
            mta._fetch_alerts = lambda lines, now: [{"lines": lines, "text": "x"}]
            out = mta.fetch_subway()
        finally:
            settings.subway_stops, mta._load_feed, mta.arrivals_from_feed, mta._fetch_alerts = saved
        st = {x["station"]: x for x in out["stations"]}
        self.assertEqual(st["Times Sq-42 St"]["directions"][0]["trains"][0]["line"], "C")
        self.assertEqual(st["Utica Av"]["directions"][1]["trains"][0]["line"], "4")
        self.assertIn("error", st["Bad"])                  # bad station doesn't hide the others
        self.assertEqual(sorted(loads), ["nyct%2Fgtfs", "nyct%2Fgtfs-ace"])  # each feed fetched once
        self.assertEqual(out["alerts"][0]["lines"], ["3", "4", "A", "C"])

    def test_fetch_bus_multiple_stops_and_routes(self):
        from app import mta
        from app.config import settings
        calls = []
        class R:
            def __init__(self, line, stop): self.line, self.stop = line, stop
            def raise_for_status(self):
                if self.stop == "BAD": raise RuntimeError("nope")
            def json(self): return {}
        def fake_get(url, params, timeout):
            calls.append((params["MonitoringRef"], params["LineRef"]))
            return R(params["LineRef"], params["MonitoringRef"])
        saved = (settings.bus_stops, settings.bustime_key, mta.requests.get, mta.parse_bus_json)
        try:
            settings.bus_stops = [
                {"stop_name": "One", "stop_id": "S1", "lines": ["M7", "B15"], "agency_prefix": "MTA NYCT"},
                {"stop_name": "Two", "stop_id": "BAD", "lines": ["B46"]}]
            settings.bustime_key = "k"
            mta.requests.get = fake_get
            mta.parse_bus_json = lambda j, now: [{"line": "B", "dest": "D", "at": now + 60, "away": ""}]
            out = mta.fetch_bus()
        finally:
            settings.bus_stops, settings.bustime_key, mta.requests.get, mta.parse_bus_json = saved
        self.assertIn(("S1", "MTA NYCT_M7"), calls)
        self.assertIn(("S1", "MTA NYCT_B15"), calls)       # both routes at one stop
        self.assertEqual(len(out["stops"][0]["buses"]), 2)
        self.assertIn("error", out["stops"][1])
        self.assertNotIn("k", out["stops"][1]["error"])    # key never leaks into messages


class GeocodeTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        from app import geocode
        from app.config import settings
        self.g, self.settings = geocode, settings
        self.tmp = tempfile.mkdtemp()
        self._saved = (geocode.DATA_DIR, geocode.CACHE_FILE, geocode._cache,
                       geocode._blocked_until, settings.geocoder_url, geocode.requests.get)
        geocode.DATA_DIR = self.tmp
        geocode.CACHE_FILE = self.tmp + "/geocode.json"
        geocode._cache = None
        geocode._blocked_until = 0
        self.calls = []
        def fake_get(url, params, timeout, headers):
            self.calls.append((url, params, headers))
            if "nowhere" in params["q"]:
                return NS(raise_for_status=lambda: None, json=lambda: [])
            return NS(raise_for_status=lambda: None, json=lambda: [
                {"lat": "40.71", "lon": "-74.01", "display_name": "123, Main Street, New York, NY, USA"}])
        geocode.requests.get = fake_get

    def tearDown(self):
        g = self.g
        (g.DATA_DIR, g.CACHE_FILE, g._cache, g._blocked_until,
         self.settings.geocoder_url, g.requests.get) = self._saved

    def test_off_by_default_makes_no_request(self):
        self.settings.geocoder_url = ""
        self.assertIsNone(self.g.geocode("123 Main St"))
        self.assertEqual(self.calls, [])

    def test_lookup_caches_and_labels(self):
        self.settings.geocoder_url = "http://nominatim:8080"
        r = self.g.geocode("123 Main St\nNew York")
        self.assertEqual((r["lat"], r["lon"]), (40.71, -74.01))
        self.assertEqual(r["label"], "123, Main Street, New York")
        n = len(self.calls)
        self.g.geocode("123 Main St\nNew York")                                  # exact repeat: cached
        self.assertEqual(len(self.calls), n)
        self.assertTrue(self.calls[0][2]["User-Agent"])                           # identifies itself
        # survives a restart: reload from disk
        self.g._cache = None
        self.g.geocode("123 Main St\nNew York")
        self.assertEqual(len(self.calls), n)

    def test_misses_are_remembered(self):
        self.settings.geocoder_url = "http://nominatim:8080"
        self.assertIsNone(self.g.geocode("nowhere land"))
        self.assertIsNone(self.g.geocode("nowhere land"))
        self.assertEqual(len(self.calls), 1)

    def test_online_meetings_are_never_sent(self):
        self.settings.geocoder_url = "http://nominatim:8080"
        for loc in ("https://zoom.us/j/123", "Zoom", "Google Meet", "Microsoft Teams Meeting", "Virtual", "Online", "Phone call"):
            self.assertIsNone(self.g.geocode(loc), loc)
        self.assertEqual(self.calls, [])
        self.assertFalse(self.g.looks_remote("Zoo New York"))

    def test_match_destination_uses_geocoder_for_unknown_places(self):
        from app import routing
        self.settings.geocoder_url = "http://nominatim:8080"
        d = routing.match_destination({"title": "Lunch", "location": "123 Main St"})
        self.assertEqual((d["id"], d["geocoded"]), (None, True))
        self.assertEqual(d["lat"], 40.71)
        # named places still win and need no lookup
        n = len(self.calls)
        self.assertEqual(routing.match_destination({"title": "x", "location": "The Office"})["id"], "work")
        self.assertEqual(len(self.calls), n)

    def test_plan_trip_explains_why_no_route(self):
        from app import routing
        ev = {"title": "Lunch", "location": "123 Main St", "start": int(time.time()) + 3600}
        self.settings.geocoder_url = ""
        self.assertIn("GEOCODER_URL", routing.plan_trip(ev, None, None)["reason"])
        self.settings.geocoder_url = "http://nominatim:8080"
        saved = self.settings.otp_url
        self.settings.otp_url = ""
        try:
            self.assertIn("OpenTripPlanner", routing.plan_trip(ev, None, None)["reason"])
        finally:
            self.settings.otp_url = saved
        self.assertIn("no location", routing.plan_trip({"title": "x", "location": "", "start": 1}, None, None)["reason"])


class MtaTests(unittest.TestCase):
    def test_arrivals_from_feed_with_fake_feed(self):
        """Uses stand-in objects shaped like the real protobuf feed."""
        from app import mta

        class Msg(NS):
            def HasField(self, name):
                return getattr(self, name, None) is not None

        now = 1_000_000
        def stu(stop, t, delay=None):
            arr = Msg(time=t, delay=delay) if delay is not None else Msg(time=t)
            arr.HasField = (lambda n, a=arr: (n == "delay" and hasattr(a, "delay")))
            return Msg(stop_id=stop, arrival=arr, departure=None)
        def ent(route, stus):
            return Msg(trip_update=Msg(trip=NS(route_id=route), stop_time_update=stus))
        feed = NS(entity=[
            ent("C", [stu("127N", now + 240, 120), stu("128N", now + 500)]),
            ent("A", [stu("127S", now + 100)]),
            ent("E", [stu("127N", now + 50)]),               # wrong line: filtered
            ent("C", [stu("1270N", now + 50)]),              # different station 1270
            ent("C", [stu("127S", now - 600)]),              # already gone
        ])
        out = mta.arrivals_from_feed(feed, "127", ["A", "C"], now)
        self.assertEqual(sorted((a["line"], a["dir"]) for a in out), [("A", "S"), ("C", "N")])
        c = [a for a in out if a["line"] == "C"][0]
        self.assertEqual(c["delay_min"], 2)

    def test_bus_json(self):
        from app import mta
        j = {"Siri": {"ServiceDelivery": {"StopMonitoringDelivery": [{"MonitoredStopVisit": [
            {"MonitoredVehicleJourney": {"PublishedLineName": ["M7"], "DestinationName": "WILLIAMSBURG BRIDGE PLAZA",
              "MonitoredCall": {"ExpectedArrivalTime": "2026-10-15T10:30:00.000-04:00",
                                "Extensions": {"Distances": {"PresentableDistance": "2 stops away"}}}}}]}]}}}
        now = int(datetime(2026, 10, 15, 10, 20, tzinfo=timezone(timedelta(hours=-4))).timestamp())
        out = mta.parse_bus_json(j, now)
        self.assertEqual(out[0]["line"], "M7")
        self.assertEqual(out[0]["at"] - now, 600)
        self.assertEqual(mta.parse_bus_json({}, now), [])


class TripFarOut(unittest.TestCase):
    """The trip is planned for the next event with a place, however far away."""

    def test_far_event_is_planned_and_unplaceable_ones_skipped(self):
        import time
        from app import main, routing
        now = time.time()
        evs = [  # sorted by start, like the real list
            {"id": "a", "all_day": False, "start": now + 3600, "end": now + 7200, "location": ""},
            {"id": "b", "all_day": False, "start": now + 86400 * 40, "end": now + 86400 * 40 + 3600, "location": "12 Far St"},
        ]
        env = {"ok": True, "data": evs}
        orig_match, orig_plan = routing.match_destination, routing.plan_trip
        routing.match_destination = lambda ev: {"name": "x"}
        routing.plan_trip = lambda ev, s, b: {"ok": True, "leave_by": ev["start"] - 600}
        main._trip_cache.clear()
        try:
            trip = main._trip_for_next_event(env, {"ok": False}, {"ok": False})
        finally:
            routing.match_destination, routing.plan_trip = orig_match, orig_plan
        self.assertEqual(trip["event_id"], "b")   # 40 days out, still planned


class OtpLegs(unittest.TestCase):
    """OTP replies are turned into readable legs, transfers included."""

    def test_transfer_legs_and_destination_name(self):
        import time
        from unittest import mock
        from app import routing
        t0 = int(time.time() + 7200) * 1000
        def leg(mode, a, b, frm, to, route="", head=""):
            return {"mode": mode, "startTime": t0 + a * 60000, "endTime": t0 + b * 60000,
                    "realTime": False, "departureDelay": 0, "from": {"name": frm},
                    "to": {"name": to}, "route": {"shortName": route} if route else None,
                    "headsign": head}
        reply = {"data": {"plan": {"itineraries": [{
            "startTime": t0, "endTime": t0 + 50 * 60000, "legs": [
                leg("WALK", 0, 5, "Origin", "Times Sq-42 St"),
                leg("SUBWAY", 5, 25, "Times Sq-42 St", "Franklin Av", "C", "Downtown"),
                leg("BUS", 28, 40, "Franklin Av", "Bedford Av", "B48", "Greenpoint"),
                leg("WALK", 40, 50, "Bedford Av", "Destination")]}]}}}
        class R:  # a stand-in for requests' response
            def raise_for_status(self): pass
            def json(self): return reply
        dest = {"name": "Office", "lat": 40.7, "lon": -73.9}
        with mock.patch.object(routing.requests, "post", return_value=R()):
            itin = routing.otp_route(dest, None, int(time.time()))
        modes = [l["mode"] for l in itin["legs"]]
        self.assertEqual(modes, ["walk", "subway", "bus", "walk"])   # a transfer is two ride legs
        self.assertEqual(itin["legs"][1]["to"], "Franklin Av")        # where to get off
        self.assertEqual(itin["legs"][3]["text"], "Walk to Office")  # not "Destination"


if __name__ == "__main__":
    unittest.main()
