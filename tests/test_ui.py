from pathlib import Path
from threading import Thread
from urllib.request import Request, urlopen

import pytest
from playwright.sync_api import expect, sync_playwright

import bridge

SCRIPT = Path("outputs/VltavaTranslate.user.js")
EXAMPLE = """<!doctype html><html lang="cs"><meta charset="utf-8">
<style>body{font:18px system-ui;margin:32px;background:#edf2f7;color:#233347}
@media (prefers-color-scheme:dark){body{background:#13151a;color:#ddd}}
h1{margin-top:110px} section{margin-top:1800px}</style>
<title>Test page</title>
<h1>Ticket details</h1><p id="one">Welcome</p><p id="copy">Welcome</p>
<button onclick="this.dataset.ok='1'" id="action">Continue</button>
<a href="#next">Offers</a>
<textarea>Private</textarea><input value="Private">
<p hidden>Hidden</p><p translate="no">Stay</p><div contenteditable>Draft</div>
<pre>Code</pre><div style="display:none">Secret</div><span lang="en">English</span>
<section>Below the fold</section></html>"""
HOST = r"""
window.requests=[];
window.GM={
  async getValue(key,d){return JSON.parse(localStorage.getItem(key)??JSON.stringify(d));},
  async setValue(key,value){localStorage.setItem(key,JSON.stringify(value));},
  xmlHttpRequest(options){
    const data=JSON.parse(options.data);
    if(options.url.endsWith('/languages')){
      const languages={en:{name:'English',nativeName:'English'},ru:{name:'Russian',nativeName:'\u0420\u0443\u0441\u0441\u043a\u0438\u0439'}};
      if(data.provider==='azure') Object.assign(languages,{de:{name:'German',nativeName:'Deutsch'},
        'zh-Hant':{name:'Chinese Traditional',nativeName:'Traditional Chinese'},
        fr:{name:'French',nativeName:'Fran\u00e7ais'}});
      options.onload({status:200,responseText:JSON.stringify({languages:data.provider==='azure' && window.catalog || languages,preferred:window.prefs||['ru','en']})});
      return;
    }
    if(options.url.endsWith('/quota')){
      (window.probes??=[]).push(data);
      const error=window.probeError;
      const reply=()=>options.onload({status:error?429:200,responseText:JSON.stringify(error?{error}:{available:true})});
      if(window.holdProbe) window.finishProbe=reply; else reply();
      return;
    }
    window.requests.push(data);
    if(window.real) return window.transport(options.data).then(r=>options.onload({status:200,responseText:r}));
    const answer=window.fail && data.provider==='azure'?{error:window.fail===true?'azure_limit':window.fail}:{translations:data.texts.map(t=>data.target+' '+t)};
    const reply=()=>options.onload({status:answer.error?429:200,responseText:JSON.stringify(answer)});
    if(window.slow) window.release=reply; else reply();
  }
};
"""


@pytest.fixture(scope="module")
def webkit():
    with sync_playwright() as pw:
        browser = pw.webkit.launch()
        yield browser
        browser.close()


@pytest.fixture
def page(webkit):
    p = webkit.new_page()
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.on(
        "console", lambda msg: errors.append(msg.text) if msg.type == "error" else None
    )
    p.route(
        "https://example.test/**",
        lambda r: r.fulfill(content_type="text/html", body=EXAMPLE),
    )
    p.add_init_script(HOST)
    p.goto("https://example.test/")
    yield p
    p.context.close()
    assert not errors


def button(page, name):
    return page.get_by_role("button", name=name, exact=True)


def choose_target(page, name):
    button(page, "Choose language").click()
    button(page, name).click()


def open_panel(page):
    button(page, "Vltava Translate").click()


def install(page):
    page.add_script_tag(path=str(SCRIPT))
    expect(button(page, "Vltava Translate")).to_be_visible()


def drag_bubble(page, x, y):
    bubble = button(page, "Vltava Translate")
    bubble.hover()
    page.mouse.down()
    page.mouse.move(x, y, steps=6)
    page.mouse.up()
    return bubble.bounding_box()


