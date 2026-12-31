# Vltava Translate for Safari on iPhone and iPad

This edition runs inside the free [Userscripts extension](https://apps.apple.com/app/userscripts/id1463298887). You can install it from Files on your device. Use a recent Safari with WebAssembly, SIMD, Web Crypto and gzip DecompressionStream support. The target is iOS or iPadOS 17 and later. Physical-device testing is still needed.

## Install

1. Download **Vltava-iOS.zip**, then tap the ZIP in **Files** to unpack it. Keep **Vltava.bin** where you can find it.
2. Install Userscripts, open it once and check its scripts directory. Use a local folder dedicated to trusted scripts. If you also use the Mac edition, keep the two scripts in different folders.
3. Copy **VltavaTranslate-iOS.user.js** into that directory. Keep the filename and extension unchanged. Leave **Vltava.bin** outside the scripts folder.
4. In Settings → Apps → Safari → Extensions (Settings → Safari → Extensions on iOS 17), turn on Userscripts. In Safari, allow it on the Czech sites you want to translate. Open the Userscripts menu once, check that the script is enabled and reload the page.
5. On a Czech HTTPS page such as [PID fares](https://pid.cz/jizdne-a-tarif/), tap **CS → Load offline pack** and select **Vltava.bin** in Files. Wait for **Ready offline**. Tap **Russian** or **English**. Close the panel to read and tap the badge again to switch languages or choose **Original**.

Only load scripts from sources you trust. Safari grants site access to Userscripts and the scripts you enable there.

## Use and privacy

- Hold the **CS**, **RU** or **EN** button and drag it to move it. Move within the outer 15% of the screen. Lift your finger to snap to the nearest edge and save the position across sites. Tap to open or close the panel. The button stays within reach when you rotate the device.
- The button appears on HTTPS pages marked as Czech and on .cz sites. **Always translate Czech** uses the last language on pages marked as Czech. **Never on this site** overrides automatic translation for that hostname. You can still translate manually.
- Text stays on the device. Page text, URLs and keys are never sent to a translation service. The Mac app, Python helper and Azure are unnecessary. Loading a website still requires a network connection unless the site itself is available offline.
- Vltava processes visible and nearby text as you scroll. It skips common form fields and editable blocks. It preserves recognized Brno iD ticket details and keeps the original when a translation fails the number or price check. Always check important details in the original.
- English uses Czech → English. Russian uses Czech → English → Russian. This extra step and the compact models can reduce accuracy compared with the desktop models.
- Preferences and the verified pack are saved in Userscripts storage. Allow about 46 MB for the stored pack, in addition to the download. Translations are held in tab memory only. If storage is unavailable, the pack works in the current tab and needs to be selected again after navigation.
- To clear the stored pack, tap **Manage offline pack → Remove offline pack**. Reload any other open tabs to release their copies. To uninstall, remove the script from the Userscripts directory.

## Troubleshooting

If CS is missing, verify the site permission, page language, HTTPS, script folder and filename. Check that the Mac script is disabled. See the [Userscripts setup guide](https://github.com/quoid/userscripts#installation).

Use the script and pack from the same ZIP. The script checks the pack size and SHA-256 before installation and again when reading stored data. A blocked worker causes the script to use the same local engine in the content script. Translation can briefly slow scrolling, particularly on older devices. If Safari reloads the tab during translation, close other memory-intensive tabs and try one page at a time. Local translation needs substantial working memory. An idle engine is released after 20 seconds.

## Build and verification

From the repository root, run `python3 ios/build.py` with Python 3.13. The builder downloads pinned assets into `work/ios-assets/`, verifies SHA-256 and builds `work/Vltava-iOS.zip`. Rebuilding with a complete cache works offline. The script shares the draggable button and page translation code with `outputs/VltavaTranslate.user.js`. Only the iOS build uses the mobile panel, local WebAssembly engine and JavaScript number guard.

Use `uv sync --frozen`, `uv run playwright install webkit` and `uv run pytest tests/test_ios.py` after building. WebKit tests emulate touch and Userscripts storage. They exercise the real models in a worker and with the fallback, pack validation, storage failure, original restoration, price checks, ticket phrases and scrolling. On a physical device also verify the Files chooser, saved pack after relaunch, a fresh translation on a loaded page in airplane mode, rotation, dark mode and restoring a tab via Back.

## Third-party software and model files

- [Bergamot Translator](https://github.com/browsermt/bergamot-translator), BrowserMT contributors, distributed under MPL 2.0. This release uses [@browsermt/bergamot-translator 0.4.9](https://registry.npmjs.org/@browsermt/bergamot-translator/-/bergamot-translator-0.4.9.tgz). The WebAssembly binary is unchanged. The included JavaScript glue is provided in source form with its exports scoped to the engine. [Upstream source](https://github.com/browsermt/bergamot-translator/tree/4917c11).
- [Firefox Translations models](https://github.com/mozilla/translations), Mozilla and contributors, distributed under MPL 2.0. This pack contains unmodified compressed tiny models, lexical shortlists and vocabularies from the [Mozilla model registry](https://storage.googleapis.com/moz-fx-translations-data--303e-prod-translations-data/db/models.json) for cs-en (spring-2024_e6SQ7TxbTOis4XmndNUGZA) and en-ru (spring-2024_CbqKRgg6QKuoGWa8n634Eg). The builder records the exact source URLs and checksums. The offsets in the script identify each original file in Vltava.bin.
- See [MPL-2.0.txt](MPL-2.0.txt) for the license text.
