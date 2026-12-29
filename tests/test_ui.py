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


def open_panel(page):
    button(page, "Vltava Translate").click()


def install(page):
    page.add_script_tag(path=str(SCRIPT))
    expect(button(page, "Vltava Translate")).to_be_visible()


def test_visibility_restore_and_switch(page):
    install(page)
    assert page.evaluate("requests.length") == 0
    open_panel(page)
    button(page, "Russian").click()
    expect(page.locator("#one")).to_have_text("ru Welcome")
    texts = page.evaluate("requests.flatMap(r=>r.texts)")
    assert texts.count("Welcome") == 1
    assert set(texts) == {"Ticket details", "Welcome", "Continue", "Offers"}
    page.locator("#action").click()
    expect(page.locator("#action")).to_have_attribute("data-ok", "1")
    button(page, "English").click()
    expect(page.locator("#one")).to_have_text("en Welcome")
    button(page, "Original").click()
    expect(page.locator("#one")).to_have_text("Welcome")
    count = page.evaluate("requests.length")
    button(page, "Russian").click()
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
    button(page, "English").click()
    expect(page.locator("#one")).to_have_text("en Welcome")


def test_cancel(page):
    page.evaluate("window.slow=true")
    install(page)
    open_panel(page)
    button(page, "Russian").click()
    page.wait_for_function("window.release !== undefined")
    button(page, "Original").click()
    page.evaluate("window.release()")
    expect(page.locator("#one")).to_have_text("Welcome")


def test_azure_failure(page):
    install(page)
    open_panel(page)
    page.evaluate("window.fail=true")
    button(page, "Azure").click()
    button(page, "Russian").click()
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
    open_panel(page)
    button(page, "Russian").click()
    expect(page.get_by_role("status")).to_contain_text("kept in Czech")
    expect(button(page, "Vltava Translate")).to_contain_text("!")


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
        button(page, "English").click()
        expect(page.locator("#one")).to_contain_text("Thank")
        button(page, "Russian").click()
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
    button(page, "English").click()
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
    button(page, "Russian").click()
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


def test_choose_permanent_local_ends_pause(page):
    page.evaluate(
        "Object.assign(localStorage,{auto:true,cloud:true,azureRetryAt:Date.now()+360000})"
    )
    install(page)
    open_panel(page)
    button(page, "On this Mac").click()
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
