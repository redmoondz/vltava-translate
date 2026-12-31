import hashlib
import json
import plistlib
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

APP = "Vltava Translate.app"
pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="Requires codesign")


def digest(path: Path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def fixture(root: Path, version: str):
    directory = root / f"release-{version}"
    app = directory / APP
    contents = app / "Contents"
    (contents / "MacOS").mkdir(parents=True)
    (contents / "Info.plist").write_bytes(
        plistlib.dumps(
            {
                "CFBundleIdentifier": "com.redmoondz.vltava-translate",
                "CFBundleExecutable": "Vltava",
                "CFBundlePackageType": "APPL",
                "VltavaVersion": version,
            }
        )
    )
    binary = contents / "MacOS/Vltava"
    binary.write_text("#!/bin/sh\nexit 0\n")
    binary.chmod(0o755)
    resources = contents / "Resources"
    resources.mkdir()
    (resources / "shared").write_bytes(b"unchanged")
    (resources / ("added" if version == "1.5.0" else "obsolete")).write_text(version)
    subprocess.run(["codesign", "-s", "-", app], check=True)
    archive = directory / f"Vltava-Translate-{version}-arm64.zip"
    subprocess.run(
        ["ditto", "-ck", "--norsrc", "--keepParent", app, archive], check=True
    )
    (directory / "SHA256SUMS").write_text(f"{digest(archive)}  {archive.name}\n")
    return archive


def build(archive: Path, root: Path):
    subprocess.run([sys.executable, "macos/delta.py", archive, root], check=True)


def test_build_and_install(tmp_path: Path):
    for version in ("1.3.1", "1.4.0", "1.4.1", "1.4.2"):
        fixture(tmp_path, version)
    target = fixture(tmp_path, "1.5.0")
    build(target, tmp_path)
    patches = sorted(target.parent.glob("Vltava-Delta-*.zip"))
    assert len(patches) == 3 and "1.4.0" in patches[0].name
    manifest = json.loads((target.parent / "manifest.json").read_text())
    assert manifest["target"] == "1.5.0"
    with zipfile.ZipFile(patches[-1]) as patch:
        assert hashlib.sha256(b"unchanged").hexdigest() not in patch.namelist()
        assert hashlib.sha256(b"1.5.0").hexdigest() in patch.namelist()
    subprocess.run(
        ["shasum", "-a", "256", "-c", "SHA256SUMS"], cwd=target.parent, check=True
    )
    app = tmp_path / "release-1.4.2" / APP
    patch = patches[-1]
    run_delta(tmp_path, app, target, patch, "1.4.2", "faults")
    with zipfile.ZipFile(patch) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    for fault in ("source", "traversal", "signature", "payload"):
        altered = members.copy()
        index = json.loads(members["manifest.json"])
        files = index["files"]
        if fault == "source":
            index["source"] = "1.3.1"
        elif fault == "traversal":
            files["Contents/../../escape"] = files["Contents/Resources/added"]
        elif fault == "signature":
            del files["Contents/_CodeSignature/CodeResources"]
        else:
            altered[files["Contents/Resources/added"]["sha256"]] = b"invalid"
        altered["manifest.json"] = json.dumps(index).encode()
        with zipfile.ZipFile(patch, "w") as archive:
            for name, data in altered.items():
                archive.writestr(name, data)
        run_delta(tmp_path, app, target, patch, "1.4.2", "reject")
    assert not (app.parent / "stage" / "escape").exists()


def run_delta(
    root: Path, app: Path, target: Path, patch: Path, version: str, mode="real"
):
    exe = root / "probe"
    if not exe.exists():
        subprocess.run(
            [
                "swiftc",
                "macos/Updates.swift",
                "macos/Delta.swift",
                "tests/DeltaProbe.swift",
                "-o",
                exe,
            ],
            check=True,
        )
    subprocess.run(
        [
            exe,
            app,
            target,
            patch,
            version,
            digest(target),
            digest(patch),
            mode,
        ],
        cwd=root,
        check=True,
    )
