"""Opt-in public page smoke checks using a fresh WebKit context. Local route only."""

import json
from urllib.parse import urlparse

import pytest
from playwright.sync_api import expect, sync_playwright
from test_ui import HOST, SCRIPT, button, choose_target, open_panel

import bridge


@pytest.mark.parametrize(
    "address",
    [
        "https://pid.cz/jizdne-a-tarif/",
        "https://portal.gov.cz/sluzby-vs/ohlaseni-zmeny-mista-trvaleho-pobytu-S605",
        "https://www.alza.cz/levne-macbook-air/18900519.htm",
    ],
)
def test_public(address):
    n = []

    def translate(raw):
        payload = json.loads(raw)
        assert payload["provider"] == "local"
        assert len(n) < 20
        n.append(len(payload["texts"]))
        return json.dumps(bridge.translate(payload))

    with sync_playwright() as pw:
        browser = pw.webkit.launch()
        p = browser.new_page(viewport={"width": 1280, "height": 780})
        p.set_default_timeout(10000)
        try:
            response = p.goto(address, wait_until="domcontentloaded", timeout=14000)
            assert response and response.status == 200
            assert urlparse(p.url).hostname == urlparse(address).hostname
            p.expose_function("transport", translate)
            p.evaluate(HOST + "\nwindow.real=true;")
            p.evaluate(SCRIPT.read_text())
            open_panel(p)
            assert not n
            count = (
                r"() => (document.body.innerText.match(/[\u0400-\u04ff]/g)||[]).length"
            )
            original = p.evaluate(count)
            choose_target(p, "Russian")
            p.wait_for_function(f"() => ({count})() > {original} + 5")
            print(urlparse(address).hostname, "first local batches", sum(n), "texts")
            button(p, "Original").click()
            expect(button(p, "Original")).to_have_attribute("aria-pressed", "true")
            p.wait_for_function(f"() => ({count})() <= {original}")
        finally:
            browser.close()
            bridge.stop_worker()