def test_drag_bubble_and_restore_position(page):
    install(page)
    trigger = button(page, "Vltava Translate")
    before = trigger.bounding_box()
    assert before["width"] == 48 and before["height"] == 25
    moved = drag_bubble(page, 180, 400)
    assert moved["x"] == 14
    assert moved["y"] == pytest.approx(387.5, abs=1)
    expect(trigger).to_have_attribute("aria-expanded", "false")
    assert page.evaluate("requests.length") == 0
    page.reload()
    install(page)
    assert trigger.bounding_box() == pytest.approx(moved, abs=1)
    open_panel(page)
    choose_target(page, "Russian")
    expect(trigger).to_have_text("RU")
    choose_target(page, "English")
    expect(trigger).to_have_text("EN")
    assert trigger.bounding_box() == pytest.approx(moved, abs=1)


@pytest.mark.parametrize(
    "start,inside,axis,limit,dock",
    [
        ((100, 360), (320, 360), "x", 168, 14),
        ((1180, 360), (960, 360), "x", 1064, 1218),
        ((640, 70), (640, 180), "y", 95.5, 14),
        ((640, 650), (640, 540), "y", 599.5, 681),
    ],
)
def test_perimeter_drag(page, start, inside, axis, limit, dock):
    install(page)
    trigger = button(page, "Vltava Translate")
    trigger.hover()
    page.mouse.down()
    page.mouse.move(*start, steps=5)
    offset = 24 if axis == "x" else 12.5
    assert trigger.bounding_box()[axis] + offset == pytest.approx(
        start[axis == "y"], abs=1
    )
    page.mouse.move(*inside, steps=5)
    assert trigger.bounding_box()[axis] == pytest.approx(limit, abs=1)
    page.mouse.move(*start)
    page.mouse.up()
    assert trigger.bounding_box()[axis] == dock
    expect(trigger).to_have_attribute("aria-expanded", "false")


def test_drag_switches_edges_only_inside_their_band(page):
    install(page)
    trigger = button(page, "Vltava Translate")
    trigger.hover()
    page.mouse.down()
    for x, y in [(1200, 360), (1190, 70), (640, 70), (170, 130)]:
        page.mouse.move(x, y, steps=4)
        box = trigger.bounding_box()
        assert box["x"] + 24 == pytest.approx(x, abs=1)
        assert box["y"] + 12.5 == pytest.approx(y, abs=1)
    page.mouse.up()
    assert trigger.bounding_box()["x"] == 14


def test_legacy_position_docks(page):
    page.evaluate("localStorage.setItem('bubblePosition', JSON.stringify({x:.9,y:.5}))")
    install(page)
    assert button(page, "Vltava Translate").bounding_box()["x"] == 1218


def test_drag_open_panel_to_edges_and_resize(page):
    install(page)
    open_panel(page)
    trigger = button(page, "Vltava Translate")
    panel = page.get_by_role("dialog")
    for x, y in [(1, 719), (1279, 1), (1279, 719)]:
        moved = drag_bubble(page, x, y)
        expect(panel).to_be_visible()
        box = panel.bounding_box()
        assert 0 < box["x"] < box["x"] + box["width"] < 1280
        assert 0 < box["y"] < box["y"] + box["height"] < 720
        if y > 360:
            assert box["y"] + box["height"] < moved["y"]
        else:
            assert box["y"] > moved["y"] + moved["height"]
    page.set_viewport_size({"width": 320, "height": 360})
    for control in (trigger, panel):
        box = control.bounding_box()
        assert 0 < box["x"] < box["x"] + box["width"] < 320
        assert 0 < box["y"] < box["y"] + box["height"] < 360
    page.keyboard.press("Escape")
    expect(panel).to_be_hidden()
    trigger.press("Enter")
    expect(panel).to_be_visible()


def test_small_pointer_motion_still_clicks(page):
    install(page)
    trigger = button(page, "Vltava Translate")
    before = trigger.bounding_box()
    after = drag_bubble(page, before["x"] + 26, before["y"] + 14)
    assert before == after
    expect(page.get_by_role("dialog")).to_be_visible()
    assert page.evaluate("localStorage.length") == 0


