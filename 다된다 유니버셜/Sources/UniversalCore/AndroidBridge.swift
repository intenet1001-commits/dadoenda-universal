import Foundation

public struct AndroidDevice: Identifiable, Equatable, Sendable {
    public let id: String
    public let name: String
    public let state: String

    public var isReady: Bool { state == "device" }

    public var statusTitle: String {
        switch state {
        case "device": "연결됨"
        case "unauthorized": "USB 디버깅 허용 필요"
        case "offline": "응답 없음"
        case "no": "접근 권한 필요"
        default: "연결 준비 중 (\(state))"
        }
    }
}

public enum AndroidAction: CaseIterable, Identifiable, Sendable {
    case home, back, settings, screenshot

    public var id: Self { self }
    public var title: String {
        switch self {
        case .home: "홈으로"
        case .back: "뒤로"
        case .settings: "기기 설정"
        case .screenshot: "화면 캡처"
        }
    }
    public var symbol: String {
        switch self {
        case .home: "house"
        case .back: "arrow.uturn.backward"
        case .settings: "gearshape"
        case .screenshot: "camera"
        }
    }

    var arguments: [String] {
        switch self {
        case .home: ["shell", "input", "keyevent", "KEYCODE_HOME"]
        case .back: ["shell", "input", "keyevent", "KEYCODE_BACK"]
        case .settings: ["shell", "am", "start", "-a", "android.settings.SETTINGS"]
        case .screenshot: ["exec-out", "screencap", "-p"]
        }
    }
}

public enum AndroidError: LocalizedError {
    case missingADB, unavailableDevice

    public var errorDescription: String? {
        switch self {
        case .missingADB: "Android SDK Platform-Tools(adb)를 설치한 뒤 다시 검색하세요."
        case .unavailableDevice: "선택한 기기에 연결할 수 없습니다. 연결 상태를 확인하고 다시 검색하세요."
        }
    }
}

public struct AndroidBridge: Sendable {
    private let adb: URL?

    public init() {
        adb = nil
    }

    init(adb: URL) {
        self.adb = adb
    }

    public func devices() async throws -> [AndroidDevice] {
        try await Task.detached(priority: .userInitiated) {
            try Self.loadDevices(at: adb ?? Self.adbURL())
        }.value
    }

    public func perform(_ action: AndroidAction, on serial: String) async throws -> Data? {
        try await Task.detached(priority: .userInitiated) {
            let adb = try adb ?? Self.adbURL()
            guard try Self.loadDevices(at: adb).contains(where: { $0.id == serial && $0.isReady }) else {
                throw AndroidError.unavailableDevice
            }
            let result = try DeviceCommand.run(at: adb, arguments: ["-s", serial] + action.arguments)
            switch action {
            case .settings:
                let output = String(decoding: result, as: UTF8.self)
                if output.split(separator: "\n").contains(where: { $0.hasPrefix("Error") || $0.hasPrefix("Exception") }) {
                    throw DeviceCommandError.failed(output.trimmingCharacters(in: .whitespacesAndNewlines))
                }
                return nil
            case .screenshot:
                return try DeviceCommand.png(result)
            default:
                return nil
            }
        }.value
    }

    static func parseDevices(_ output: String) -> [AndroidDevice] {
        var seen: Set<String> = []
        return output.split(whereSeparator: \.isNewline).compactMap { line in
            // adb separates the serial with a tab and may append model/transport fields.
            let columns = line.split(whereSeparator: \.isWhitespace)
            guard columns.count >= 2, !line.hasPrefix("List of devices"), !line.hasPrefix("*"),
                  seen.insert(String(columns[0])).inserted else { return nil }
            let model = columns.dropFirst(2).first(where: { $0.hasPrefix("model:") })
                .map { $0.dropFirst("model:".count).replacingOccurrences(of: "_", with: " ") }
            return AndroidDevice(id: String(columns[0]), name: model ?? "Android 기기", state: String(columns[1]))
        }
    }

    private static func loadDevices(at adb: URL) throws -> [AndroidDevice] {
        parseDevices(String(decoding: try DeviceCommand.run(at: adb, arguments: ["devices", "-l"]), as: UTF8.self))
    }

    private static func adbURL() throws -> URL {
        let env = ProcessInfo.processInfo.environment
        let home = FileManager.default.homeDirectoryForCurrentUser.path
        let candidates = [
            env["PHONE_ADB"],
            env["ANDROID_HOME"].map { $0 + "/platform-tools/adb" },
            env["ANDROID_SDK_ROOT"].map { $0 + "/platform-tools/adb" },
            home + "/Library/Android/sdk/platform-tools/adb",
            "/opt/homebrew/bin/adb",
            "/usr/local/bin/adb"
        ]
        guard let adb = DeviceCommand.findExecutable("adb", paths: candidates) else {
            throw AndroidError.missingADB
        }
        return adb
    }

}
