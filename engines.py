"""Offline translation routes. Only the helper's child imports native model code."""

import json
import select
import sys
import textwrap
from pathlib import Path

import ctranslate2
import sentencepiece as spm

ROOT = Path(__file__).resolve().parent / "models"


def split_text(text: str) -> list[str]:
    return textwrap.wrap(text, width=400, break_on_hyphens=False)


class Model:
    def __init__(self, name: str):
        path = ROOT / name
        self.name = name
        self.engine = ctranslate2.Translator(
            str(path),
            device="cpu",
            compute_type="int8",
            inter_threads=1,
            intra_threads=2,
        )
        self.prefix = [">>rus<<"] if name == "ru" else []
        if name == "csen":
            from sacremoses import (
                MosesDetokenizer,
                MosesPunctNormalizer,
                MosesTokenizer,
            )
            from subword_nmt.apply_bpe import BPE

            self.normalizer = MosesPunctNormalizer(lang="cs")
            self.tokenizer = MosesTokenizer(lang="cs")
            self.detokenizer = MosesDetokenizer(lang="en")
            with (path / "bpe.model").open() as stream:
                self.bpe = BPE(stream)
        else:
            src, dst = (
                ("source.spm", "target.spm")
                if name in {"en", "ru"}
                else ("sentencepiece.model",) * 2
            )
            self.src = spm.SentencePieceProcessor(model_file=str(path / src))
            self.dst = spm.SentencePieceProcessor(model_file=str(path / dst))

    def encode(self, text: str) -> list[str]:
        if self.name == "csen":
            return self.bpe.segment_tokens(
                self.tokenizer.tokenize(self.normalizer.normalize(text))
            )
        pieces = self.src.encode(text, out_type=str)
        if self.name == "enru":
            return pieces
        return [*self.prefix, *pieces, "</s>"]

    def decode(self, tokens: list[str]) -> str:
        if self.name == "csen":
            return self.detokenizer.detokenize(
                " ".join(tokens).replace("@@ ", "").split()
            )
        return self.dst.decode_pieces(tokens).strip()

    def run(self, texts: list[str]) -> list[str]:
        batch = [self.encode(t) for t in texts]
        results = self.engine.translate_batch(
            batch,
            beam_size=1,
            max_batch_size=12,
            max_input_length=512,
            max_decoding_length=min(512, max(map(len, batch)) * 2 + 16),
            no_repeat_ngram_size=4,
        )
        return [
            self.decode(r.hypotheses[0]) or original
            for original, r in zip(texts, results, strict=True)
        ]


class Route:
    def __init__(self, route: str, target: str):
        if route not in ("argos", "opus") or target not in ("ru", "en"):
            raise ValueError("Unsupported translation route")
        self.models = [Model(target)] if route == "opus" else [Model("csen")]
        if route == "argos" and target == "ru":
            self.models.append(Model("enru"))

    def translate(self, texts: list[str]) -> list[str]:
        chunks = [split_text(t) for t in texts]
        parts = [piece for group in chunks for piece in group]
        if not parts:
            return texts
        for model in self.models:
            parts = model.run(parts)
        it = iter(parts)
        return [" ".join(next(it) for _ in group) for group in chunks]


def worker(target: str, idle: float):
    route = Route("opus", target)
    while select.select([sys.stdin], [], [], idle)[0]:
        request = sys.stdin.readline()
        if not request:
            break
        print(json.dumps(route.translate(json.loads(request))), flush=True)


if __name__ == "__main__":
    worker(sys.argv[1], float(sys.argv[2]))