def test_visibility_restore_and_switch(page):
    install(page)
    assert page.evaluate("requests.length") == 0
    open_panel(page)
    choose_target(page, "Russian")
    expect(page.locator("#one")).to_have_text("ru Welcome")
    texts = page.evaluate("requests.flatMap(r=>r.texts)")
    assert texts.count("Welcome") == 1
    assert set(texts) == {"Ticket details", "Welcome", "Continue", "Offers"}
    page.locator("#action").click()
    expect(page.locator("#action")).to_have_attribute("data-ok", "1")
    choose_target(page, "English")
    expect(page.locator("#one")).to_have_text("en Welcome")
    button(page, "Original").click()
    expect(page.locator("#one")).to_have_text("Welcome")
    count = page.evaluate("requests.length")
    choose_target(page, "Russian")
    expect(page.locator("#one")).to_have_text("ru Welcome")
    assert page.evaluate("requests.length") == count
    page.evaluate("document.querySelector('#one').textContent='New price'")
    expect(page.locator("#one")).to_have_text("ru New price")
    page.locator("body > section").scroll_into_view_if_needed()
    expect(page.locator("body > section")).to_have_text("ru Below the fold")
    button(page, "Original").click()
    expect(page.locator("#one")).to_have_text("New price")
    expect(page.locator("body > section")).to_have_text("Below the fold")


def test_auto_and_site(page):
    install(page)
    open_panel(page)
    page.get_by_label("Always translate Czech").check()
    expect(page.locator("#one")).to_have_text("ru Welcome")
    page.reload()
    install(page)
    expect(page.locator("#one")).to_have_text("ru Welcome")
    open_panel(page)
    page.get_by_label("Never on this site").check()
    expect(page.locator("#one")).to_have_text("Welcome")
    page.reload()
    install(page)
    open_panel(page)
    expect(page.get_by_label("Never on this site")).to_be_checked()
    assert page.evaluate("requests.length") == 0
    choose_target(page, "English")
    expect(page.locator("#one")).to_have_text("en Welcome")


def test_cancel(page):
    page.evaluate("window.slow=true")
    install(page)
    open_panel(page)
    choose_target(page, "Russian")
    page.wait_for_function("window.release !== undefined")
    button(page, "Original").click()
    page.evaluate("window.release()")
    expect(page.locator("#one")).to_have_text("Welcome")


def test_azure_failure(page):
    install(page)
    open_panel(page)
    page.evaluate("window.fail=true")
    button(page, "Azure").click()
    choose_target(page, "Russian")
    expect(page.get_by_text("Azure quota used up", exact=True)).to_be_visible()
    assert page.evaluate("requests.every(r=>r.provider==='azure')")


def test_azure_is_opt_in(page):
    install(page)
    open_panel(page)
    button(page, "Azure").click()
    assert page.evaluate("requests.length") == 0
    page.get_by_label("Use Azure across sites").check()
    page.reload()
    install(page)
    open_panel(page)
    expect(button(page, "Azure")).to_have_attribute("aria-pressed", "true")
    cloud = page.get_by_label("Use Azure across sites")
    button(page, "On this Mac").click()
    expect(button(page, "On this Mac")).to_have_attribute("aria-pressed", "true")
    assert page.evaluate("localStorage.cloud") == "true"
    button(page, "Azure").click()
    expect(cloud).to_be_checked()
    button(page, "On this Mac").click()
    page.reload()
    install(page)
    open_panel(page)
    expect(button(page, "Azure")).to_have_attribute("aria-pressed", "true")
    expect(cloud).to_be_checked()
    cloud.uncheck()
    button(page, "On this Mac").click()
    button(page, "Azure").click()
    expect(cloud).not_to_be_checked()
    button(page, "On this Mac").click()
    page.reload()
    install(page)
    open_panel(page)
    expect(button(page, "On this Mac")).to_have_attribute("aria-pressed", "true")


def test_wrong_language(page):
    page.evaluate("document.documentElement.lang='de'")
    page.add_script_tag(path=str(SCRIPT))
    expect(button(page, "Vltava Translate")).to_have_count(0)


def test_preserved_warning(page):
    page.evaluate("""() => {window.GM.xmlHttpRequest = o => {
    o.onload({status:200,responseText:JSON.stringify({translations:JSON.parse(o.data).texts,preserved:[0]})})}}""")
    install(page)
    before = button(page, "Vltava Translate").bounding_box()
    open_panel(page)
    choose_target(page, "Russian")
    expect(page.get_by_role("status")).to_contain_text("kept in Czech")
    expect(button(page, "Vltava Translate")).to_contain_text("!")
    expect(page.locator("#badge")).to_have_text("RU")
    assert button(page, "Vltava Translate").bounding_box() == before


