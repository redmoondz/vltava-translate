import AppKit
import CryptoKit

func releaseCaption(_ info: [String: Any]) -> String? {
    guard let version = info["VltavaVersion"] as? String, !version.isEmpty else { return nil }
    let label = "Version \(version)"
    guard let date = info["VltavaReleaseDate"] as? String, !date.isEmpty else { return label }
    return "\(label) · Released \(date)"
}

func updateNotes(_ body: String) -> NSAttributedString {
    let output = NSMutableAttributedString()
    for raw in body.prefix(12000).components(separatedBy: .newlines) {
        var line = raw.trimmingCharacters(in: .whitespaces)
        let hashes = line.prefix(while: { $0 == "#" }).count
        let heading = (1...6).contains(hashes) && line.dropFirst(hashes).first == " "
        if heading { line.removeFirst(hashes + 1) }
        if ["- ", "* ", "+ "].contains(String(line.prefix(2))) {
            line = "• " + line.dropFirst(2)
        }
        let parsed = try? AttributedString(markdown: line,
            options: .init(interpretedSyntax: .inlineOnlyPreservingWhitespace))
        let text = parsed.map { String($0.characters) } ?? line
        let font = heading ? NSFont.boldSystemFont(ofSize: 15) : NSFont.systemFont(ofSize: 13)
        output.append(NSAttributedString(string: (output.length == 0 ? "" : "\n") + text,
            attributes: [.font: font, .foregroundColor: NSColor.labelColor]))
    }
    return output
}

func downloadPercent(_ received: Int64, _ total: Int64) -> Int? {
    guard total > 0 else { return nil }
    return Int(min(100, max(0, Double(received) * 100 / Double(total))))
}

struct UpdateHandoff {
    private let pid: Int32

    private static func valid(_ name: String) -> Bool {
        name.hasPrefix(".vltava-") && UUID(uuidString: String(name.dropFirst(8))) != nil
    }

    static func arguments(parent: Int32, stageName: String) -> [String]? {
        guard parent > 1, valid(stageName) else { return nil }
        return ["--updated", String(parent), stageName]
    }

    init?(arguments: [String], parent: Int32) {
        guard arguments.count == 3, let pid = Int32(arguments[1]),
              parent == pid || parent == 1,
              Self.arguments(parent: pid, stageName: arguments[2]) == arguments else { return nil }
        self.pid = pid
    }

    func waitForExit() {
        for _ in 0..<150 {
            if kill(pid, 0) != 0 { return }
            Thread.sleep(forTimeInterval: 0.1)
        }
    }

