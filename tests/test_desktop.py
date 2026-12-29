import os
import subprocess
import sys
from pathlib import Path

import pytest


def test_desktop_config_never_prompts(tmp_path, monkeypatch, capsys):
    from macos import desktop

    monkeypatch.setenv("AZURE_TRANSLATOR_KEY", "inherited")
    monkeypatch.setenv("AZURE_TRANSLATOR_REGION", "inherited")
    assert desktop.configure(None) == "LOCAL"
    assert not os.getenv("AZURE_TRANSLATOR_KEY")
    path = tmp_path / ".env"
    assert desktop.configure(path) == "NO_KEY"
    path.write_text("AZURE_TRANSLATOR_KEY=\n")
    assert desktop.configure(path) == "NO_KEY"
    path.write_text("AZURE_TRANSLATOR_KEY=fixture\nAZURE_TRANSLATOR_REGION=Global\n")
    assert desktop.configure(path) == "AZURE"
    assert os.getenv("AZURE_TRANSLATOR_KEY") == "fixture"
    assert os.getenv("AZURE_TRANSLATOR_REGION") == "global"
    assert desktop.configure(None) == "LOCAL"
    assert not os.getenv("AZURE_TRANSLATOR_KEY")
    assert not os.getenv("AZURE_TRANSLATOR_REGION")
    captured = capsys.readouterr()
    assert "fixture" not in captured.out + captured.err


def test_script_install(tmp_path):
    from macos import desktop

    source = Path("outputs/VltavaTranslate.user.js")
    folder = tmp_path / "Custom Scripts"
    desktop.install(source, folder)
    installed = folder / source.name
    assert list(folder.iterdir()) == [installed]
    assert installed.read_bytes() == source.read_bytes()
    (folder / "other.js").write_text("private")
    desktop.install(source, folder)
    assert (folder / "other.js").read_text() == "private"
    installed.write_text("user changes")
    with pytest.raises(FileExistsError):
        desktop.install(source, folder)
    assert installed.read_text() == "user changes"
    installed.unlink()
    installed.symlink_to(folder / "other.js")
    with pytest.raises(FileExistsError):
        desktop.install(source, folder)
    assert (folder / "other.js").read_text() == "private"
    link = tmp_path / "link"
    link.symlink_to(folder, target_is_directory=True)
    with pytest.raises(OSError):
        desktop.install(source, link)


def test_port_conflict_and_shutdown():
    import bridge

    with bridge.make_server(0) as listener:
        port = listener.server_port
        cmd = [
            sys.executable,
            "-c",
            f"from macos.desktop import serve; serve(None,{port})",
        ]
        result = subprocess.run(cmd, check=False, capture_output=True, timeout=6)
        assert result.returncode != 0 and result.stdout == b"BUSY\n"
    result = subprocess.run(cmd, input=b"", check=False, capture_output=True, timeout=6)
    assert result.returncode == 0
    assert result.stdout == b"LOCAL\n"
    with bridge.make_server(port):
        pass


def test_bundle_allowlist(tmp_path):
    from macos import package

    source = tmp_path / "project"
    source.mkdir()
    (source / ".env").write_text("PRIVATE")
    for lang in ("ru", "en", "csen", "enru"):
        place = source / "models" / lang
        place.mkdir(parents=True)
        for file in (
            "config.json",
            "source.spm",
            "target.spm",
            "model.bin",
            "shared_vocabulary.json",
            ".env",
            "unexpected.key",
        ):
            (place / file).write_text(file)
    target = tmp_path / "stage"
    package.copy_models(source, target)
    assert sorted(p.name for p in (target / "models").iterdir()) == ["en", "ru"]
    assert len(list((target / "models").glob("*/*"))) == 10
    assert not list(target.rglob(".env*"))
    assert not list(target.rglob("*.key"))
    model = source / "models/ru/model.bin"
    model.unlink()
    model.symlink_to(source / ".env")
    with pytest.raises(ValueError):
        package.copy_models(source, tmp_path / "other")


def test_isolated_worker():
    import bridge

    args = bridge.worker_command("ru", isolated=True)
    assert args == [sys.executable, "-I", "-B", "-m", "engines", "ru", "20"]
    assert bridge.worker_command("en", isolated=False)[1].endswith("engines.py")


def test_key_pipe(tmp_path, monkeypatch):
    import bridge
    from macos import desktop

    monkeypatch.delenv("AZURE_TRANSLATOR_KEY", raising=False)
    monkeypatch.delenv("AZURE_TRANSLATOR_REGION", raising=False)
    assert desktop.configure(None, secret="fixture") == "AZURE"
    assert os.getenv("AZURE_TRANSLATOR_KEY") == "fixture"
    assert desktop.configure(None, secret="bad\rheader") == "NO_KEY"
    assert not os.getenv("AZURE_TRANSLATOR_KEY")
    with bridge.make_server(0) as listener:
        port = listener.server_port
    cmd = [
        sys.executable,
        "-c",
        f"from macos.desktop import serve; serve(None,{port},read_key=True)",
    ]
    result = subprocess.run(
        cmd, input=b"unique-test-value\n", capture_output=True, timeout=6, check=True
    )
    assert result.stdout == b"AZURE\n"
    assert not result.stderr


def test_setup_asks_only_for_api_key():
    source = Path("macos/Vltava.swift").read_text()
    view = source.split("struct Setup: View")[1].split("final class AppDelegate")[0]
    assert 'SecureField("API key"' in view
    assert ".env" not in view
    assert "region" not in view.lower()
    assert "UserDefaults.standard.set(key" not in source
    assert '"--key-stdin"' in source
