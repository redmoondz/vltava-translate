import Foundation
import CryptoKit

private struct DeltaManifest: Decodable {
    struct Entry: Decodable {
        let sha256: String
        let mode: Int
    }
    let format: Int
    let source: String
    let target: String
    let files: [String: Entry]
}

extension Release {
    typealias Download = (url: URL, hash: String)

    static func checksum(_ file: URL) throws -> String {
        let handle = try FileHandle(forReadingFrom: file)
        defer { try? handle.close() }
        var hash = SHA256()
        while let block = try handle.read(upToCount: 1024 * 1024), !block.isEmpty {
            hash.update(data: block)
        }
        return hash.finalize().map { String(format: "%02x", $0) }.joined()
    }

    private func delta(for source: String) -> Download? {
        guard let old = Self.components(source), old[3] == 1,
              let next = Self.components(version), old.lexicographicallyPrecedes(next) else { return nil }
        return asset(named: "Vltava-Delta-\(source)-\(version).zip")
    }

    // Stream only a literal digest or manifest to an explicitly chosen path.
    // No directory entries or symlinks from the patch are unpacked.
    private func extract(_ member: String, from zip: URL, to file: URL) throws {
        try Data().write(to: file, options: .withoutOverwriting)
        let output = try FileHandle(forWritingTo: file)
        defer { try? output.close() }
        try runTool("/usr/bin/unzip", ["-p", zip.path, member], output: output)
    }

    private func reconstruct(_ zip: URL, hash: String, current: URL, source: String, stage: URL) throws -> URL {
        guard try Self.checksum(zip) == hash else { throw UpdateError.invalid }
        let fm = FileManager.default
        let index = stage.appendingPathComponent("manifest.json")
        try extract("manifest.json", from: zip, to: index)
        let manifest = try JSONDecoder().decode(DeltaManifest.self, from: Data(contentsOf: index))
        try fm.removeItem(at: index)
        guard manifest.format == 1, manifest.source == source, manifest.target == version,
              !manifest.files.isEmpty else { throw UpdateError.invalid }
        let app = stage.appendingPathComponent("Vltava Translate.app")
        let root = current.resolvingSymlinksInPath()
        for (path, entry) in manifest.files {
            guard path.hasPrefix("Contents/"),
                  path.components(separatedBy: "/").allSatisfy({ !["", ".", ".."].contains($0) }),
                  !path.contains("\0"), entry.sha256.count == 64, entry.sha256.allSatisfy({ $0.isHexDigit }),
                  (0...0o777).contains(entry.mode) else { throw UpdateError.invalid }
            let old = root.appendingPathComponent(path)
            let file = app.appendingPathComponent(path)
            try fm.createDirectory(at: file.deletingLastPathComponent(), withIntermediateDirectories: true)
            if fm.fileExists(atPath: old.path) {
                guard old.resolvingSymlinksInPath().path == old.path,
                      try old.resourceValues(forKeys: [.isRegularFileKey]).isRegularFile == true else {
                    throw UpdateError.invalid
                }
                try fm.copyItem(at: old, to: file)
                if try Self.checksum(file) != entry.sha256 { try fm.removeItem(at: file) }
            }
            if !fm.fileExists(atPath: file.path) {
                try extract(entry.sha256, from: zip, to: file)
                guard try Self.checksum(file) == entry.sha256 else { throw UpdateError.invalid }
            }
            try fm.setAttributes([.posixPermissions: entry.mode], ofItemAtPath: file.path)
        }
        return app
    }

    @MainActor
    func prepare(current: URL, stage: URL, status: (String) -> Void,
                 fetch: (URL, URL) async throws -> Void) async throws -> URL {
        guard let full = download else { throw UpdateError.invalid }
        let info = current.appendingPathComponent("Contents/Info.plist")
        let source = (try? PropertyListDecoder().decode(InstalledVersion.self, from: Data(contentsOf: info)))?.VltavaVersion
        let fm = FileManager.default
        let zip = stage.appendingPathComponent("update.zip")
        let patch = source.flatMap { delta(for: $0) }
        if let source, let patch {
            do {
                status("Downloading delta update…")
                try await fetch(patch.url, zip)
                status("Applying changes…")
                let app = try await Task.detached {
                    try reconstruct(zip, hash: patch.hash, current: current, source: source, stage: stage)
                }.value
                status("Verifying installation…")
                try await Task.detached { try verify(app) }.value
                try fm.removeItem(at: zip)
                return app
            } catch {
                // A failed patch must never leave files in the full extraction.
                for name in ["update.zip", "manifest.json", "Vltava Translate.app"] {
                    let file = stage.appendingPathComponent(name)
                    if fm.fileExists(atPath: file.path) { try fm.removeItem(at: file) }
                }
            }
        }
        status(patch == nil ? "Downloading full update…" : "Downloading full update instead…")
        defer { try? fm.removeItem(at: zip) }
        try await fetch(full.url, zip)
        status("Verifying installation…")
        return try await Task.detached { try unpack(zip, into: stage) }.value
    }

    private struct InstalledVersion: Decodable {
        let VltavaVersion: String
    }
}
