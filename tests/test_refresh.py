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


@pytest.mark.skipif(sys.platform != "darwin", reason="Requires macOS bookmarks")
def test_persistent_folder(tmp_path):
    harness = tmp_path / "main.swift"
    harness.write_text("""
import Foundation
let suite = UUID().uuidString
let defaults = UserDefaults(suiteName: suite)!
defer { defaults.removePersistentDomain(forName: suite) }
let root = URL(fileURLWithPath: CommandLine.arguments[1])
let folder = root.appendingPathComponent("Custom")
let moved = root.appendingPathComponent("Renamed")
let source = root.appendingPathComponent("fixture.js")
try Data("original".utf8).write(to: source)
let fm = FileManager.default
try fm.createDirectory(at: folder, withIntermediateDirectories: false)
let first = ScriptFolder(defaults: defaults)
assert(first.location.path.hasSuffix("/Userscripts-Extension/Data/Documents/scripts") ||
       first.location.path.hasSuffix("/com.userscripts.macos.Userscripts-Extension/Data/Documents/scripts"))
defaults.set(folder.path, forKey: "scriptFolder")
try first.sync(source, install: true)
assert(defaults.data(forKey: "scriptBookmark") != nil)
try fm.moveItem(at: folder, to: moved)
let second = ScriptFolder(defaults: defaults)
try second.sync(source, install: false)
assert(defaults.string(forKey: "scriptFolder") == moved.path)
let file = moved.appendingPathComponent("fixture.js")
try Data("edited".utf8).write(to: file)
do { try second.sync(source, install: true); assertionFailure() }
catch ScriptFolder.Failure.modified {}
let saved = try Data(contentsOf: file)
assert(saved == Data("edited".utf8))
try fm.removeItem(at: file)
do { try second.sync(source, install: false); assertionFailure() }
catch ScriptFolder.Failure.missing {
    let hint = ScriptFolder.Failure.missing.localizedDescription
    assert(hint.contains("Install for Safari") && hint.contains("Choose folder"))
}
assert(!fm.fileExists(atPath: file.path))
try second.sync(source, install: true)
assert(fm.fileExists(atPath: file.path))
try fm.removeItem(at: moved)
for install in [false, true] {
    do { try second.sync(source, install: install); assertionFailure() }
    catch ScriptFolder.Failure.folderMissing {
        let hint = ScriptFolder.Failure.folderMissing.localizedDescription
        assert(hint.contains("Choose folder") && hint.contains("Userscripts"))
    }
    assert(!fm.fileExists(atPath: moved.path))
    assert(defaults.string(forKey: "scriptFolder") == moved.path)
}
try fm.createDirectory(at: folder, withIntermediateDirectories: false)
try second.sync(source, install: true, selected: folder)
assert(defaults.string(forKey: "scriptFolder") == folder.path)
try ScriptFolder(defaults: defaults).sync(source, install: false)
""")
    binary = tmp_path / "folder"
    subprocess.run(
        ["swiftc", "macos/ScriptRefresh.swift", harness, "-o", binary], check=True
    )
    subprocess.run([binary, tmp_path.resolve()], check=True)
