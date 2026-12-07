import Foundation

public struct IPhoneDevice: Identifiable, Equatable, Sendable {
    public let id: String
    public let name: String
    public let model: String
    public let isReady: Bool
    let udid: String
}

public struct IPhoneApp: Decodable, Identifiable, Equatable, Sendable {
    public let bundleIdentifier: String
    public let name: String
    public var id: String { bundleIdentifier }
}

public enum IPhoneError: LocalizedError {
    case unavailableDevice, missingXcode, missingCaptureTool, invalidApp

    public var errorDescription: String? {
        switch self {
        case .unavailableDevice: "선택한 iPhone을 사용할 수 없습니다. USB 연결과 ‘이 컴퓨터를 신뢰’를 확인하세요."
        case .missingXcode: "iPhone 연결에는 Xcode의 devicectl이 필요합니다."
        case .missingCaptureTool: "iPhone 화면 캡처에는 pymobiledevice3가 필요합니다."
        case .invalidApp: "실행할 앱을 목록에서 다시 선택하세요."
        }
    }
}

public struct IPhoneBridge: Sendable {
    private let xcrun: URL
    private let captureTool: URL?

    public init() {
        xcrun = URL(fileURLWithPath: "/usr/bin/xcrun")
        captureTool = nil
    }

    init(xcrun: URL, captureTool: URL) {
        self.xcrun = xcrun
        self.captureTool = captureTool
    }

    public func devices() async throws -> [IPhoneDevice] {
        try await Task.detached(priority: .userInitiated) { try loadDevices() }.value
    }

    public func apps(on id: String) async throws -> [IPhoneApp] {
        try await Task.detached(priority: .userInitiated) {
            let device = try readyDevice(id)
            let result: Apps = try devicectl(
                ["device", "info", "apps", "--device", device.id, "--include-default-apps"]
            )
            var seen: Set<String> = []
            return result.apps
                .filter { Self.validBundleID($0.id) && seen.insert($0.id).inserted }
                .sorted { $0.name.localizedStandardCompare($1.name) == .orderedAscending }
        }.value
    }

    public func launch(_ app: IPhoneApp, on id: String) async throws {
        try await Task.detached(priority: .userInitiated) {
            guard Self.validBundleID(app.id) else { throw IPhoneError.invalidApp }
            let device = try readyDevice(id)
            _ = try runDevicectl(["device", "process", "launch", "--device", device.id, app.id])
        }.value
    }

    public func screenshot(on id: String) async throws -> Data {
        try await Task.detached(priority: .userInitiated) {
            let device = try readyDevice(id)
            let env = ProcessInfo.processInfo.environment
            let home = FileManager.default.homeDirectoryForCurrentUser.path
            guard let tool = captureTool ?? DeviceCommand.findExecutable("pymobiledevice3", paths: [
                env["PHONE_PMD"],
                home + "/.cache/phone-test/venv/bin/pymobiledevice3",
                home + "/.local/bin/pymobiledevice3",
                "/opt/homebrew/bin/pymobiledevice3",
                "/usr/local/bin/pymobiledevice3"
            ]) else { throw IPhoneError.missingCaptureTool }

            let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString, isDirectory: true)
            try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: false, attributes: [.posixPermissions: 0o700])
            defer { try? FileManager.default.removeItem(at: folder) }
            let file = folder.appendingPathComponent("screen.png")
            _ = try DeviceCommand.run(at: tool, arguments: [
                "developer", "dvt", "screenshot", "--udid", device.udid, file.path
            ], timeout: 35)
            return try DeviceCommand.png(Data(contentsOf: file))
        }.value
    }

    private func readyDevice(_ id: String) throws -> IPhoneDevice {
        guard let device = try loadDevices().first(where: { $0.id == id && $0.isReady }) else {
            throw IPhoneError.unavailableDevice
        }
        return device
    }

    private func loadDevices() throws -> [IPhoneDevice] {
        try Self.parseDevices(runDevicectl(["list", "devices"]))
    }

    static func parseDevices(_ json: Data) throws -> [IPhoneDevice] {
        try JSONDecoder().decode(Response<Devices>.self, from: json).result.wiredPhones
    }

    private func devicectl<Result: Decodable>(_ args: [String]) throws -> Result {
        try JSONDecoder().decode(Response<Result>.self, from: runDevicectl(args)).result
    }

    private func runDevicectl(_ args: [String]) throws -> Data {
        do {
            return try DeviceCommand.run(
                at: xcrun,
                arguments: ["devicectl"] + args + ["--timeout", "12", "--json-output", "-", "--quiet"],
                timeout: 15
            )
        } catch DeviceCommandError.failed(let message) where message.contains("unable to find utility") {
            throw IPhoneError.missingXcode
        }
    }

    private static func validBundleID(_ id: String) -> Bool {
        id.range(of: #"^[A-Za-z0-9][A-Za-z0-9.-]*\.[A-Za-z0-9-]+$"#, options: .regularExpression) != nil
    }

    private struct Response<Result: Decodable>: Decodable {
        let result: Result
    }

    private struct Apps: Decodable {
        let apps: [IPhoneApp]
    }

    private struct Devices: Decodable {
        let devices: [Record]

        var wiredPhones: [IPhoneDevice] {
            devices.compactMap { record in
                guard let hardware = record.properties?.hardware ?? record.hardwareProperties,
                      hardware.deviceType == "iPhone", hardware.platform == "iOS",
                      let connection = record.properties?.connection ?? record.connectionProperties,
                      connection.transportType == "wired",
                      let udid = hardware.udid, !udid.isEmpty, !record.identifier.isEmpty else { return nil }

                let model = hardware.marketingName ?? "iPhone"
                let name = record.properties?.software?.name ?? record.deviceProperties?.name ?? model
                return IPhoneDevice(id: record.identifier, name: name, model: model,
                                    isReady: connection.pairingState == "paired", udid: udid)
            }
        }
    }

    private struct Record: Decodable {
        struct Properties: Decodable {
            let hardware: Hardware?
            let software: Details?
            let connection: Connection?
        }
        struct Hardware: Decodable {
            let platform: String?
            let deviceType: String?
            let udid: String?
            let marketingName: String?
        }
        struct Details: Decodable {
            let name: String?
        }
        struct Connection: Decodable {
            let transportType: String?
            let pairingState: String?
        }
        let identifier: String
        let properties: Properties?
        let hardwareProperties: Hardware?
        let deviceProperties: Details?
        let connectionProperties: Connection?
    }
}
