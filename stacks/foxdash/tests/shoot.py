"""Take screenshots of every screen at the real panel size (1024x600)."""
from playwright.sync_api import sync_playwright
import sys
base = "http://localhost:8099/"
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1024, "height": 600})
    msgs = []
    pg.on("console", lambda m: msgs.append(m.text))
    pg.on("pageerror", lambda e: msgs.append("PAGEERROR " + str(e)))
    pg.goto(base); pg.wait_for_timeout(1500)
    pg.screenshot(path="shots/1_home.png")
    for name, sel in [("2_weather", "#card-weather"), ("3_calendar", "#card-calendar"),
                      ("5_subway", "#card-subway"), ("6_bus", "#card-bus")]:
        pg.click(sel); pg.wait_for_timeout(400)
        pg.screenshot(path=f"shots/{name}.png")
        if name == "3_calendar":
            pg.click(".list-row"); pg.wait_for_timeout(300)
            pg.screenshot(path="shots/4_event.png")
        pg.click("#back-btn"); pg.wait_for_timeout(200)
        if pg.is_visible("#sheet"): pg.click("#back-btn"); pg.wait_for_timeout(200)
    pg.click("#ready-btn"); pg.wait_for_timeout(400)
    pg.screenshot(path="shots/7_ready.png")
    print("console:", msgs)
    b.close()
