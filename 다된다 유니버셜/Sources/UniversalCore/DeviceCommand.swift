import Darwin
import Foundation

enum DeviceCommandError: LocalizedError {
    case timedOut, failed(String)

    var errorDescription: String? {
        switch self {
        case .timedOut: "기기 응답 시간이 초과되었습니다. 연결 상태를 확인하세요."
        case .failed(let details): details.isEmpty ? "기기 작업을 완료하지 못했습니다." : details
        }
    }
}

enum DeviceCommand {
    static func findExecutable(_ name: String, paths: [String?]) -> URL? {
        let searchPath = ProcessInfo.processInfo.environment["PATH"] ?? ""
        let candidates = paths.compactMap { $0 } + searchPath.split(separator: ":").map { $0 + "/" + name }
        return candidates.first {
            $0.hasPrefix("/") && FileManager.default.isExecutableFile(atPath: $0)
        }.map { URL(fileURLWithPath: $0) }
    }

    static func png(_ data: Data) throws -> Data {
        guard data.starts(with: [137, 80, 78, 71, 13, 10, 26, 10]) else {
            throw DeviceCommandError.failed("기기에서 올바른 PNG 이미지를 받지 못했습니다.")
        }
        return data
    }

    static func run(at executable: URL, arguments: [String], timeout: Int = 12) throws -> Data {
        let files = FileManager.default
        let workspace = files.temporaryDirectory.appendingPathComponent(UUID().uuidString, isDirectory: true)
        try files.createDirectory(at: workspace, withIntermediateDirectories: false, attributes: [.posixPermissions: 0o700])
        defer { try? files.removeItem(at: workspace) }

        // File-backed streams let tools write a full-resolution screenshot without blocking on a pipe.
        let stdout = workspace.appendingPathComponent("stdout")
        let stderr = workspace.appendingPathComponent("stderr")
        try Data().write(to: stdout)
        try Data().write(to: stderr)
        let output = try FileHandle(forWritingTo: stdout)
        defer { try? output.close() }
        let errors = try FileHandle(forWritingTo: stderr)
        defer { try? errors.close() }

        let process = Process()
        process.executableURL = executable
        process.arguments = arguments
        process.standardInput = FileHandle.nullDevice
        process.standardOutput = output
        process.standardError = errors
        let terminated = DispatchSemaphore(value: 0)
        process.terminationHandler = { _ in terminated.signal() }
        try process.run()
        if terminated.wait(timeout: .now() + .seconds(timeout)) == .timedOut {
            if process.isRunning { process.terminate() }
            if terminated.wait(timeout: .now() + 1) == .timedOut, process.isRunning {
                kill(process.processIdentifier, SIGKILL)
            }
            throw DeviceCommandError.timedOut
        }
        guard process.terminationStatus == 0 else {
            let message = String(decoding: try Data(contentsOf: stderr).prefix(1500), as: UTF8.self)
            throw DeviceCommandError.failed(message.trimmingCharacters(in: .whitespacesAndNewlines))
        }
        return try Data(contentsOf: stdout)
    }
}
