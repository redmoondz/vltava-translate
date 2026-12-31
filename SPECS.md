# Vltava Translate specification

## Scope and decisions
Personal Safari on macOS, with a Userscripts script and a loopback translation helper. A visitor sees a button first. Remember an explicit choice to always translate Czech across sites, or never automatically translate this site. Start in Russian, allow English, show the original immediately, support manual translation, and process new visible content as the reader scrolls. A page may be translated in place. Keep existing controls, links and layout structure intact. Use English UI text.

## Boundaries
Send only text to the selected backend. Omit form entries, editable content, scripts, hidden nodes, code, untranslated blocks and embedded frames. No automatic chargeable fallback. A local process loads one direct Helsinki-NLP OPUS model for the selected language on demand. After inactivity exit the model process to release its memory. Azure is explicitly selected, uses the EU text translation endpoint, and receives no page URL or HTML. No credentials in the client. Never log page content. The script runs only in top-level web documents, with site permissions controlled by Safari.

## Interfaces
- Userscripts GM storage for preferences and privileged XMLHttpRequest to the helper. Cache successful translations in tab memory by input, target and provider. Do not retain source text on disk.
- HTTP POST /translate at 127.0.0.1:17831. Private custom header, JSON with provider local or azure, target ru or en and a bounded texts array. Return ordered translations or a sanitized error. No browser CORS access. Azure uses an environment key and optional resource region.
- HTTP POST /quota uses the same loopback restrictions as /translate. Only a boolean manual field is allowed. Return available=true on success or a sanitized error. Share the next check time in GM storage. Only explicit opt-out clears the global Azure preference and cancels a temporary pause. Engine buttons affect the current page only.
- Benchmark on this Mac with the same Czech inputs per route from public Alza, PID and gov.cz examples. Compare compact Argos, using English as pivot for Russian, with direct OPUS-MT. Measure wall time, process CPU, peak RSS and macOS process energy when available. Do not infer battery percentage. Azure testing requires a configured F0 resource.

The worker exits after 20 idle seconds. The helper stays open until stopped by the user. Local is the default. Cloud selection is page-specific unless the user enables the cross-site option. Automatic translation requires a Czech language tag. A .cz domain also offers manual translation. The local guard makes no guarantee of semantic accuracy.

## Temporary on-device translation
- Only HTTP 403 with structured Translator error code 403001 means exhausted free quota. Distinguish HTTP 429 throttling, missing credentials, authorization and network failures. Do not retry page text silently.
- Offer an explicit choice between temporary on-device translation and the original. Acceptance restarts the current target locally. Persist the pause across sites in Userscripts storage. Preserve the previous cloud opt-in, per-page choice, language, automatic mode and site exceptions. Never enable cloud across sites by accepting a pause.
- On the next eligible translation after 24 hours, check the EU translation endpoint with a fixed three-character word. No page text, timer, background polling or assumption about a calendar reset. Serialize overlapping automatic probes. A manual check may run earlier. Only success ends the pause. Restore the previous preference and retranslate the active page if appropriate. Keep local reading available on any failure.
- Run the same 15 public or constructed samples on Argos, direct OPUS and Azure for both targets. Also check each of the three public sites in fresh WebKit contexts. Use at most 22,000 Azure source characters. Keep page text out of logs, cache only hashed identities, metrics and checks. Use synthetic quota failures.

## macOS beta distribution
- Publish v0.2.0-beta.1 as a GitHub prerelease for Apple silicon, macOS 14 or newer. Preserve the previous tag. Ship a single ZIP containing a menu bar app with a standalone Python runtime, both direct models, the Safari script and notices. No package manager, administrator privileges, model download, or login item required. Use local ad hoc signing. No Developer ID or notarization is available for this build.
- The first launch offers Install for Safari. Copy just VltavaTranslate.user.js to the Userscripts extension's standard script directory or a user-selected folder. Retain unrelated files, refuse symlink destinations and unknown collisions, and support repeat installation. Safari site access stays with the user.
- The app starts the bundled helper on loopback. Show readiness and port conflicts, stop the child when the app quits, and keep the local worker idle until a translation request. Local mode starts without credentials. The Azure UI asks for only an API key in a secure field. Store user-entered keys in macOS Keychain and transfer them to the child over a private pipe. Support disconnect and replacement. For the existing local development configuration, a noninteractive launch can retain the authorized file path only. No configuration files, region or endpoints appear in the UI. Do not copy credentials into the artifact or logs.
- Test the release archive, install the downloaded build under ~/Applications, install the script and leave the app running with the authorized .env. Verify local and Azure requests, public sites, original restoration and the release digest. Safari itself is the user's final check.

