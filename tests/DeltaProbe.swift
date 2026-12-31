import Foundation

@main
struct Probe {
    @MainActor static func main() async throws {
        let args = CommandLine.arguments
        let current = URL(fileURLWithPath: args[1])
        let full = URL(fileURLWithPath: args[2])
        let patch = URL(fileURLWithPath: args[3])
        let stage = current.deletingLastPathComponent().appendingPathComponent("stage")
        let fm = FileManager.default
        let version = args[7] == "real" ? "1.6.0" : "1.5.0"
        let base = "https://github.com/redmoondz/vltava-translate/releases/download/v" + version + "/"
        let cases = args[7] == "faults" ? ["ok", "absent", "network", "digest", "missing", "both"] :
            [args[7] == "real" ? "ok" : "reject"]
        for mode in cases {
            try fm.createDirectory(at: stage, withIntermediateDirectories: false)
            defer { try? fm.removeItem(at: stage) }
            let resource = current.appendingPathComponent("Contents/Resources/shared")
            if mode == "missing" { try fm.removeItem(at: resource) }
            var assets = [Release.Asset(browser_download_url: base + full.lastPathComponent, digest: "sha256:" + args[5])]
            if mode != "absent" {
                assets.append(.init(browser_download_url: base + patch.lastPathComponent, digest: "sha256:" + args[6]))
            }
            let release = Release(tag_name: "v" + version, draft: false, prerelease: false, body: nil, assets: assets)
            var calls = [String]()
            var phases = [String]()
            do {
                let app = try await release.prepare(current: current, stage: stage, status: { phases.append($0) }) { url, zip in
                    let delta = url.lastPathComponent == patch.lastPathComponent
                    calls.append(delta ? "delta" : "full")
                    if mode == "network" && delta { throw URLError(.timedOut) }
                    if mode == "both" || (mode == "digest" && delta) {
                        try Data("invalid".utf8).write(to: zip)
                    } else { try fm.copyItem(at: delta ? patch : full, to: zip) }
                }
                precondition(mode != "both")
                precondition(tryList(stage) == ["Vltava Translate.app"])
                if args[7] != "real" {
                    let resources = app.appendingPathComponent("Contents/Resources")
                    precondition(Set(tryList(resources)) == ["shared", "added"])
                } else {
                    try fm.moveItem(at: app, to: stage.deletingLastPathComponent().appendingPathComponent("result.app"))
                }
            } catch {
                guard mode == "both" else { throw error }
                precondition(tryList(stage).isEmpty)
            }
            let expected = mode == "ok" ? ["delta"] : mode == "absent" ? ["full"] : ["delta","full"]
            precondition(calls == expected, "\(mode) \(calls) \(phases)")
            precondition(phases.contains("Downloading full update instead…") == (expected.count == 2))
            if mode == "ok" { precondition(phases == ["Downloading delta update…", "Applying changes…", "Verifying installation…"]) }
            precondition(fm.fileExists(atPath: current.path))
            if mode == "missing" { try Data("unchanged".utf8).write(to: resource) }
        }
    }

    static func tryList(_ directory: URL) -> [String] {
        try! FileManager.default.contentsOfDirectory(atPath: directory.path)
    }
}
