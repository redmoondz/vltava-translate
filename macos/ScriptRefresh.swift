import CryptoKit
import Foundation

enum ScriptRefresh {
    // The first distributed build stored the chosen folder but no digest.
    static let betaOne = "2d31010250a53bd6c5e8960402ffb419db4e9a25c46ad9e96d12d6bfcb4198ce"

    static func digest(_ data: Data) -> String {
        SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
    }

    static func refresh(source: URL, target: URL, previous: String) throws -> Bool {
        guard target.standardizedFileURL.path == target.resolvingSymlinksInPath().path,
              FileManager.default.fileExists(atPath: target.path) else { return false }
        let info = try target.resourceValues(forKeys: [.isRegularFileKey, .fileSizeKey])
        guard info.isRegularFile == true, let size = info.fileSize, size < 8_388_608 else { return false }
        let current = try Data(contentsOf: target)
        let bundled = try Data(contentsOf: source)
        if current == bundled { return true }
        guard digest(current) == previous else { return false }
        try bundled.write(to: target, options: .atomic)
        return true
    }
}

struct ScriptFolder {
    enum Failure: Error { case modified, missing, unsafe }
    static let standard = FileManager.default.homeDirectoryForCurrentUser
        .appendingPathComponent("Library/Containers/com.userscripts.macos.Userscripts-Extension/Data/Documents/scripts", isDirectory: true)
    let defaults: UserDefaults

    var location: URL {
        var stale = false
        if let data = defaults.data(forKey: "scriptBookmark") {
            let base: URL.BookmarkResolutionOptions = [.withoutUI, .withoutMounting]
            for options in [base.union(.withSecurityScope), base] {
                if let url = try? URL(resolvingBookmarkData: data, options: options,
                                      relativeTo: nil, bookmarkDataIsStale: &stale) {
                    return url
                }
            }
        }
        guard let path = defaults.string(forKey: "scriptFolder") else { return Self.standard }
        return URL(fileURLWithPath: path, isDirectory: true)
    }

    func sync(_ source: URL, install: Bool, selected: URL? = nil) throws {
        let folder = selected ?? location
        let scoped = folder.startAccessingSecurityScopedResource()
        defer { if scoped { folder.stopAccessingSecurityScopedResource() } }
        let fm = FileManager.default
        guard folder.standardizedFileURL.path == folder.resolvingSymlinksInPath().path else {
            throw Failure.unsafe
        }
        if install { try fm.createDirectory(at: folder, withIntermediateDirectories: true) }
        let target = folder.appendingPathComponent(source.lastPathComponent)
        let bundled = try Data(contentsOf: source)
        do {
            let info = try fm.attributesOfItem(atPath: target.path)
            guard info[.type] as? FileAttributeType == .typeRegular else { throw Failure.unsafe }
            let managed = defaults.string(forKey: "scriptFolder") != nil && folder.path == location.path
            let previous = managed ? defaults.string(forKey: "scriptDigest") ?? ScriptRefresh.betaOne : ""
            guard try ScriptRefresh.refresh(source: source, target: target, previous: previous) else {
                throw Failure.modified
            }
        } catch CocoaError.fileReadNoSuchFile {
            guard install else { throw Failure.missing }
            try bundled.write(to: target, options: .withoutOverwriting)
        }
        // Renew on success, including migration of legacy path-only preferences.
        let bookmark = (try? folder.bookmarkData(options: .withSecurityScope)) ??
            (try? folder.bookmarkData(options: .minimalBookmark))
        if let bookmark { defaults.set(bookmark, forKey: "scriptBookmark") }
        else if selected != nil { defaults.removeObject(forKey: "scriptBookmark") }
        defaults.set(folder.path, forKey: "scriptFolder")
        defaults.set(ScriptRefresh.digest(bundled), forKey: "scriptDigest")
    }
}