## Acceptance cases
| Case | Expected |
|---|---|
| Fresh Czech page | Offer translation, no page data sent until chosen |
| Translate, switch targets, restore | RU first, EN starts from originals, restore without reload or duplicate calls |
| Always, never and manual | Persist preferences, site exclusion takes precedence, manual action remains possible |
| Scrolling and dynamic updates | Translate near viewport only, no mutation loops or stale writes |
| Inputs, private text and layout | Exclude editable and hidden elements, preserve DOM and interaction |
| Local mode | Both direct models operate offline, cleanup on idle or host exit |
| Azure | EU HTTPS call with selected target, optional region, never expose key, offer a temporary switch only on confirmed free-quota exhaustion |
| Configuration | Only Azure mode reads the project-root .env. Shell values override file settings. Blank or missing keys keep the hidden prompt. Offline mode ignores inherited credentials. |
| Bad requests | Reject invalid origin, host, format, backend, target or size |
| Price and number guard | Preserve the original and report an unverified fragment when numerals, a percent sign or a Czech currency marker are lost or changed |
| Benchmark | Same samples, separate worker processes and startup vs warm figures |
| Browser | WebKit screenshots on desktop and mobile, light and dark, no console errors |
| Free quota | Only a structured 403001 offers temporary local or original. Neither choice triggers a new translation before consent. |
| Temporary mode | Same language, preserves opt-in and automatic settings across navigation, skips excluded sites. Manual local use remains available. |
| Recovery | No automatic probe before 24 hours. Successful daily or explicit check restores prior behavior. Failed checks keep the pause. No stale writes or extra checks on idle pages. |
| Other Azure errors | Throttle, connection and authentication errors cannot start a monthly pause. |
| Standalone archive | Only the intended app and allowlisted payload, direct models, runtime and license texts. No development environment, secrets, logs or unrelated files. |
| Setup | Default and custom script directories, repeat install safe, unknown file and link conflicts preserved, site permissions untouched. |
| App lifecycle | Menu bar, first launch, port conflict, offline by default, no terminal prompt, key-only setup, secure handoff, shutdown and restart. |
| Installed beta | Standalone translation in both languages and opt-in Azure. The downloaded ZIP checksum matches the tested archive. |

## Login and updates
Use SMAppService and a one-time first-open choice. Keep login launches silent.
Check GitHub Releases daily by default independently of offline translation. Offer manual checks, automatic check toggle and a simple unchecked beta checkbox in the app. Verify downloads before installation and restart. Update only unchanged managed Safari scripts.

| Case | Expected |
|---|---|
| First interactive launch, decline, relaunch | Ask once, login off, menu can enable |
| Login or CLI | No setup prompt |
| Stable default / beta enabled | Ignore prereleases / allow newer prereleases |
| Later / skip | Delay 24 hours / ignore that version |
| Invalid download / valid install | Preserve app / replace and relaunch |
| Managed script / edited script | Upgrade / preserve |

## 1.0.0 persistent Safari setup
Use the standard extension scripts path unless a saved selection exists. Resolve a persistent folder bookmark on every launch and retry, renew stale bookmarks, migrate stored paths, and install natively within the access scope. Never silently replace modified files.

| Case | Expected |
|---|---|
| First launch with existing matching script | Recognize and remember without rewriting |
| Saved folder moved or app restarted | Resolve bookmark, refresh location and reuse |
| Permission denied | Keep selection, guide user to grant access |
| Stable release | Version and ZIP match v1.0.0, beta.2 offers it |
| Saved folder missing on launch or reopening setup | Show a menu warning and prompt to select the Userscripts folder. Do not recreate the old path. |
| Script missing in a saved folder | Offer explicit installation or a different folder. Keep first-time setup neutral. |
| Valid folder reselected | Save the selection and clear the warning. |
| Stable 1.1.0 | Version 1.1.0, build 1100, matching ZIP name and digest accepted by the previous stable updater. |

## 1.2.0 Brno iD ticket translation
On Czech Brno iD ticket pages, translate known fare, validity and ticket media phrases for Russian and English before calling either provider. Preserve literal numeric spans, punctuation, dates, times, fare zones and masked identifiers. Leave unrelated sites, unknown sentences and the bridge number guard unchanged. Do not send page URLs or recognized ticket rows to the provider.

| Case | Expected |
|---|---|
| Full validity notice and split inline nodes | Both languages translate the ticket terms and preserve literal values |
| Numbered ticket medium, heading, mobile label and actions | Use ticket terminology in both languages |
| Dynamic date, language switch, Original | Update current values and restore the original nodes |
| Unknown content or another host | Normal provider, retain unsafe result warnings |

## 1.3.0 Safari mobile edition
Ship separate macOS and iOS archives. The mobile Userscripts build shares page handling,
uses verified local Bergamot assets for Czech to English and via English to Russian,
and requires no helper. Keep desktop update compatibility and never log page text.

