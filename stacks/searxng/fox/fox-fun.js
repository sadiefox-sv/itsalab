/* FoXNG fun stuff: ear-tilt while typing, boop, seasonal outfits.
   Plain JS, no libraries. Each part checks that the element exists first,
   so it is safe to load on every page. */
(function () {
  "use strict";

  /* ---------- 1. corner fox tilts its head while you type ---------- */
  var q = document.getElementById("q");
  var corner = document.getElementById("search_logo");
  if (q && corner) {
    var flip = false, t = null;
    q.addEventListener("input", function () {
      flip = !flip;                                   // alternate left / right tilt
      corner.classList.remove("tilt-l", "tilt-r");
      void corner.offsetWidth;                        // restart the CSS animation
      corner.classList.add(flip ? "tilt-l" : "tilt-r");
      clearTimeout(t);
      t = setTimeout(function () { corner.classList.remove("tilt-l", "tilt-r"); }, 700);
    });
  }

  /* ---------- everything below only exists on the home page ---------- */
  var stage = document.getElementById("fox-stage");
  if (!stage) return;

  /* ---------- 2. seasonal outfits ---------- */
  var OUTFITS = {
    // red Santa hat with a fluffy white brim and pom-pom
    santa: '<svg class="outfit santa" viewBox="0 0 120 100"><path d="M10 80 C 20 30 55 5 95 20 C 85 28 80 45 82 80Z" fill="#e64553"/><ellipse cx="55" cy="82" rx="52" ry="13" fill="#fff"/><circle cx="97" cy="20" r="11" fill="#fff"/></svg>',
    // little orange pumpkin with a carved face, sits on the fox's hand
    pumpkin: '<svg class="outfit pumpkin" viewBox="0 0 80 70"><ellipse cx="22" cy="40" rx="18" ry="24" fill="#e8721c"/><ellipse cx="58" cy="40" rx="18" ry="24" fill="#e8721c"/><ellipse cx="40" cy="40" rx="20" ry="26" fill="#f58a2c"/><path d="M36 14 C 36 6 42 4 46 2 L 48 8 C 44 9 42 12 42 16Z" fill="#40a02b"/><path d="M26 33 l8 8 h-16z M54 33 l8 8 h-16z" fill="#1e1e2e"/><path d="M24 52 q16 14 32 0 l-5 -3 l-4 4 l-4 -4 l-4 4 l-4 -4 l-4 4 z" fill="#1e1e2e"/></svg>',
    // cozy striped scarf around the neck with a hanging end
    scarf: '<svg class="outfit scarf" viewBox="0 0 140 80"><path d="M6 14 C 40 40 100 40 134 14 L 134 36 C 100 62 40 62 6 36Z" fill="#cba6f7"/><path d="M30 24 l0 22 M60 31 l0 22 M90 31 l0 22 M115 24 l0 22" stroke="#f5c2e7" stroke-width="7"/><path d="M96 46 l22 0 l4 32 l-26 0Z" fill="#cba6f7"/><path d="M98 58 h22 M99 68 h22" stroke="#f5c2e7" stroke-width="6"/></svg>',
    // tiny black beanie with a neon-green hacker stripe
    defcon: '<svg class="outfit defcon" viewBox="0 0 100 70"><path d="M8 55 C 8 10 92 10 92 55Z" fill="#11111b"/><rect x="4" y="50" width="92" height="16" rx="6" fill="#181825"/><rect x="4" y="56" width="92" height="4" fill="#a6e3a1"/><circle cx="50" cy="8" r="6" fill="#a6e3a1"/></svg>'
  };

  // which outfits for today's date?  (month is 1-12)
  function outfitsFor(d) {
    var m = d.getMonth() + 1, day = d.getDate(), list = [];
    if (m === 10) list.push("pumpkin");                                  // October
    if (m === 12) list.push("santa");                                    // December
    if ((m === 11 && day >= 15) || m === 12 || m <= 2) list.push("scarf"); // mid-Nov to Feb
    if (m === 8 && day <= 12) list.push("defcon");                       // early August
    return list;
  }

  // preview any outfit with  /?outfit=santa,scarf   (or ?outfit=none)
  var forced = null;
  try { forced = new URLSearchParams(location.search).get("outfit"); } catch (e) {}
  var wear = forced !== null ? (forced === "none" ? [] : forced.split(",")) : outfitsFor(new Date());
  var box = document.getElementById("fox-outfits");
  wear.forEach(function (name) { if (OUTFITS[name]) box.insertAdjacentHTML("beforeend", OUTFITS[name]); });

  /* ---------- 3. boop the nose: squeak + hearts + tail wag ---------- */
  var audio = null;
  function squeak() {
    try {
      audio = audio || new (window.AudioContext || window.webkitAudioContext)();
      var now = audio.currentTime;
      [[700, 1700, 0], [1100, 2300, 0.11]].forEach(function (c) {
        var o = audio.createOscillator(), g = audio.createGain();
        o.type = "sine";
        o.frequency.setValueAtTime(c[0], now + c[2]);
        o.frequency.exponentialRampToValueAtTime(c[1], now + c[2] + 0.09);
        g.gain.setValueAtTime(0.0001, now + c[2]);
        g.gain.exponentialRampToValueAtTime(0.18, now + c[2] + 0.02);
        g.gain.exponentialRampToValueAtTime(0.0001, now + c[2] + 0.1);
        o.connect(g); g.connect(audio.destination);
        o.start(now + c[2]); o.stop(now + c[2] + 0.12);
      });
    } catch (e) { /* no audio available: silently skip */ }
  }

  var nose = document.getElementById("fox-nose");
  var hearts = document.getElementById("fox-hearts");
  nose.addEventListener("click", function () {
    squeak();
    stage.classList.remove("booped"); void stage.offsetWidth; stage.classList.add("booped");
    for (var i = 0; i < 3; i++) {
      var h = document.createElement("span");
      h.className = "heart"; h.textContent = ["❤️", "🧡", "💛"][i % 3];
      h.style.setProperty("--dx", (Math.random() * 60 - 40) + "px");
      h.style.animationDelay = (i * 0.12) + "s";
      hearts.appendChild(h);
      (function (el) { setTimeout(function () { el.remove(); }, 1600); })(h);
    }
    stage.classList.add("wag"); setTimeout(function () { stage.classList.remove("wag"); }, 900);
  });
})();
