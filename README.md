# Vltava Translate

Translate Czech websites in Safari with local models or Azure Translator. The menu bar app includes both offline models. It needs no terminal, package manager or additional Python installation.

**Fixed in 1.6.1** — Switching to **On this Mac** affects only the current page. Your **Use Azure across sites** preference stays checked until you uncheck it.

**New in 1.6.0 on Mac** — Select Azure to search the [Translator language catalog](https://learn.microsoft.com/en-us/azure/ai-services/translator/text-translation/reference/v3/languages) by English name, native name or language code. Supported languages from macOS System Settings → General → Language & Region appear first. Flags are visual hints. Userscripts remembers the target across sites and restores your Azure choice when you switch back. Choose **Original** for Czech.

**Offline limitation** — **On this Mac** supports only English (EN) and Russian (RU), the two bundled models. This also applies while Azure is paused. Other targets require Azure, an API key and a network connection. The iOS edition remains at 1.4.2.

**New in 1.5.0 on Mac** — Updates can reuse installed files and download only changes.

**New in 1.4.2** — Drag the button along the outer 15% of the screen. Release it to snap to the nearest edge.

**New in 1.4.1 on Mac** — Updates show download progress, verification and restart status. Setup opens after installation so you can check the version and helper status. Reload existing Safari tabs to use the refreshed script.

**New in 1.4.0** — Drag the smaller translation button with a mouse or finger to move it out of the way. A click or tap opens the panel. Userscripts remembers the position across sites on that device.

## Safari on iPhone and iPad

The [iOS edition](ios/README.md) runs offline in Userscripts with a separate language pack. It translates Czech into English and into Russian via English. Install the two files from [Vltava-iOS.zip](https://github.com/redmoondz/vltava-translate/releases/download/v1.4.2/Vltava-iOS.zip) using the linked guide. To build the ZIP from source, run `python3 ios/build.py` and look in `work/`. This edition does not use the Mac helper or Azure.

## Install the Mac app

1. Install the free [Userscripts extension](https://apps.apple.com/app/userscripts/id1463298887) and open it once. In Safari → Settings → Extensions, enable Userscripts for the sites you want to translate.
2. [Download the Apple silicon ZIP](https://github.com/redmoondz/vltava-translate/releases/download/v1.6.1/Vltava-Translate-1.6.1-arm64.zip), unzip it, move **Vltava Translate** to Applications and open it.
3. Click **Install for Safari**. If you already use a custom Userscripts folder, choose **Choose folder…** instead. Open the Userscripts toolbar menu once, wait for it to load, then reload a [Czech page](https://pid.cz/jizdne-a-tarif/).
4. Click **CS** on the page, choose an engine and open the language menu next to **Original**. Click **Original** to switch back. Closing the setup window keeps the app in the menu bar.

This release requires Apple silicon and macOS 14 or newer. It is locally signed without Apple notarization. If macOS blocks launch, check the download source and follow [Apple's instructions](https://support.apple.com/en-us/102445) only if you trust the build.

<img src="macos/Setup.png" alt="Vltava Translate setup with Install for Safari and one optional API key field" width="430">

**Optional Azure.** Enter your global Azure Translator API key in the app and click **Connect**. The app stores the key in macOS Keychain. Select **Azure** on a page to use it. If the free quota runs out, Vltava offers temporary translation on your Mac.

[Changelog](CHANGELOG.md) · [Setup and privacy](outputs/Getting%20Started.md) · [M5 measurements](outputs/M5%20Benchmark.md) · [Third-party notices](macos/Notices.md)

## Development

The commands below are for building from source. The app includes everything needed at runtime except the free Userscripts extension. See the [specification](SPECS.md) and [implementation plan](PLAN.md) for details.

## Rebuild

Use `uv sync --frozen` and `uv run playwright install webkit`. Model weights are cached here outside version control. The local routes use [Helsinki-NLP OPUS-MT](https://github.com/Helsinki-NLP/Opus-MT), J. Tiedemann and collaborators, converted from the [English](https://huggingface.co/Helsinki-NLP/opus-mt-tc-big-zlw-en) and [East Slavic](https://huggingface.co/Helsinki-NLP/opus-mt-tc-big-zlw-zle) models under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The conversion changes the format and quantizes the weights to INT8. The comparison uses the [Argos index](https://github.com/argosopentech/argospm-index) model packages as published. Rebuild only missing directories.

```sh
mkdir -p work models/csen models/enru
HF_HUB_DISABLE_IMPLICIT_TOKEN=1 hf download Helsinki-NLP/opus-mt-tc-big-zlw-zle --revision 437d13b38db897503331b5f057a202265563a772 --include '*.spm' --include '*.json' --include model.safetensors --local-dir work/ru --max-workers 3
HF_HUB_DISABLE_IMPLICIT_TOKEN=1 hf download Helsinki-NLP/opus-mt-tc-big-zlw-en --revision 97c7fded18343c86508898e40245b92bce836992 --include '*.spm' --include '*.json' --include model.safetensors --local-dir work/en --max-workers 3
for target in ru en
do
  HF_HUB_OFFLINE=1 uv run --no-project --python 3.13 --with ctranslate2==4.9.5 --with transformers==4.57.6 --with torch --with sentencepiece --with sacremoses ct2-transformers-converter --model "work/$target" --output_dir "models/$target" --quantization int8 --copy_files source.spm target.spm
done
curl -fsSL https://argos-net.com/v1/translate-cs_en-1_9_6.argosmodel -o work/csen.zip
curl -fsSL https://argos-net.com/v1/translate-en_ru-1_9.argosmodel -o work/enru.zip
unzip -j work/csen.zip '*/model/*' '*/bpe.model' -d models/csen
unzip -j work/enru.zip '*/model/*' '*/sentencepiece.model' -d models/enru
```

Run `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`, and `uv run pytest`. The optional `uv run pytest tests/live_sites.py` opens public sites in isolated contexts and uses local inference only.

## Package and verify

Use Apple silicon, macOS 14 or newer, Swift with the macOS SDK, uv and the two converted model directories. Run `./macos/build.sh`. It verifies the upstream runtime and license downloads, assembles and signs the app, and prints the ZIP path and SHA-256. The OPUS model directories are the only required models for the ZIP.

Quit any running Vltava helper first or set VLTAVA_TEST_PORT to a free loopback port to test alongside it. Run `VLTAVA_ZIP=/path/to/archive.zip uv run pytest tests/release.py` to check clean extraction, the payload, a repeated script install, startup, both offline translations, shutdown and code signing. Standard development launchers in outputs work separately with the local environment. The optional source launcher reads an untracked project-root configuration file. Never include a key in the userscript or in a release.

## Desktop updates from 1.0.0

See [Login and updates](outputs/Getting%20Started.md#login-and-updates) for the first-run choice and beta opt-in. For release builds, keep the full VltavaVersion in macos/package.py consistent with the ZIP name and GitHub tag. Publish Vltava-Translate-VERSION-arm64.zip under vVERSION and mark beta releases as prereleases. The updater relies on the repository and GitHub's SHA-256 asset digest. Ad hoc signing checks bundle integrity but does not authenticate the publisher independently of GitHub.


## Mac delta release workflow

Keep the full Mac ZIP and SHA256SUMS for each stable version in work/release-X.Y.Z. The Mac build checks the three newest available earlier releases by numeric version. It writes the following files beside the new ZIP in the build directory.

- manifest.json lists the target files, SHA-256 digests and modes.
- Vltava-Delta-FROM-TO.zip embeds that inventory with a source version and contains only changed or new file contents keyed by digest.
- SHA256SUMS covers the full ZIP, the manifest and each patch.

Run `VLTAVA_ZIP=/absolute/path/to/zip VLTAVA_TEST_PORT=47831 uv run pytest tests/release.py tests/delta_release.py` for the 1.6.1 release matrix. Archive the resulting distribution files in work/release-1.6.1 and attach them together to the release. A build without local history produces a full ZIP, manifest and checksums only.

The client selects one exact source-to-target patch. It validates the GitHub asset digest, constructs a separate bundle from the inventory, checks each file and verifies the app identity, version and signature. Removed files are omitted. Missing or unusable patches trigger one full download before replacement. If neither candidate verifies, the current installation stays in place. The normal launch and backup cleanup rules apply to both paths.
