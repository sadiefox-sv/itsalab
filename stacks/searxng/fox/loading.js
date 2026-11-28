/* FoXNG loading screen: shows a fox animation while waiting for results. */
(function () {
  "use strict";
  var form = document.getElementById("search");
  if (!form) return;

  // build the overlay once
  var o = document.createElement("div");
  o.id = "fox-loading";
  o.setAttribute("aria-hidden", "true");
  o.innerHTML =
    '<div class="fox-loading-box">' +
    '<img id="fox-loading-img" alt="" src="' + (window.FOX_LOADING_SRC || "") + '">' +
    '<div class="fox-paw-trail"><i></i><i></i><i></i><i></i></div>' +
    '<p id="fox-loading-text"></p>' +
    '</div>';
  document.body.appendChild(o);

  // if loading.gif does not exist (yet), show the little paw trail instead
  var img = document.getElementById("fox-loading-img");
  img.addEventListener("error", function () { o.classList.add("nogif"); });
  img.addEventListener("load", function () { o.classList.remove("nogif"); });

  var timer = null;
  var NORMAL = ["sniffing around for results\u2026 \uD83D\uDC3E", "following the scent trail\u2026 \uD83D\uDC3E", "digging through the web\u2026 \uD83E\uDD8A"];
  var SECURITY = ["\uD83E\uDD8A sniffing for CVEs\u2026", "\uD83E\uDD8A digging through the vuln burrow\u2026", "\uD83E\uDD8A tracking open ports\u2026", "\uD83E\uDD8A following the paw prints of scanners\u2026"];
  function show() {
    // pick a random line; security-flavored if security search is on
    var sec = typeof window.foxSecurityActive === "function" && window.foxSecurityActive();
    var lines = sec ? SECURITY : NORMAL;
    document.getElementById("fox-loading-text").textContent = lines[Math.floor(Math.random() * lines.length)];
    o.classList.add("show");
  }
  function hide() { clearTimeout(timer); o.classList.remove("show"); }

  // wait 200ms first, so very fast searches don't flash the screen
  form.addEventListener("submit", function () { clearTimeout(timer); timer = setTimeout(show, 200); });

  // coming back with the browser Back button: make sure it is gone
  window.addEventListener("pageshow", hide);
})();
