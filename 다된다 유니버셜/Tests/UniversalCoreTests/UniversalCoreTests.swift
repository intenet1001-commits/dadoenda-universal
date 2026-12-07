import Foundation
import XCTest
@testable import UniversalCore

final class UniversalCoreTests: XCTestCase {
    func testWebsiteNormalizesOrdinaryAddressesAndRejectsOtherSchemes() throws {
        var shortcut = Shortcut(name: "Docs", kind: .website, address: " example.com/docs ")
        XCTAssertEqual(try shortcut.destination().absoluteString, "https://example.com/docs")
        for address in ["", "file:///tmp/report", "ftp://example.com", "https://user:secret@example.com", "https://bad host"] {
            shortcut.address = address
            XCTAssertThrowsError(try shortcut.destination(), address)
        }
    }

    func testLocalDestinationsKeepPathsSeparateFromWebAddresses() throws {
        var shortcut = Shortcut(name: "Mac 앱", kind: .app, address: "/Applications/My App.app")
        XCTAssertEqual(try shortcut.destination().path, "/Applications/My App.app")
        shortcut.address = "/Applications"
        XCTAssertThrowsError(try shortcut.destination())
        shortcut.kind = .file
        XCTAssertEqual(try shortcut.destination().path, "/Applications")
    }

    func testSavedShortcutsSurviveReloadAndEmptyListIsDistinctFromFirstLaunch() throws {
        let folder = try makeTemporaryFolder()
        defer { try? FileManager.default.removeItem(at: folder) }
        let file = folder.appendingPathComponent("nested/shortcuts.json")
        let shortcut = Shortcut(name: "문서", kind: .website, address: "https://example.com")
        let store = ShortcutStore(file: file)
        XCTAssertNil(try store.load())
        try store.save([shortcut])
        XCTAssertEqual(try ShortcutStore(file: file).load(), [shortcut])
        try store.save([])
        XCTAssertEqual(try ShortcutStore(file: file).load(), [])
        try Data("broken".utf8).write(to: file)
        XCTAssertThrowsError(try store.load())
    }

    func testAndroidOnlyDispatchesActionsToTheExplicitReadyDevice() async throws {
        let folder = try makeTemporaryFolder()
        defer { try? FileManager.default.removeItem(at: folder) }
        let adb = folder.appendingPathComponent("adb")
        try """
        #!/bin/sh
        if [ "$1" = devices ]; then
            printf 'List of devices attached\nunit-a\tdevice model:Pixel_9\nunit-b\tdevice model:Galaxy_S25\nunit-c\tunauthorized\n'
        else
            printf '%s\n' "$*" >> "${0%/*}/actions"
            case "$3" in
                exec-out) printf '\\211PNG\\r\\n\\032\\n' ;;
            esac
        fi
        """.write(to: adb, atomically: true, encoding: .utf8)
        try FileManager.default.setAttributes([.posixPermissions: 0o700], ofItemAtPath: adb.path)
        let bridge = AndroidBridge(adb: adb)
        let devices = try await bridge.devices()
        XCTAssertEqual(devices.map(\.name), ["Pixel 9", "Galaxy S25", "Android 기기"])
        XCTAssertEqual(devices.map(\.isReady), [true, true, false])
        for serial in ["missing", "unit-c"] {
            do {
                _ = try await bridge.perform(.home, on: serial)
                XCTFail("Dispatched an action for \(serial)")
            } catch AndroidError.unavailableDevice {}
        }
        _ = try await bridge.perform(.home, on: "unit-b")
        _ = try await bridge.perform(.settings, on: "unit-b")
        let screenshot = try await bridge.perform(.screenshot, on: "unit-b")
        XCTAssertNotNil(screenshot)
        let commands = try String(contentsOf: folder.appendingPathComponent("actions"), encoding: .utf8)
        XCTAssertEqual(commands.split(separator: "\n").map(String.init), [
            "-s unit-b shell input keyevent KEYCODE_HOME",
            "-s unit-b shell am start -a android.settings.SETTINGS",
            "-s unit-b exec-out screencap -p"
        ])
    }

    func testIPhoneUsesSelectedCoreDeviceIDForLaunchAndHardwareUDIDForCapture() async throws {
        let folder = try makeTemporaryFolder()
        defer { try? FileManager.default.removeItem(at: folder) }
        let xcrun = folder.appendingPathComponent("xcrun")
        let capture = folder.appendingPathComponent("capture")
        let devices = """
        {"result":{"devices":[
          {"identifier":"core-a","hardwareProperties":{"platform":"iOS","deviceType":"iPhone","udid":"udid-a"},
           "connectionProperties":{"transportType":"wired","pairingState":"paired"}},
          {"identifier":"core-b","properties":{"hardware":{"platform":"iOS","deviceType":"iPhone","udid":"udid-b"},
           "connection":{"transportType":"wired","pairingState":"paired"}}},
          {"identifier":"wifi","properties":{"hardware":{"platform":"iOS","deviceType":"iPhone","udid":"udid-wifi"},
           "connection":{"transportType":"localNetwork","pairingState":"paired"}}},
          {"identifier":"ipad","properties":{"hardware":{"platform":"iOS","deviceType":"iPad","udid":"udid-ipad"},
           "connection":{"transportType":"wired","pairingState":"paired"}}}
        ]}}
        """
        try """
        #!/bin/sh
        case "$2" in
            list) printf '%s' '\(devices)' ;;
            device)
                printf '%s\\n' "$*" >> "${0%/*}/actions"
                printf '%s' '{"result":{"apps":[{"bundleIdentifier":"com.example.demo","name":"Demo"}]}}'
                ;;
        esac
        """.write(to: xcrun, atomically: true, encoding: .utf8)
        try """
        #!/bin/sh
        printf '%s\\n' "$1 $2 $3 $4 $5" >> "${0%/*}/actions"
        printf '\\211PNG\\r\\n\\032\\n' > "$6"
        """.write(to: capture, atomically: true, encoding: .utf8)
        for executable in [xcrun, capture] {
            try FileManager.default.setAttributes([.posixPermissions: 0o700], ofItemAtPath: executable.path)
        }

        let bridge = IPhoneBridge(xcrun: xcrun, captureTool: capture)
        let connected = try await bridge.devices()
        XCTAssertEqual(connected.map(\.id), ["core-a", "core-b"])
        do {
            _ = try await bridge.apps(on: "wifi")
            XCTFail("Read apps on a device outside the wired iPhone list")
        } catch IPhoneError.unavailableDevice {}

        let apps = try await bridge.apps(on: "core-b")
        let demo = try XCTUnwrap(apps.first)
        XCTAssertEqual(demo.name, "Demo")
        try await bridge.launch(demo, on: "core-b")
        let png = try await bridge.screenshot(on: "core-b")
        XCTAssertFalse(png.isEmpty)
        let commands = try String(contentsOf: folder.appendingPathComponent("actions"), encoding: .utf8)
        XCTAssertEqual(commands.split(separator: "\n").map(String.init), [
            "devicectl device info apps --device core-b --include-default-apps --timeout 12 --json-output - --quiet",
            "devicectl device process launch --device core-b com.example.demo --timeout 12 --json-output - --quiet",
            "developer dvt screenshot --udid udid-b"
        ])
    }

    private func makeTemporaryFolder() throws -> URL {
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString, isDirectory: true)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: false)
        return folder
    }
}
