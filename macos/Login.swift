import AppKit
import ServiceManagement

protocol LoginService {
    var status: SMAppService.Status { get }
    func register() throws
    func unregister() throws
}

extension SMAppService: LoginService {}

final class LoginController: NSObject, NSMenuDelegate {
    private let service: LoginService
    private let defaults: UserDefaults
    private let ask: () -> Bool
    private let report: (String) -> Void
    private let item = NSMenuItem(title: "Open at Login", action: #selector(toggle), keyEquivalent: "")

    init(service: LoginService = SMAppService.mainApp, defaults: UserDefaults = .standard,
         ask: @escaping () -> Bool = {
             NSApp.activate(ignoringOtherApps: true)
             let alert = NSAlert()
             alert.messageText = "Open Vltava Translate at login?"
             alert.informativeText = "Start in the menu bar when you sign in. You can change this anytime from the menu bar."
             alert.addButton(withTitle: "Open at Login")
             alert.addButton(withTitle: "No Thanks").keyEquivalent = "\u{1b}"
             return alert.runModal() == .alertFirstButtonReturn
         }, report: @escaping (String) -> Void = { message in
             let alert = NSAlert()
             alert.messageText = "Open at Login"
             alert.informativeText = message
             alert.runModal()
         }) {
        self.service = service
        self.defaults = defaults
        self.ask = ask
        self.report = report
    }

    func configure(_ menu: NSMenu) {
        menu.delegate = self
        item.target = self
        menu.addItem(item)
        refresh()
    }

    func menuNeedsUpdate(_ menu: NSMenu) { refresh() }

    private func refresh() {
        item.state = service.status == .enabled ? .on : .off
    }

    func launch() -> Bool {
        let event = NSAppleEventManager.shared().currentAppleEvent
        let marker = AEKeyword(keyAELaunchedAsLogInItem)
        return launch(atLogin: event?.paramDescriptor(forKeyword: marker) != nil ||
            event?.paramDescriptor(forKeyword: AEKeyword(keyAEPropData))?.enumCodeValue == marker)
    }

    func launch(atLogin: Bool) -> Bool {
        guard !atLogin else { return false }
        let key = "didAskOpenAtLogin"
        if !defaults.bool(forKey: key) {
            defaults.set(true, forKey: key)
            if service.status == .notRegistered && ask() { toggle() }
        }
        return true
    }

    @objc func toggle() {
        defer { refresh() }
        do {
            if service.status == .enabled {
                try service.unregister()
            } else {
                if service.status != .requiresApproval { try service.register() }
                if service.status == .requiresApproval {
                    report("Allow Vltava Translate in System Settings → General → Login Items.")
                }
            }
        } catch {
            report(error.localizedDescription)
        }
    }
}
