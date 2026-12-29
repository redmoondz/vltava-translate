# Vltava Translate specification

## Scope and decisions
Personal Safari on macOS, with a Userscripts script and a loopback translation helper. A visitor sees a button first. Remember an explicit choice to always translate Czech across sites, or never automatically translate this site. Start in Russian, allow English, show the original immediately, support manual translation, and process new visible content as the reader scrolls. A page may be translated in place. Keep existing controls, links and layout structure intact. Use English UI text.

## Boundaries
Send only text to the selected backend. Omit form entries, editable content, scripts, hidden nodes, code, untranslated blocks and embedded frames. No automatic chargeable fallback. A local process loads one direct Helsinki-NLP OPUS model for the selected language on demand. After inactivity exit the model process to release its memory. Azure is explicitly selected, uses the EU text translation endpoint, and receives no page URL or HTML. No credentials in the client. Never log page content. The script runs only in top-level web documents, with site permissions controlled by Safari.

## Interfaces
- Userscripts GM storage for preferences and privileged XMLHttpRequest to the helper. Cache successful translations in tab memory by input, target and provider. Do not retain source text on disk.
- HTTP POST /translate at 127.0.0.1:17831. Private custom header, JSON with provider local or azure, target ru or en and a bounded texts array. Return ordered translations or a sanitized error. No browser CORS access. Azure uses an environment key and optional resource region.
- Benchmark on this Mac with the same Czech inputs per route from public Alza, PID and gov.cz examples. Compare compact Argos, using English as pivot for Russian, with direct OPUS-MT. Measure wall time, process CPU, peak RSS and macOS process energy when available. Do not infer battery percentage. Azure testing requires a configured F0 resource.

The worker exits after 20 idle seconds. The helper stays open until stopped by the user. Local is the default. Cloud selection is page-specific unless the user enables the cross-site option. Automatic translation requires a Czech language tag. A .cz domain also offers manual translation. The local guard makes no guarantee of semantic accuracy.

## Acceptance cases
| Case | Expected |
|---|---|
| Fresh Czech page | Offer translation, no page data sent until chosen |
| Translate, switch targets, restore | RU first, EN starts from originals, restore without reload or duplicate calls |
| Always, never and manual | Persist preferences, site exclusion takes precedence, manual action remains possible |
| Scrolling and dynamic updates | Translate near viewport only, no mutation loops or stale writes |
| Inputs, private text and layout | Exclude editable and hidden elements, preserve DOM and interaction |
| Local mode | Both direct models operate offline, cleanup on idle or host exit |
| Azure | EU HTTPS call with selected target, optional region, never expose key, handle quota without switching |
| Configuration | Only Azure mode reads the project-root .env. Shell values override file settings. Blank or missing keys keep the hidden prompt. Offline mode ignores inherited credentials. |
| Bad requests | Reject invalid origin, host, format, backend, target or size |
| Price and number guard | Preserve the original and report an unverified fragment when numerals, a percent sign or a Czech currency marker are lost or changed |
| Benchmark | Same samples, separate worker processes and startup vs warm figures |
| Browser | WebKit screenshots on desktop and mobile, light and dark, no console errors |