    static func cleanPending(directory: URL, defaults: UserDefaults, ready: Bool) {
        guard ready, let name = defaults.string(forKey: "pendingUpdateFolder"), valid(name) else { return }
        let stage = directory.appendingPathComponent(name)
        let fm = FileManager.default
        if fm.fileExists(atPath: stage.path) {
            guard (try? stage.resourceValues(forKeys: [.isSymbolicLinkKey]).isSymbolicLink) == false else { return }
            for item in ["update.zip", "manifest.json", "Vltava Translate.app"] {
                let file = stage.appendingPathComponent(item)
                if fm.fileExists(atPath: file.path) {
                    do { try fm.removeItem(at: file) } catch { return }
                }
            }
            _ = rmdir(stage.path)
        }
        if defaults.string(forKey: "pendingUpdateFolder") == name {
            defaults.removeObject(forKey: "pendingUpdateFolder")
        }
    }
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

enum UpdateError: Error { case invalid }

func runTool(_ path: String, _ arguments: [String], output: FileHandle = .nullDevice) throws {
    let task = Process()
    task.executableURL = URL(fileURLWithPath: path)
    task.arguments = arguments
    task.standardOutput = output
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
    var version: String { String(tag_name.dropFirst()) }

    // Only canonical stable and numbered beta tags are supported.
    static func components(_ value: String) -> [Int]? {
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

    var download: Download? {
        asset(named: "Vltava-Translate-\(version)-arm64.zip")
    }

    func asset(named name: String) -> Download? {
        let base = "https://github.com/redmoondz/vltava-translate/releases/download"
        let path = "\(base)/\(tag_name)/\(name)"
        guard let asset = assets.first(where: { $0.browser_download_url == path }),
              let digest = asset.digest, digest.hasPrefix("sha256:"), digest.count == 71,
              digest.dropFirst(7).allSatisfy({ $0.isHexDigit }),
              let url = URL(string: path) else { return nil }
        return (url, String(digest.dropFirst(7)).lowercased())
    }

    func unpack(_ zip: URL, into stage: URL) throws -> URL {
        guard try Self.checksum(zip) == download?.hash else { throw UpdateError.invalid }
        try runTool("/usr/bin/ditto", ["-x", "-k", zip.path, stage.path])
        let app = stage.appendingPathComponent("Vltava Translate.app")
        try verify(app)
        return app
    }

    func verify(_ app: URL) throws {
        let info = app.appendingPathComponent("Contents/Info.plist")
        let plist = try PropertyListSerialization.propertyList(from: Data(contentsOf: info), format: nil)
        guard let fields = plist as? [String: Any],
              fields["CFBundleIdentifier"] as? String == "com.redmoondz.vltava-translate",
              fields["CFBundleExecutable"] as? String == "Vltava",
              fields["VltavaVersion"] as? String == version,
              let files = FileManager.default.enumerator(atPath: app.path) else { throw UpdateError.invalid }
        for case let file as String in files {
            if try app.appendingPathComponent(file).resourceValues(forKeys: [.isSymbolicLinkKey]).isSymbolicLink == true {
                throw UpdateError.invalid
            }
        }
        try runTool("/usr/bin/codesign", ["--verify", "--deep", "--strict", app.path])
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
        let notes = updateNotes(release.body ?? "")
        if notes.length > 0 {
            let scroll = NSScrollView(frame: NSRect(x: 0, y: 0, width: 360, height: 210))
            scroll.hasVerticalScroller = true
            let text = NSTextView(frame: scroll.contentView.bounds)
            text.isEditable = false
            text.autoresizingMask = [.width]
            text.isVerticallyResizable = true
            text.textContainerInset = NSSize(width: 6, height: 6)
            text.textStorage?.setAttributedString(notes)
            scroll.documentView = text
            alert.accessoryView = scroll
        }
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

    func download(_ url: URL, to zip: URL, bar: NSProgressIndicator, label: NSTextField) async throws {
        var monitor: Task<Void, Never>?
        defer { monitor?.cancel() }
        try await withCheckedThrowingContinuation { (done: CheckedContinuation<Void, Error>) in
            let task = session.downloadTask(with: url) { file, response, error in
                do {
                    if let error { throw error }
                    guard let file, (response as? HTTPURLResponse)?.statusCode == 200,
                          response?.url?.scheme == "https" else { throw UpdateError.invalid }
                    try FileManager.default.moveItem(at: file, to: zip)
                    done.resume()
                } catch { done.resume(throwing: error) }
            }
            monitor = Task { @MainActor in
                while !Task.isCancelled {
                    let received = task.countOfBytesReceived
                    let total = task.countOfBytesExpectedToReceive
                    let size = ByteCountFormatter.string(fromByteCount: received, countStyle: .file)
                    if let percent = downloadPercent(received, total) {
                        bar.isIndeterminate = false
                        bar.doubleValue = Double(percent)
                        label.stringValue = "\(percent)%  ·  \(size) of " +
                            ByteCountFormatter.string(fromByteCount: total, countStyle: .file)
                    } else { label.stringValue = size + " downloaded" }
                    try? await Task.sleep(nanoseconds: 100_000_000)
                }
            }
            task.resume()
        }
    }

    private func install(_ release: Release) async throws {
        guard policy.defaults.string(forKey: "pendingUpdateFolder") == nil else {
            message("The previous update has not finished. Open Setup and restart the helper before trying again.")
            return
        }
        let progress = NSAlert()
        progress.messageText = "Downloading Vltava Translate " + release.tag_name
        progress.informativeText = "The app will restart automatically. Keep it open until the update finishes."
        let bar = NSProgressIndicator(frame: NSRect(x: 0, y: 0, width: 300, height: 16))
        bar.isIndeterminate = true
        bar.startAnimation(nil)
        let label = NSTextField(labelWithString: "Connecting…")
        let view = NSView(frame: NSRect(x: 0, y: 0, width: 300, height: 44))
        label.frame = NSRect(x: 0, y: 22, width: 300, height: 20)
        view.addSubview(label)
        view.addSubview(bar)
        progress.accessoryView = view
        progress.addButton(withTitle: "Installing…").isEnabled = false
        progress.layout()
        progress.window.center()
        progress.window.makeKeyAndOrderFront(nil)
        defer { progress.window.orderOut(nil) }
        let fm = FileManager.default
        let current = Bundle.main.bundleURL
        let stage = current.deletingLastPathComponent().appendingPathComponent(".vltava-\(UUID())")
        try fm.createDirectory(at: stage, withIntermediateDirectories: false, attributes: [.posixPermissions: 0o700])
        policy.defaults.set(stage.lastPathComponent, forKey: "pendingUpdateFolder")
        let next: URL
        do {
            next = try await release.prepare(current: current, stage: stage, status: { phase in
                progress.messageText = phase
                label.stringValue = phase.hasPrefix("Downloading") ? "Connecting…" : "100%  ·  Download complete"
                bar.doubleValue = 0
                bar.isIndeterminate = true
                bar.startAnimation(nil)
                progress.layout()
            }) { url, zip in
                try await self.download(url, to: zip, bar: bar, label: label)
            }
            guard current.lastPathComponent == next.lastPathComponent else { throw UpdateError.invalid }
        } catch {
            try? fm.removeItem(at: stage)
            policy.defaults.removeObject(forKey: "pendingUpdateFolder")
            throw error
        }
        bar.isIndeterminate = false
        bar.doubleValue = 100
        progress.messageText = "Restarting Vltava Translate…"
        label.stringValue = "Update verified. Restarting…"
        progress.layout()
        try? await Task.sleep(nanoseconds: 600_000_000)
        // Start the verified binary directly. It waits for the old helper to stop.
        guard let args = UpdateHandoff.arguments(parent: getpid(), stageName: stage.lastPathComponent)
        else { throw UpdateError.invalid }
        do {
            try replaceAndLaunch(current, next) {
                let launcher = Process()
                launcher.executableURL = current.appendingPathComponent("Contents/MacOS/Vltava")
                launcher.arguments = args
                try launcher.run()
            }
        } catch {
            // Delete only the candidate after rollback, never an unrecovered original.
            if Bundle(url: next)?.infoDictionary?["VltavaVersion"] as? String == String(release.tag_name.dropFirst()) {
                UpdateHandoff.cleanPending(directory: current.deletingLastPathComponent(), defaults: policy.defaults, ready: true)
            }
            throw error
        }
        NSApp.terminate(nil)
    }
}
