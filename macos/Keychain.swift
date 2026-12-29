import Foundation
import Security

struct Keychain {
    let service: String
    private var query: [String: Any] {
        [kSecClass as String: kSecClassGenericPassword,
         kSecAttrService as String: service,
         kSecAttrAccount as String: "Azure Translator"]
    }

    func read() -> Data? {
        var request = query
        request[kSecReturnData as String] = true
        request[kSecMatchLimit as String] = kSecMatchLimitOne
        var item: CFTypeRef?
        guard SecItemCopyMatching(request as CFDictionary, &item) == errSecSuccess else { return nil }
        return item as? Data
    }

    func save(_ value: Data) -> Bool {
        let changes = [kSecValueData as String: value]
        let result = SecItemUpdate(query as CFDictionary, changes as CFDictionary)
        if result == errSecSuccess { return true }
        guard result == errSecItemNotFound else { return false }
        var record = query
        record[kSecValueData as String] = value
        record[kSecAttrLabel as String] = "Vltava Translate · Azure"
        return SecItemAdd(record as CFDictionary, nil) == errSecSuccess
    }

    func remove() -> Bool {
        let result = SecItemDelete(query as CFDictionary)
        return result == errSecSuccess || result == errSecItemNotFound
    }
}
