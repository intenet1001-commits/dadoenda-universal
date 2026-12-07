import AppKit
import SwiftUI
import UniformTypeIdentifiers
import UniversalCore

@main
struct UniversalApp: App {
    @StateObject private var model = DashboardModel()

    var body: some Scene {
        Window("다된다 유니버셜", id: "dashboard") {
            DashboardView(model: model)
                .frame(minWidth: 810, minHeight: 560)
                .preferredColorScheme(.dark)
                .tint(Palette.accent)
        }
        .defaultSize(width: 1030, height: 660)
    }
}

@MainActor
final class DashboardModel: ObservableObject {
    struct Notice {
        let text: String
        var isError = false
    }

    @Published private(set) var shortcuts: [Shortcut] = []
    @Published private(set) var storageError: String?
    @Published private(set) var devices: [AndroidDevice] = []
    @Published private(set) var androidError: String?
    @Published private(set) var androidBusy = false
    @Published private(set) var deviceScanFinished = false
    @Published private(set) var iPhones: [IPhoneDevice] = []
    @Published private(set) var iPhoneError: String?
    @Published private(set) var iPhoneBusy = false
    @Published private(set) var iPhoneScanFinished = false
    @Published private(set) var notice: Notice?
    @Published var serial: String?
    @Published var iPhoneID: String?

    private let bridge = AndroidBridge()
    private let iPhoneBridge = IPhoneBridge()
    private let store: ShortcutStore

    init() {
        let support = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        store = ShortcutStore(file: support.appendingPathComponent("DadoendaUniversal/shortcuts.json"))
        do {
            shortcuts = try store.load() ?? [
                Shortcut(name: "응용 프로그램", kind: .file, address: "/Applications"),
                Shortcut(
                    name: "다운로드",
                    kind: .file,
                    address: FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Downloads").path
                )
            ]
        } catch {
            storageError = "저장된 바로가기를 읽지 못했습니다. \(error.localizedDescription)"
        }
    }

    var readyDevice: AndroidDevice? {
        devices.first { $0.id == serial && $0.isReady }
    }

    var readyIPhone: IPhoneDevice? {
        iPhones.first { $0.id == iPhoneID && $0.isReady }
    }

    func save(_ shortcut: Shortcut) throws {
        var updated = shortcuts
        if let index = updated.firstIndex(where: { $0.id == shortcut.id }) {
            updated[index] = shortcut
        } else {
            updated.append(shortcut)
        }
        try store.save(updated)
        shortcuts = updated
        notice = Notice(text: "‘\(shortcut.name)’ 바로가기를 저장했습니다.")
    }

    func remove(_ shortcut: Shortcut) {
        do {
            let updated = shortcuts.filter { $0.id != shortcut.id }
            try store.save(updated)
            shortcuts = updated
            notice = Notice(text: "‘\(shortcut.name)’ 바로가기를 삭제했습니다.")
        } catch {
            notice = Notice(text: error.localizedDescription, isError: true)
        }
    }

    func open(_ shortcut: Shortcut) async {
        do {
            let url = try shortcut.destination()
            if shortcut.kind == .app {
                _ = try await NSWorkspace.shared.openApplication(at: url, configuration: .init())
            } else if !NSWorkspace.shared.open(url) {
                notice = Notice(text: "‘\(shortcut.name)’을 열 수 없습니다. 경로나 주소를 확인하세요.", isError: true)
                return
            }
            notice = Notice(text: "‘\(shortcut.name)’을 열었습니다.")
        } catch {
            notice = Notice(text: "‘\(shortcut.name)’을 열 수 없습니다. \(error.localizedDescription)", isError: true)
        }
    }

    func refreshAndroid() async {
        guard !androidBusy else { return }
        androidBusy = true
        defer {
            androidBusy = false
            deviceScanFinished = true
        }
        do {
            devices = try await bridge.devices()
            androidError = nil
        } catch {
            devices = []
            androidError = error.localizedDescription
        }
        if readyDevice == nil { serial = nil }
    }

    func perform(_ action: AndroidAction) async {
        guard !androidBusy, let device = readyDevice else { return }
        androidBusy = true
        defer { androidBusy = false }
        do {
            if let png = try await bridge.perform(action, on: device.id) {
                try await saveCapture(png, prefix: "Android")
            } else {
                notice = Notice(text: "\(device.name) · \(action.title) 완료")
            }
        } catch {
            notice = Notice(text: "\(action.title) 실패. \(error.localizedDescription)", isError: true)
            if case AndroidError.unavailableDevice = error {
                devices.removeAll { $0.id == device.id }
                serial = nil
            }
        }
    }

    func refreshIPhones() async {
        guard !iPhoneBusy else { return }
        iPhoneBusy = true
        defer {
            iPhoneBusy = false
            iPhoneScanFinished = true
        }
        do {
            iPhones = try await iPhoneBridge.devices()
            iPhoneError = nil
        } catch {
            iPhones = []
            iPhoneError = error.localizedDescription
        }
        if readyIPhone == nil { iPhoneID = nil }
    }

    func iPhoneApps(on id: String) async -> [IPhoneApp]? {
        guard !iPhoneBusy, readyIPhone?.id == id else { return nil }
        iPhoneBusy = true
        defer { iPhoneBusy = false }
        do {
            return try await iPhoneBridge.apps(on: id)
        } catch {
            reportIPhoneError(error, action: "설치 앱 검색")
            return nil
        }
    }

    func openIPhoneApp(_ app: IPhoneApp, on id: String) async {
        guard !iPhoneBusy, let device = readyIPhone, device.id == id else { return }
        iPhoneBusy = true
        defer { iPhoneBusy = false }
        do {
            try await iPhoneBridge.launch(app, on: id)
            notice = Notice(text: "\(device.model)에서 ‘\(app.name)’ 앱을 열었습니다.")
        } catch {
            reportIPhoneError(error, action: "앱 실행")
        }
    }

    func captureIPhone() async {
        guard !iPhoneBusy, let device = readyIPhone else { return }
        iPhoneBusy = true
        defer { iPhoneBusy = false }
        do {
            let png = try await iPhoneBridge.screenshot(on: device.id)
            try await saveCapture(png, prefix: "iPhone")
        } catch {
            reportIPhoneError(error, action: "화면 캡처")
        }
    }

    private func reportIPhoneError(_ error: Error, action: String) {
        notice = Notice(text: "iPhone \(action) 실패. \(error.localizedDescription)", isError: true)
        if case IPhoneError.unavailableDevice = error {
            iPhones.removeAll { $0.id == iPhoneID }
            iPhoneID = nil
        }
    }

    private func saveCapture(_ png: Data, prefix: String) async throws {
        guard NSImage(data: png) != nil else { throw CaptureError.invalidImage }
        let panel = NSSavePanel()
        panel.allowedContentTypes = [.png]
        panel.nameFieldStringValue = "\(prefix)-\(Int(Date().timeIntervalSince1970)).png"
        guard await panel.begin() == .OK, let url = panel.url else { return }
        try png.write(to: url, options: .atomic)
        notice = Notice(text: "화면 캡처를 ‘\(url.lastPathComponent)’에 저장했습니다.")
    }
}

private enum CaptureError: LocalizedError {
    case invalidImage

    var errorDescription: String? { "기기에서 받은 PNG 이미지를 읽을 수 없습니다." }
}
