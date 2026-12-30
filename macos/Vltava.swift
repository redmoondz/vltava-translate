import AppKit
import SwiftUI

private let product = "Vltava Translate"
private let extensionID = "com.userscripts.macos.Userscripts-Extension"
private let settings = UserDefaults.standard
private let support = FileManager.default.homeDirectoryForCurrentUser
    .appendingPathComponent("Library/Containers/\(extensionID)/Data/Documents")
private let scripts = support.appendingPathComponent("scripts")
private let runtime = Bundle.main.resourceURL!.appendingPathComponent("Runtime/bin/python3.13")

private func process(_ args: [String]) -> Process {
    let child = Process()
    child.executableURL = runtime
    child.arguments = ["-I", "-B", "-m", "desktop"] + args
    child.currentDirectoryURL = runtime.deletingLastPathComponent()
    child.environment = ["PATH": "/usr/bin:/bin", "OMP_WAIT_POLICY": "PASSIVE"]
    child.standardError = FileHandle.nullDevice
    return child
}

final class Controller: ObservableObject {
    @Published var status = "Starting…"
    @Published var ready = false
    @Published var configured = false
    @Published var keyIssue = ""
    @Published var inputKey = ""
    @Published var editing = false
    @Published var savedKey = settings.bool(forKey: "savedKey")
    private let keychain = Keychain(service: "com.redmoondz.vltava-translate.azure")
    @Published var installed = false
    @Published var issue = ""
    @Published var selected = settings.string(forKey: "configPath")
    private var service: Process?
    private var input: Pipe?

    func stop() {
        let old = service
        service = nil
        input?.fileHandleForWriting.closeFile()
        input = nil
        for _ in 0..<18 {
            if old?.isRunning != true { break }
            Thread.sleep(forTimeInterval: 0.05)
        }
        if old?.isRunning == true { old?.terminate() }
    }

    func start() {
        stop()
        ready = false
        configured = false
        status = "Starting…"
        let useVault = savedKey && selected == nil
        let secret = useVault ? keychain.read() : nil
        let args = selected.map { ["--config", $0] } ?? []
        let task = process(useVault ? ["--key-stdin"] : args)
        let stdin = Pipe()
        let stdout = Pipe()
        task.standardInput = stdin
        task.standardOutput = stdout
        self.service = task
        self.input = stdin
        task.terminationHandler = { [weak self] task in
            DispatchQueue.main.async {
                guard let self, self.service === task else { return }
                self.ready = false
                self.status = task.terminationStatus == 2 ? "Port in use. Quit the other helper." : "Helper stopped"
            }
        }
        do {
            try task.run()
            if useVault {
                var data = secret ?? Data()
                data.append(10)
                try stdin.fileHandleForWriting.write(contentsOf: data)
            }
        } catch {
            status = "Could not start the helper"
            return
        }
        DispatchQueue.global().async { [weak self] in
            let data = stdout.fileHandleForReading.availableData
            let result = String(decoding: data, as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
            DispatchQueue.main.async {
                guard let self, self.service === task else { return }
                self.ready = ["AZURE", "LOCAL", "NO_KEY"].contains(result)
                self.configured = result == "AZURE"
                switch result {
                case "AZURE": self.status = "On-device ready  ·  Azure configured"
                case "LOCAL": self.status = "On-device translation ready"
                case "NO_KEY": self.status = "On-device only  ·  Check your API key"
                case "BUSY": self.status = "Port in use. Quit the other helper."
                default: self.status = "Helper unavailable"
                }
            }
        }
    }

    func connect(_ input: String) -> Bool {
        let key = input.trimmingCharacters(in: .whitespacesAndNewlines)
        guard (16...1024).contains(key.utf8.count), key.utf8.allSatisfy({ (33...126).contains($0) }) else {
            keyIssue = "Enter a valid Translator API key."
            return false
        }
        guard keychain.save(Data(key.utf8)) else {
            keyIssue = "Could not save your API key. Check Keychain access."
            return false
        }
        keyIssue = ""
        savedKey = true
        settings.set(true, forKey: "savedKey")
        selected = nil
        settings.removeObject(forKey: "configPath")
        start()
        return true
    }

    func disconnect() {
        guard !savedKey || keychain.remove() else {
            keyIssue = "Could not remove your key. Check Keychain access."
            return
        }
        keyIssue = ""
        selected = nil
        savedKey = false
        settings.removeObject(forKey: "configPath")
        settings.removeObject(forKey: "savedKey")
        start()
    }

    func appURL() -> URL? {
        NSWorkspace.shared.urlForApplication(withBundleIdentifier: "com.userscripts.macos")
    }

    func checkInstalled() {
        let folder = settings.string(forKey: "scriptFolder").map { URL(fileURLWithPath: $0) } ?? scripts
        let source = runtime.deletingLastPathComponent().deletingLastPathComponent()
            .appendingPathComponent("lib/python3.13/site-packages/VltavaTranslate.user.js")
        let target = folder.appendingPathComponent("VltavaTranslate.user.js")
        guard settings.string(forKey: "scriptFolder") != nil else {
            installed = FileManager.default.contentsEqual(atPath: source.path, andPath: target.path)
            return
        }
        do {
            let previous = settings.string(forKey: "scriptDigest") ?? ScriptRefresh.betaOne
            installed = try ScriptRefresh.refresh(source: source, target: target, previous: previous)
            if installed {
                settings.set(ScriptRefresh.digest(try Data(contentsOf: source)), forKey: "scriptDigest")
            } else if FileManager.default.fileExists(atPath: target.path) {
                issue = "The existing Safari script was left unchanged. Move it aside to install this version."
            }
        } catch {
            installed = false
            issue = "Could not update the Safari script. Choose its folder again."
        }
    }

    func install(_ folder: URL) {
        issue = ""
        if folder == scripts {
            guard let url = appURL() else {
                NSWorkspace.shared.open(URL(string: "https://apps.apple.com/app/userscripts/id1463298887")!)
                issue = "Get Userscripts, open it once, then try again."
                return
            }
            if !FileManager.default.fileExists(atPath: support.path) {
                NSWorkspace.shared.open(url)
                issue = "Enable Userscripts in Safari, then try again."
                return
            }
        }
        let task = process(["--install", folder.path])
        task.standardOutput = FileHandle.nullDevice
        do {
            try task.run()
            task.waitUntilExit()
            if task.terminationStatus == 0 {
                settings.set(folder.path, forKey: "scriptFolder")
                checkInstalled()
                return
            }
            if task.terminationStatus == 3 {
                issue = "Another version exists. Move it aside first."
                return
            }
        } catch { }
        issue = "Choose the Userscripts folder to allow access."
    }

    func selectFolder() {
        let dialog = NSOpenPanel()
        dialog.title = "Choose your Userscripts folder"
        dialog.prompt = "Install Here"
        dialog.canChooseDirectories = true
        dialog.canChooseFiles = false
        dialog.canCreateDirectories = true
        if dialog.runModal() == .OK, let url = dialog.url { install(url.standardizedFileURL) }
    }
}

struct Setup: View {
    @ObservedObject var control: Controller
    @AppStorage("includeBetas") private var includeBetas = false
    private func connect() {
        if control.connect(control.inputKey) {
            control.inputKey = ""
            control.editing = false
        }
    }
    private let brand = Color(red: 0.12, green: 0.37, blue: 0.86)

