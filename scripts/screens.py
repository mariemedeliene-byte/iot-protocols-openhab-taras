"""Знімки сторінок openHAB (Main UI, Basic UI) через Chrome (Playwright).
Пароль адміністратора береться з локального secrets.json і на кадри не потрапляє
(знімки робляться після входу, форма логіну не фотографується)."""
import json
import os
import sys

from playwright.sync_api import sync_playwright

STAND = os.environ.get("PR3_STAND", "D:/tools/oh_pr3")
SEC = json.load(open(os.path.join(STAND, "secrets.json")))
OUT = sys.argv[1]
BASE = "http://127.0.0.1:8081"
os.makedirs(OUT, exist_ok=True)


def login(page):
    if page.locator("input[type=password]").count():
        page.locator("input[type=text], input[name=username], input:not([type])").first.fill("pr3")
        page.locator("input[type=password]").first.fill(SEC["OH_PW"])
        page.keyboard.press("Enter")
        page.wait_for_timeout(4000)


with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    ctx = b.new_context(viewport={"width": 1600, "height": 950}, locale="uk-UA", color_scheme="dark")
    page = ctx.new_page()
    page.goto(BASE + "/")
    page.wait_for_timeout(3000)
    login(page)
    skip = page.get_by_text("Пропустити налаштування")
    if skip.count():
        skip.first.click()
        page.wait_for_timeout(3000)

    def shot(url, name, wait=5000, full=False, scroll=None, tab=None):
        page.goto(BASE + url)
        page.wait_for_timeout(2500)
        login(page)
        if "settings" in url and page.url.rstrip("/") != (BASE + url).rstrip("/"):
            page.goto(BASE + url)
        page.wait_for_timeout(wait)
        if tab:
            page.get_by_text(tab, exact=True).first.click()
            page.wait_for_timeout(2500)
        if scroll:
            page.mouse.wheel(0, scroll)
            page.wait_for_timeout(1500)
        page.screenshot(path=os.path.join(OUT, name), full_page=full)
        print(name, page.url, flush=True)

    shot("/settings/things/", "oh_things.png", 6000)
    shot("/settings/items/", "oh_items.png", 6000)
    shot("/settings/things/http:url:api", "oh_thing_http.png", 6000, tab="Channels")
    shot("/settings/things/mqtt:topic:bleadapter:sensor", "oh_thing_ble.png", 6000, tab="Channels")
    shot("/settings/things/mqtt:topic:monitor:weather", "oh_thing_mqtt.png", 6000, tab="Channels")
    shot("/settings/rules/", "oh_rules.png", 6000)
    shot("/static/api/current.json", "http_current.png", 2000)
    shot("/static/api/devices.json", "http_devices.png", 2000)
    shot("/basicui/app?sitemap=pr3", "oh_sitemap.png", 9000, full=True)
    b.close()
