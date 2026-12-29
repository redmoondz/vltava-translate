# Vltava Translate · third-party notices

## Translation models

Both models are by Helsinki-NLP / OPUS-MT, Jörg Tiedemann and collaborators. The weights and tokenizers are distributed here under [Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/). The license permits redistribution and adaptation with attribution. The authors do not endorse this app.

- [West Slavic to English](https://huggingface.co/Helsinki-NLP/opus-mt-tc-big-zlw-en/tree/97c7fded18343c86508898e40245b92bce836992)
- [West Slavic to East Slavic](https://huggingface.co/Helsinki-NLP/opus-mt-tc-big-zlw-zle/tree/437d13b38db897503331b5f057a202265563a772)

The upstream models were converted from Marian to Transformers. Vltava converted them to CTranslate2 and applied INT8 quantization. No additional training took place.

- Jörg Tiedemann et al. [Democratizing neural machine translation with OPUS-MT](https://doi.org/10.1007/s10579-023-09704-w).
- Jörg Tiedemann. [The Tatoeba Translation Challenge](https://aclanthology.org/2020.wmt-1.139/).

## Software

License texts are in the adjacent Licenses folder. The self-contained macOS package includes the [Astral standalone CPython distribution](https://github.com/astral-sh/python-build-standalone/releases/tag/20261026), [CTranslate2](https://github.com/OpenNMT/CTranslate2/tree/v4.9.5), [SentencePiece](https://github.com/google/sentencepiece/tree/v0.2.3), [NumPy](https://numpy.org/), [python-dotenv](https://github.com/theskumar/python-dotenv) and [PyYAML](https://pyyaml.org/). The packaging process omits unrelated development files and tests and applies local signatures to the executables.

Userscripts is installed separately from the Mac App Store. Microsoft Translator is an optional online service.