    var body: some View {
        VStack(alignment: .leading, spacing: 20) {
            HStack(spacing: 14) {
                Image(nsImage: NSApp.applicationIconImage).resizable().frame(width: 68, height: 68)
                VStack(alignment: .leading, spacing: 5) {
                    Text(product).font(.system(size: 24, weight: .semibold))
                    Text("Czech to Russian or English in Safari")
                        .foregroundStyle(.secondary)
                }
                Spacer()
            }
            HStack(spacing: 8) {
                Circle().fill(control.ready ? Color.green : .orange).frame(width: 8,height: 8)
                Text(control.status).font(.callout.weight(.medium))
                Spacer()
                Button("Restart") { control.start() }.buttonStyle(.link)
            }
            Divider()
            VStack(alignment: .leading, spacing: 10) {
                Label(control.installed ? "Script installed" : "Connect Safari", systemImage: control.installed ? "checkmark.circle.fill" : "safari")
                    .font(.headline)
                Text(control.installed ?
                     "Enable Userscripts in Safari and allow your sites. Open its toolbar menu once, then reload a Czech page and click CS." :
                     "This adds one script to Userscripts, a free Safari extension. You decide which sites it can read.")
                    .foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                    .lineSpacing(2)
                HStack(spacing: 16) {
                    if control.installed {
                        Button("Open Userscripts") {
                            if let url = control.appURL() { NSWorkspace.shared.open(url) }
                            else { NSWorkspace.shared.open(URL(string: "https://apps.apple.com/app/userscripts/id1463298887")!) }
                        }.controlSize(.large).buttonStyle(.borderedProminent).tint(brand)
                    } else {
                        Button("Install for Safari") { control.install(scripts) }
                            .controlSize(.large).buttonStyle(.borderedProminent).tint(brand)
                    }
                    Button("Choose folder…") { control.selectFolder() }.buttonStyle(.link)
                }.padding(.top, 4)
                if !control.issue.isEmpty {
                    Text(control.issue).foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true)
                }
            }
            Divider()
            VStack(alignment: .leading, spacing: 8) {
                HStack {
                    Label("Azure", systemImage: "cloud").font(.headline)
                    Text("Optional").foregroundStyle(.secondary)
                    Spacer()
                    if (control.selected != nil || control.savedKey) && !control.editing {
                        if control.configured { Button("Change key") { control.editing = true }.buttonStyle(.link) }
                        Button("Disconnect") { control.disconnect() }
                    }
                }
                if !control.configured || control.editing {
                    HStack {
                        SecureField("API key", text: $control.inputKey)
                            .textFieldStyle(.roundedBorder)
                            .onSubmit { connect() }
                        if control.editing {
                            Button("Cancel") {
                                control.inputKey = ""
                                control.editing = false
                                control.keyIssue = ""
                            }.buttonStyle(.link)
                        }
                        Button("Connect") { connect() }.disabled(control.inputKey.isEmpty)
                    }
                    Text("Use a global Azure Translator key. Saved in macOS Keychain.")
                        .font(.caption).foregroundStyle(.secondary)
                } else {
                    Text("Choosing Azure sends visible text to Microsoft. Websites never receive your key.")
                        .foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true).lineSpacing(2)
                }
                if !control.keyIssue.isEmpty {
                    Text(control.keyIssue).foregroundStyle(.orange).font(.caption)
                }
            }
            Divider()
            Toggle("Include beta versions", isOn: $includeBetas)
                .toggleStyle(.checkbox)
            HStack {
                Text("Close this window to keep translating from the menu bar.")
                    .font(.caption).foregroundStyle(.secondary)
                Spacer()
                Button("Done") { NSApp.keyWindow?.close() }.keyboardShortcut(.defaultAction)
            }
        }
        .onDisappear {
            control.inputKey = ""
            control.editing = false
        }
        .padding(26).frame(width: 474)
        .background(Color(nsColor: .windowBackgroundColor))
    }
}

