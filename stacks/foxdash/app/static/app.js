/* =====================================================================
   app.js - the dashboard's behaviour.

   The big picture:
     1. Every 20 seconds we ask the server for /api/dashboard (one JSON blob).
     2. We draw the home screen (3 columns) from that data.
     3. Tapping a card opens a full-screen "sheet" with more detail.
     4. Every second a tiny timer updates the clock and the "in 4 min"
        countdowns, WITHOUT asking the server - the server sends absolute
        times ("epoch seconds") and the browser does the subtraction.
   ===================================================================== */
"use strict";

// ---------------------------------------------------------------------
// State: the few variables that describe what the screen is doing.
// ---------------------------------------------------------------------
let data = null;                   // latest JSON from the server
let skew = 0;                      // server clock minus this device's clock (sec)
let offline = false;               // true if the last fetch failed
let view = { name: "home", id: null, from: "home" };  // which screen we are on
let lastTouch = Date.now();        // for "go back home after a while"
const checked = {};                // which "bring" items are ticked off

const POLL_MS = 20 * 1000;         // how often to ask the server
const IDLE_HOME_MS = 90 * 1000;    // detail screens return home after this
const READY_WINDOW_SEC = 45 * 60;  // highlight "Getting ready" this close to leaving

// Shorthand helpers ----------------------------------------------------
const $ = (id) => document.getElementById(id);

/* Escape text before putting it into HTML so an event title like
   "<b>hi</b>" can't break the page (or inject anything). */
