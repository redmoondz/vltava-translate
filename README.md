# Vltava Translate

**Czech pages, in your language — local-first translation for Safari on Apple silicon.**

Vltava combines a Safari userscript with a loopback translation helper. Translate Czech pages into Russian or English using on-device models, or explicitly choose the optional Azure Translator backend.

## Highlights

**Local-first.** On-device inference is the default. Azure is opt-in. If the free quota runs out, choose temporary on-device translation until Azure is available again.

**In control.** Choose translation per site, translate on demand, and restore the original text.

**Built for browsing.** Dynamic content is handled as you scroll; form inputs and editable text are excluded.

## Getting started

Follow the [setup guide](outputs/Getting%20Started.md) and explore the [Mac results](outputs/M5%20Benchmark.md). The launchers depend on this directory's `.venv` and models; keep them together.

See the [specification](SPECS.md) and [implementation plan](PLAN.md) for details.

For Azure, use the untracked project-root `.env` file with `AZURE_TRANSLATOR_KEY` and `AZURE_TRANSLATOR_REGION`. Leave the region blank for Global. Run `outputs/Start with Azure.command` after saving changes. The offline launcher does not use this file.

> WebKit checks exercised both local and live Azure translation on three public sites. Free-quota exhaustion was simulated. The installed Safari extension and site permissions still need a separate check.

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
