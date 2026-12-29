import AppKit
import SwiftUI
import WebKit

@MainActor
final class ConnectionSetupServer: ObservableObject {
    @Published private(set) var url: URL?
    @Published private(set) var error: String?
    @Published var message: String?

    private var process: Process?
    private var parentSignal: Pipe?

    func start() async {
        guard process == nil else { return }
        error = nil
        message = nil

        let directory = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString, isDirectory: true)
        let ready = directory.appendingPathComponent("ready")
        let launcher = Self.phoneLauncher
        let parentSignal = Pipe()
        let process = Process()
        do {
            guard FileManager.default.isExecutableFile(atPath: launcher.path) else {
                error = "앱에 포함된 연결 준비 도구를 찾지 못했습니다. 유니버셜을 다시 빌드해 주세요."
                return
            }
            try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: false, attributes: [.posixPermissions: 0o700])
            process.executableURL = launcher
            process.currentDirectoryURL = launcher.deletingLastPathComponent().deletingLastPathComponent()
            process.arguments = ["page", "--serve", "--no-open", "--minutes", "180"]
            var env = ProcessInfo.processInfo.environment
            for key in ["ANDROID_SERIAL", "PHONE_IOS_DEVICE", "PHONE_ANDROID_PINNED"] {
                env.removeValue(forKey: key)
            }
            env["PHONE_UNIVERSAL_SETUP"] = "1"
            env["PHONE_SETUP_READY_FILE"] = ready.path
            env["PHONE_LOG_DIR"] = FileManager.default.homeDirectoryForCurrentUser
                .appendingPathComponent(".cache/phone-test/universal/logs").path
            process.environment = env
            process.standardInput = parentSignal
            process.standardOutput = FileHandle.nullDevice
            process.standardError = FileHandle.nullDevice
            process.terminationHandler = { [weak self] ended in
                try? FileManager.default.removeItem(at: directory)
                Task { @MainActor in
                    guard let self, self.process === ended else { return }
                    self.process = nil
                    self.parentSignal = nil
                    self.url = nil
                    self.error = "연결 준비가 닫혔습니다. Mac 개발자 도구 설치가 진행 중이면 완료 후 다시 열어 주세요."
                }
            }
            try process.run()
            try parentSignal.fileHandleForReading.close()
            self.process = process
            self.parentSignal = parentSignal
        } catch {
            try? FileManager.default.removeItem(at: directory)
            self.error = "연결 준비를 시작하지 못했습니다."
            return
        }

        for _ in 0..<100 {
            guard process.isRunning, self.process === process else { return }
            if let text = try? String(contentsOf: ready, encoding: .utf8),
               let candidate = URL(string: text), candidate.scheme == "http",
               candidate.host == "127.0.0.1", candidate.port != nil, candidate.fragment == "setup" {
                url = candidate
                return
            }
            do {
                try await Task.sleep(nanoseconds: 100_000_000)
            } catch {
                stop()
                return
            }
        }
        stop()
        error = "연결 준비 화면이 응답하지 않습니다. Mac 개발자 도구를 확인하고 다시 시도하세요."
    }

    func showDeveloperToolsInstaller() {
        let installer = Process()
        installer.executableURL = URL(fileURLWithPath: "/usr/bin/xcode-select")
        installer.arguments = ["--install"]
        installer.standardOutput = FileHandle.nullDevice
        installer.standardError = FileHandle.nullDevice
        do {
            try installer.run()
            message = "macOS 설치 창이 열리면 개발자 도구를 설치하고 다시 시도하세요."
        } catch {
            message = "Mac 개발자 도구 설치 창을 열 수 없습니다."
        }
    }

    private func stop() {
        self.process = nil
        try? parentSignal?.fileHandleForWriting.close()
        parentSignal = nil
        url = nil
    }

    private static var phoneLauncher: URL {
        let bundle = Bundle.main.bundleURL.appendingPathComponent("Contents/Resources/PhoneSetup/bin/phone")
        #if DEBUG
        if !FileManager.default.isExecutableFile(atPath: bundle.path) {
            return URL(fileURLWithPath: #filePath)
                .deletingLastPathComponent().deletingLastPathComponent()
                .deletingLastPathComponent().deletingLastPathComponent()
                .appendingPathComponent("bin/phone")
        }
        #endif
        return bundle
    }
}

