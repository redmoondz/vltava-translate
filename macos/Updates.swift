import AppKit
import CryptoKit

func releaseCaption(_ info: [String: Any]) -> String? {
    guard let version = info["VltavaVersion"] as? String, !version.isEmpty else { return nil }
    let label = "Version \(version)"
    guard let date = info["VltavaReleaseDate"] as? String, !date.isEmpty else { return label }
    return "\(label) · Released \(date)"
}

struct UpdatePolicy {
    let defaults: UserDefaults

    init(defaults: UserDefaults = .standard) {
        self.defaults = defaults
        defaults.register(defaults: ["automaticUpdates": true])
    }

    func due(_ now: Date) -> Bool {
        defaults.bool(forKey: "automaticUpdates") &&
            now >= (defaults.object(forKey: "nextUpdateCheck") as? Date ?? .distantPast)
    }

    func later(_ now: Date) {
        defaults.set(now + 86400, forKey: "nextUpdateCheck")
    }

    func skip(_ release: Release) { defaults.set(release.tag_name, forKey: "skippedUpdate") }
    func show(_ release: Release) -> Bool { defaults.string(forKey: "skippedUpdate") != release.tag_name }
}

private enum UpdateError: Error { case invalid }

private func runTool(_ path: String, _ arguments: [String]) throws {
    let task = Process()
    task.executableURL = URL(fileURLWithPath: path)
    task.arguments = arguments
    task.standardOutput = FileHandle.nullDevice
    task.standardError = FileHandle.nullDevice
    try task.run()
    task.waitUntilExit()
    guard task.terminationStatus == 0 else { throw UpdateError.invalid }
}

struct Release: Decodable {
    struct Asset: Decodable {
        let browser_download_url: String
        let digest: String?
    }
    let tag_name: String
    let draft: Bool
    let prerelease: Bool
    let body: String?
    let assets: [Asset]
    private var version: String { String(tag_name.dropFirst()) }

    // Only canonical stable and numbered beta tags are supported.
    private static func components(_ value: String) -> [Int]? {
        let parts = value.components(separatedBy: "-beta.")
        let numbers = parts[0].components(separatedBy: ".")
        func number(_ s: String) -> Int? {
            guard let n = Int(s), n >= 0, String(n) == s else { return nil }
            return n
        }
        let core = numbers.compactMap(number)
        guard core.count == 3, numbers.count == 3 else { return nil }
        if parts.count == 1 { return core + [1, 0] }
        guard parts.count == 2, let beta = number(parts[1]) else { return nil }
        return core + [0, beta]
    }

    static func latest(_ list: [Release], current: String, betas: Bool) -> Release? {
        guard var best = components(current) else { return nil }
        var result: Release?
        for item in list where !item.draft && item.tag_name.hasPrefix("v") {
            guard let key = components(item.version),
                  (betas || (!item.prerelease && key[3] == 1)),
                  best.lexicographicallyPrecedes(key) else { continue }
            best = key
            result = item
        }
        return result
    }

    var download: (url: URL, hash: String)? {
        let base = "https://github.com/redmoondz/vltava-translate/releases/download"
        let path = "\(base)/\(tag_name)/Vltava-Translate-\(version)-arm64.zip"
        guard let asset = assets.first(where: { $0.browser_download_url == path }),
              let digest = asset.digest, digest.hasPrefix("sha256:"), digest.count == 71,
              digest.dropFirst(7).allSatisfy({ $0.isHexDigit }),
              let url = URL(string: path) else { return nil }
        return (url, String(digest.dropFirst(7)).lowercased())
    }

    func unpack(_ zip: URL, into stage: URL) throws -> URL {
        let data = try Data(contentsOf: zip, options: .mappedIfSafe)
        let hash = SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
        guard hash == download?.hash else { throw UpdateError.invalid }
        try runTool("/usr/bin/ditto", ["-x", "-k", zip.path, stage.path])
        let app = stage.appendingPathComponent("Vltava Translate.app")
        let info = app.appendingPathComponent("Contents/Info.plist")
        let plist = try PropertyListSerialization.propertyList(from: Data(contentsOf: info), format: nil)
        guard let fields = plist as? [String: Any],
              fields["CFBundleIdentifier"] as? String == "com.redmoondz.vltava-translate",
              fields["CFBundleExecutable"] as? String == "Vltava",
              fields["VltavaVersion"] as? String == version,
              let files = FileManager.default.enumerator(atPath: stage.path) else { throw UpdateError.invalid }
        for case let file as String in files {
            if try stage.appendingPathComponent(file).resourceValues(forKeys: [.isSymbolicLinkKey]).isSymbolicLink == true {
                throw UpdateError.invalid
            }
        }
        try runTool("/usr/bin/codesign", ["--verify", "--deep", "--strict", app.path])
        return app
    }
}

private func exchange(_ current: URL, _ next: URL) throws {
    guard renamex_np(current.path, next.path, UInt32(RENAME_SWAP)) == 0 else {
        throw UpdateError.invalid
    }
}

func replaceAndLaunch(_ current: URL, _ next: URL, launch: () throws -> Void) throws {
    try exchange(current, next)
    do { try launch() }
    catch {
        try exchange(current, next)
        throw error
    }
}

@MainActor
final class UpdateController: NSObject {
    private let policy = UpdatePolicy()
    private var busy = false
    private let session = URLSession(configuration: .ephemeral)