function esc(s) {
  return String(s == null ? "" : s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

// "Now" in seconds, corrected to match the server's clock.
const nowSec = () => Date.now() / 1000 + skew;

// ---------------------------------------------------------------------
// Time formatting. Everything uses the timezone the SERVER says, so the
// display is right even if the Pi's own timezone is wrong.
// ---------------------------------------------------------------------
const tz = () => (data && data.tz) || undefined;

function fmtTime(sec) {              // "15:05" (24-hour; hourCycle h23 makes midnight 00:00, not 24:00)
  return new Intl.DateTimeFormat("en-GB", { timeZone: tz(), hour: "2-digit", minute: "2-digit", hourCycle: "h23" })
    .format(new Date(sec * 1000));
}
function fmtHourShort(sec) {         // "15:00" - the hourly weather labels
  return new Intl.DateTimeFormat("en-GB", { timeZone: tz(), hour: "2-digit", minute: "2-digit", hourCycle: "h23" })
    .format(new Date(sec * 1000));
}
function dayKey(sec) {               // "2026-10-15" - used to compare days
  return new Intl.DateTimeFormat("en-CA", { timeZone: tz() }).format(new Date(sec * 1000));
}
function fmtDay(sec) {               // "Today" / "Tomorrow" / "Sat"
  const k = dayKey(sec);
  if (k === dayKey(nowSec())) return "Today";
  if (k === dayKey(nowSec() + 86400)) return "Tomorrow";
  return new Intl.DateTimeFormat("en-US", { timeZone: tz(), weekday: "short", month: "short", day: "numeric" })
    .format(new Date(sec * 1000));
}
function evWhen(ev) {                // "Tomorrow 09:00" or "Tomorrow · all day"
  return ev.all_day ? `${fmtDay(ev.start)} · all day` : `${fmtDay(ev.start)} ${fmtTime(ev.start)}`;
}

/* Whole minutes until a time. Never negative. */
function minsUntil(at) { return Math.max(0, Math.floor((at - nowSec()) / 60)); }
function minsText(at) {
  const m = minsUntil(at);
  if (m < 1) return "Now";
  if (m < 60) return `${m} min`;
  return `${Math.floor(m / 60)}h ${m % 60}m`;
}
/* Countdown to leaving: handles "already time to go" and "late". */
function leaveText(at) {
  const s = at - nowSec();
  if (s >= 86400) return `${Math.floor(s / 86400)}d ${Math.floor((s % 86400) / 3600)}h`;  // days away
  if (s >= 3600) return `${Math.floor(s / 3600)}h ${Math.floor((s % 3600) / 60)}m`;
  if (s >= 60) return `${Math.floor(s / 60)} min`;
  if (s > -60) return "Go now!";
  return `${Math.round(-s / 60)} min late`;
}

// A <span> whose text the 1-second timer keeps fresh.
/* Different countdown "flavours": "mins" -> "5 min", "short" -> "5m",
   "num" -> "5" (or "Now"), "leave" -> "Go now!". tick() refreshes them. */
function fmtLive(kind, at) {
  if (kind === "leave" || kind === "leave-big") return leaveText(at);
  if (kind === "short") { const m = minsUntil(at); return m < 1 ? "now" : m < 60 ? `${m}m` : `${Math.floor(m / 60)}h${m % 60}m`; }
  if (kind === "num") { const m = minsUntil(at); return m < 1 ? "Now" : m < 60 ? String(m) : `${Math.floor(m / 60)}h${m % 60}m`; }
  return minsText(at);
}
const live = (at, kind) => `<span data-at="${at}" data-kind="${kind}">${fmtLive(kind, at)}</span>`;

// ---------------------------------------------------------------------
// Small pieces of HTML used in several places
// ---------------------------------------------------------------------
const staleTag = (env) => (env && env.stale ? `<span class="stale">⚠ old</span>` : "");
const errBox = (env, what) => `<div class="err">${esc(what)} unavailable${env && env.error ? `<br><small>${esc(shortErr(env.error))}</small>` : ""}</div>`;
function shortErr(e) { return e.length > 90 ? e.slice(0, 90) + "…" : e; }

function trainRow(t) {
  const late = t.delay_min >= 2 ? `<span class="late">+${t.delay_min}</span>` : "";
  return `<div class="arr"><span class="badge line-${esc(t.line)}">${esc(t.line)}</span>${late}
          <span class="when">${live(t.at, "mins")}</span></div>`;
}
/* (old single-row helper, replaced by busRouteRows below) */
/* Only accept a plain #hex colour from the server, so a odd value in the
   config can never inject anything into the page. */
function safeColor(c) { return /^#[0-9a-fA-F]{3,8}$/.test(c || "") ? c : "#8d9aa3"; }

/* One stop's buses grouped by ROUTE: [{line, dest, buses:[soonest first]}],
   soonest route first. A stop can serve several routes. */
function busRoutes(stop) {
  const by = {};
  (stop.buses || []).slice().sort((a, b) => a.at - b.at).forEach((b) => {
    (by[b.line] = by[b.line] || { line: b.line, dest: b.dest, buses: [] }).buses.push(b);
  });
  return Object.values(by).sort((a, b) => a.buses[0].at - b.buses[0].at);
}

/* "3 · 11 · 19 min" with live countdowns. */
function timesHtml(buses, n) {
  return buses.slice(0, n).map((b) => live(b.at, "num")).join(" · ") + " min";
}

function titleCase(s) {
  return String(s || "").toLowerCase().replace(/\b\w/g, (c) => c.toUpperCase());
}

// ---------------------------------------------------------------------
// HOME SCREEN cards
// ---------------------------------------------------------------------
function renderWeatherCard() {
  const env = data.weather;
  if (!env.ok) return `<h2>Outside</h2>${errBox(env, "Weather")}`;
  const w = env.data;
  // Next 6 hours as little rows: time, icon, temperature, chance of rain.
  const hours = (w.hourly || []).slice(0, 6).map((h) =>
    `<div><span class="h-t">${fmtHourShort(h.at)}</span><span class="h-i">${h.icon}</span>` +
    `<span class="h-d">${h.temp_f}°</span><span class="h-p">☔ ${h.precip}%</span></div>`).join("");
  return `<h2>Outside ${staleTag(env)}</h2>
    <div class="w-now"><div class="w-temp">${w.temp_f}°</div><div class="w-icon">${w.icon}</div></div>
    <div class="w-sum">${esc(w.summary)}</div>
    <div class="w-sub">Feels ${w.feels_f}° · H ${w.high_f}° L ${w.low_f}°<br>
      💨 ${w.wind_mph} mph · ☔ ${w.precip_max}%</div>
    <div class="w-hours">${hours}</div>`;
}

function upcomingEvents() {
  if (!data.events.ok) return [];
  return data.events.data.filter((e) => e.end > nowSec());
}

function renderCalendarCard() {
  const env = data.events;
  if (!env.ok) return `<h2>Up next</h2>${errBox(env, "Calendar")}`;
  const evs = upcomingEvents().slice(0, 4);
  // Show which calendar an event is from only if there are several.
  const multiCal = new Set(env.data.map((e) => e.calendar)).size > 1;
  let html = `<h2>Up next ${staleTag(env)}</h2>`;
  if (!evs.length) html += `<div class="err">Nothing on the calendar. 🎉</div>`;
  evs.forEach((e, i) => {
    html += `<div class="ev" style="--cal:${safeColor(e.color)}">
      <div class="ev-when">${esc(evWhen(e))}${multiCal && e.calendar ? ` <span class="cal-name">· ${esc(e.calendar)}</span>` : ""}</div>
      <div class="ev-title">${esc(e.title)}</div>
      ${e.location ? `<div class="ev-where">📍 ${esc(e.location)}</div>` : ""}
      ${i === 0 && e.bring.length ? `<div class="ev-bring">🎒 ${esc(e.bring.join(", "))}</div>` : ""}</div>`;
  });
  // Banner: when to leave for the next event that has a known destination.
  const t = data.trip;
  if (t && t.ok) {
    const ev = data.events.data.find((e) => e.id === t.event_id);
    if (ev) html += `<div class="trip-banner">🚇 Leave ${live(t.leave_by, "leave")} for <b>${esc(ev.title)}</b>
      <br><small>${esc(tripOneLiner(t))}</small></div>`;
  }
  return html;
}
function tripOneLiner(t) {
  const ride = t.legs.find((l) => l.mode !== "walk");
  return ride ? `${ride.text.replace(/^Take the /, "")} · arrive ${fmtTime(t.arrive)}` : `arrive ${fmtTime(t.arrive)}`;
}

function renderSubwayCard() {
  const env = data.subway;
  if (!env.ok) return `<h2>Subway</h2>${errBox(env, "Subway")}`;
  const s = env.data, stations = s.stations;
  const alertTag = s.alerts.length ? `<span class="stale">⚠ ${s.alerts.length}</span>` : "";
  const multi = stations.length > 1;
  // One station: big, easy-to-read rows. Several: a compact line per
  // direction, and the home screen shows the first five (all are on the detail view).
  // Several stop ids can share one station name (e.g. 34 St-Penn Station has
  // separate A/C, J/Z and L platforms): the name is printed once, followed
  // by the rows for each of them.
  const shown = stations.slice(0, 5);
  let html = `<h2>${multi ? "Subway" : esc(stations[0].station)} ${staleTag(env)}${alertTag}</h2>`;
  let lastName = null;
  shown.forEach((st) => {
    if (multi && st.station !== lastName) html += `<div class="stname">${esc(st.station)}</div>`;
    lastName = st.station;
    if (st.error) { html += `<div class="err">unavailable</div>`; return; }
    st.directions.forEach((d) => {
      if (!multi) {
        html += `<div class="dirlabel">to ${esc(d.label)}</div>`;
        html += d.trains.slice(0, 2).map(trainRow).join("") || `<div class="err">No trains listed</div>`;
      } else {
        const chips = d.trains.slice(0, 3).map((t) =>
          `<span class="chip"><span class="badge sm line-${esc(t.line)}">${esc(t.line)}</span>${live(t.at, "short")}</span>`).join("");
        html += `<div class="crow"><span class="clabel">${esc(d.label)}</span>${chips || '<span class="err">none</span>'}</div>`;
      }
    });
  });
  if (stations.length > shown.length) html += `<div class="more">+${stations.length - shown.length} more · tap</div>`;
  return html;
}

function renderBusCard() {
  const env = data.bus;
  if (!env.ok) return `<h2>Bus</h2>${errBox(env, "Bus")}`;
  const stops = env.data.stops, multi = stops.length > 1;
  $("card-bus").classList.toggle("dense", stops.length > 2);

  // MANY stops (3+): one compact line per stop+route, no stop headings.
  // The destination already tells you which way the bus is going, and the
  // detail view (tap) has every stop with its name.
  if (stops.length > 2) {
    const rows = [];
    stops.forEach((stop) => {
      if (stop.error) { rows.push(`<div class="brow"><span class="dest err">${esc(stop.stop)}: unavailable</span></div>`); return; }
      const routes = busRoutes(stop);
      if (!routes.length) rows.push(`<div class="brow"><span class="dest err">${esc(stop.stop)}: no buses</span></div>`);
      routes.forEach((r) => rows.push(`<div class="brow"><span class="badge bus">${esc(r.line)}</span>
        <span class="dest">${esc(titleCase(r.dest))}</span>
        <span class="when">${timesHtml(r.buses, 2)}</span></div>`));
    });
    const MAX_ROWS = 7;
    let html = `<h2>Bus ${staleTag(env)}</h2>` + rows.slice(0, MAX_ROWS).join("");
    if (rows.length > MAX_ROWS) html += `<div class="more">+${rows.length - MAX_ROWS} more · tap</div>`;
    return html;
  }

  // One stop: up to 3 routes. Two stops: 2 routes each.
  const perStop = multi ? 2 : 3;
  let html = `<h2>${multi ? "Bus" : esc(stops[0].stop)} ${staleTag(env)}</h2>`;
  stops.forEach((stop) => {
    if (multi) html += `<div class="stname">${esc(stop.stop)}</div>`;
    if (stop.error) { html += `<div class="err">unavailable</div>`; return; }
    const routes = busRoutes(stop).slice(0, perStop);
    html += routes.map((r) => `<div class="arr"><span class="badge bus">${esc(r.line)}</span>
      <span class="dest">${esc(titleCase(r.dest))}</span>
      <span class="when">${timesHtml(r.buses, multi ? 2 : 3)}</span></div>`).join("")
      || `<div class="err">No buses listed</div>`;
  });
  return html;
}

function renderHome() {
  $("card-weather").innerHTML = renderWeatherCard();
  $("card-calendar").innerHTML = renderCalendarCard();
  $("card-subway").innerHTML = renderSubwayCard();
  // With lots of station rows (e.g. 3 stop ids at one station), give the
  // subway card more of the right-hand column and tighten its rows.
  const subRows = data.subway.ok ? data.subway.data.stations.slice(0, 5).reduce((n, st) => n + (st.error ? 1 : st.directions.length), 0) : 0;
  $("card-subway").classList.toggle("dense", subRows > 6);
  $("rightcol").classList.toggle("subway-tall", subRows > 6);
  $("card-bus").innerHTML = renderBusCard();
}

// ---------------------------------------------------------------------
// DETAIL SHEETS
// ---------------------------------------------------------------------
function sheetWeather() {
  const env = data.weather;
  if (!env.ok) return `<h1>Weather</h1>${errBox(env, "Weather")}`;
  const w = env.data;
  const grid = (w.hourly || []).map((h) =>
    `<div>${fmtTime(h.at)}<span class="ic">${h.icon}</span><b>${h.temp_f}°</b>☔ ${h.precip}%</div>`).join("");
  return `<h1>${w.icon} ${w.temp_f}° ${esc(w.summary)}</h1>
    <div class="sub">Feels like ${w.feels_f}° · High ${w.high_f}° / Low ${w.low_f}° ·
      Wind ${w.wind_mph} mph · Humidity ${w.humidity ?? "–"}% · <small>${esc(w.source)}</small></div>
    <div class="hour-grid">${grid}</div>`;
}

function sheetCalendar() {
  const env = data.events;
  if (!env.ok) return `<h1>Calendar</h1>${errBox(env, "Calendar")}`;
  const rows = upcomingEvents().map((e) =>
    `<button class="list-row" data-event="${esc(e.id)}" type="button" style="border-left:6px solid ${safeColor(e.color)}">
       <div><div class="s">${esc(evWhen(e))}${e.calendar ? " · " + esc(e.calendar) : ""}</div><div class="t">${esc(e.title)}</div>
       ${e.location ? `<div class="s">📍 ${esc(e.location)}</div>` : ""}</div></button>`).join("");
  return `<h1>Upcoming</h1>${rows || '<div class="sub">Nothing coming up.</div>'}`;
}

/* The tick-box list of things to bring. Ticks live only in memory. */
function bringList(ev) {
  if (!ev.bring.length) return `<div class="sub">No "Bring:" list in the notes.</div>`;
  return ev.bring.map((item, i) => {
    const key = `${ev.id}:${i}`;
    return `<button class="check ${checked[key] ? "done" : ""}" data-check="${esc(key)}" type="button">
      <span class="box">${checked[key] ? "✓" : ""}</span>${esc(item)}</button>`;
  }).join("");
}

function legsHtml(t) {
  const icon = { walk: "🚶", subway: "🚇", bus: "🚌" };
  return t.legs.map((l) => {
    const delay = l.delay_min >= 2 ? ` <span class="late" style="color:var(--warn)">+${l.delay_min} min</span>` : "";
    const lineBadge = l.mode === "subway" ? `<span class="badge line-${esc(l.line)}">${esc(l.line)}</span>` :
                      l.mode === "bus" ? `<span class="badge bus">${esc(l.line)}</span>` :
                      `<span class="ic">${icon[l.mode] || "🚆"}</span>`;
    // Small extra lines under each step. A ride gets its entry and exit
    // stations on separate lines (with the arrival time at the exit);
    // a walk gets how long it takes.
    const details = [];
    if (l.mode === "walk") {
      if (l.end && l.start) details.push(`${Math.max(1, Math.round((l.end - l.start) / 60))} min walk`);
    } else {
      if (l.from) details.push(`Enter: ${l.from}`);
      if (l.to) details.push(`Exit: ${l.to}${l.end ? " · " + fmtTime(l.end) : ""}`);
    }
    const detailHtml = details.map((d) => `<span class="det">${esc(d)}</span>`).join("");
    return `<div class="leg">${lineBadge}<span>${esc(l.text)}${delay}${detailHtml}</span><span class="time">${fmtTime(l.start)}</span></div>`;
  }).join("");
}

function sheetEvent(id) {
  const ev = data.events.ok && data.events.data.find((e) => e.id === id);
  if (!ev) return `<h1>Event</h1><div class="sub">That event has passed or was removed.</div>`;
  const t = data.trip && data.trip.event_id === id ? data.trip : null;
  const route = t ? (t.ok
      ? `<div class="panel"><h3>Route to ${esc(t.destination)}</h3>${legsHtml(t)}
         <div class="note-line">Leave ${live(t.leave_by, "leave")} (${fmtTime(t.leave_by)}) · arrive ${fmtTime(t.arrive)}
         ${t.late_min > 0 ? `<br><span style="color:var(--bad)">⚠ ${t.late_min} min late</span>` : ""}
         ${t.estimated ? "<br>Estimate – live times appear closer to departure." : ""}</div></div>`
      : `<div class="panel"><h3>Route</h3><div class="sub">${esc(t.reason || "")}</div></div>`) : "";
  return `<h1>${esc(ev.title)}</h1>
    <div class="sub">${esc(evWhen(ev))}${ev.all_day ? "" : " – " + fmtTime(ev.end)}${ev.location ? " · 📍 " + esc(ev.location) : ""}${ev.calendar ? ` · <span style="color:${safeColor(ev.color)}">● ${esc(ev.calendar)}</span>` : ""}</div>
    <div class="two-col" style="margin-top:12px">
      <div>
        <div class="panel" style="margin-bottom:12px"><h3>Bring</h3>${bringList(ev)}</div>
        <div class="panel"><h3>Notes</h3><div class="notes">${esc(ev.description) || '<span class="sub">No notes.</span>'}</div></div>
      </div><div>${route}</div></div>`;
}

function sheetSubway() {
  const env = data.subway;
  if (!env.ok) return `<h1>Subway</h1>${errBox(env, "Subway")}`;
  const s = env.data;
  const alerts = s.alerts.map((a) => `<div class="alert">⚠ ${a.lines.map(esc).join(" ")}: ${esc(a.text)}</div>`).join("");
  let prevName = null;      // print a station's name once even if it has several stop ids
  const blocks = s.stations.map((st) => {
    const head = st.station !== prevName ? `<h1 class="sec">${esc(st.station)}</h1>` : "";
    prevName = st.station;
    if (st.error) return `${head}<div class="err">Unavailable: ${esc(shortErr(st.error))}</div>`;
    const cols = st.directions.map((d) =>
      `<div class="panel"><h3>to ${esc(d.label)}</h3>${d.trains.map(trainRow).join("") || '<div class="sub">No trains listed</div>'}</div>`).join("");
    return `${head}<div class="two-col">${cols}</div>`;
  }).join("");
  return `${alerts}${blocks}`;
}

function sheetBus() {
  const env = data.bus;
  if (!env.ok) return `<h1>Bus</h1>${errBox(env, "Bus")}`;
  let prevStop = null;       // opposite-direction stops share a name: print it once
  return env.data.stops.map((stop) => {
    const head = stop.stop !== prevStop ? `<h1 class="sec">${esc(stop.stop)}</h1>` : "";
    prevStop = stop.stop;
    if (stop.error) return `${head}<div class="err">Unavailable (${esc(stop.error)})</div>`;
    const rows = busRoutes(stop).map((r) =>
      `<div class="list-row"><span class="badge bus">${esc(r.line)}</span>
        <div><div class="t">${esc(titleCase(r.dest))}</div>
        <div class="s">${esc(r.buses[0].away || "")}</div></div>
        <span class="t" style="margin-left:auto">${timesHtml(r.buses, 4)}</span></div>`).join("");
    return `${head}${rows || '<div class="sub">No buses listed.</div>'}`;
  }).join("");
}

/* GETTING READY: everything you need while putting your shoes on. */
function sheetReady() {
  const upcoming = upcomingEvents().filter((e) => !e.all_day);
  const t = data.trip;
  const ev = (t && data.events.ok && data.events.data.find((e) => e.id === t.event_id)) || upcoming[0];
  if (!ev) return `<h1>Getting ready</h1><div class="sub">Nothing coming up. Enjoy the day! 🦊</div>`;
  const route = t && t.event_id === ev.id ? t : null;

  let left = "";
  if (route && route.ok) {
    const late = route.late_min > 0;
    left = `<div class="leave">Leave in</div>
      <div class="leave-big ${late ? "late" : ""}" data-at="${route.leave_by}" data-kind="leave-big">${leaveText(route.leave_by)}</div>
      <div class="leave">at ${fmtTime(route.leave_by)} → arrive ${fmtTime(route.arrive)}</div>
      ${late ? `<div class="rain" style="color:var(--bad)">⚠ Arrives ${route.late_min} min after the start</div>` : ""}
      <div class="panel" style="margin-top:12px"><h3>Your route · ${esc(route.destination)}</h3>${legsHtml(route)}
      ${route.estimated ? '<div class="note-line">Estimate – live times appear closer to departure.</div>' : ""}
      ${route.note ? `<div class="note-line">${esc(route.note)}</div>` : ""}</div>`;
  } else {
    left = `<div class="panel"><h3>Route</h3><div class="sub">${esc((route && route.reason) || "No route for this event.")}</div></div>`;
  }

  // Rain warning around event time
  let rain = "";
  if (data.weather.ok) {
    const hrs = data.weather.data.hourly || [];
    const near = hrs.reduce((best, h) => (!best || Math.abs(h.at - ev.start) < Math.abs(best.at - ev.start)) ? h : best, null);
    if (near && near.precip >= 40) rain = `<div class="rain">☔ ${near.precip}% chance of rain around then – bring an umbrella.</div>`;
  }
  const alerts = data.subway.ok ? data.subway.data.alerts.slice(0, 2).map((a) =>
    `<div class="alert">⚠ ${a.lines.map(esc).join(" ")}: ${esc(a.text)}</div>`).join("") : "";

  return `<div class="two-col"><div>${left}</div>
    <div><h1 style="font-size:28px">${esc(ev.title)}</h1>
      <div class="sub">${esc(evWhen(ev))}${ev.location ? " · 📍 " + esc(ev.location) : ""}</div>${rain}
      <div class="panel" style="margin-top:10px"><h3>Bring</h3>${bringList(ev)}</div>
      ${ev.description ? `<div class="panel" style="margin-top:10px"><h3>Notes</h3><div class="notes" style="font-size:18px">${esc(ev.description)}</div></div>` : ""}
      <div style="margin-top:10px">${alerts}</div></div></div>`;
}

// ---------------------------------------------------------------------
// Navigation
// ---------------------------------------------------------------------
function go(name, id) {
  view = { name, id: id || null, from: view.name === "event" ? view.from : view.name };
  draw();
}

/* Draw whatever screen we are on. */
function draw() {
  if (!data) return;
  const sheet = $("sheet"), body = $("sheet-body");
  if (view.name === "home") {
    sheet.hidden = true;
    renderHome();
    return;
  }
  renderHome();                              // keep home fresh underneath
  const keep = body.scrollTop;               // remember scroll position
  const makers = {
    weather: sheetWeather, calendar: sheetCalendar, subway: sheetSubway,
    bus: sheetBus, ready: sheetReady, event: () => sheetEvent(view.id),
  };
  body.innerHTML = (makers[view.name] || sheetCalendar)();
  body.scrollTop = keep;
  sheet.hidden = false;
}

// One click handler for the whole page ("event delegation"): we look at
// what was tapped and decide what to do. Much simpler than wiring up each
// button separately, and it keeps working when we redraw the HTML.
document.addEventListener("click", (e) => {
  const t = e.target;
  const goEl = t.closest("[data-go]");
  const evEl = t.closest("[data-event]");
  const chkEl = t.closest("[data-check]");
  if (chkEl) { checked[chkEl.dataset.check] = !checked[chkEl.dataset.check]; draw(); return; }
  if (evEl) { go("event", evEl.dataset.event); return; }
  if (goEl) { go(goEl.dataset.go); return; }
  if (t.closest("#ready-btn")) { view.name === "ready" ? go("home") : go("ready"); return; }
  if (t.closest("#back-btn")) {
    // Event details go back to the calendar list, everything else to home.
    (view.name === "event" && view.from === "calendar") ? go("calendar") : go("home");
  }
});
document.addEventListener("pointerdown", () => { lastTouch = Date.now(); });

// ---------------------------------------------------------------------
// The 1-second timer: clock, countdowns, night mode, idle-return
// ---------------------------------------------------------------------
function tick() {
  const now = new Date(Date.now() + skew * 1000);
  const z = tz();
  // 24-hour clock ("07:05", "18:40"). en-GB gives that layout; hourCycle
  // "h23" makes midnight show as 00:00 instead of 24:00.
  $("clock").textContent = new Intl.DateTimeFormat("en-GB", { timeZone: z, hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).format(now);
  $("date").textContent = new Intl.DateTimeFormat("en-US", { timeZone: z, weekday: "long", month: "long", day: "numeric" }).format(now);
  if (!data) return;

  // Refresh every countdown on the page.
  document.querySelectorAll("[data-at]").forEach((el) => {
    const at = Number(el.dataset.at);
    el.textContent = fmtLive(el.dataset.kind, at);
    if (el.dataset.kind === "leave-big") {
      const s = at - nowSec();
      el.classList.toggle("late", s < -60);
      el.classList.toggle("ok", s > 600);
    }
  });

  // Header button turns orange when it's nearly time to go.
  const btn = $("ready-btn"), t = data.trip;
  if (t && t.ok) {
    const s = t.leave_by - nowSec();
    const urgent = s < READY_WINDOW_SEC && s > -600;
    btn.classList.toggle("urgent", urgent);
    btn.textContent = urgent ? `🦊 Leave ${leaveText(t.leave_by)}` : "🦊 Getting ready";
  } else {
    btn.classList.remove("urgent");
    btn.textContent = "🦊 Getting ready";
  }

  // Status text (top right)
  const msgs = [];
  if (offline) msgs.push("Offline – showing old data");
  if (data.mock) msgs.push("MOCK DATA");
  $("status").textContent = msgs.join(" · ");

  // Night dimming: between night.start and night.end (may cross midnight).
  const parts = new Intl.DateTimeFormat("en-GB", { timeZone: z, hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).format(now);
  const toMin = (hhmm) => { const [h, m] = hhmm.split(":").map(Number); return h * 60 + m; };
  const cur = toMin(parts), a = toMin(data.night.start), b = toMin(data.night.end);
  const isNight = a < b ? (cur >= a && cur < b) : (cur >= a || cur < b);
  document.body.classList.toggle("night", isNight);

  // Go back to the home screen if nobody has touched it for a while.
  if (view.name !== "home" && Date.now() - lastTouch > IDLE_HOME_MS) go("home");
}

// ---------------------------------------------------------------------
// Fetching from the server
// ---------------------------------------------------------------------
async function poll() {
  try {
    const ctl = new AbortController();
    const timer = setTimeout(() => ctl.abort(), 10000);   // give up after 10 s
    const r = await fetch("/api/dashboard", { cache: "no-store", signal: ctl.signal });
    clearTimeout(timer);
    if (!r.ok) throw new Error("HTTP " + r.status);
    data = await r.json();
    skew = data.now - Date.now() / 1000;                  // sync to the server clock
    offline = false;
    draw();
  } catch (err) {
    offline = true;                                       // keep showing old data
    console.warn("poll failed:", err);
  }
}

$("card-weather").innerHTML = '<div class="err">Loading…</div>';
tick();
poll();
setInterval(poll, POLL_MS);
setInterval(tick, 1000);
