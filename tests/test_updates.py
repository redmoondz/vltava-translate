import hashlib
import plistlib
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.skipif(sys.platform != "darwin", reason="Requires macOS")
def test_updater(tmp_path: Path):
    app = tmp_path / "Vltava Translate.app"
    contents = app / "Contents"
    (contents / "MacOS").mkdir(parents=True)
    (contents / "Info.plist").write_bytes(
        plistlib.dumps(
            {
                "CFBundleIdentifier": "com.redmoondz.vltava-translate",
                "CFBundleExecutable": "Vltava",
                "CFBundlePackageType": "APPL",
                "VltavaVersion": "0.2.0",
            }
        )
    )
    binary = contents / "MacOS/Vltava"
    binary.write_text("#!/bin/sh\nexit 0\n")
    binary.chmod(0o755)
    subprocess.run(["codesign", "-s", "-", str(app)], check=True)
    archive = tmp_path / "test.zip"
    subprocess.run(["ditto", "-ck", "--keepParent", app, archive], check=True)
    main = tmp_path / "main.swift"
    main.write_text(
        """
import AppKit
assert(downloadPercent(25, 100) == 25)
assert(downloadPercent(200, 100) == 100)
assert(downloadPercent(1, -1) == nil)
assert(downloadPercent(0, 0) == nil)
let notes = updateNotes("# Changes\\n- **Drag** the `button`\\n## Mac")
assert(notes.string == "Changes\\n• Drag the button\\nMac")
assert((notes.attribute(.font, at: 0, effectiveRange: nil) as! NSFont).pointSize > 13)
assert(updateNotes("").length == 0)
assert(UpdateHandoff.arguments(parent: 123, stageName: "bad") == nil)
let stageName = ".vltava-" + UUID().uuidString
let args = UpdateHandoff.arguments(parent: 123, stageName: stageName)!
assert(args == ["--updated", "123", stageName])
assert(UpdateHandoff.arguments(parent: 0, stageName: stageName) == nil)
assert(UpdateHandoff.arguments(parent: 123, stageName: ".vltava-../bad") == nil)
assert(releaseCaption(["VltavaVersion": "2.0.0", "VltavaReleaseDate": "2026-12-30"])
    == "Version 2.0.0 · Released 2026-12-30")
assert(releaseCaption(["VltavaVersion": "2.0.0"]) == "Version 2.0.0")
assert(releaseCaption([:]) == nil)
let root = URL(fileURLWithPath: FileManager.default.currentDirectoryPath)
let folder = root.appendingPathComponent(stageName)
let backup = folder.appendingPathComponent("Vltava Translate.app")
try FileManager.default.createDirectory(at: backup, withIntermediateDirectories: true)
assert(UpdateHandoff(arguments: args, parent: 123) != nil)
assert(UpdateHandoff(arguments: args, parent: 124) == nil)
let digest = "DIGEST"
func release(_ v: String, _ beta: Bool = false, _ hash: String? = "sha256:" + digest,
             _ host: String = "github.com") -> Release {
    Release(tag_name: "v" + v, draft: false, prerelease: beta, body: nil,
        assets: [.init(browser_download_url: "https://\\(host)/redmoondz/vltava-translate/releases/download/v\\(v)/Vltava-Translate-\\(v)-arm64.zip", digest: hash)])
}
let stable = release("0.2.0")
let releases = [release("0.10.0-beta.11", true), stable, release("0.10.0-beta.2", true)]
func pick(_ list: [Release], _ beta: Bool = false) -> String? {
    Release.latest(list, current: "0.2.0-beta.2", betas: beta)?.tag_name
}
assert(pick(releases) == "v0.2.0")
assert(pick(releases, true) == "v0.10.0-beta.11")
assert(pick([release("0.2.0-beta.2", true), release("0.1.9")], true) == nil)
assert(pick([release("0.2.0-beta.3"), release("0.3.0", true)]) == nil)
assert(stable.download != nil)
assert(release("0.2.0", false, nil).download == nil)
assert(release("0.2.0", false, "sha256:" + digest, "github.com.example").download == nil)
let suite = UUID().uuidString
let defaults = UserDefaults(suiteName: suite)!
defer { defaults.removePersistentDomain(forName: suite) }
let partial = folder.appendingPathComponent("update.zip")
try Data().write(to: partial)
let unrelated = folder.appendingPathComponent("keep.txt")
try Data().write(to: unrelated)
defaults.set(stageName, forKey: "pendingUpdateFolder")
UpdateHandoff.cleanPending(directory: root, defaults: defaults, ready: false)
assert(FileManager.default.fileExists(atPath: backup.path))
UpdateHandoff.cleanPending(directory: root, defaults: defaults, ready: true)
assert(!FileManager.default.fileExists(atPath: partial.path))
assert(!FileManager.default.fileExists(atPath: backup.path))
assert(FileManager.default.fileExists(atPath: unrelated.path))
assert(defaults.string(forKey: "pendingUpdateFolder") == nil)
let policy = UpdatePolicy(defaults: defaults)
let now = Date()
assert(policy.due(now))
policy.later(now)
assert(!policy.due(now + 86399))
assert(policy.due(now + 86400))
policy.skip(stable)
assert(!policy.show(stable) && policy.show(releases[0]))
defaults.set(false, forKey: "automaticUpdates")
assert(!policy.due(now + 90000))
let old = URL(fileURLWithPath: "old")
let next = URL(fileURLWithPath: "new")
try Data("a".utf8).write(to: old)
try Data("b".utf8).write(to: next)
func readOld() -> String { try! String(contentsOf: old, encoding: .utf8) }
do {
    try replaceAndLaunch(old, next) {
        assert(readOld() == "b")
        throw CocoaError(.fileReadUnknown)
    }
    assertionFailure()
} catch { assert(readOld() == "a") }
try replaceAndLaunch(old, next) { assert(readOld() == "b") }
assert(readOld() == "b")
let zip = URL(fileURLWithPath: "test.zip")
let staging = URL(fileURLWithPath: "stage")
try FileManager.default.createDirectory(at: staging, withIntermediateDirectories: false)
assert((try? stable.unpack(zip, into: staging)) != nil)
assert((try? release("0.2.1").unpack(zip, into: staging)) == nil)
try Data("bad".utf8).write(to: zip)
assert((try? stable.unpack(zip, into: staging)) == nil)
""".replace("DIGEST", hashlib.sha256(archive.read_bytes()).hexdigest())
    )
    exe = tmp_path / "updates"
    subprocess.run(
        [
            "swiftc",
            "-swift-version",
            "5",
            "macos/Updates.swift",
            "macos/Delta.swift",
            main,
            "-o",
            exe,
        ],
        check=True,
    )
    subprocess.run([exe], cwd=tmp_path, check=True)


