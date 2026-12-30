import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.skipif(sys.platform != "darwin", reason="Requires macOS CryptoKit")
def test_script_refresh(tmp_path):
    harness = tmp_path / "main.swift"
    harness.write_text("""
import Foundation
let folder = URL(fileURLWithPath: CommandLine.arguments[1])
let source = folder.appendingPathComponent("source")
let target = folder.appendingPathComponent("installed")
let old = Data("old".utf8)
let new = Data("new".utf8)
try new.write(to: source)
let digest = ScriptRefresh.digest(old)
func refresh() throws -> Bool {
    try ScriptRefresh.refresh(source: source, target: target, previous: digest)
}
let missing = try refresh()
precondition(!missing && !FileManager.default.fileExists(atPath: target.path))
try old.write(to: target)
let updated = try refresh()
let contents = try Data(contentsOf: target)
precondition(updated && contents == new)
let edited = Data("edited".utf8)
try edited.write(to: target)
let overwritten = try refresh()
let preserved = try Data(contentsOf: target)
precondition(!overwritten && preserved == edited)
try FileManager.default.removeItem(at: target)
try old.write(to: source)
try FileManager.default.createSymbolicLink(at: target, withDestinationURL: source)
let followed = try refresh()
precondition(!followed)
""")
    binary = tmp_path / "refresh"
    subprocess.run(
        ["swiftc", "macos/ScriptRefresh.swift", harness, "-o", binary], check=True
    )
    subprocess.run([binary, tmp_path.resolve()], check=True)


def test_update_preferences():
    app = Path("macos/Vltava.swift").read_text()
    assert '@AppStorage("includeBetas") private var includeBetas = false' in app
    assert 'Toggle("Include beta versions", isOn: $includeBetas)' in app
    assert "updates.configure(menu)" in app
    assert "login.configure(menu)" in app
