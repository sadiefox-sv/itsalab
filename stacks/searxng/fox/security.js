/* FoXNG security picker: chips to choose which security sites to search.
   Plain JS, no libraries. See the separate explanation for what each part does. */
(function () {
  "use strict";

  // ---- the list of security engines (name must match settings.yml exactly) ----
  var ENGINES = [
    ["shodan internetdb", "Shodan InternetDB", false, "🌐"],
    ["shodan cvedb", "Shodan CVEDB", false, "🐛"],
    ["national vulnerability database", "NVD", false, "📚"],
    ["crt.sh", "crt.sh", false, "🔐"],
    ["urlscan", "urlscan", false, "🔗"],
    ["greynoise", "GreyNoise", false, "📡"],
    ["shodan", "Shodan", true, "🛰️"],
    ["censys", "Censys", true, "🔭"],
    ["virustotal", "VirusTotal", true, "🦠"]
  ];
  var KEY_ENGINES = "fox_sec_engines"; // remembers which chips are on
  var KEY_MODE = "fox_sec_mode";       // remembers the home-page toggle

  function load(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function save(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }

  var form = document.getElementById("search");
  var header = document.getElementById("search_header");
  if (!form || !header) return;

  var isHome = !!document.getElementById("main_index");

  // Is the Security tab the active one on a results page?
  function securityTabActive() {
    if (isHome) return false;
    return !!(
      document.querySelector('button.category_button.selected[name="category_security"]') ||
      document.querySelector("#checkbox_security:checked") ||
      document.querySelector('input[type="hidden"][name="category_security"]')
    );
  }

  // chips currently switched on (default = all of them)
  var saved = load(KEY_ENGINES);
  var on = saved ? JSON.parse(saved) : ENGINES.map(function (e) { return e[0]; });

  // ---- build the panel ----
  var panel = document.createElement("div");
  panel.id = "fox-sec";

  var toggle = null;
  if (isHome) {
    toggle = document.createElement("button");
    toggle.type = "button";
    toggle.id = "fox-sec-toggle";
    panel.appendChild(toggle);
  }

  var chipsBox = document.createElement("div");
  chipsBox.id = "fox-sec-chips";
  panel.appendChild(chipsBox);

  function makeChip(e) {
    var b = document.createElement("button");
    b.type = "button";
    b.className = "fox-chip";
    b.textContent = e[3] + " " + e[1] + (e[2] ? " \uD83D\uDD11" : "");
    b.title = e[2] ? "Needs an API key in settings.yml" : "Free, no key needed";
    b.setAttribute("data-engine", e[0]);
    b.addEventListener("click", function () {
      var i = on.indexOf(e[0]);
      if (i >= 0) on.splice(i, 1); else on.push(e[0]);
      save(KEY_ENGINES, JSON.stringify(on));
      paint();
    });
    return b;
  }
  ENGINES.forEach(function (e) { chipsBox.appendChild(makeChip(e)); });

  function makeLink(text, fn) {
    var b = document.createElement("button");
    b.type = "button"; b.className = "fox-chip fox-chip-link"; b.textContent = text;
    b.addEventListener("click", function () { fn(); save(KEY_ENGINES, JSON.stringify(on)); paint(); });
    chipsBox.appendChild(b);
  }
  makeLink("all", function () { on = ENGINES.map(function (e) { return e[0]; }); });
  makeLink("none", function () { on = []; });

  function modeOn() { return isHome ? load(KEY_MODE) === "1" : securityTabActive(); }

  function paint() {
    var chips = chipsBox.querySelectorAll("[data-engine]");
    for (var i = 0; i < chips.length; i++) {
      var name = chips[i].getAttribute("data-engine");
      chips[i].classList.toggle("on", on.indexOf(name) >= 0);
    }
    if (toggle) {
      toggle.textContent = modeOn() ? "🛡️ Security search: ON" : "🛡️ Security search: off";
      toggle.classList.toggle("on", modeOn());
    }
    panel.style.display = modeOn() || isHome ? "" : "none";
    chipsBox.style.display = modeOn() ? "" : "none";
  }

  if (toggle) toggle.addEventListener("click", function () {
    save(KEY_MODE, modeOn() ? "0" : "1"); paint();
  });

  // let loading.js ask "is security mode on?" so it can say security-flavored things
  window.foxSecurityActive = modeOn;

  header.parentNode.insertBefore(panel, header.nextSibling);
  paint();

  // ---- on submit: turn the chosen chips into the "engines" form field ----
  form.addEventListener("submit", function (ev) {
    if (!modeOn()) return;                       // not in security mode: do nothing
    var s = ev.submitter;                        // clicking a different tab? let it go
    if (s && s.name && s.name.indexOf("category_") === 0 && s.id !== "send_search") return;

    ev.preventDefault();
    // remove every category field so only our choice is used
    var old = form.querySelectorAll('input[name^="category_"], input[name="categories"], input[name="engines"]');
    for (var i = 0; i < old.length; i++) old[i].parentNode.removeChild(old[i]);
    var boxes = form.querySelectorAll('input[type="checkbox"][name^="category_"]');
    for (var j = 0; j < boxes.length; j++) boxes[j].disabled = true;

    var add = document.createElement("input");
    add.type = "hidden";
    var chosen = on.length && on.length < ENGINES.length;
    if (chosen) { add.name = "engines"; add.value = on.join(","); }
    else { add.name = "category_security"; add.value = "1"; }
    form.appendChild(add);
    form.submit();                               // submit() skips the submitter button
  });
})();
