"""Safari Userscripts on a touch viewport. No external requests or model downloads."""

import hashlib
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

from ios.build import build, render

PAGE = """<!doctype html><html lang="cs"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<body><p id="one">Děkuji.</p><input value="Private">
<p hidden>Hidden</p><div contenteditable>Draft</div>
<p style="margin-top:1300px" id="later">Děkuji.</p></body></html>"""
SCRIPT = Path("work/ios/VltavaTranslate-iOS.user.js")
PACK = SCRIPT.with_name("Vltava.bin")
TICKET = "https://www.brnoid.cz/cs/koupit-jizdenku-brno/"
HOST = """window.store=new Map();
window.GM={
  async getValue(k,d){return store.has(k)?store.get(k):d},
  async setValue(k,v){store.set(k,v)},
  async deleteValue(k){store.delete(k)}
};"""


@pytest.fixture(scope="module")
def webkit():
    with sync_playwright() as pw:
        browser = pw.webkit.launch()
        yield browser
        browser.close()


@pytest.fixture
def page(webkit):
    p = webkit.new_page(
        viewport={"width": 375, "height": 667}, has_touch=True, is_mobile=True
    )
    errors = []
    p.on("pageerror", lambda _: errors.append("script error"))
    p.on(
        "console",
        lambda m: errors.append("console error") if m.type == "error" else None,
    )
    p.add_init_script(HOST)
    p.route(
        "https://example.cz/", lambda r: r.fulfill(content_type="text/html", body=PAGE)
    )
    p.goto("https://example.cz/")
    p.on(
        "request",
        lambda r: errors.append("network") if r.url.startswith("http") else None,
    )
    yield p
    p.context.close()
    assert not errors


def tap(page, label):
    page.get_by_role("button", name=label, exact=True).tap()


def install(page, script=None):
    # Userscripts runs the file inside a function in the content world.
    page.evaluate("src => Function('GM',src)(GM)", script or render("", {}))
    tap(page, "Vltava Translate")


def choose(page, path):
    with page.expect_file_chooser() as picker:
        tap(page, "Load offline pack")
    picker.value.set_files(path)


def test_mobile_bubble_drag_and_rotation(page):
    install(page)
    tap(page, "Close")
    trigger = page.get_by_role("button", name="Vltava Translate")
    pill = trigger.locator(".pill").bounding_box()
    assert pill and pill["width"] == 54 and pill["height"] == 31
    assert trigger.evaluate("b => getComputedStyle(b).touchAction") == "none"
    box = trigger.bounding_box()
    assert box["height"] >= 44
    # Playwright's touchscreen supports taps only. Drive the same pointer handlers
    # with a mouse on the touch viewport, then use a native tap at the new location.
    page.mouse.move(box["x"] + 20, box["y"] + 22)
    page.mouse.down()
    page.mouse.move(98, 330, steps=6)
    assert trigger.bounding_box()["x"] + 27 == pytest.approx(375 * 0.15, abs=1)
    page.mouse.up()
    assert trigger.bounding_box()["x"] == 10
    page.mouse.move(30, 330)
    page.mouse.down()
    page.mouse.move(2, 665, steps=6)
    page.mouse.up()
    expect(trigger).to_have_attribute("aria-expanded", "false")
    assert page.evaluate("window.scrollY") == 0
    assert page.evaluate("store.size") == 1
    tap(page, "Vltava Translate")
    panel = page.get_by_role("dialog")
    for width, height in [(375, 667), (844, 390), (320, 568)]:
        page.set_viewport_size({"width": width, "height": height})
        box = trigger.bounding_box()
        assert 0 < box["x"] < 20 and height - 70 < box["y"]
        assert box["y"] + box["height"] < height
        dialog = panel.bounding_box()
        assert 0 < dialog["x"] < dialog["x"] + dialog["width"] < width
        assert 0 < dialog["y"] < dialog["y"] + dialog["height"] < box["y"]
    tap(page, "English")
    expect(page.get_by_role("status")).to_contain_text("Vltava.bin")
    assert trigger.bounding_box() == box


@pytest.mark.parametrize(
    "width,height,scheme", [(320, 568, "light"), (844, 390, "dark")]
)
def test_touch_layout_and_rejected_file(page, width, height, scheme):
    page.set_viewport_size({"width": width, "height": height})
    page.emulate_media(color_scheme=scheme)
    install(page)
    panel = page.get_by_role("dialog")
    box = panel.bounding_box()
    assert box and 0 <= box["x"] < box["x"] + box["width"] <= width
    assert 0 <= box["y"] < box["y"] + box["height"] <= height
    assert panel.evaluate("e => e.scrollWidth <= e.clientWidth")
    assert page.get_by_role("button").evaluate_all(
        "buttons=>buttons.filter(b=>b.offsetHeight).every(b=>b.offsetHeight>=44)"
    )
    assert page.evaluate("store.size") == 0
    choose(
        page,
        {"name": "wrong.bin", "mimeType": "application/octet-stream", "buffer": b"bad"},
    )
    expect(page.get_by_role("status")).to_contain_text("Vltava.bin")
    assert page.evaluate("store.size") == 0
    page.screenshot(path=f"work/ios-{width}.png")