@pytest.mark.skipif(sys.platform != "darwin", reason="Requires macOS")
def test_download_progress(tmp_path: Path):
    import threading
    import time
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class Payload(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Length", str(65536 * 50))
            self.end_headers()
            for _ in range(50):
                self.wfile.write(bytes(65536))
                time.sleep(0.035)

    with HTTPServer(("127.0.0.1", 0), Payload) as server:
        main = tmp_path / "main.swift"
        main.write_text(
            """
import AppKit
let app = NSApplication.shared
Task { @MainActor in
    let label = NSTextField(labelWithString: "")
    let bar = NSProgressIndicator()
    let controller = UpdateController()
    var samples = Set<Int>()
    let monitor = Task { @MainActor in
        while !Task.isCancelled {
            if bar.doubleValue > 0 && bar.doubleValue < 100 { samples.insert(Int(bar.doubleValue)) }
            try? await Task.sleep(nanoseconds: 100_000_000)
        }
    }
    do {
        try await controller.download(URL(string:"http://127.0.0.1:PORT/")!,
            to: URL(fileURLWithPath:"download.zip"), bar:bar, label:label)
        exit(2) // Insecure transport must not reach installation.
    } catch {
        monitor.cancel()
        exit(samples.count > 3 && label.stringValue.contains("%") ? 0 : 1)
    }
}
app.run()
""".replace("PORT", str(server.server_port))
        )
        exe = tmp_path / "progress"
        subprocess.run(
            ["swiftc", "macos/Updates.swift", "macos/Delta.swift", main, "-o", exe],
            check=True,
        )
        threading.Thread(target=server.handle_request, daemon=True).start()
        subprocess.run([exe], cwd=tmp_path, timeout=15, check=True)
        assert not (tmp_path / "download.zip").exists()
