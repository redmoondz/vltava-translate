"""Opt-in acceptance test of the actual ZIP in a clean directory on the build Mac."""

import hashlib
import json
import os
import plistlib
import select
import subprocess
import time
from http.client import HTTPConnection
from pathlib import Path


def test_mac_archive(tmp_path):
    archive = Path(os.environ["VLTAVA_ZIP"]).resolve(strict=True)
    env = {"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"}
    stage = tmp_path / "Fresh install"
    subprocess.run(["ditto", "-x", "-k", str(archive), str(stage)], check=True)
    app = stage / "Vltava Translate.app"
    assert list(stage.iterdir()) == [app]
    contents = app / "Contents"
    info = plistlib.loads((contents / "Info.plist").read_bytes())
    assert info["CFBundleShortVersionString"] == info["VltavaVersion"] == "1.6.0"
    assert info["CFBundleVersion"] == "1600" and info["LSUIElement"]
    assert info["VltavaReleaseDate"] == "2026-12-31"
    assert archive.name == "Vltava-Translate-1.6.0-arm64.zip"
    assert os.access(contents / "MacOS" / info["CFBundleExecutable"], os.X_OK)
    resources = contents / "Resources"
    for name in (
        "CTranslate2.txt",
        "SentencePiece.txt",
        "Python",
        "numpy",
        "pyyaml",
        "python-dotenv",
    ):
        assert (resources / "Licenses" / name).exists()
    for path in contents.rglob("*"):
        assert not path.is_symlink()
        assert not path.name.startswith((".env", ".git", ".venv"))
        assert path.suffix not in (".log", ".sqlite", ".key", ".pem", ".pyc", ".jsonl")
        if path.is_file() and path.suffix != ".bin":
            assert str(Path.home()).encode() not in path.read_bytes()
    runtime = resources / "Runtime"
    catalog = runtime / "lib/python3.13/site-packages/languages.json"
    assert catalog.read_bytes() == Path("languages.json").read_bytes()
    env["VLTAVA_LANGUAGES"] = "en-US,ru-RU"
    models = runtime / "lib/python3.13/site-packages/models"
    assert {m.name for m in models.iterdir()} == {"ru", "en"}
    for m in models.glob("*/*"):
        original = Path("models") / m.parent.name / m.name
        with original.open("rb") as a, m.open("rb") as b:
            assert (
                hashlib.file_digest(a, "sha256").digest()
                == hashlib.file_digest(b, "sha256").digest()
            )
    cmd = [str(runtime / "bin/python3.13"), "-I", "-B", "-m", "desktop"]
    dest = tmp_path / "User Scripts"
    for _ in range(2):
        subprocess.run(
            [*cmd, "--install", str(dest)], cwd=tmp_path, env=env, check=True
        )
    assert (dest / "VltavaTranslate.user.js").read_bytes() == Path(
        "outputs/VltavaTranslate.user.js"
    ).read_bytes()
    assert len(list(dest.iterdir())) == 1
    port = int(os.environ.get("VLTAVA_TEST_PORT", "17831"))
    if port != 17831:
        cmd = [*cmd[:-2], "-c", f"import desktop; desktop.serve(None, {port})"]
    child = subprocess.Popen(
        cmd, cwd=tmp_path, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE
    )
    assert child.stdin and child.stdout
    try:
        assert select.select([child.stdout], [], [], 10)[0]
        assert child.stdout.readline() == b"LOCAL\n"
        connection = HTTPConnection("127.0.0.1", port, timeout=5)
        connection.request(
            "POST",
            "/languages",
            '{"provider":"local"}',
            {"Content-Type": "application/json", "X-Czech-Pages": "1"},
        )
        data = json.load(connection.getresponse())
        connection.close()
        assert data["preferred"] == ["en", "ru"]
        assert set(data["languages"]) == {"ru", "en"}
        for provider, target in (("local", "ru"), ("local", "en"), ("azure", "ru")):
            connection = HTTPConnection("127.0.0.1", port, timeout=18)
            connection.request(
                "POST",
                "/translate",
                json.dumps(
                    {"texts": ["D\u011bkuji."], "provider": provider, "target": target}
                ),
                {"Content-Type": "application/json", "X-Czech-Pages": "1"},
            )
            response = connection.getresponse()
            result = json.load(response)
            connection.close()
            if provider == "azure":
                assert result == {"error": "azure_unavailable"}
            else:
                assert response.status == 200
                value = result["translations"][0].lower()
                terms = (
                    ["thank"]
                    if target == "en"
                    else [
                        "\u0441\u043f\u0430\u0441\u0438\u0431",
                        "\u0431\u043b\u0430\u0433\u043e\u0434\u0430\u0440",
                    ]
                )
                assert any(term in value for term in terms)
    finally:
        child.stdin.close()
        deadline = time.monotonic() + 5
        while child.poll() is None and time.monotonic() < deadline:
            time.sleep(0.05)
        if child.poll() is None:
            child.terminate()
        assert child.wait(timeout=5) == 0
    subprocess.run(["codesign", "--verify", "--strict", "--deep", str(app)], check=True)
