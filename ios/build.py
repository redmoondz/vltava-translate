"""Build the Userscripts file and offline pack. Only this build step uses the network."""

import hashlib
import json
import tarfile
import zipfile
from pathlib import Path
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ASSETS = ROOT / "work/ios-assets"
OUT = ROOT / "work/ios"
NPM = "https://registry.npmjs.org/@browsermt/bergamot-translator/-/bergamot-translator-0.4.9.tgz"
BASE = "https://storage.googleapis.com/moz-fx-translations-data--303e-prod-translations-data/models"
CS = "cs-en/spring-2024_e6SQ7TxbTOis4XmndNUGZA/exported"
RU = "en-ru/spring-2024_CbqKRgg6QKuoGWa8n634Eg/exported"

# Tiny models from Mozilla's registry. Pin every compressed input, including vocabularies.
FILES = {
    "cs-en.model": (
        f"{CS}/model.csen.intgemm.alphas.bin.gz",
        "e45843ca6cac24a7dbb46f18c811a912c0b585882f6566d75a4204f086a7c9df",
    ),
    "cs-en.lexicalShortlist": (
        f"{CS}/lex.50.50.csen.s2t.bin.gz",
        "aa3a8048e00283e02f7173f775ea92e5d0281d58dd4b014146fc7c7609b3772f",
    ),
    "cs-en.vocab": (
        f"{CS}/vocab.csen.spm.gz",
        "eac003e770924e8d77d071b65092de29a19a8d04acf157c0b282a2a3b2a91f2e",
    ),
    "en-ru.model": (
        f"{RU}/model.enru.intgemm.alphas.bin.gz",
        "445d69eee843bf8fa633b3b72bc708e9565009025da6a8b86352666ffc7bf553",
    ),
    "en-ru.lexicalShortlist": (
        f"{RU}/lex.50.50.enru.s2t.bin.gz",
        "8bf4e709e015e8fce1f2d79f64889e719a085e2fb02bff8347977fd71de43b9e",
    ),
    "en-ru.vocab": (
        f"{RU}/vocab.enru.spm.gz",
        "5230936c4a69514c263778cb3eb1bd429fcd182ea9300aae48415212c41abeb8",
    ),
}


def asset(name: str, url: str, digest: str) -> Path:
    path = ASSETS / name
    if not path.exists():
        with urlopen(url, timeout=90) as response:
            data = response.read()
    else:
        data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Unexpected digest for {name}")
    if not path.exists():
        path.write_bytes(data)
    return path


def render(glue: str, pack: dict) -> str:
    desktop = (ROOT / "outputs/VltavaTranslate.user.js").read_text()

    def shared(name: str) -> str:
        _, section = desktop.split(f"  // BEGIN shared {name}\n")
        code, _ = section.split(f"  // END shared {name}\n")
        return code

    # Keep Emscripten's exports inside the engine, even without a dedicated worker.
    glue = glue.replace(
        "var global_object = this;",
        """
    var global_object = Module;
    _malloc = asm.malloc;
    _free = asm.free;
    ___getTypeName = asm.__getTypeName;""",
    )
    engine = (HERE / "engine.js").read_text().replace("/* BERGAMOT */", glue)
    return (
        (HERE / "mobile.js")
        .read_text()
        .replace("/* PACK */", json.dumps(pack))
        .replace("/* ENGINE */", engine)
        .replace("/* GUARD */", (HERE / "guard.js").read_text())
        .replace("  /* BUBBLE */", shared("bubble"))
        .replace("  /* PAGE */", shared("page translation"))
    )


def build():
    ASSETS.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    archive = asset(
        "bergamot.tgz",
        NPM,
        "9011be93222d839d7448ffdf00549d53ce8f541fd782ffc79779d1756397c41f",
    )
    with tarfile.open(archive, "r:gz") as tgz:

        def read(ext: str):
            stream = tgz.extractfile(f"package/worker/bergamot-translator-worker.{ext}")
            if stream is None:
                raise ValueError("Incomplete Bergamot archive")
            return stream.read()

        glue = read("js").decode()
        data = bytearray(read("wasm"))
    parts = {"wasm": [0, len(data)]}
    for key, (path, sha) in FILES.items():
        start = len(data)
        data.extend(asset(key + ".gz", f"{BASE}/{path}", sha).read_bytes())
        parts[key] = [start, len(data)]
    meta = {"size": len(data), "sha": hashlib.sha256(data).hexdigest(), "parts": parts}
    pack = OUT / "Vltava.bin"
    script = OUT / "VltavaTranslate-iOS.user.js"
    pack.write_bytes(data)
    script.write_text(render(glue, meta))
    with zipfile.ZipFile(OUT.parent / "Vltava-iOS.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for file in (script, pack, HERE / "README.md", HERE / "MPL-2.0.txt"):
            z.write(file, file.name)


if __name__ == "__main__":
    build()
    print(OUT.parent / "Vltava-iOS.zip")