| Case | Expected |
| --- | --- |
| Valid pack, worker or fallback | Offline translation and restoration |
| Invalid pack or storage failure | Reject corruption, allow session-only use |
| Scroll and ticket prices | Translate nearby text and preserve numbers |
| Release | Both archives independently installable |

## 1.4.0 Movable translation button
Both editions share the button and pointer handlers. The visible button measures 48 × 25 CSS pixels on Mac and 54 × 31 on iOS, with a 44-pixel-high touch target on iOS. The language code and warning keep the same footprint.

| Case | Expected |
| --- | --- |
| Click, tap or keyboard activation | Toggle the panel. Motion under 5 CSS pixels counts as a click. |
| Drag with the panel open or closed | Keep the current panel state. Move without translating or scrolling the page. |
| Release or cancel | Save the relative position in Userscripts on release. On cancellation restore the previous position. |
| Navigation, resizing and rotation | Respect safe areas. Keep the button and panel in view and let longer panels scroll. |

## 1.4.1 macOS update feedback
Keep the shared bubble gesture from 1.4.0. Use a distinct script version for Safari. Display GitHub release notes as native formatted text. Keep the existing download and signature checks. Show installation activity and start the verified new executable, waiting for the old process to release its helper. Show Setup for both legacy and new update launches. Only remove the backup after helper readiness.

| Case | Expected |
| --- | --- |
| Heading, bullet and inline Markdown | Styled heading and clean list text |
| Download or launch fails | Show failure and keep or restore the original app |
| Successful update | New executable starts automatically and shows version and helper status |
| Busy or failed helper | Show recovery controls and retain the backup |
| Normal launch | Existing login behavior remains unchanged |
| Download | Show received bytes and percentage when total size is known |
| Verification and restart | Label each phase and remove the ZIP before exiting |
| Interrupted update | Clean recorded staging files on the next healthy launch without scanning user folders |

## 1.4.2 Edge docking
Use shared pointer handling for Mac and iOS. Measure the button center against the safe viewport. Respect existing margins, touch targets and panel bounds. Store the docked relative position.

| Case | Expected |
| --- | --- |
| Pointer enters central rectangle | Keep the center within the outer 15% of width or height |
| Pointer moves inside the band | Track the pointer until release |
| Release after drag | Snap to the closest eligible edge and retain the coordinate along it |
| Legacy free position | Dock on load without writing preferences |
| Tap, cancel, rotation | Preserve activation, restore on cancellation and keep the saved edge on rotation |

## 1.5.0 macOS delta updates
The build reads up to three prior stable release archives from work/release-X.Y.Z, validates their checksums and generates direct arm64 patches, a target manifest and SHA256SUMS alongside the full ZIP. No chained updates. iOS stays on 1.4.2.
Each patch embeds a versioned target inventory, source and destination versions, file SHA-256 values and permission bits. Only changed or new file contents travel. Reconstruct in private staging using regular files only, omit removed paths and verify each file, identity, version and strict code signature before replacement. Trust the same exact GitHub release URLs and asset digests as full updates.
Show transfer type, byte progress, application, verification and restart. Try the full archive once on any delta preparation error. Leave the existing app intact on double failure. Use the existing atomic swap, launch rollback and readiness-based cleanup.

| Case | Expected |
| --- | --- |
| Valid direct patch | One transfer, unchanged resources reused, obsolete files gone |
| Missing patch or unsupported source | Only full ZIP |
| Download error, bad digest, invalid path, wrong base, missing file or invalid signature | Clean stage and retry full once |
| Full ZIP fails | No replacement, no temporary payload |
| Interrupted or successful launch | Retain backup until helper readiness, clean patch workspace |
| Prior releases | Rebuild 1.5.0 from 1.4.0, 1.4.1 and 1.4.2 and compare to full package |

## 1.6.0 Mac target languages
Keep Czech as the source and Original action. The existing restricted loopback transport accepts POST /languages with a provider. Return English and native names, codes and ordered macOS matches. The local provider exposes only installed EN/RU models and never contacts Azure. Refresh public translation metadata for Azure, cache in the helper and fall back to a bundled snapshot. Validate provider targets before translation. Never send page text or credentials to the catalog endpoint.

| Case | Expected |
| --- | --- |
| First use | First supported macOS preference, then alphabetical fallback |
| Search and selection | Flags, English/native names, code search, no duplicates, separate Original |
| Existing users and sites | Preserve legacy target, remember compatible local and Azure choices globally |
| Engine or quota change | Never send a cloud-only target to local models. Restore the Azure choice on return |
| Regional code and Brno terms | Keep exact Azure code, skip EN/RU terminology for other targets |
| Service failure | Use cached catalog or bundled metadata. Offline list stays usable |
| Release | Mac 1.6.0 with three deltas. iOS stays at 1.4.2. Document EN/RU offline limitation |
