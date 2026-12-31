"""Assemble the standalone macOS resources from an explicit file list."""

import importlib.metadata
import plistlib
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_NAME = "Vltava Translate"
SCRIPT = "VltavaTranslate.user.js"
MODEL_FILES = (
    "config.json",
    "source.spm",
    "target.spm",
    "model.bin",
    "shared_vocabulary.json",
)


def copy_file(source: Path, destination: Path):
    if (
        source.is_symlink()
        or source.resolve() != source.absolute()
        or not source.is_file()
    ):
        raise ValueError(f"Untrusted input: {source.name}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)
    destination.chmod(0o644)


def copy_models(source: Path, target: Path):
    for lang in ("ru", "en"):
        for name in MODEL_FILES:
            rel = Path("models", lang, name)
            copy_file(source / rel, target / rel)


def assemble(app: Path):
    work = ROOT / "work"
    python = app.parent / "python/install"
    contents = app / "Contents"
    resources = contents / "Resources"
    runtime = resources / "Runtime"
    stdlib = runtime / "lib/python3.13"
    modules = stdlib / "site-packages"
    notices = resources / "Licenses"
    executable = runtime / "bin/python3.13"
    copy_file(python / "bin/python3.13", executable)
    executable.chmod(0o755)
    skip = shutil.ignore_patterns(
        "__pycache__",
        "*.pyc",
        "*.pyo",
        "test",
        "tests",
        "idlelib",
        "tkinter",
        "turtledemo",
        "ensurepip",
        "site-packages",
        "_tkinter*",
        "*.a",
        "*.dSYM",
        "*.dylib.debug",
        "*.key",
        ".env*",
        "*.pem",
        "venv",
        "config-*",
        "__phello__",
        "*.whl",
    )
    shutil.copytree(python / "lib/python3.13", stdlib, ignore=skip)
    shutil.copytree(app.parent / "python/licenses", notices / "Python")
    libraries = ROOT / ".venv/lib/python3.13/site-packages"
    for package in ("ctranslate2", "sentencepiece", "numpy", "dotenv", "yaml"):
        src = libraries / package
        for file in src.rglob("*"):
            rel = file.relative_to(libraries)
            if set(rel.parts) & {"__pycache__", "tests", "test", "converters", "specs"}:
                continue
            if file.suffix in {".py", ".so", ".dylib"} and file.is_file():
                copy_file(file, modules / rel)
    for name in ("numpy", "python-dotenv", "pyyaml"):
        dist = importlib.metadata.distribution(name)
        for file in dist.files or []:
            if "licenses" in file.parts:
                copy_file(
                    Path(str(dist.locate_file(file))),
                    notices / name / Path(*file.parts[2:]),
                )
    for name in ("CTranslate2", "SentencePiece"):
        copy_file(work / "licenses" / f"{name}.txt", notices / f"{name}.txt")
    copy_file(ROOT / "macos/Notices.md", resources / "Notices.md")
    for script in (
        "bridge.py",
        "languages.json",
        "engines.py",
        "macos/desktop.py",
        "outputs/" + SCRIPT,
    ):
        copy_file(ROOT / script, modules / Path(script).name)
    copy_models(ROOT, modules)
    info = {
        "CFBundleIdentifier": "com.redmoondz.vltava-translate",
        "CFBundleName": APP_NAME,
        "CFBundleDisplayName": APP_NAME,
        "CFBundleExecutable": "Vltava",
        "CFBundlePackageType": "APPL",
        "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundleShortVersionString": "1.6.1",
        "CFBundleVersion": "1601",
        "VltavaVersion": "1.6.1",
        "VltavaReleaseDate": "2026-12-31",
        "CFBundleIconFile": "Vltava",
        "LSMinimumSystemVersion": "14.0",
        "LSUIElement": True,
        "NSHighResolutionCapable": True,
        "LSMultipleInstancesProhibited": True,
        "NSHumanReadableCopyright": "Vltava Translate · OPUS-MT, CC BY 4.0",
    }
    (contents / "Info.plist").write_bytes(plistlib.dumps(info))
    for file in app.rglob("*"):
        if (
            file.is_symlink()
            or file.name.startswith(".env")
            or file.suffix in {".key", ".pem", ".log", ".pyc"}
        ):
            raise ValueError("Unexpected file in app bundle")


if __name__ == "__main__":
    assemble(Path(sys.argv[1]))