def test_integrity_before_storage(page):
    pack = {"size": 3, "sha": hashlib.sha256(b"abc").hexdigest()}
    install(page, render("", pack))
    choose(
        page,
        {
            "name": "Vltava.bin",
            "mimeType": "application/octet-stream",
            "buffer": b"xyz",
        },
    )
    expect(page.get_by_role("status")).to_contain_text("matching Vltava.bin")
    assert page.evaluate("store.size") == 0


def test_ticket_without_pack_and_original(webkit):
    page = webkit.new_page(has_touch=True)
    page.route(
        TICKET,
        lambda r: r.fulfill(
            content_type="text/html",
            body=PAGE.replace("Děkuji.", "Platnost od 12.06.2026"),
        ),
    )
    page.add_init_script(HOST)
    page.goto(TICKET)
    install(page)
    tap(page, "English")
    expect(page.locator("#one")).to_have_text("Valid from 12.06.2026")
    tap(page, "Original")
    expect(page.locator("#one")).to_have_text("Platnost od 12.06.2026")
    page.context.close()


def test_price_guard_matches_bridge(page):
    import bridge

    guard = Path("ios/guard.js").read_text()
    pairs = [
        ["Cena 1 200 Kč", "Price 1,200 CZK"],
        ["Cena 500 Kč", "Цена 500 рублей"],
        ["Cena 500 Kč", "Price 500"],
        ["Cena 5,50 korun", "Цена 5.50 крон"],
        ["Sleva 10 %", "Discount 10"],
        ["Rok 2026", "Year 2025"],
        ["Děkuji", ""],
    ]
    assert page.evaluate(
        "pairs=>{" + guard + ";return pairs.map(([a,b])=>safeTranslation(a,b))}", pairs
    ) == [bool(b.strip()) and bridge.safe_numbers(a, b) for a, b in pairs]


@pytest.mark.skipif(
    not Path("work/ios-assets/bergamot.tgz").exists(),
    reason="Run python ios/build.py first",
)
@pytest.mark.parametrize("worker", [True, False])
def test_offline_translation(page, worker):
    build()
    if worker:
        page.evaluate("""() => {
          window.responses = 0;
          window.Worker = class extends Worker {
            constructor(url) {
              super(url);
              this.addEventListener('message', e => {
                if (Array.isArray(e.data)) window.responses++;
              });
            }
          }
        }""")
    else:
        page.evaluate("""() => {
          window.Worker = undefined;
          const save = GM.setValue;
          GM.setValue = async (k,v) => {
            if (k.startsWith('offline:')) throw new Error('quota');
            await save(k,v);
          };
        }""")
    script = SCRIPT.read_text()
    install(page, script)
    choose(page, PACK)
    expect(page.get_by_role("status")).to_contain_text("Ready", timeout=60000)
    if not worker:
        expect(page.get_by_role("status")).to_contain_text("this tab only")
    one = page.locator("#one")
    tap(page, "Russian")
    tap(page, "Original")
    expect(one).to_have_text("Děkuji.")
    tap(page, "English")
    page.wait_for_function(
        "document.querySelector('#one').textContent.toLowerCase().includes('thank')",
        timeout=60000,
    )
    expect(page.locator("#later")).to_have_text("Děkuji.")
    expect(page.locator("[contenteditable]")).to_have_text("Draft")
    tap(page, "Russian")
    page.wait_for_function(
        "document.querySelector('#one').textContent.toLowerCase().includes('спасибо')",
        timeout=60000,
    )
    page.locator("#later").scroll_into_view_if_needed()
    page.wait_for_function(
        "document.querySelector('#later').textContent.toLowerCase().includes('спасибо')"
    )
    tap(page, "Original")
    expect(one).to_have_text("Děkuji.")
    expect(page.locator("#later")).to_have_text("Děkuji.")
    if worker:
        assert page.evaluate("responses") >= 2
    assert page.evaluate(
        "Array.from(store.values()).every(v=>!String(v).includes('Děkuji'))"
    )
    tap(page, "Manage offline pack")
    tap(page, "Remove offline pack")
    expect(page.get_by_role("button", name="Load offline pack")).to_be_visible()
    assert page.evaluate("store.size") <= 1


def test_storage_unavailable_at_startup(page):
    page.evaluate("""() => {
        GM.getValue = GM.setValue = GM.deleteValue = async () => {
            throw new Error('unavailable');
        };
    }""")
    page.set_default_timeout(2000)
    install(page)
    tap(page, "English")
    expect(page.get_by_role("status")).to_contain_text("Vltava.bin")
