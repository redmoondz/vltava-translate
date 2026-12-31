// ==UserScript==
// @name          Vltava Translate
// @namespace     local.czechpages
// @version       1.6.1
// @description   Translate Czech sites on device or with Azure with a private Mac helper.
// @match         https://*/*
// @match         http://*/*
// @noframes
// @inject-into   content
// @run-at        document-end
// @grant         GM.getValue
// @grant         GM.setValue
// @grant         GM.xmlHttpRequest
// @connect       127.0.0.1
// ==/UserScript==

(async () => {
  'use strict';
  const lang = document.documentElement.lang.trim().toLowerCase();
  const isCzech = /^cs(?:-|$)/.test(lang);
  const localSite = location.hostname.endsWith('.cz');
  if (window !== window.top || !document.body || (!isCzech && !localSite) ||
      document.getElementById('czech-pages-host')) return;

  const siteKey = 'skip:' + location.hostname;
  const [savedTarget, savedAzureTarget, savedAuto, savedSkip, savedAzure, savedRetry, savedPosition] = await Promise.all([
    GM.getValue('target', ''), GM.getValue('azureTarget',''), GM.getValue('auto', false), GM.getValue(siteKey, false),
    GM.getValue('cloud',false), GM.getValue('azureRetryAt',0),
    GM.getValue('bubblePosition',null).catch(() => null)
  ]);
  let preferred;
  let provider = savedAzure ? 'azure' : 'local';
  let followsCloud = savedAzure;
  const day = 24 * 60 * 60 * 1000;
  let retryAt = Number(savedRetry) || 0;
  const engine = () => retryAt ? 'local' : provider;
  let offer = false;
  let checking = false;
  let notice = '';
  let mode = '';
  let epoch = 0;
  let activeRequest;
  let processed = 0;
  let preserved = 0;
  let error = '';
  let busy = false;
  let timer;

  // BEGIN shared bubble
  const host = document.createElement('div');
  host.id = 'czech-pages-host';
  host.style.cssText = 'all:initial!important;display:block!important;position:fixed!important;inset:0!important;pointer-events:none!important;z-index:2147483647!important;direction:ltr!important;';
  const root = host.attachShadow({mode:'open'});
  const bubbleStyles = `
      .shell {position:absolute;
        inset:calc(var(--edge) + env(safe-area-inset-top)) calc(var(--edge) + env(safe-area-inset-right))
              calc(var(--edge) + env(safe-area-inset-bottom)) calc(var(--edge) + env(safe-area-inset-left))}
      #trigger,aside {position:absolute;pointer-events:auto}
      #trigger {width:var(--pill-width);padding:0;border:0;border-radius:99px;color:var(--blue);touch-action:none;
        -webkit-touch-callout:none;-webkit-user-select:none;user-select:none;cursor:grab}
      #trigger.dragging {cursor:grabbing}
      .pill {pointer-events:none;display:flex;position:relative;align-items:center;justify-content:center;
        width:100%;height:var(--pill-height);gap:3px;white-space:nowrap;border-radius:99px;
        background:var(--surface);border:1px solid var(--border);box-shadow:0 2px 8px #101e371f,0 1px 2px #11244212}
      #trigger.dragging .pill {background:var(--soft);box-shadow:0 4px 12px #101e3733}
      @media(hover:hover) {#trigger:hover .pill {background:var(--soft)}}
      #trigger svg {width:1.45em;height:1.45em;stroke-width:2;flex:none}
      #badge {width:1.65em;text-align:center;font-weight:700;letter-spacing:.02em;line-height:1}
      #badge.alert {color:var(--warn)}
      #warning:empty {display:none}
      #warning {position:absolute;top:-5px;right:-4px;background:var(--warn);color:var(--surface);
        font:800 10px/13px system-ui;text-align:center;width:13px;border-radius:50%;box-shadow:0 0 0 1px var(--surface)}
      aside {overflow:auto;overscroll-behavior:contain}
  `;
  const bubbleButton = `
      <button id="trigger" aria-label="Vltava Translate" aria-expanded="false" title="Vltava Translate · Drag to move">
        <span class="pill">
          <svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M2 5h12M8 2v3M5 8c1 3 3 5 6 7M12 5c-1 6-5 10-10 12M12 21l5-12 5 12M14 17h6"/></svg>
          <span id="badge">CS</span><span id="warning"></span>
        </span>
      </button>`;

  function updateBadge(code, warning) {
    $('#badge').textContent = code;
    $('#badge').classList.toggle('alert', code === '!');
    $('#warning').textContent = warning ? '!' : '';
    $('#trigger').title = error || (warning ? 'Check numbers and prices' : 'Vltava Translate · Drag to move');
  }

  function bindBubble(saved) {
    const shell = $('.shell'), trigger = $('#trigger'), dialog = $('aside');
    const valid = n => Number.isFinite(n) && n >= 0 && n <= 1;
    // Fractions of the available travel keep edges anchored after a rotation.
    let position = valid(saved?.x) && valid(saved?.y) ? saved : {x:1, y:0};
    let drag, suppressClick = false;

    // Project the center onto the perimeter band, then dock on release.
    function constrain(dock) {
      const margin = parseFloat(getComputedStyle(shell).getPropertyValue('--edge'));
      function axis(value, size, button) {
        const travel = Math.max(0, size - button);
        const distance = Math.min(value, 1 - value) * travel;
        const limit = Math.max(0, Math.floor((size + 2 * margin) * 0.15 - margin - button / 2));
        const inset = dock || !travel ? 0 : Math.min(distance, limit) / travel;
        return {distance, excess:distance - limit, value:value < 0.5 ? inset : 1 - inset};
      }
      const x = axis(position.x, shell.clientWidth, trigger.offsetWidth);
      const y = axis(position.y, shell.clientHeight, trigger.offsetHeight);
      const inX = x.excess < 0.001, inY = y.excess < 0.001;
      if (!dock && (inX || inY)) return;
      // At a corner choose the closest edge, otherwise stay in the active band.
      const horizontal = inX && inY ? x.distance <= y.distance : x.excess <= y.excess;
      position = horizontal ? {...position, x:x.value} : {...position, y:y.value};
    }

    function place() {
      const width = shell.clientWidth, height = shell.clientHeight;
      const w = trigger.offsetWidth, h = trigger.offsetHeight;
      const x = Math.round(position.x * Math.max(0, width - w));
      const y = Math.round(position.y * Math.max(0, height - h));
      trigger.style.left = x + 'px';
      trigger.style.top = y + 'px';
      if (dialog.hidden) return;
      const panelWidth = dialog.offsetWidth;
      const left = Math.round(x + (w - panelWidth) / 2);
      const below = height - y - h;
      dialog.style.left = Math.max(0, Math.min(left, width - panelWidth)) + 'px';
      dialog.style.top = below >= y ? y + h + 8 + 'px' : 'auto';
      dialog.style.bottom = below < y ? height - y + 8 + 'px' : 'auto';
      dialog.style.maxHeight = Math.max(0, Math.max(y, below) - 8) + 'px';
    }

    function fitViewport() {
      const view = window.visualViewport;
      if (view) {
        host.style.setProperty('left', view.offsetLeft + 'px', 'important');
        host.style.setProperty('top', view.offsetTop + 'px', 'important');
        host.style.setProperty('width', view.width + 'px', 'important');
        host.style.setProperty('height', view.height + 'px', 'important');
      }
      constrain(!drag);
      place();
    }
    window.addEventListener('resize', fitViewport);
    window.visualViewport?.addEventListener('resize', fitViewport);
    window.visualViewport?.addEventListener('scroll', fitViewport);
    fitViewport();

    trigger.onpointerdown = e => {
      if (!e.isTrusted || !e.isPrimary || e.button !== 0 || drag) return;
      trigger.setPointerCapture(e.pointerId);
      suppressClick = false;
      const rect = trigger.getBoundingClientRect();
      drag = {id:e.pointerId, x:e.clientX, y:e.clientY, dx:e.clientX - rect.left,
              dy:e.clientY - rect.top, start:position};
    };
    trigger.onpointermove = e => {
      if (!e.isTrusted || e.pointerId !== drag?.id) return;
      if (!suppressClick && Math.hypot(e.clientX - drag.x, e.clientY - drag.y) < 5) return;
      suppressClick = true;
      trigger.classList.add('dragging');
      const area = shell.getBoundingClientRect();
      const fraction = (offset, travel) => Math.min(1, Math.max(0, offset / Math.max(1, travel)));
      position = {
        x:fraction(e.clientX - drag.dx - area.left, area.width - trigger.offsetWidth),
        y:fraction(e.clientY - drag.dy - area.top, area.height - trigger.offsetHeight)
      };
      constrain(false);
      place();
    };
    function finish(e) {
      if (!e.isTrusted || !drag || (e.type !== 'blur' && e.pointerId !== drag.id)) return;
      if (e.type === 'pointerup') {
        if (suppressClick) {
          constrain(true);
          place();
          void GM.setValue('bubblePosition', position).catch(() => {});
        }
      } else {
        position = drag.start;
        place();
      }
      drag = undefined;
      trigger.classList.remove('dragging');
    }
    trigger.onpointerup = trigger.onpointercancel = trigger.onlostpointercapture = finish;
    window.addEventListener('blur', finish);
    trigger.oncontextmenu = e => e.preventDefault();
    trigger.onclick = e => {
      // A captured pointer can still synthesize a click on release. Keep keyboard activation.
      if (suppressClick && (e.detail || e.pointerType)) {
        e.preventDefault();
        e.stopPropagation();
        return;
      }
      panel(dialog.hidden);
    };
    return place;
  }
  // END shared bubble
  root.innerHTML = `
    <style>
      * { box-sizing:border-box }
      [hidden] { display:none!important }
      .shell { --edge:14px;--pill-width:48px;--pill-height:25px;--warn:#b34717;
        --ink:#192438;--surface:#fff;--faint:#f0f3f8;--border:#dfe4ec;--sub:#556178;--blue:#245bcc;--soft:#eaf1ff;
        font:14px/1.35 -apple-system,BlinkMacSystemFont,system-ui,sans-serif; text-align:left; color:var(--ink); letter-spacing:normal; color-scheme:light; }
      button,select,input { font:inherit; cursor:pointer; color:inherit; margin:0; accent-color:var(--blue) }
      button { appearance:none; border:0; background:transparent; padding:0; display:flex; align-items:center; justify-content:center }
      :focus-visible { outline:3px solid var(--blue);outline-offset:2px }
      #trigger {font-size:11px}
      .close:hover { background:var(--soft) }
      .icon { width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:1.75;stroke-linecap:round;stroke-linejoin:round }
      aside { background:var(--surface);border:1px solid var(--border); box-shadow:0 6px 24px #101e371c,0 1px 5px #11244212;
        width:min(312px,100%);padding:16px;border-radius:18px }
      header,.row,label { display:flex;align-items:center }
      header { gap:9px;font-size:16px;font-weight:650;letter-spacing:-.3px }
      .mark { color:var(--blue);display:grid;place-items:center; width:30px;height:30px;border-radius:9px;background:var(--soft) }
      .close { margin-left:auto;border-radius:50%;height:28px;width:28px;color:var(--sub) }
      .modes {display:grid;grid-template-columns:1fr 1.85fr;background:var(--faint);border-radius:11px;padding:3px;margin:15px 0 11px;gap:3px}
      .modes button {font-size:13px;border-radius:8px; padding:9px 3px; font-weight:550}
      .modes button[aria-pressed=true] {background:var(--surface);box-shadow:0 1px 4px #07192e24;color:var(--blue)}
      .modes button:hover {color:var(--blue)}
      #choose {gap:6px;min-width:0;padding-inline:9px}
      #choose span {white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
      #choose::after {content:"";width:6px;height:6px;border:solid currentColor;border-width:0 1.5px 1.5px 0;transform:rotate(45deg);margin:-3px 2px 0 3px;flex:none}
      #choose[aria-expanded=true]::after {transform:rotate(225deg);margin-top:3px}
      #picker {margin:0 0 12px;border:1px solid var(--border);border-radius:12px;padding:8px}
      #search {width:100%;height:34px;background:var(--faint);border:0;border-radius:8px;cursor:text;padding:0 10px;font-size:13px}
      #languages {max-height: min(242px,36vh);overflow:auto;overscroll-behavior:contain;margin-top:6px;color:var(--sub);font-size:13px}
      #languages h3 {font-size:11px;text-transform:uppercase;letter-spacing:.06em;margin:10px 7px 4px;font-weight:600}
      #languages button {width:100%;min-height:36px;justify-content:flex-start;gap:9px;text-align:left;padding:6px 8px;border-radius:8px;color:var(--ink);overflow-wrap:anywhere}
      #languages button span:first-child {font-size:17px}
      #languages bdi {color:var(--sub);margin-left:7px;font-size:12px}
      #languages button:hover,#languages button:focus-visible {background:var(--faint);outline-offset:-2px}
      #languages button[aria-pressed=true] {background:var(--soft);color:var(--blue);font-weight:600}
      #languages button[aria-pressed=true]::after {content:"✓";margin-left:auto}
      .row {justify-content:space-between;margin-bottom:5px}
      .engines {display:flex;gap:4px;padding-block:4px}
      .engines button {padding:6px 10px; font-size:13px; font-weight:550; color:var(--sub); border-radius:8px}
      .engines button[aria-pressed=true],.engines button:hover {background:var(--soft);color:var(--blue)}
      label {gap:9px;min-height:33px;cursor:pointer}
      input {width:16px;height:16px}
      footer {margin-top:11px;border-top:1px solid var(--border);padding-top:12px;color:var(--sub);font-size:12px;line-height:1.5}
      footer.warn {color:var(--warn)}
      .quota {margin-top:11px;background:var(--soft);border-radius:11px;padding:12px}
      .quota strong {font-size:14px}
      .quota p {font-size:13px;margin:5px 0 11px;color:var(--sub);line-height:1.4}
      .quota button {padding:8px 6px;border-radius:8px;font-size:13px;font-weight:600;width:100%;color:var(--blue)}
      .quota button.primary {background:var(--blue);color:var(--surface)}
      .quota button:disabled {opacity:.65;cursor:progress}
      #decline {margin-top:3px}
      #paused {display:flex;align-items:center;justify-content:space-between;gap:6px;padding:10px 11px}
      #paused strong {font-size:13px}
      #paused button {width:auto;padding:5px;flex-shrink:0}
      @media(prefers-color-scheme:dark) {
       .shell {--ink:#f2f5fc;--surface:#23262e;--faint:#171921;--border:#414653;--sub:#b3bed1;--blue:#8eb6ff;--soft:#293b5a;--warn:#ffc795;color-scheme:dark}
      }
      ${bubbleStyles}
    </style>
    <div class="shell" lang="en" translate="no">
      ${bubbleButton}
      <aside role="dialog" aria-label="Translate Czech" hidden>
        <header><span class="mark"></span>Vltava Translate<button class="close" aria-label="Close"><svg class="icon" viewBox="0 0 24 24"><path d="M6 6l12 12M6 18L18 6"/></svg></button></header>
        <div class="modes">
          <button data-target="">Original</button><button id="choose" aria-label="Choose language" aria-expanded="false" aria-controls="picker"><span></span></button>
        </div>
        <div id="picker" hidden>
          <input type="search" placeholder="Search languages" aria-label="Search languages" id="search" autocomplete="off">
          <div id="languages"></div>
        </div>
        <div class="row">Engine
          <div class="engines" role="group" aria-label="Translation engine"><button data-engine="local">On this Mac</button><button data-engine="azure">Azure</button></div>
        </div>
        <label id="remember" hidden><input id="cloud" type="checkbox">Use Azure across sites</label>
        <label><input id="auto" type="checkbox">Always translate Czech</label>
        <label><input id="skip" type="checkbox">Never on this site</label>
        <section id="offer" class="quota" role="alert" hidden>
          <strong>Azure quota used up</strong>
          <p>Use this Mac (English or Russian only) on all sites until Azure is back? We’ll check once a day when you translate.</p>
          <button id="accept" class="primary">Use Mac temporarily</button>
          <button id="decline">Keep original</button>
        </section>
        <section id="paused" class="quota" hidden>
          <strong>Azure paused</strong><button id="check">Check now</button>
        </section>
        <footer role="status" aria-live="polite"></footer>
      </aside>
    </div>`;
  const $ = sel => root.querySelector(sel);
  $('.mark').append($('.icon').cloneNode(true));
  $('#auto').checked = savedAuto;
  $('#skip').checked = savedSkip;
  $('#cloud').checked = savedAzure;
  document.documentElement.append(host);
  const placeBubble = bindBubble(savedPosition);

  // Only the helper talks to the public catalog. Local mode never fetches it.
  const fallback = {languages:{
    en:{name:'English',nativeName:'English'},ru:{name:'Russian',nativeName:'Russian'}
  },preferred:[]};
  const catalogs = {};
  const targets = {local:savedTarget, azure:savedAzureTarget || savedTarget};
  let languageEngine = '';
  const loading = {};
  async function loadLanguages() {
    const key = engine();
    if (!catalogs[key]) {
      try {
        loading[key] ??= request('languages',{provider:key});
        const data = await loading[key];
        if (data.languages?.en && data.languages?.ru && Array.isArray(data.preferred)) catalogs[key] = data;
      } catch { /* Retry when the helper returns. */ }
      finally { delete loading[key]; }
    }
    if (engine() !== key) return;
    const {languages,preferred:priority} = catalogs[key] || fallback;
    const choices = [targets[key], key === 'local' && targets.azure, ...priority, 'en'];
    preferred = choices.find(code => Object.hasOwn(languages,code));
    languageEngine = key;
  }

  function flag(code) {
    try {
      const region = new Intl.Locale(code).maximize().region;
      if (/^[A-Z]{2}$/.test(region)) {
        return String.fromCodePoint(...[...region].map(c => 127397 + c.charCodeAt(0)));
      }
    } catch { /* Some Azure codes have no matching region. */ }
    return '🌐';
  }

  const chooser = $('#choose'), search = $('#search'), list = $('#languages');
  function closePicker() {
    $('#picker').hidden = true;
    chooser.setAttribute('aria-expanded','false');
  }
  function selectLanguage(event,code) {
    if (!event.isTrusted) return;
    const key = engine();
    if (!Object.hasOwn((catalogs[key] || fallback).languages,code)) return;
    preferred = targets[key] = code;
    void GM.setValue(key === 'azure' ? 'azureTarget' : 'target',code).catch(() => {});
    closePicker();
    chooser.focus();
    start(code);
  }

  function drawLanguages() {
    const {languages,preferred:priority} = catalogs[engine()] || fallback;
    const query = search.value.trim().toLowerCase();
    list.replaceChildren();
    const codes = Object.keys(languages).filter(code => {
      const {name,nativeName} = languages[code];
      return [code,name,nativeName].some(value => value.toLowerCase().includes(query));
    }).sort((a,b) => languages[a].name.localeCompare(languages[b].name,'en'));
    function group(title, entries) {
      if (!entries.length) return;
      const heading = document.createElement('h3');
      heading.textContent = title;
      list.append(heading);
      for (const code of entries) {
        const {name,nativeName} = languages[code];
        const item = document.createElement('button');
        item.setAttribute('aria-label',name);
        item.setAttribute('aria-pressed',String(code === preferred));
        const icon = document.createElement('span');
        icon.textContent = flag(code);
        const text = document.createElement('span');
        text.textContent = name;
        if (nativeName !== name) {
          const native = document.createElement('bdi');
          native.textContent = nativeName;
          text.append(native);
        }
        item.append(icon,text);
        item.dataset.code = code;
        item.onclick = event => selectLanguage(event,code);
        list.append(item);
      }
    }
    group('Preferred',priority.filter(code => codes.includes(code)));
    group(engine() === 'local' ? 'On this Mac' : 'All languages',codes.filter(code => !priority.includes(code)));
    if (!codes.length) list.textContent = 'No languages found';
    list.scrollTop = 0;
  }
  chooser.onclick = async e => {
    if (!e.isTrusted) return;
    if (!$('#picker').hidden) return closePicker();
    if (!catalogs[engine()]) {
      await loadLanguages();
      show();
    }
    if ($('aside').hidden) return;
    search.value = '';
    drawLanguages();
    $('#picker').hidden = false;
    chooser.setAttribute('aria-expanded','true');
    search.focus();
  };
  search.oninput = drawLanguages;
  $('#picker').onkeydown = event => {
    const entries = [...list.querySelectorAll('button')];
    const index = entries.indexOf(root.activeElement);
    if (event.key === 'Enter' && index < 0 && entries.length) {
      event.preventDefault();
      selectLanguage(event,entries[0].dataset.code);
    } else if (['ArrowDown','ArrowUp'].includes(event.key)) {
      event.preventDefault();
      (entries[index + (event.key === 'ArrowDown' ? 1 : -1)] || search).focus();
    }
  };
  root.addEventListener('pointerdown', event => {
    if (!event.target.closest('#picker,#choose')) closePicker();
  });

  function panel(open) {
    if (!open) closePicker();
    $('aside').hidden = !open;
    $('#trigger').setAttribute('aria-expanded', String(open));
    if (open) placeBubble();
  }
  $('.close').onclick = () => panel(false);
  document.addEventListener('keydown', e => {
    if (e.key !== 'Escape' || $('aside').hidden) return;
    if ($('#picker').hidden) panel(false);
    else { closePicker(); chooser.focus(); }
  });

  function show() {
    $('#remember').hidden = engine() !== 'azure' && !$('#cloud').checked;
    $('#offer').hidden = !offer;
    $('#paused').hidden = !retryAt;
    $('#check').disabled = checking;
    $('#check').textContent = checking ? 'Checking…' : 'Check now';
    root.querySelectorAll('[data-engine]').forEach(b =>
      b.setAttribute('aria-pressed',String(engine()===b.dataset.engine)));
    root.querySelectorAll('[data-target]').forEach(b =>
      b.setAttribute('aria-pressed', String(mode === b.dataset.target)));
    const chosen = (catalogs[engine()] || fallback).languages[preferred];
    $('#choose span').textContent = chosen ? flag(preferred) + ' ' + chosen.name : 'Choose language';
    chooser.setAttribute('aria-pressed',String(!!mode));
    updateBadge(error ? '!' : (mode || 'cs').split('-')[0].toUpperCase(), !error && preserved);
    const footer = $('footer');
    footer.className = error || preserved ? 'warn' : '';
    const source = retryAt ? 'Translating on this Mac. Checks send a test word only.' :
      provider === 'local' ? 'Offline · English and Russian only.' : 'Visible text goes to Microsoft in the EU.';
    footer.hidden = offer;
    footer.textContent = error || notice || [
      mode ? busy ? 'Translating…' : processed + ' translated.' : 'Choose a language to translate.',
      preserved ? preserved + ' kept in Czech. Check numbers and prices.' : source
    ].join(' ');
  }

  const messages = {
    azure_limit:'Azure quota used up.',
    azure_busy:'Too many requests. Wait a moment, then select the language again.',
    azure_unavailable:'Add your API key in Vltava Translate, or choose On this Mac.',
    azure_auth:'Check the API key in Vltava Translate.',
    azure_error:'Azure is unreachable. Check your connection and retry.',
    local_timeout:'Translation timed out. Select the language to retry.',
    model_unavailable:'Local model unavailable. Check the helper window.',
    blocked:'Request blocked. Check the Userscripts permissions.',
    offline:'Open Vltava Translate on your Mac, then select the language again.'
  };

  function request(path, payload) {
    return new Promise((resolve,reject) => {
      const fail = () => reject(new Error('offline'));
      const finish = response => {
        try {
          const data = JSON.parse(response.responseText);
          if (response.status !== 200) reject(new Error(data.error || 'blocked'));
          else resolve(data);
        } catch { fail(); }
      };
      const req = GM.xmlHttpRequest({
        method:'POST',url:'http://127.0.0.1:17831/' + path,
        headers:{'Content-Type':'application/json','X-Czech-Pages':'1'},
        timeout:path === 'languages' ? 4500 : 50000, data:JSON.stringify(payload),
        onload:finish, onerror:fail, ontimeout:fail, onabort:fail
      });
      if (path === 'translate') activeRequest = req;
      req?.catch?.(fail);
    });
  }

  async function checkQuota(manual, run) {
    if (checking || !retryAt) return;
    checking = true;
    show();
    let failure = '';
    try {
      const result = await request('quota', {manual});
      if (result.available !== true) failure = 'azure_error';
    } catch (e) { failure = e.message || 'offline'; }
    if (run !== epoch) return;
    checking = false;
    retryAt = failure ? Date.now() + day : 0;
    notice = failure === 'azure_limit' ? 'Quota still exhausted. Using this Mac.' :
      failure ? 'Could not verify Azure. Still using this Mac.' : '';
    await GM.setValue('azureRetryAt', retryAt);
    if (run !== epoch) return;
    if (manual && !failure && provider === 'azure') await switchLanguage();
    else show();
  }

  async function switchLanguage() {
    const run = epoch;
    closePicker();
    chooser.disabled = true;
    chooser.querySelector('span').textContent = 'Loading languages…';
    await loadLanguages();
    chooser.disabled = false;
    if (run === epoch) start(mode ? preferred : '');
  }

  $('#accept').onclick = async e => {
    if (!e.isTrusted || !offer) return;
    const run = epoch;
    offer = false;
    retryAt = Date.now() + day;
    await GM.setValue('azureRetryAt', retryAt);
    if (run === epoch) await switchLanguage();
  };
  $('#decline').onclick = e => {
    if (e.isTrusted && offer) start('');
  };
  $('#check').onclick = e => {
    if (e.isTrusted) void checkQuota(true, epoch);
  };

  async function prepareEngine(run) {
    // Read shared state again when a tab that was already open needs more text.
    if (provider === 'azure' || retryAt) {
      const [shared, allowed] = await Promise.all([
        GM.getValue('azureRetryAt', 0),
        followsCloud ? GM.getValue('cloud', false) : true
      ]);
      if (run !== epoch) return;
      if (!allowed) {
        provider = 'local';
        followsCloud = $('#cloud').checked = false;
      }
      retryAt = Number(shared) || 0;
      if (!retryAt) notice = '';
      if (retryAt && Date.now() >= retryAt) {
        await checkQuota(false, run);
        if (run !== epoch) return;
      }
    }
    if (languageEngine !== engine()) {
      await loadLanguages();
      if (run === epoch && mode !== preferred) start(preferred);
    }
  }
  function reportError(e) {
    offer = e.message === 'azure_limit' && provider === 'azure' && !retryAt;
    error=messages[e.message] || 'Translation failed. Select a language to retry.';
  }
  function resetStatus() {
    error=notice='';
    offer=checking=false;
  }

  // BEGIN shared page translation
  const exclude = 'script,style,noscript,template,textarea,input,select,option,pre,code,kbd,samp,svg,math,iframe,[hidden],[aria-hidden="true"],[translate="no"],.notranslate,[contenteditable]:not([contenteditable="false"]),[role="textbox"]';
  const sources = new Map();
  const cache = new Map();
  const pending = new Set();
  const visible = new Set();
  let viewport;
  let changes;
  const eligible = el => {
    if (!el || el.closest(exclude) || el.isContentEditable) return false;
    const tagged = el.closest('[lang]');
    return !tagged || tagged === document.documentElement || /^cs(-|$)/i.test(tagged.lang);
  };
  function register(node) {
    const parent = node.parentElement;
    if (!parent || !eligible(parent)) return;
    const previous = sources.get(node);
    if (previous?.applied === node.data) return;
    const text = node.data.trim();
    if (!text || text.length > 4000 || !/\p{L}/u.test(text) ||
        /^(?:https?:\/\/|www\.)|^[^\s@]+@[^\s@]+$/i.test(text)) return;
    if (visible.has(parent)) enqueue(node);
    else viewport.observe(parent);
  }
  function scan(node) {
    if (node.nodeType === Node.TEXT_NODE) return register(node);
    if (node.nodeType !== Node.ELEMENT_NODE || node.closest(exclude)) return;
    const walker = document.createTreeWalker(node,NodeFilter.SHOW_TEXT);
    while(walker.nextNode()) register(walker.currentNode);
  }
  function enqueue(node) {
    if (!mode || error) return;
    pending.add(node);
    if (!busy && !timer) timer = setTimeout(pump, 30);
  }
  function current(node) {
    const el = node.parentElement;
    if (!node.isConnected || !visible.has(el) || !eligible(el)) return false;
    const css = getComputedStyle(el);
    return css.visibility === 'visible' && css.opacity !== '0' && el.getClientRects().length;
  }
  // Ticket notices can be a single node or split around inline dates and labels.
  // Translate only fully recognized wording. Copy literal spans without parsing values.
  const ticketPage = /^(www\.)?brnoid\.cz$/i.test(location.hostname) &&
    /^\/cs\/koupit-jizdenku-brno\/?$/.test(location.pathname);
  const ticketTerms = ticketPage && new Map([
    ['m\xe1te aktu\xe1ln\u011b platnou j\xedzdenku', ['\u0423 \u0432\u0430\u0441 \u0435\u0441\u0442\u044c \u0434\u0435\u0439\u0441\u0442\u0432\u0443\u044e\u0449\u0438\u0439 \u043f\u0440\u043e\u0435\u0437\u0434\u043d\u043e\u0439', 'You have a valid pass']],
    ['m\xe1 j\xedzdenku platnou od', ['\u041f\u0440\u043e\u0435\u0437\u0434\u043d\u043e\u0439 \u0434\u0435\u0439\u0441\u0442\u0432\u0443\u0435\u0442 \u0441', 'Pass valid from']],
    ['koupit navazuj\xedc\xed j\xedzdenku', ['\u041f\u0440\u043e\u0434\u043b\u0438\u0442\u044c \u043f\u0440\u043e\u0435\u0437\u0434\u043d\u043e\u0439', 'Renew pass']],
    ['zakoupit navazuj\xedc\xed j\xedzdenku', ['\u041f\u0440\u043e\u0434\u043b\u0438\u0442\u044c \u043f\u0440\u043e\u0435\u0437\u0434\u043d\u043e\u0439', 'Renew pass']],
    ['platnost od', ['\u0414\u0435\u0439\u0441\u0442\u0432\u0443\u0435\u0442 \u0441', 'Valid from']],
    ['plat\xed od', ['\u0414\u0435\u0439\u0441\u0442\u0432\u0443\u0435\u0442 \u0441', 'Valid from']],
    ['nosi\u010d j\xedzdn\xedch doklad\u016f', ['\u041d\u043e\u0441\u0438\u0442\u0435\u043b\u044c', 'Ticket medium']],
    ['nosi\u010d j\xedzdenek', ['\u041d\u043e\u0441\u0438\u0442\u0435\u043b\u044c', 'Ticket medium']],
    ['nosi\u010d j\xedzdenky', ['\u041d\u043e\u0441\u0438\u0442\u0435\u043b\u044c', 'Ticket medium']],
    ['moje nosi\u010de', ['\u041c\u043e\u0438 \u043d\u043e\u0441\u0438\u0442\u0435\u043b\u0438', 'My ticket media']],
    ['p\u0159idat nov\xfd nosi\u010d', ['\u0414\u043e\u0431\u0430\u0432\u0438\u0442\u044c \u043d\u043e\u0441\u0438\u0442\u0435\u043b\u044c', 'Add ticket medium']],
    ['na nosi\u010di', ['\u043d\u0430 \u043d\u043e\u0441\u0438\u0442\u0435\u043b\u0435', 'on ticket medium']],
    ['nosi\u010d', ['\u041d\u043e\u0441\u0438\u0442\u0435\u043b\u044c', 'Ticket medium']],
    ['\u010d.', ['\u2116', 'No.']],
    ['mobiln\xed aplikace', ['\u041c\u043e\u0431\u0438\u043b\u044c\u043d\u043e\u0435 \u043f\u0440\u0438\u043b\u043e\u0436\u0435\u043d\u0438\u0435', 'Mobile app']],
    ['mobiln\xed', ['\u041c\u043e\u0431\u0438\u043b\u044c\u043d\u044b\u0439', 'Mobile']],
    ['z\xe1kladn\xed', ['\u0411\u0430\u0437\u043e\u0432\u044b\u0439', 'Standard']],
    ['m\u011bs\xed\u010dn\xed', ['\u043c\u0435\u0441\u044f\u0447\u043d\u044b\u0439', 'monthly']],
    ['\u010dtvrtletn\xed', ['\u043a\u0432\u0430\u0440\u0442\u0430\u043b\u044c\u043d\u044b\u0439', 'quarterly']],
    ['ro\u010dn\xed', ['\u0433\u043e\u0434\u043e\u0432\u043e\u0439', 'annual']],
    ['z\xf3ny', ['\u0437\u043e\u043d\u044b', 'zones']],
    ['z\xf3na', ['\u0437\u043e\u043d\u0430', 'zone']],
    ['od', ['\u0441', 'from']],
    ['do', ['\u043f\u043e', 'to']]
  ]);
  // Prefer complete phrases over shorter terms. Unknown words defer the entire
  // node to the normal provider, including its number and currency checks.
  const ticketPattern = ticketPage && new RegExp(
    [...ticketTerms.keys()].sort((a,b) => b.length - a.length)
      .map(term => term.replaceAll('.', '\\.').replaceAll(' ', '\\s+') + '(?!\\p{L})')
      .join('|') + '|\\p{L}+', 'giu'
  );
  function ticketTranslation(text) {
    if (!ticketPage || !['ru','en'].includes(mode)) return;
    let complete = true;
    const translated = text.replace(ticketPattern, phrase => {
      const pair = ticketTerms.get(phrase.toLowerCase().replace(/\s+/g,' '));
      if (pair) return pair[mode === 'ru' ? 0 : 1];
      complete = false;
      return phrase;
    });
    if (complete) return translated;
  }

  function apply(node, before, result) {
    if (node.data !== before || !current(node)) return;
    const after = before.replace(/\S[\s\S]*\S|\S/u, () => result.text);
    sources.set(node,{original:before, applied:after});
    if (after !== before) node.data=after;
    if (result.kept) preserved++;
    else processed++;
  }
  async function pump() {
    timer = undefined;
    if (busy || !mode || error || document.hidden) return;
    const run = epoch;
    busy=true;
    try {
      await prepareEngine(run);
      if (run !== epoch) return;
      const selected = engine();
      const key = text => selected + ':' + mode + ':' + text;
      const batch = new Map();
      let size = 0;
      for (const node of pending) {
        pending.delete(node);
        if (!current(node) || sources.get(node)?.applied === node.data) continue;
        const before = node.data;
        const text = before.trim();
        if (!text || text.length > 4000) continue;
        const cached = cache.get(key(text));
        if (cached) { apply(node,before,cached); continue; }
        const ticket = ticketTranslation(text);
        if (ticket) {
          apply(node,before,{text:ticket});
          continue;
        }
        if (!batch.has(text)) { batch.set(text,[]); size += text.length; }
        batch.get(text).push([node,before]);
        if (batch.size >= 24 || size >= 1600) break;
      }
      if (!batch.size) return;
      show();
      const texts = [...batch.keys()];
      const data = await request('translate', {provider:selected, target:mode, texts});
      if (epoch !== run) return;
      if (!Array.isArray(data.translations) || data.translations.length !== texts.length)
        throw new Error('blocked');
      texts.forEach((text,i) => {
        const result = {text:data.translations[i], kept:data.preserved?.includes(i)};
        if (typeof result.text !== 'string') throw new Error('blocked');
        if (cache.size >= 2500) cache.delete(cache.keys().next().value);
        cache.set(key(text),result);
        for (const [node,original] of batch.get(text)) apply(node,original,result);
      });
    } catch (e) {
      if (epoch !== run) return;
      reportError(e);
      panel(true);
    } finally {
      if (epoch === run) {
        busy=false;
        activeRequest=undefined;
        show();
        if (pending.size && !error) timer=setTimeout(pump,20);
      }
    }
  }

  function start(next) {
    epoch++;
    activeRequest?.abort?.();
    activeRequest=undefined;
    clearTimeout(timer);
    timer=undefined;
    changes?.disconnect();
    viewport?.disconnect();
    visible.clear();
    pending.clear();
    for (const [node, item] of sources) {
      if (node.isConnected && node.data === item.applied) node.data=item.original;
    }
    sources.clear();
    resetStatus();
    busy=false;
    mode=next;
    preserved=processed=0;
    show();
    if (!mode) return;
    const run=epoch;
    viewport=new IntersectionObserver(entries=>{
      if (run!==epoch) return;
      for (const entry of entries) {
        const el=entry.target;
        if (!entry.isIntersecting) { visible.delete(el); continue; }
        visible.add(el);
        for (const node of el.childNodes) if (node.nodeType===Node.TEXT_NODE) register(node);
      }
    },{rootMargin:'90px 0px'});
    changes=new MutationObserver(records=>{
      for (const record of records) {
        if (record.type==='characterData') {
          if (sources.get(record.target)?.applied===record.target.data) continue;
          sources.delete(record.target);
          register(record.target);
        } else if (record.type==='attributes') {
          scan(record.target);
        } else {
          for (const node of record.addedNodes) scan(node);
          for (const node of record.removedNodes) {
            if (node.isConnected) continue;
            const drop = n => {
              if (n.nodeType===Node.ELEMENT_NODE) {
                viewport.unobserve(n); visible.delete(n);
              } else {
                const state=sources.get(n);
                if (state && n.data===state.applied) n.data=state.original;
                pending.delete(n);
                sources.delete(n);
              }
            };
            drop(node);
            const walker=document.createTreeWalker(node,NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
            while(walker.nextNode()) drop(walker.currentNode);
          }
        }
      }
    });
    changes.observe(document.body,{subtree:true,characterData:true,childList:true,attributes:true,attributeFilter:['hidden','aria-hidden','open']});
    scan(document.body);
  }

  document.addEventListener('visibilitychange',()=>{
    if (!document.hidden && pending.size && !busy && !timer) timer=setTimeout(pump,25);
  });
  root.querySelectorAll('[data-target]').forEach(button => {
    button.onclick = event => {
      if (!event.isTrusted) return;
      const next = button.dataset.target;
      if (next) {
        preferred=next;
        void GM.setValue('target',next).catch(() => {});
      }
      start(next);
    };
  });
  $('#auto').onchange = e => {
    if (!e.isTrusted) return;
    const enabled=$('#auto').checked;
    void GM.setValue('auto',enabled).catch(() => {});
    if (enabled && !$('#skip').checked) start(mode || preferred);
  };
  $('#skip').onchange = e => {
    if (!e.isTrusted) return;
    const skip=$('#skip').checked;
    void GM.setValue(siteKey,skip).catch(() => {});
    if (skip) start('');
    else if ($('#auto').checked && isCzech) start(preferred);
  };
  // END shared page translation
  root.querySelectorAll('[data-engine]').forEach(b => {
    b.onclick = e => {
      if (!e.isTrusted) return;
      provider=b.dataset.engine;
      followsCloud = provider === 'azure' && $('#cloud').checked;
      if (provider === 'azure' && retryAt) {
        void checkQuota(true, epoch);
        return;
      }
      void switchLanguage();
    };
  });
  $('#cloud').onchange = e => {
    if (!e.isTrusted) return;
    followsCloud = $('#cloud').checked;
    void GM.setValue('cloud', followsCloud);
    if (!followsCloud && retryAt) {
      provider = 'local';
      retryAt = 0;
      void GM.setValue('azureRetryAt', 0);
      void switchLanguage();
    } else show();
  };
  await loadLanguages();
  start(savedAuto && isCzech && !savedSkip ? preferred : '');
})();