    func configure(_ menu: NSMenu) {
        let manual = menu.addItem(withTitle: "Check for Updates…", action: #selector(checkNow), keyEquivalent: "")
        manual.target = self
        let auto = menu.addItem(withTitle: "Check Automatically", action: #selector(toggle(_:)), keyEquivalent: "")
        auto.target = self
        auto.state = policy.defaults.bool(forKey: "automaticUpdates") ? .on : .off
    }

    @objc private func toggle(_ sender: NSMenuItem) {
        sender.state = sender.state == .on ? .off : .on
        policy.defaults.set(sender.state == .on, forKey: "automaticUpdates")
        check()
    }

    func start() {
        check()
        Timer.scheduledTimer(withTimeInterval: 300, repeats: true) { [weak self] _ in
            Task { @MainActor in self?.check() }
        }
    }

    @objc private func checkNow() { check(manual: true) }

    private func check(manual: Bool = false) {
        guard !busy, manual || policy.due(Date()) else { return }
        busy = true
        if !manual { policy.later(Date()) }
        Task {
            defer { busy = false }
            do {
                let url = URL(string: "https://api.github.com/repos/redmoondz/vltava-translate/releases?per_page=100")!
                let (data, response) = try await session.data(from: url)
                guard (response as? HTTPURLResponse)?.statusCode == 200,
                      let current = Bundle.main.infoDictionary?["VltavaVersion"] as? String else {
                    throw UpdateError.invalid
                }
                let list = try JSONDecoder().decode([Release].self, from: data)
                let betas = policy.defaults.bool(forKey: "includeBetas")
                guard let release = Release.latest(list, current: current, betas: betas) else {
                    if manual { message("Vltava Translate is up to date.") }
                    return
                }
                if manual || (policy.defaults.bool(forKey: "automaticUpdates") && policy.show(release)) {
                    await offer(release)
                }
            } catch {
                if manual { message("Could not check GitHub for updates. Try again later.") }
            }
        }
    }

    private func message(_ text: String) {
        let alert = NSAlert()
        alert.messageText = text
        NSApp.activate(ignoringOtherApps: true)
        alert.runModal()
    }

    private func offer(_ release: Release) async {
        let alert = NSAlert()
        alert.messageText = "Vltava Translate \(release.tag_name) is available"
        alert.informativeText = String((release.body ?? "").prefix(900))
        for button in ["Install and Restart", "Later", "Skip This Version"] {
            alert.addButton(withTitle: button)
        }
        NSApp.activate(ignoringOtherApps: true)
        switch alert.runModal() {
        case .alertFirstButtonReturn:
            do { try await install(release) }
            catch { message("Update failed. Check your connection, available disk space and permission to replace the app.") }
        case .alertThirdButtonReturn: policy.skip(release)
        default: policy.later(Date())
        }
    }

    private func install(_ release: Release) async throws {
        guard let asset = release.download else { throw UpdateError.invalid }
        let (zip, response) = try await session.download(from: asset.url)
        let fm = FileManager.default
        defer { try? fm.removeItem(at: zip) }
        guard (response as? HTTPURLResponse)?.statusCode == 200, response.url?.scheme == "https"
        else { throw UpdateError.invalid }
        let current = Bundle.main.bundleURL
        let stage = current.deletingLastPathComponent().appendingPathComponent(".vltava-\(UUID())")
        try fm.createDirectory(at: stage, withIntermediateDirectories: false, attributes: [.posixPermissions: 0o700])
        let next: URL
        do {
            next = try await Task.detached { try release.unpack(zip, into: stage) }.value
            guard current.lastPathComponent == next.lastPathComponent else { throw UpdateError.invalid }
        } catch {
            try? fm.removeItem(at: stage)
            throw error
        }
        // Start the previous executable from the backup. It can restore itself if open fails.
        try replaceAndLaunch(current, next) {
            let launcher = Process()
            launcher.executableURL = next.appendingPathComponent("Contents/MacOS/Vltava")
            launcher.arguments = ["--finish-update", String(getpid())]
            try launcher.run()
        }
        NSApp.terminate(nil)
    }

    nonisolated static func finishIfNeeded() {
        let args = CommandLine.arguments
        guard args.dropFirst().first == "--finish-update" else { return }
        let backup = Bundle.main.bundleURL
        let stage = backup.deletingLastPathComponent()
        let current = stage.deletingLastPathComponent().appendingPathComponent("Vltava Translate.app")
        // No paths are accepted from arguments. Only a staged backup can perform recovery.
        guard args.count == 3, let parent = Int32(args[2]), parent > 1,
              parent == getppid() || getppid() == 1,
              backup.lastPathComponent == current.lastPathComponent,
              stage.lastPathComponent.hasPrefix(".vltava-"),
              UUID(uuidString: String(stage.lastPathComponent.dropFirst(8))) != nil,
              Bundle(url: current)?.bundleIdentifier == "com.redmoondz.vltava-translate"
        else { exit(1) }
        while kill(parent, 0) == 0 { Thread.sleep(forTimeInterval: 0.2) }
        do {
            try runTool("/usr/bin/open", ["-n", current.path, "--args", "--updated"])
        } catch {
            do {
                try exchange(current, backup)
                try runTool("/usr/bin/open", ["-n", current.path])
            } catch { exit(1) }
        }
        try? FileManager.default.removeItem(at: backup)
        _ = rmdir(stage.path)
        exit(0)
    }
}
