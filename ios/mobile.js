// ==UserScript==
// @name          Vltava Translate for iOS
// @namespace     local.czechpages.ios
// @version       1.3.1
// @description   Read Czech sites offline in Russian or English on iPhone and iPad.
// @match         https://*/*
// @noframes
// @inject-into   content
// @run-at        document-end
// @grant         GM.getValue
// @grant         GM.setValue
// @grant         GM.deleteValue
// ==/UserScript==

(async () => {
  'use strict';
  const isCzech = /^cs(?:-|$)/i.test(document.documentElement.lang.trim());
  if (window !== window.top || !document.body || location.protocol !== 'https:' ||
      (!isCzech && !location.hostname.endsWith('.cz')) ||
      document.getElementById('czech-pages-host')) return;

  const pack = /* PACK */;
  const prefix = 'offline:' + pack.sha + ':';
  const siteKey = 'skip:' + location.hostname;
  async function preference(key, fallback) {
    try { return await GM.getValue(key, fallback); }
    catch { return fallback; }
  }
  const [target, auto, skip, installed] = await Promise.all([
    preference('target','ru'), preference('auto',false), preference(siteKey,false),
    preference(prefix+'ready',false)
  ]);
  let preferred = target === 'en' ? 'en' : 'ru';
  let ready = installed, sessionPack, saving = false, managing = false;
  let mode = '', error = '', note = '', busy = false;
  let epoch = 0, processed = 0, preserved = 0, timer, activeRequest;

  const host = document.createElement('div');
  host.id = 'czech-pages-host';
  host.style.cssText = 'all:initial!important;display:block!important;position:fixed!important;top:calc(10px + env(safe-area-inset-top))!important;right:calc(10px + env(safe-area-inset-right))!important;z-index:2147483647!important;direction:ltr!important;';
  const root = host.attachShadow({mode:'open'});
  root.innerHTML = `
    <style>
      * {box-sizing:border-box}
      [hidden] {display:none!important}
      .shell {--paper:white;--ink:#17243a;--sub:#516079;--blue:#1655bc;--tint:#edf3ff;--line:#dce4ef;--warn:#a43b09;
        color-scheme:light;font:15px/1.35 -apple-system,system-ui,sans-serif;color:var(--ink);text-align:left}
      @media(prefers-color-scheme:dark) {
        .shell {color-scheme:dark;--paper:#20252f;--ink:#eef3ff;--sub:#bbc6dc;--blue:#97beff;--tint:#2a3953;--line:#424d5f;--warn:#ffbe90}
      }
      button,label {min-height:44px;display:flex;align-items:center;gap:8px;cursor:pointer;touch-action:manipulation}
      button {font:inherit;font-weight:600;justify-content:center;appearance:none;border:0;border-radius:12px;
        margin:0;padding:0 6px;background:none;color:var(--blue)}
      #trigger,aside {background:var(--paper);box-shadow:0 4px 20px #0f24412b;border:1px solid var(--line)}
      #trigger {padding:0 13px;border-radius:24px}
      svg {width:21px;height:21px;fill:none;stroke:currentColor;stroke-width:1.75;stroke-linecap:round;stroke-linejoin:round}
      aside {position:absolute;right:0;top:52px;padding:8px 14px 14px;border-radius:20px;
        width:min(340px,calc(100vw - 20px - env(safe-area-inset-left) - env(safe-area-inset-right)));
        max-height:calc(100dvh - 74px - env(safe-area-inset-top) - env(safe-area-inset-bottom));overflow:auto;overscroll-behavior:contain}
      header {display:flex;align-items:center;justify-content:space-between;font-size:17px;font-weight:650}
      #close {width:44px;margin-right:-8px;color:var(--sub)}
      .modes {display:grid;grid-template-columns:repeat(3,1fr);gap:3px;background:var(--tint);padding:3px;border-radius:14px;margin:6px 0}
      .modes button {font-size:14px;color:var(--sub)}
      .modes button[aria-pressed=true] {background:var(--paper);box-shadow:0 1px 5px #13274e1c;color:var(--blue)}
      input {width:20px;height:20px;accent-color:var(--blue);margin:0 3px}
      footer {border-top:1px solid var(--line);margin-top:5px;padding-top:12px;color:var(--sub);font-size:14px}
      footer.warn {color:var(--warn)}
      #pack {width:100%;margin-top:10px;font-size:14px;background:var(--tint)}
      #pack.manage {background:none;color:var(--sub);margin-top:4px}
      #pack.remove {color:var(--warn)}
      #pack:disabled {opacity:.6}
    </style>
    <div class="shell" lang="en" translate="no">
      <button id="trigger" aria-label="Vltava Translate" aria-expanded="false">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 5h12M8 2v3M5 8c1 3 3 5 6 7M12 5c-1 6-5 10-10 12M12 21l5-12 5 12M14 17h6"/></svg>
        <span id="badge">CS</span>
      </button>
      <aside role="dialog" aria-label="Translate Czech" hidden>
        <header>Vltava Translate<button id="close" aria-label="Close">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M6 18L18 6"/></svg>
        </button></header>
        <div class="modes">
          <button data-target="">Original</button><button data-target="ru">Russian</button><button data-target="en">English</button>
        </div>
        <label><input id="auto" type="checkbox">Always translate Czech</label>
        <label><input id="skip" type="checkbox">Never on this site</label>
        <footer role="status" aria-live="polite"></footer>
        <button id="pack"></button>
      </aside>
    </div>`;
  const $ = sel => root.querySelector(sel);
  $('#auto').checked = auto;
  $('#skip').checked = skip;
  document.documentElement.append(host);

  function panel(open) {
    if (managing) {
      managing = false;
      show();
    }
    $('aside').hidden = !open;
    $('#trigger').setAttribute('aria-expanded',String(open));
  }
  $('#trigger').onclick = () => panel($('aside').hidden);
  $('#close').onclick = () => panel(false);
  document.addEventListener('pointerdown', e => { if (e.target !== host) panel(false); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape') panel(false); });
  function show() {
    root.querySelectorAll('[data-target]').forEach(b => {
      b.setAttribute('aria-pressed',String(mode === b.dataset.target));
      b.disabled = saving;
    });
    $('#auto').disabled = $('#skip').disabled = $('#pack').disabled = saving;
    $('#badge').textContent = error ? '!' : busy ? '…' : (mode || 'cs').toUpperCase() + (preserved ? ' !' : '');
    $('#pack').className = managing ? 'remove' : ready ? 'manage' : '';
    $('#pack').textContent = managing ? 'Remove offline pack' : ready ? 'Manage offline pack' : 'Load offline pack';
    $('footer').className = error || preserved ? 'warn' : '';
    $('footer').textContent = error || note || (managing ?
      'Removing the pack restores the original page. You can load Vltava.bin again later.' : busy ? 'Translating on this device…' :
      mode ? processed + ' translated.' + (preserved ? ' ' + preserved + ' kept in Czech. Check numbers and prices.' : '') :
      ready ? (sessionPack ? 'Ready for this tab only. Storage is full or unavailable.' : 'Ready offline. Choose a language.') :
      'Choose Vltava.bin from Files to set up offline translation.');
  }

  /* ENGINE */
  /* GUARD */

  // Userscripts stores JSON. Keep messages small and publish the ready flag last.
  const chunkSize = 384 * 1024;
  async function verify(bytes) {
    const hash = new Uint8Array(await crypto.subtle.digest('SHA-256',bytes));
    const hex = Array.from(hash, b => b.toString(16).padStart(2,'0')).join('');
    if (hex !== pack.sha) throw new Error('pack');
    return bytes;
  }
  async function forget() {
    await GM.deleteValue(prefix+'ready');
    for (let i=0; i<pack.size; i+=chunkSize) await GM.deleteValue(prefix+i);
  }
  async function save(bytes) {
    for (let i=0; i<pack.size; i+=chunkSize) {
      const chunk = bytes.subarray(i,i+chunkSize);
      let text = '';
      for (let j=0; j<chunk.length; j+=8192)
        text += String.fromCharCode(...chunk.subarray(j,j+8192));
      await GM.setValue(prefix+i,btoa(text));
      note = 'Saving offline pack… ' + Math.floor(100*(i+chunk.length)/pack.size) + '%';
      show();
    }
    await GM.setValue(prefix+'ready',true);
  }
  async function readPack(signal) {
    if (sessionPack) return sessionPack;
    if (!ready) throw new Error('pack');
    const data = new Uint8Array(pack.size);
    try {
      for (let i=0; i<pack.size; i+=chunkSize) {
        if (signal.aborted) throw new Error('cancelled');
        const text = atob(await GM.getValue(prefix+i,''));
        if (text.length !== Math.min(chunkSize,pack.size-i)) throw new Error('pack');
        for (let j=0; j<text.length; j++) data[i+j] = text.charCodeAt(j);
      }
      return await verify(data);
    } catch { throw new Error('pack'); }
  }

  async function updatePack(file) {
    if (saving) return;
    const resume = file ? mode : '';
    start('');
    stopEngine();
    cache.clear();
    saving = true;
    note = file ? 'Checking offline pack…' : 'Removing offline pack…';
    show();
    try {
      if (file) {
        if (file.size !== pack.size) throw new Error('pack');
        const bytes = await verify(new Uint8Array(await file.arrayBuffer()));
        try { await save(bytes); }
        catch {
          sessionPack = bytes;
          await forget().catch(() => {});
        }
        ready = true;
      } else {
        if (!sessionPack) await forget();
        sessionPack = undefined;
        ready = false;
      }
    } catch {
      error = file ? 'Choose the matching Vltava.bin from the iOS download.' : 'Could not remove the pack. Try again.';
    } finally {
      saving = false;
      note = '';
      if (ready && resume) start(resume);
      else show();
    }
  }
  $('#pack').onclick = e => {
    if (!e.isTrusted || saving) return;
    if (managing) return void updatePack();
    if (ready) {
      managing = true;
      show();
      return;
    }
    const picker = document.createElement('input');
    picker.type = 'file';
    picker.onchange = () => { if (picker.files[0]) void updatePack(picker.files[0]); };
    picker.click();
  };

  let controller, translate, idle;
  function stopEngine() {
    clearTimeout(idle);
    controller?.abort();
    controller = translate = undefined;
  }
  const engine = () => 'offline';
  function prepareEngine() {}
  function resetStatus() { managing = false; error = note = ''; }
  function reportError(e) {
    stopEngine();
    managing = false;
    if (e.message === 'pack') {
      ready = false;
      error = 'Load Vltava.bin from Files to translate offline.';
    } else {
      error = 'Offline translation failed. Check Safari support and available memory, then try again.';
    }
  }
  async function request(path, {target, texts}) {
    clearTimeout(idle);
    activeRequest = {abort:stopEngine};
    controller ??= new AbortController();
    const {signal} = controller;
    if (!translate) {
      const bytes = await readPack(signal);
      if (signal.aborted) throw new Error('cancelled');
      const instance = await openEngine(bytes, pack.parts, signal);
      if (signal.aborted) throw new Error('cancelled');
      translate = instance;
    }
    const translations = await translate(target,texts);
    if (signal.aborted) throw new Error('cancelled');
    idle = setTimeout(stopEngine,20000);
    const preserved = [];
    translations.forEach((text,i) => {
      if (!safeTranslation(texts[i], text)) {
        translations[i] = texts[i];
        preserved.push(i);
      }
    });
    return {translations, preserved};
  }
  // A page restored from Safari's back-forward cache may have lost a running batch.
  let interrupted = false;
  window.addEventListener('pagehide', () => {
    interrupted = busy;
    if (interrupted) epoch++;
    stopEngine();
  });
  window.addEventListener('pageshow', () => {
    if (interrupted) start(mode);
    interrupted = false;
  });
  /* PAGE */
  start(ready && auto && isCzech && !skip ? preferred : '');
})();