struct ConnectionSetupView: View {
    @ObservedObject var server: ConnectionSetupServer
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        VStack(spacing: 0) {
            HStack {
                Text("휴대폰 연결 준비").font(.headline)
                Spacer(minLength: 16)
                if let message = server.message {
                    Text(message).font(.callout).foregroundStyle(.secondary)
                }
                Button("닫기") { dismiss() }
                    .keyboardShortcut(.cancelAction)
            }
            .padding(14)
            Divider()
            if let url = server.url {
                SetupWebView(url: url, server: server).id(url)
            } else if let error = server.error {
                VStack(spacing: 12) {
                    Text(error)
                    HStack {
                        Button("Mac 개발자 도구 설치…") { server.showDeveloperToolsInstaller() }
                        Button("다시 시도") { Task { await server.start() } }
                    }
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity)
            } else {
                ProgressView("연결 준비를 여는 중…")
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
            }
        }
        .frame(minWidth: 690, idealWidth: 880, minHeight: 485, idealHeight: 620)
        .task { await server.start() }
    }
}

private struct SetupWebView: NSViewRepresentable {
    let url: URL
    let server: ConnectionSetupServer

    func makeCoordinator() -> Coordinator { Coordinator(url: url, server: server) }

    func makeNSView(context: Context) -> WKWebView {
        let configuration = WKWebViewConfiguration()
        configuration.websiteDataStore = .nonPersistent()
        configuration.userContentController.add(context.coordinator, name: "setupAgent")
        let view = WKWebView(frame: .zero, configuration: configuration)
        view.navigationDelegate = context.coordinator
        view.uiDelegate = context.coordinator
        view.appearance = NSAppearance(named: .aqua)
        view.load(URLRequest(url: url))
        return view
    }

    func updateNSView(_ view: WKWebView, context: Context) {}

    static func dismantleNSView(_ view: WKWebView, coordinator: Coordinator) {
        view.configuration.userContentController.removeScriptMessageHandler(forName: "setupAgent")
        view.stopLoading()
    }

    @MainActor
    final class Coordinator: NSObject, WKNavigationDelegate, WKScriptMessageHandler, WKUIDelegate {
        private let url: URL
        private weak var server: ConnectionSetupServer?

        init(url: URL, server: ConnectionSetupServer) {
            self.url = url
            self.server = server
        }

        func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction) async -> WKNavigationActionPolicy {
            guard let next = action.request.url, next.scheme == url.scheme, next.host == url.host,
                  next.port == url.port, action.targetFrame?.isMainFrame == true else { return .cancel }
            return .allow
        }

        func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String,
                     initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
            guard let window = webView.window else { completionHandler(false); return }
            let alert = NSAlert()
            alert.messageText = message
            alert.addButton(withTitle: "확인")
            alert.addButton(withTitle: "취소")
            alert.beginSheetModal(for: window) { result in
                completionHandler(result == .alertFirstButtonReturn)
            }
        }

        func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
            let frame = message.frameInfo
            guard message.name == "setupAgent", frame.isMainFrame, frame.securityOrigin.protocol == url.scheme,
                  frame.securityOrigin.host == url.host, frame.securityOrigin.port == url.port,
                  let data = message.body as? [String: String], let agent = data["agent"],
                  let text = data["text"], !text.isEmpty, text.utf8.count < 8_000 else { return }

            let app: (name: String, id: String)
            switch agent {
            case "claude": app = ("Claude", "com.anthropic.claudefordesktop")
            case "codex": app = ("Codex", "com.openai.codex")
            default: return
            }

            NSPasteboard.general.clearContents()
            NSPasteboard.general.setString(text, forType: .string)
            guard let appURL = NSWorkspace.shared.urlForApplication(withBundleIdentifier: app.id) else {
                server?.message = "\(app.name) 앱을 찾을 수 없습니다. 프롬프트는 복사했습니다."
                return
            }
            Task {
                do {
                    _ = try await NSWorkspace.shared.openApplication(at: appURL, configuration: .init())
                    let location = agent == "claude" ? "Claude의 Code 탭" : "Codex의 로컬 프로젝트"
                    server?.message = "복사했습니다. \(location)에서 새 대화에 붙여 넣으세요."
                } catch {
                    server?.message = "\(app.name) 앱을 열지 못했습니다. 프롬프트는 복사했습니다."
                }
            }
        }
    }
}