def test_bridge_integration(page):
    server = bridge.make_server(0)
    t = Thread(target=server.serve_forever, daemon=True)
    t.start()

    def transport(body):
        req = Request(
            f"http://127.0.0.1:{server.server_port}/translate",
            data=body.encode(),
            headers={"Content-Type": "application/json", "X-Czech-Pages": "1"},
        )
        with urlopen(req, timeout=12) as res:
            return res.read().decode()

    try:
        page.expose_function("transport", transport)
        page.evaluate(
            r"window.real=true;document.body.innerHTML='<p id=one>D\u011bkuji.</p>'"
        )
        install(page)
        open_panel(page)
        choose_target(page, "English")
        expect(page.locator("#one")).to_contain_text("Thank")
        choose_target(page, "Russian")
        page.wait_for_function(
            r"/[\u0400-\u04ff]/.test(document.querySelector('#one').textContent)"
        )
        button(page, "Original").click()
        expect(page.locator("#one")).to_have_text("D\u011bkuji.")
    finally:
        server.shutdown()
        server.server_close()
        bridge.stop_worker()


@pytest.mark.parametrize(
    "width,scheme", [(1280, "light"), (390, "light"), (1280, "dark"), (390, "dark")]
)
def test_screens(page, width, scheme):
    page.set_viewport_size({"width": width, "height": 780})
    page.emulate_media(color_scheme=scheme)
    install(page)
    open_panel(page)
    panel = page.get_by_role("dialog")
    box = panel.bounding_box()
    assert box and 0 <= box["x"] < box["x"] + box["width"] <= width
    page.screenshot(path=f"work/{width}-{scheme}.png")


def quota_prompt(page, cloud=True):
    page.evaluate("window.fail='azure_limit'")
    install(page)
    open_panel(page)
    button(page, "Azure").click()
    if cloud:
        page.get_by_label("Use Azure across sites").check()
    choose_target(page, "English")
    expect(button(page, "Use Mac temporarily")).to_be_visible(timeout=1200)
    assert page.evaluate("requests.map(r=>r.provider)") == ["azure"]


def test_quota_consent_and_global_pause(page):
    quota_prompt(page)
    button(page, "Use Mac temporarily").click()
    expect(page.locator("#one")).to_have_text("en Welcome")
    assert page.evaluate("requests.map(r=>r.provider)") == ["azure", "local"]
    assert page.evaluate("JSON.parse(localStorage.cloud)") is True
    assert page.evaluate("Number(localStorage.azureRetryAt||0)-Date.now()") > 86_390_000
    page.get_by_label("Always translate Czech").check()
    page.reload()
    install(page)
    expect(page.locator("#one")).to_have_text("en Welcome")
    assert page.evaluate("requests.map(r=>r.provider)") == ["local"]
    assert not page.evaluate("window.probes")
    open_panel(page)
    button(page, "Original").click()
    expect(page.locator("#one")).to_have_text("Welcome")
    page.get_by_label("Never on this site").check()
    page.evaluate("localStorage.azureRetryAt='1'")
    page.reload()
    install(page)
    page.wait_for_timeout(120)
    assert not page.evaluate("window.probes || requests.length")


