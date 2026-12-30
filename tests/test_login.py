import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.skipif(sys.platform != "darwin", reason="Requires macOS ServiceManagement")
def test_login_preferences(tmp_path: Path) -> None:
    main = tmp_path / "main.swift"
    main.write_text("""
import AppKit
import ServiceManagement

final class FakeService: LoginService {
    var status = SMAppService.Status.notRegistered
    var fail = false
    func register() throws {
        if fail { throw CocoaError(.fileWriteNoPermission) }
        status = .enabled
    }
    func unregister() throws { status = .notRegistered }
}

for consent in [false, true] {
    let suite = UUID().uuidString
    let preferences = UserDefaults(suiteName: suite)!
    defer { preferences.removePersistentDomain(forName: suite) }
    let service = FakeService()
    var prompts = 0
    var errors = 0
    let controller = LoginController(service: service, defaults: preferences,
        ask: { prompts += 1; return consent }, report: { _ in errors += 1 })
    let menu = NSMenu()
    controller.configure(menu)
    let item = menu.item(withTitle: "Open at Login")!
    assert(!controller.launch(atLogin: true))
    assert(prompts == 0)
    assert(controller.launch(atLogin: false))
    assert(controller.launch(atLogin: false))
    assert(prompts == 1)
    assert(item.state == (consent ? .on : .off))
    controller.toggle()
    assert(service.status == (consent ? .notRegistered : .enabled))
    service.status = .notRegistered
    controller.menuNeedsUpdate(menu)
    assert(item.state == .off)
    service.fail = true
    controller.toggle()
    assert(errors == 1 && item.state == .off)
}
""")
    binary = tmp_path / "login"
    subprocess.run(
        ["swiftc", "-swift-version", "5", "macos/Login.swift", main, "-o", binary],
        check=True,
    )
    subprocess.run([binary], check=True)
