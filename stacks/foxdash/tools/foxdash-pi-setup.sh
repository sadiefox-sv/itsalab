#!/usr/bin/env bash
# =====================================================================
# foxdash-pi-setup.sh
#
# One-shot setup for the "foxdash" touchscreen: turns a fresh
# Raspberry Pi OS Lite (64-bit) install on a Pi Zero 2 W into a kiosk
# that shows ONE web page full screen and nothing else.
#
# HOW TO USE IT
#   1. Flash "Raspberry Pi OS Lite (64-bit)" with Raspberry Pi Imager.
#      In the Imager's customisation screen set: hostname foxdash,
#      your user, your SSH public key, and your WiFi.
#   2. Boot the Pi, ssh in, copy this file over, then run:
#          sudo DASH_URL="http://your-backend:8080/" bash foxdash-pi-setup.sh
#      (If you leave DASH_URL off, it shows a local test page that
#      proves the screen and touch work. Use that for the first run.)
#   3. Reboot. The Pi should come up straight into the kiosk.
#
# It is safe to run more than once: every step checks whether it has
# already been done before changing anything.
#
# WHY THIS DESIGN: the Zero 2 W only has 512MB of RAM, so it does no
# real work. A server on your homelab gathers the weather, calendar and
# transit data and serves the page; the Pi only has to display it.
# =====================================================================

# ---------------------------------------------------------------
# Safety switches for the whole script:
#   -e  stop immediately if any command fails (so we never carry on
#       half-configured)
#   -u  treat use of an undefined variable as an error (catches typos)
#   -o pipefail  a failure anywhere in a pipeline counts as a failure
# ---------------------------------------------------------------
set -euo pipefail

# ---------------------------------------------------------------
# SETTINGS - the only part you normally need to touch.
# Each one can also be overridden from the command line, like
#   sudo DASH_URL="http://docker-host:8080/" bash foxdash-pi-setup.sh
# The ${NAME:-default} form means "use $NAME if it was provided,
# otherwise use the default after the dash".
# ---------------------------------------------------------------

# The page the kiosk shows. The default is a local test page that this
# script creates further down.
DASH_URL="${DASH_URL:-file:///opt/foxdash/test.html}"

# The user account that runs the kiosk. Defaults to whoever ran sudo,
# which is the account you made in the Imager.
KIOSK_USER="${KIOSK_USER:-${SUDO_USER:-}}"

# The screen's native resolution. 1024x600 is the 7" panel.
SCREEN_MODE="${SCREEN_MODE:-1024x600@60}"

# ---------------------------------------------------------------
# Pre-flight checks
# ---------------------------------------------------------------

# This script edits system files and installs packages, so it must run
# as root. "id -u" prints the numeric user id; root is always 0.
if [ "$(id -u)" -ne 0 ]; then
    echo "Please run this with sudo." >&2
    exit 1
fi

# We need to know which user account the kiosk should run as. If the
# script was run directly as root (not through sudo) we cannot guess.
if [ -z "$KIOSK_USER" ] || [ "$KIOSK_USER" = "root" ]; then
    echo "Could not work out which user should run the kiosk." >&2
    echo "Run with:  sudo KIOSK_USER=<your-username> bash $0" >&2
    exit 1
fi

# Make sure that account actually exists ("id" fails if it does not).
id "$KIOSK_USER" >/dev/null

echo "==> Kiosk user : $KIOSK_USER"
echo "==> Page       : $DASH_URL"
echo "==> Screen mode: $SCREEN_MODE"

# ---------------------------------------------------------------
# STEP 1: Install the software.
#   cage      - a tiny Wayland "compositor" whose only job is to show
#               one application full screen. Far lighter than a full
#               desktop, which matters with 512MB of RAM.
#   chromium  - the browser that displays the dashboard page.
#   zram-tools- compressed swap held in RAM, so the Pi has some
#               breathing room without wearing out the SD card.
#   fonts-noto-color-emoji - so weather/transit emoji draw properly.
# ---------------------------------------------------------------
echo "==> Installing packages (this can take a few minutes)"
export DEBIAN_FRONTEND=noninteractive   # never stop to ask questions
apt-get update

# The browser package is called "chromium" on newer Raspberry Pi OS
# releases and "chromium-browser" on older ones. Pick whichever the
# package list knows about. ("apt-cache show" succeeds only if the
# package exists.)
if apt-cache show chromium >/dev/null 2>&1; then
    CHROMIUM_PKG="chromium"
else
    CHROMIUM_PKG="chromium-browser"
fi

apt-get install -y --no-install-recommends \
    cage "$CHROMIUM_PKG" zram-tools fonts-noto-color-emoji

# Work out the command that starts the browser, for the service below.
# "command -v" prints the full path of a program if it is installed.
CHROMIUM_BIN="$(command -v chromium || command -v chromium-browser)"

# ---------------------------------------------------------------
# STEP 2: Set the screen resolution.
#
# IMPORTANT: current Raspberry Pi OS uses the "KMS" video driver, which
# IGNORES the old config.txt lines (hdmi_group, hdmi_mode, hdmi_cvt)
# that older guides - and an earlier message of mine - tell you to use.
# With KMS the resolution is set on the kernel command line instead,
# using video=<connector>:<width>x<height>@<refresh>.
#
# cmdline.txt must stay ONE single line, so we append to the end of
# that line with sed instead of adding a new line. The grep check makes
# this step safe to run twice.
# ---------------------------------------------------------------
CMDLINE=/boot/firmware/cmdline.txt
[ -f "$CMDLINE" ] || CMDLINE=/boot/cmdline.txt   # older layout