def test_decline_keeps_original(page):
    quota_prompt(page)
    button(page, "Keep original").click()
    expect(button(page, "Original")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#one")).to_have_text("Welcome")
    assert not page.evaluate("Number(localStorage.azureRetryAt||0)")
    assert page.evaluate("requests.length") == 1


def test_manual_check_preserves_one_page_opt_in(page):
    quota_prompt(page, False)
    button(page, "Use Mac temporarily").click()
    expect(page.locator("#one")).to_have_text("en Welcome")
    page.evaluate("window.probeError='azure_limit'")
    button(page, "Check now").click()
    expect(page.get_by_role("status")).to_contain_text("still")
    expect(page.locator("#one")).to_have_text("en Welcome")
    assert page.evaluate("requests.length") == 2
    page.evaluate("window.probeError=null;window.fail=false")
    button(page, "Check now").click()
    page.wait_for_function("requests.length===3")
    assert page.evaluate("probes") == [{"manual": True}] * 2
    assert page.evaluate("requests.at(-1).provider") == "azure"
    assert not page.evaluate("Number(localStorage.azureRetryAt||0)")
    page.reload()
    install(page)
    open_panel(page)
    expect(button(page, "On this Mac")).to_have_attribute("aria-pressed", "true")


@pytest.mark.parametrize(
    "reason", ["azure_limit", "azure_auth", "azure_busy", "azure_error", None]
)
def test_daily_check(page, reason):
    page.evaluate(
        """error=>{
        window.probeError=error;
        Object.assign(localStorage,{auto:true,cloud:true,azureRetryAt:1});
    }""",
        reason,
    )
    install(page)
    expect(page.locator("#one")).to_have_text("ru Welcome")
    assert page.evaluate("window.probes") == [{"manual": False}]
    assert page.evaluate("requests.map(r=>r.provider)") == [
        "local" if reason else "azure"
    ]
    if reason:
        assert page.evaluate("Number(localStorage.azureRetryAt||0)>Date.now()")
        page.locator("body > section").scroll_into_view_if_needed()
        expect(page.locator("body > section")).to_have_text("ru Below the fold")
        assert page.evaluate("probes.length") == 1
    else:
        assert not page.evaluate("Number(localStorage.azureRetryAt||0)")


def test_late_probe_cannot_translate_restored_page(page):
    page.evaluate(
        "Object.assign(localStorage,{auto:true,cloud:true,azureRetryAt:1});window.holdProbe=true"
    )
    install(page)
    page.wait_for_function("!!window.finishProbe", timeout=1200)
    open_panel(page)
    button(page, "Original").click()
    page.evaluate("finishProbe()")
    page.wait_for_timeout(120)
    assert not page.evaluate("requests.length")
    expect(page.locator("#one")).to_have_text("Welcome")


@pytest.mark.parametrize("code", ["azure_busy", "azure_auth", "azure_error"])
def test_other_failures_never_pause(page, code):
    page.evaluate("code=>window.fail=code", code)
    install(page)
    open_panel(page)
    button(page, "Azure").click()
    choose_target(page, "Russian")
    expect(button(page, "Vltava Translate")).to_have_text("!")
    expect(button(page, "Use Mac temporarily")).not_to_be_visible()
    if code == "azure_busy":
        expect(page.get_by_role("status")).to_contain_text("Too many requests")
    assert not page.evaluate("Number(localStorage.azureRetryAt||0)")


def test_existing_tab_sees_pause_and_recovery(page):
    page.evaluate("Object.assign(localStorage,{auto:true,cloud:true})")
    install(page)
    expect(page.locator("#one")).to_have_text("ru Welcome")
    page.evaluate("localStorage.azureRetryAt=Date.now()+86000000")
    page.locator("body > section").scroll_into_view_if_needed()
    expect(page.locator("body > section")).to_have_text("ru Below the fold")
    assert page.evaluate("requests.at(-1).provider") == "local"
    page.evaluate(
        "localStorage.azureRetryAt=0;document.querySelector('section').textContent='Updated'"
    )
    expect(page.locator("body > section")).to_have_text("ru Updated")
    assert page.evaluate("requests.at(-1).provider") == "azure"


@pytest.mark.parametrize(
    "width,scheme", [(1280, "light"), (390, "light"), (1280, "dark"), (390, "dark")]
)
def test_quota_screens(page, width, scheme):
    page.set_viewport_size({"width": width, "height": 780})
    page.emulate_media(color_scheme=scheme)
    quota_prompt(page)
    for state in ("quota", "paused"):
        if state == "paused":
            button(page, "Use Mac temporarily").click()
            expect(page.locator("#one")).to_have_text("en Welcome")
        panel = page.get_by_role("dialog")
        box = panel.bounding_box()
        assert box and 0 <= box["x"] < box["x"] + box["width"] <= width
        assert panel.evaluate(
            "e=>e.scrollWidth<=e.clientWidth && e.scrollHeight<=e.clientHeight"
        )
        page.screenshot(path=f"work/{state}-{width}-{scheme}.png")


def test_daily_probe_does_not_expand_one_page_consent(page):
    # A previous page requested temporary local mode without permanent Azure opt-in.
    page.evaluate("Object.assign(localStorage,{auto:true,cloud:false,azureRetryAt:1})")
    install(page)
    expect(page.locator("#one")).to_have_text("ru Welcome")
    assert page.evaluate("window.probes") == [{"manual": False}]
    assert page.evaluate("requests.map(r=>r.provider)") == ["local"]
    assert not page.evaluate("Number(localStorage.azureRetryAt||0)")
    assert page.evaluate("localStorage.cloud") == "false"


def test_explicit_opt_out_ends_pause(page):
    page.evaluate(
        "Object.assign(localStorage,{auto:true,cloud:true,azureRetryAt:Date.now()+360000})"
    )
    install(page)
    open_panel(page)
    button(page, "On this Mac").click()
    assert page.evaluate("localStorage.cloud") == "true"
    assert page.evaluate("Number(localStorage.azureRetryAt)>Date.now()")
    page.get_by_label("Use Azure across sites").uncheck()
    expect(button(page, "Check now")).not_to_be_visible(timeout=1200)
    assert page.evaluate("localStorage.cloud") == "false"
    assert not page.evaluate("Number(localStorage.azureRetryAt||0)")
    page.reload()
    install(page)
    expect(page.locator("#one")).to_have_text("ru Welcome")
    assert page.evaluate("requests.map(r=>r.provider)") == ["local"]
    assert not page.evaluate("window.probes")


def test_existing_tab_respects_disabled_cloud_preference(page):
    page.evaluate(
        "Object.assign(localStorage,{auto:true,cloud:true,azureRetryAt:Date.now()+360000})"
    )
    install(page)
    expect(page.locator("#one")).to_have_text("ru Welcome")
    page.evaluate("Object.assign(localStorage,{cloud:false,azureRetryAt:0})")
    page.locator("body > section").scroll_into_view_if_needed()
    expect(page.locator("body > section")).to_have_text("ru Below the fold")
    assert page.evaluate("requests.map(r=>r.provider)") == ["local", "local"]


@pytest.mark.parametrize("provider", ["local", "azure"])
def test_brno_ticket(page, provider):
    notice = (
        "M\xe1te aktu\xe1ln\u011b platnou j\xedzdenku \u201eZ\xe1kladn\xed, m\u011bs\xed\u010dn\xed, z\xf3ny 230 + 231\u201d "
        "od 2. 4. 2031 08:04:02 do 30. 4. 2031 23:59:59 na nosi\u010di \u010d. 7."
    )
    html = f"""<!doctype html><html lang="cs"><meta charset="utf-8"><body>
    <div id="notice">{notice}<br><button>Koupit navazuj\xedc\xed j\xedzdenku</button>
    <label>Platnost od: <input value="01.05.2031"></label></div>
    <h2>1. Nosi\u010d j\xedzdenek</h2>
    <label id="card"><input type="radio">Nosi\u010d \u010d. 7 - <i>Mobiln\xed</i> ****5555</label>
    <em>m\xe1 j\xedzdenku platnou od 02.04.2031</em>
    <div id="split">M\xe1te aktu\xe1ln\u011b platnou j\xedzdenku <b>\u201eZ\xe1kladn\xed, m\u011bs\xed\u010dn\xed, z\xf3ny 101 + 102\u201c</b>
    od <span>02.04.2031</span> do <span>01.05.2031</span> na nosi\u010di \u010d. 4.</div>
    <p>Unrelated text</p></body></html>"""
    page.route(
        "https://www.brnoid.cz/**",
        lambda r: r.fulfill(content_type="text/html", body=html),
    )
    page.goto("https://www.brnoid.cz/cs/koupit-jizdenku-brno")
    original = page.locator("#notice").inner_text()
    install(page)
    open_panel(page)
    if provider == "azure":
        button(page, "Azure").click()
    for lang, intro, zones, medium, valid in [
        (
            "Russian",
            "\u0423 \u0432\u0430\u0441 \u0435\u0441\u0442\u044c \u0434\u0435\u0439\u0441\u0442\u0432\u0443\u044e\u0449\u0438\u0439 \u043f\u0440\u043e\u0435\u0437\u0434\u043d\u043e\u0439",
            "\u0437\u043e\u043d\u044b",
            "\u041d\u043e\u0441\u0438\u0442\u0435\u043b\u044c",
            "\u0434\u0435\u0439\u0441\u0442\u0432\u0443\u0435\u0442 \u0441",
        ),
        ("English", "You have a valid pass", "zones", "Ticket medium", "valid from"),
    ]:
        choose_target(page, lang)
        expect(page.locator("#notice")).to_contain_text(intro)
        expect(page.locator("#notice")).to_contain_text(zones + " 230 + 231")
        for value in ("2. 4. 2031 08:04:02", "30. 4. 2031 23:59:59", "7."):
            expect(page.locator("#notice")).to_contain_text(value)
        expect(page.locator("h2")).to_have_text("1. " + medium)
        serial = "\u2116 7" if lang == "Russian" else "No. 7"
        expect(page.locator("#card")).to_contain_text(medium + " " + serial)
        expect(page.locator("#notice")).to_contain_text(serial + ".")
        expect(page.locator("#card")).to_contain_text("****5555")
        expect(page.locator("em")).to_contain_text(valid + " 02.04.2031")
        expect(page.locator("#split")).to_contain_text(intro)
        expect(page.locator("#split")).to_contain_text(zones + " 101 + 102")
        expect(page.locator("#notice input")).to_have_value("01.05.2031")
        expect(button(page, "Vltava Translate")).not_to_contain_text("!")
        expect(page.locator("body > p")).to_have_text(
            ("ru" if lang == "Russian" else "en") + " Unrelated text"
        )
    page.locator("em").evaluate(
        "(el) => el.textContent = 'm\xe1 j\xedzdenku platnou od 17. 5. 2032'"
    )
    expect(page.locator("em")).to_contain_text("valid from 17. 5. 2032")
    assert page.evaluate(
        "requests.every(r => r.texts.every(t => t === 'Unrelated text'))"
    )
    assert page.evaluate("requests.map(r => r.provider)") == [provider, provider]
    button(page, "Original").click()
    assert page.locator("#notice").inner_text() == original
    expect(page.locator("em")).to_have_text("m\xe1 j\xedzdenku platnou od 17. 5. 2032")


def test_brno_terms_are_site_specific(page):
    page.evaluate("document.body.innerHTML='<p>Nosi\u010d \u010d. 7</p>'")
    install(page)
    open_panel(page)
    choose_target(page, "English")
    expect(page.locator("body > p")).to_have_text("en Nosi\u010d \u010d. 7")


def test_brno_unknown_ticket_text_keeps_number_guard(page):
    original = "Nosi\u010d \u010d. 8, 25 CZK"
    page.route(
        "https://brnoid.cz/**",
        lambda r: r.fulfill(
            content_type="text/html",
            body=f'<html lang="cs"><meta charset="utf-8"><p id="fare">{original}</p>',
        ),
    )
    page.goto("https://brnoid.cz/cs/koupit-jizdenku-brno/")
    page.evaluate("""() => {
      const request = window.GM.xmlHttpRequest;
      window.GM.xmlHttpRequest = o => {
      if (o.url.endsWith('/languages')) return request(o);
      const data = JSON.parse(o.data);
      window.requests.push(data);
      o.onload({status:200,responseText:JSON.stringify({translations:data.texts,preserved:[0]})});
    }}""")
    install(page)
    open_panel(page)
    choose_target(page, "Russian")
    expect(button(page, "Vltava Translate")).to_contain_text("!")
    assert page.evaluate("requests[0].texts") == [original]
    expect(page.locator("#fare")).to_have_text(original)


@pytest.mark.parametrize(
    "width,scheme", [(1280, "light"), (390, "dark"), (390, "light"), (1280, "dark")]
)
def test_language_picker(page, width, scheme):
    page.set_viewport_size({"width": width, "height": 780})
    page.emulate_media(color_scheme=scheme)
    page.evaluate("window.prefs=['en','ru']")
    install(page)
    open_panel(page)
    picker = button(page, "Choose language")
    expect(picker).to_contain_text("English")
    picker.click()
    expect(button(page, "German")).to_have_count(0)
    page.keyboard.press("Escape")
    button(page, "Azure").click()
    picker.click()
    items = page.locator("#languages button")
    expect(items).to_have_count(5)
    assert items.evaluate_all("els=>els.map(e=>e.getAttribute('aria-label'))") == [
        "English",
        "Russian",
        "Chinese Traditional",
        "French",
        "German",
    ]
    expect(items.first).to_contain_text("\U0001f1fa\U0001f1f8")
    page.screenshot(path=f"work/picker-{width}-{scheme}.png")
    page.get_by_placeholder("Search languages").fill("deutsch")
    expect(items).to_have_count(1)
    button(page, "German").click()
    expect(page.locator("#one")).to_have_text("de Welcome")
    button(page, "On this Mac").click()
    expect(page.locator("#one")).to_have_text("en Welcome")
    button(page, "Azure").click()
    expect(page.locator("#one")).to_have_text("de Welcome")
    page.get_by_label("Use Azure across sites").check()
    page.get_by_label("Always translate Czech").check()
    page.reload()
    install(page)
    expect(page.locator("#one")).to_have_text("de Welcome")
    open_panel(page)
    choose_target(page, "Chinese Traditional")
    expect(page.locator("#one")).to_have_text("zh-Hant Welcome")
    expect(page.locator("#badge")).to_have_text("ZH")
    assert page.evaluate(
        "requests.every(r=>r.provider!=='local'||['ru','en'].includes(r.target))"
    )


def test_cloud_only_quota_recovery(page):
    install(page)
    open_panel(page)
    button(page, "Azure").click()
    page.evaluate("window.fail=true")
    choose_target(page, "German")
    button(page, "Use Mac temporarily").click()
    expect(page.locator("#one")).to_have_text("ru Welcome")
    page.evaluate("window.fail=false")
    button(page, "Check now").click()
    expect(page.locator("#one")).to_have_text("de Welcome")


def test_existing_language_migration(page):
    page.evaluate(
        """Object.assign(localStorage,{target:JSON.stringify('en'),auto:true,cloud:true})"""
    )
    install(page)
    expect(page.locator("#one")).to_have_text("en Welcome")


def test_full_catalog_search_and_ticket(page):
    page.route(
        "https://brnoid.cz/**",
        lambda r: r.fulfill(
            content_type="text/html",
            body='<!doctype html><html lang="cs"><meta charset="utf-8"><body><p id="one">Platnost od</p></body></html>',
        ),
    )
    page.goto("https://brnoid.cz/cs/koupit-jizdenku-brno/")
    page.evaluate("d=>{window.catalog=d;window.prefs=['en','ru'];}", bridge.BUNDLED)
    install(page)
    open_panel(page)
    button(page, "Azure").click()
    button(page, "Choose language").click()
    items = page.locator("#languages button")
    expect(items).to_have_count(len(bridge.BUNDLED))
    page.screenshot(path="work/catalog.png")
    search = page.get_by_placeholder("Search languages")
    search.fill("zh-hant")
    expect(items).to_have_count(1)
    search.press("Enter")
    expect(page.locator("#one")).to_have_text("zh-Hant Platnost od")
    assert page.evaluate("requests.at(-1).target") == "zh-Hant"


def test_first_preferred_target_and_switching(page):
    page.evaluate(
        "window.prefs=['de','en','ru'];localStorage.cloud=true;localStorage.auto=true"
    )
    install(page)
    expect(page.locator("#one")).to_have_text("de Welcome")
    open_panel(page)
    button(page, "On this Mac").click()
    expect(page.locator("#one")).to_have_text("en Welcome")
    choose_target(page, "Russian")
    button(page, "Azure").click()
    expect(page.locator("#one")).to_have_text("de Welcome")
    button(page, "On this Mac").click()
    expect(page.locator("#one")).to_have_text("ru Welcome")


def test_language_across_hosts(page):
    # Simulate extension storage shared by origins in this tab.
    page.evaluate("window.prefs=['en','ru']")
    install(page)
    open_panel(page)
    button(page, "Azure").click()
    choose_target(page, "German")
    page.get_by_label("Use Azure across sites").check()
    page.get_by_label("Always translate Czech").check()
    saved = page.evaluate("({...localStorage})")
    page.route(
        "https://second.test/**",
        lambda r: r.fulfill(content_type="text/html", body=EXAMPLE),
    )
    page.goto("https://second.test/")
    page.evaluate("data=>Object.assign(localStorage,data)", saved)
    install(page)
    expect(page.locator("#one")).to_have_text("de Welcome")
    open_panel(page)
    button(page, "On this Mac").click()
    expect(page.get_by_role("status")).to_contain_text("English and Russian only")
    page.wait_for_function("requests.at(-1).provider === 'local'")
    assert page.evaluate("requests.at(-1).target") in ("en", "ru")
