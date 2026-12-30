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