if ! grep -q "video=HDMI-A-1" "$CMDLINE"; then
    echo "==> Setting screen mode in $CMDLINE"
    sed -i "1 s|\$| video=HDMI-A-1:${SCREEN_MODE}|" "$CMDLINE"
else
    echo "==> Screen mode already set in $CMDLINE (leaving it alone)"
fi

# ---------------------------------------------------------------
# STEP 3: Swap in RAM (zram).
# Raspberry Pi OS may also set up a swap FILE on the SD card, which
# wears the card. We turn that off if it exists and use zram instead.
# "|| true" means "do not stop the script if this particular command
# fails" - it fails harmlessly on systems without that service.
# ---------------------------------------------------------------
systemctl disable --now dphys-swapfile 2>/dev/null || true

# Configure zram: use zstd compression and let it use half the RAM as
# a compressed swap area.
cat > /etc/default/zramswap <<'EOF'
ALGO=zstd
PERCENT=50
EOF
systemctl enable --now zramswap 2>/dev/null || systemctl restart zramswap || true

# ---------------------------------------------------------------
# STEP 4: A local test page.
# Shows the time and a counter that goes up when you tap the screen,
# so you can confirm the display AND touch work before the real
# dashboard exists. It needs no internet.
# ---------------------------------------------------------------
mkdir -p /opt/foxdash
cat > /opt/foxdash/test.html <<'EOF'
<!doctype html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  /* Fill the whole screen with a dark background. */
  html, body { margin: 0; height: 100%; background: #101418; color: #e8eef2;
               font-family: sans-serif; }
  body { display: flex; flex-direction: column; align-items: center;
         justify-content: center; text-align: center; }
  h1 { font-size: 64px; margin: 0 0 12px; }
  #clock { font-size: 96px; font-variant-numeric: tabular-nums; }
  #taps  { font-size: 40px; margin-top: 24px; color: #7fd1ae; }
  small  { margin-top: 24px; font-size: 22px; color: #8a97a0; }
</style>
</head>
<body>
  <h1>foxdash online</h1>
  <div id="clock">--:--:--</div>
  <div id="taps">Tap the screen to test touch</div>
  <small>1024 x 600 &middot; waiting for the dashboard backend</small>
<script>
  // Update the clock every second.
  function tick() {
    document.getElementById('clock').textContent =
      new Date().toLocaleTimeString();
  }
  tick();
  setInterval(tick, 1000);

  // Count taps. "pointerdown" fires for touch, mouse and pen alike.
  var taps = 0;
  document.addEventListener('pointerdown', function (e) {
    taps += 1;
    document.getElementById('taps').textContent =
      'Touch works! Taps: ' + taps +
      '  (last at x=' + Math.round(e.clientX) +
      ', y=' + Math.round(e.clientY) + ')';
  });
</script>
</body>
</html>
EOF

# ---------------------------------------------------------------
# STEP 5: The kiosk service.
# A "systemd service" is how Linux starts programs at boot and
# restarts them if they crash. This one starts cage, and cage starts
# Chromium full screen.
#
# Notes on the lines below:
#   PAMName=login / TTYPath    - give the service a proper login
#       session on the first console, which cage needs to get access
#       to the screen and the touch input.
#   XDG_RUNTIME_DIR            - a per-user scratch folder that Wayland
#       programs require. 'id -u' gives the numeric user id.
#   Restart=always             - if Chromium ever crashes, start again.
#
# Chromium flags:
#   --kiosk                full screen, no window controls
#   --noerrdialogs, --disable-infobars   no pop-up error bars
#   --ozone-platform=wayland   talk to cage directly
#   --disable-pinch / --overscroll-history-navigation=0
#       stop accidental pinch-zoom and swipe-back on the touchscreen
#   --check-for-update-interval  (huge) never nag about updates
# ---------------------------------------------------------------
KIOSK_UID="$(id -u "$KIOSK_USER")"

cat > /etc/systemd/system/foxdash-kiosk.service <<EOF
[Unit]
Description=foxdash kiosk (cage + Chromium)
After=systemd-user-sessions.service network-online.target
Wants=network-online.target
# Conflicts= tells systemd that the normal text login on the first
# console and this kiosk cannot both own it, so the kiosk wins.
Conflicts=getty@tty1.service

[Service]
User=${KIOSK_USER}
PAMName=login
TTYPath=/dev/tty1
TTYReset=yes
TTYVHangup=yes
TTYVTDisallocate=yes
StandardInput=tty
StandardOutput=journal
Environment=XDG_RUNTIME_DIR=/run/user/${KIOSK_UID}
ExecStart=/usr/bin/cage -s -- ${CHROMIUM_BIN} \\
    --kiosk --noerrdialogs --disable-infobars \\
    --ozone-platform=wayland \\
    --disable-pinch --overscroll-history-navigation=0 \\
    --check-for-update-interval=31536000 \\
    ${DASH_URL}
Restart=always
RestartSec=3

[Install]
WantedBy=graphical.target
EOF

# The kiosk takes over the first console, so stop the normal text login
# from also trying to use it.
systemctl disable getty@tty1.service 2>/dev/null || true

# Make the machine boot to the graphical target (where our service
# lives) instead of the plain text console, then enable the service.
systemctl set-default graphical.target
systemctl daemon-reload
systemctl enable foxdash-kiosk.service

# The kiosk user needs to be allowed to use the screen and input
# devices. "video" and "input" and "render" are the Linux groups that
# grant that. "usermod -aG" ADDS groups without removing existing ones.
usermod -aG video,input,render "$KIOSK_USER"

echo
echo "==> Done. Reboot to start the kiosk:  sudo reboot"
echo "    Afterwards: 'journalctl -u foxdash-kiosk -f' shows its log."