@MainActor
final class AppDelegate: NSObject, NSApplicationDelegate {
    let control = Controller()
    let login = LoginController()
    let updates = UpdateController()
    var item: NSStatusItem!
    var window: NSWindow?

    func applicationDidFinishLaunching(_ notification: Notification) {
        item = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
        item.button?.image = NSImage(systemSymbolName: "character.bubble", accessibilityDescription: product)
        item.button?.toolTip = product
        let menu = NSMenu()
        func add(_ name: String, _ action: Selector, key: String = "") {
            menu.addItem(withTitle: name, action: action, keyEquivalent: key).target = self
        }
        add("Vltava Translate…", #selector(showSetup))
        add("Restart Helper", #selector(restart))
        menu.addItem(.separator())
        login.configure(menu)
        updates.configure(menu)
        menu.addItem(.separator())
        add("Licenses", #selector(licenses))
        add("Quit Vltava Translate", #selector(quit), key: "q")
        item.menu = menu
        let args = CommandLine.arguments
        if let n = args.firstIndex(of: "--azure-config"), args.indices.contains(n+1) {
            let url = URL(fileURLWithPath: args[n+1])
            if url.lastPathComponent == ".env" && FileManager.default.fileExists(atPath: url.path) {
                control.selected = url.path
                settings.set(url.path, forKey: "configPath")
            }
        }
        control.start()
        control.checkInstalled()
        if args.contains("--install-for-safari") {
            control.install(scripts)
            if !control.installed || !control.issue.isEmpty { showSetup() }
            return
        }
        if !args.contains("--updated") && login.launch() { showSetup() }
        updates.start()
    }

    @objc func showSetup() {
        if window == nil {
            let view = NSHostingController(rootView: Setup(control: control))
            let win = NSWindow(contentViewController: view)
            win.styleMask = [.titled, .closable, .miniaturizable]
            win.title = product
            win.titleVisibility = .hidden
            win.titlebarAppearsTransparent = true
            win.isReleasedWhenClosed = false
            win.center()
            window = win
        }
        window?.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        showSetup()
        return true
    }

    @objc func restart() { control.start() }
    @objc func licenses() {
        NSWorkspace.shared.activateFileViewerSelecting([Bundle.main.resourceURL!.appendingPathComponent("Notices.md")])
    }
    @objc func quit() { NSApp.terminate(nil) }
    func applicationWillTerminate(_ notification: Notification) { control.stop() }
}

@main
struct Vltava {
    @MainActor
    static func main() {
        UpdateController.finishIfNeeded()
        let app = NSApplication.shared
        let delegate = AppDelegate()
        app.setActivationPolicy(.accessory)
        app.delegate = delegate
        withExtendedLifetime(delegate) { app.run() }
    }
}
