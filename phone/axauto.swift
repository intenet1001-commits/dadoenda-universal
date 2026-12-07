// 테스트폰: 브라우저 로그인 창의 '허용'(Authorize·Continue·Allow access) 버튼을 접근성으로 대신 누르는 도우미.
//
// AgentsToZ Computer Use(native/computer-use: ScopedElements·ScopedOSGuard·ScopedBackgroundInput, 2026-11-16)의
// 방식을 옮겼다. 마우스·키보드는 쓰지 않는다. 창 안의 접근성 요소만 읽고, 이름이 정확히 같은 버튼이 하나만 보일 때
// 그 버튼에 AXPress 동작만 보낸다. 다음이면 누르지 않고 사람 차례로 돌려준다:
//   접근성 허용 없음 · 맥 잠김 · 보안 입력(암호 칸에 입력 중) · 보안 창(암호·인증 창)이 화면에 있음 ·
//   사람이 방금 마우스·키보드를 씀 · 그 페이지에 글자 칸·암호 칸(로그인 화면)이나 고를 것(계정·조직·체크 상자)이 있음 ·
//   같은 이름 버튼이 여러 개.
// 계정·암호·인증 코드는 절대 넣지 않는다. 페이지 주소는 허용한 사이트일 때만, 경로까지만(쿼리 없이) 돌려준다.
//
//   phone-ax trusted
//   phone-ax default-browser
//   phone-ax consent --hosts claude.ai,anthropic.com [--paths /oauth] --labels 'Authorize|허용' [--plain] [--bundle ID] [--press]
//        사람이 보고 있는 앞 창(주 창)의 그 사이트 페이지만 읽는다(다른 탭·창은 읽지 않음). --plain: 글자 칸·고를 것이
//        있어도 그 이름의 버튼 하나만 누른다(다운로드 페이지).
//   phone-ax ui --bundle ID [--menu-key ,] [--row 'Apple Accounts'] [--labels 'Add Apple Account…'] [--press]
//        맥 앱(Xcode·개발자 도구 설치 창) 창 안의 버튼·목록 행을 이름이 정확히 같을 때만 누른다(행은 고른다).
//   phone-ax popup [--bundles a,b]        맥이 띄운 확인 창(암호·키체인·권한 묻기·인터넷에서 받은 앱 열기)이 화면에 있으면
//        창 주인·위치와, 읽을 수 있으면 글자·버튼 이름(암호 칸 값은 읽지 않음)을 돌려준다. 누르지 않는다(읽기만).
//        글자는 안내 문장을 고르는 데만 쓰고 기록하지 않는다.
//   phone-ax restore --bundle ID          (consent가 켠 AXManualAccessibility를 끈다)
//   phone-ax coach                        (표준 입력의 JSON 줄로 안내 카드·화살표를 띄운다: coach.swift 부분)
import AppKit
import ApplicationServices
import Carbon

func emit(_ d: [String: Any]) -> Never {
    let data = (try? JSONSerialization.data(withJSONObject: d, options: [.sortedKeys])) ?? Data("{}".utf8)
    FileHandle.standardOutput.write(data)
    FileHandle.standardOutput.write(Data("\n".utf8))
    exit(0)
}

var args = Array(CommandLine.arguments.dropFirst())
let command = args.isEmpty ? "" : args.removeFirst()
func opt(_ name: String) -> String? {
    guard let i = args.firstIndex(of: name), i + 1 < args.count else { return nil }
    return args[i + 1]
}
let flag = { (name: String) in args.contains(name) }

// ---------- 지킴이(ScopedOSGuard에서 옮김) ----------
let humanIdleSeconds = 1.5
func secondsSinceHumanInput() -> Double {
    guard let any = CGEventType(rawValue: ~0) else { return 0 }
    return CGEventSource.secondsSinceLastEventType(.hidSystemState, eventType: any)
}
let physicalTypes: [CGEventType] = [.keyDown, .keyUp, .flagsChanged, .mouseMoved, .leftMouseDown, .leftMouseUp,
    .rightMouseDown, .rightMouseUp, .otherMouseDown, .otherMouseUp, .leftMouseDragged, .rightMouseDragged,
    .otherMouseDragged, .scrollWheel]
func physicalCounters() -> [UInt32] { physicalTypes.map { CGEventSource.counterForEventType(.hidSystemState, eventType: $0) } }

func screenLocked() -> Bool {
    guard let d = CGSessionCopyCurrentDictionary() as? [String: Any] else { return true }
    if (d["CGSSessionScreenIsLocked"] as? Bool) == true { return true }
    if let on = d[kCGSessionOnConsoleKey as String] as? Bool, !on { return true }
    return false
}
// 화면에 떠 있으면 아무것도 누르지 않는 창(암호·인증·키체인·시스템 알림). ScopedProtectedTargets.swift와 같은 목록.
let protectedOverlay: Set<String> = ["com.apple.loginwindow", "com.apple.passwords", "com.apple.authorizationhost",
    "com.apple.usernotificationcenter", "com.apple.coreservices.uiagent", "com.apple.localauthentication.uiagent",
    "com.apple.localauthenticationremoteservice", "com.apple.certificateassistant", "com.apple.escrowsecurityalert",
    "com.apple.security.keychain-circle-notification"]
// 누르는 대상이 되면 안 되는 앱(시스템 설정·키체인·보안 앱·이 도구 자신·터미널)
let protectedTarget: Set<String> = ["com.apple.systempreferences", "com.apple.keychainaccess", "kr.phonetest.testphone",
    "com.apple.terminal", "com.googlecode.iterm2", "dev.warp.warp-stable", "com.mitchellh.ghostty"]
func protectedOverlayVisible() -> String? {
    guard let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]] else { return nil }
    for w in list {
        guard let pid = w[kCGWindowOwnerPID as String] as? pid_t,
              let b = NSRunningApplication(processIdentifier: pid)?.bundleIdentifier?.lowercased() else { continue }
        if protectedOverlay.contains(b) || b.hasPrefix("com.apple.securityagent") { return b }
    }
    return nil
}
func guardReason(counters: [UInt32]? = nil) -> String? {
    if !AXIsProcessTrusted() { return "not-trusted" }
    if screenLocked() { return "locked" }
    if IsSecureEventInputEnabled() { return "secure-input" }
    if protectedOverlayVisible() != nil { return "protected-overlay" }
    let idle = secondsSinceHumanInput()
    if !idle.isFinite || idle < humanIdleSeconds { return "human-active" }
    if let counters, counters != physicalCounters() { return "human-active" }
    return nil
}

// ---------- 접근성 읽기(ScopedElements에서 옮김) ----------
let readNames = [kAXRoleAttribute, kAXSubroleAttribute, kAXTitleAttribute, kAXDescriptionAttribute, kAXValueAttribute,
                 kAXEnabledAttribute, kAXPositionAttribute, kAXSizeAttribute, "AXURL", kAXPlaceholderValueAttribute].map { $0 as CFString }
func attributes(_ el: AXUIElement, _ names: [CFString]) -> [Any?]? {
    guard AXUIElementSetMessagingTimeout(el, 0.15) == .success else { return nil }
    var values: CFArray?
    guard AXUIElementCopyMultipleAttributeValues(el, names as CFArray, AXCopyMultipleAttributeOptions(rawValue: 0), &values) == .success,
          let array = values as? [Any], array.count == names.count else { return nil }
    return array.map { v in
        if CFGetTypeID(v as CFTypeRef) == AXValueGetTypeID(), AXValueGetType(v as! AXValue) == .axError { return nil }
        if v is NSNull { return nil }
        return v
    }
}
func attr(_ el: AXUIElement, _ name: String) -> CFTypeRef? {
    var v: CFTypeRef?
    return AXUIElementCopyAttributeValue(el, name as CFString, &v) == .success ? v : nil
}
func elements(_ name: String, of el: AXUIElement, limit: Int) -> [AXUIElement] {
    var count: CFIndex = 0
    guard AXUIElementGetAttributeValueCount(el, name as CFString, &count) == .success, count > 0 else { return [] }
    var values: CFArray?
    guard AXUIElementCopyAttributeValues(el, name as CFString, 0, min(count, limit), &values) == .success,
          let array = values as? [AnyObject] else { return [] }
    return array.compactMap { CFGetTypeID($0) == AXUIElementGetTypeID() ? ($0 as! AXUIElement) : nil }
}
func owner(_ el: AXUIElement) -> pid_t? { var p: pid_t = 0; return AXUIElementGetPid(el, &p) == .success ? p : nil }
func actionNames(_ el: AXUIElement) -> [String] {
    var names: CFArray?
    return AXUIElementCopyActionNames(el, &names) == .success ? (names as? [String] ?? []) : []
}
func point(_ v: Any?) -> CGPoint? {
    guard let v, CFGetTypeID(v as CFTypeRef) == AXValueGetTypeID() else { return nil }
    var p = CGPoint.zero; return AXValueGetValue(v as! AXValue, .cgPoint, &p) ? p : nil
}
func size(_ v: Any?) -> CGSize? {
    guard let v, CFGetTypeID(v as CFTypeRef) == AXValueGetTypeID() else { return nil }
    var s = CGSize.zero; return AXValueGetValue(v as! AXValue, .cgSize, &s) ? s : nil
}
func isSecure(_ role: String, _ sub: String?) -> Bool {
    role == "AXSecureTextField" || sub == "AXSecureTextField" || sub?.hasPrefix("AXSecure") == true
}
// 일반 창인지(시트·대화상자·모달은 아님). ScopedBackgroundInput.ordinaryWindow
func ordinaryWindow(_ w: AXUIElement) -> Bool {
    guard (attr(w, kAXRoleAttribute as String) as? String) == "AXWindow" else { return false }
    if let sub = attr(w, kAXSubroleAttribute as String) as? String, sub != "AXStandardWindow" { return false }
    if let m = attr(w, kAXModalAttribute as String), CFGetTypeID(m) == CFBooleanGetTypeID() { return !CFBooleanGetValue((m as! CFBoolean)) }
    return true
}
let textRoles: Set<String> = ["AXTextField", "AXTextArea", "AXComboBox", "AXSearchField"]
// 고를 것이 있는 페이지(계정·조직·워크스페이스 고르기, 체크 상자)는 사람이 고른다
let choiceRoles: Set<String> = ["AXRadioButton", "AXCheckBox", "AXPopUpButton", "AXSwitch"]
let pressRoles: Set<String> = ["AXButton", "AXLink", "AXMenuButton"]
func norm(_ s: String) -> String {
    s.folding(options: [.caseInsensitive, .diacriticInsensitive, .widthInsensitive], locale: nil)
        .components(separatedBy: .whitespacesAndNewlines).filter { !$0.isEmpty }.joined(separator: " ")
}

struct Hit { let el: AXUIElement; let role: String; let label: String; let frame: CGRect? }
final class Reading {
    var areas = 0, matched = 0, fields = 0, secure = 0, choices = 0, visited = 0, emailFields = 0
    var truncated = false
    var host: String?, path: String?
    var hits: [Hit] = []
    var fieldFrame: CGRect?
}
// 이메일(아이디)을 넣는 칸인지: 안내 화살표를 그 칸에 대기 위해서만 본다(칸의 값은 읽어 내보내지 않는다)
func emailHint(_ v: [Any?]) -> Bool {
    let t = [v[2], v[3], v.count > 9 ? v[9] : nil].compactMap { $0 as? String }.joined(separator: " ").lowercased()
    return ["mail", "이메일", "phone number", "apple id", "apple 계정", "전화번호"].contains { t.contains($0) }
}
func rectJSON(_ r: CGRect?) -> Any { r.map { [Int($0.minX), Int($0.minY), Int($0.width), Int($0.height)] } ?? NSNull() }
func frameOf(_ el: AXUIElement) -> CGRect? {
    guard let v = attributes(el, [kAXPositionAttribute, kAXSizeAttribute].map { $0 as CFString }),
          let o = point(v[0]), let s = size(v[1]), s.width > 0, s.height > 0 else { return nil }
    return CGRect(origin: o, size: s)
}
// 사람이 보고 있는 창: 주 창 → 초점 창 → 맨 앞 일반 창 하나
func frontWindow(_ app: AXUIElement) -> AXUIElement? {
    for name in [kAXMainWindowAttribute, kAXFocusedWindowAttribute] {
        if let w = attr(app, name as String), CFGetTypeID(w) == AXUIElementGetTypeID() {
            let el = w as! AXUIElement
            if ordinaryWindow(el), (attr(el, kAXMinimizedAttribute as String) as? Bool) != true { return el }
        }
    }
    return elements(kAXWindowsAttribute as String, of: app, limit: 30).first {
        ordinaryWindow($0) && (attr($0, kAXMinimizedAttribute as String) as? Bool) != true
    }
}

func hostMatches(_ host: String, _ hosts: [String]) -> Bool {
    let h = host.lowercased()
    return hosts.contains { h == $0 || h.hasSuffix("." + $0) }
}

func read(pid: pid_t, hosts: [String], paths: [String] = [], labels: [String]) -> Reading {
    let r = Reading()
    let deadline = ProcessInfo.processInfo.systemUptime + 2.5
    let want = Set(labels.map(norm))
    let app = AXUIElementCreateApplication(pid)
    guard AXUIElementSetMessagingTimeout(app, 0.15) == .success else { r.truncated = true; return r }
    // 버튼 이름: 제목 → 설명 → 값 → 바로 아래 글자(웹 버튼은 글자를 자식으로 둔다)
    func name(_ el: AXUIElement, _ v: [Any?]) -> String? {
        for x in [v[2], v[3], v[4]] { if let s = x as? String, !s.trimmingCharacters(in: .whitespaces).isEmpty { return s } }
        for c in elements(kAXChildrenAttribute as String, of: el, limit: 4) {
            if let cv = attributes(c, [kAXRoleAttribute, kAXValueAttribute, kAXTitleAttribute].map { $0 as CFString }) {
                if let s = (cv[1] as? String) ?? (cv[2] as? String), !s.isEmpty { return s }
            }
        }
        return nil
    }
    func visit(_ node: AXUIElement, clip: CGRect, depth: Int, web: Bool) {
        guard r.visited < 3000, depth <= 48, ProcessInfo.processInfo.systemUptime < deadline else { r.truncated = true; return }
        r.visited += 1
        guard owner(node) == pid, let v = attributes(node, readNames), let role = v[0] as? String, !role.isEmpty,
              role != "AXMenuBar" else { return }
        let sub = v[1] as? String
        var area = clip
        if let o = point(v[6]), let s = size(v[7]), s.width > 0, s.height > 0 {
            let frame = CGRect(origin: o, size: s)
            guard frame.intersects(clip) else { return }          // 창 밖·스크롤 밖은 아래까지 건너뜀
            if role == "AXScrollArea" { area = clip.intersection(frame) }
        }
        var inWeb = web
        if role == "AXWebArea" {
            r.areas += 1
            var url: URL? = nil
            if let u = v[8] { url = (u as? URL) ?? (u as? String).flatMap(URL.init(string:)) }
            guard let u = url, let host = u.host, ["https", "http"].contains(u.scheme?.lowercased() ?? ""),
                  hostMatches(host, hosts) else { return }    // 허용한 사이트가 아닌 페이지는 읽지 않는다
            if !web && !paths.isEmpty && !paths.contains(where: { u.path.lowercased().contains($0) }) { return }  // 그 사이트의 다른 페이지
            r.matched += 1
            if r.host == nil { r.host = host.lowercased(); r.path = u.path }
            inWeb = true
        }
        if inWeb {
            if isSecure(role, sub) { r.secure += 1; return }   // 암호 칸 아래로는 내려가지 않는다
            if textRoles.contains(role) {
                r.fields += 1
                if emailHint(v) { r.emailFields += 1; if r.fieldFrame == nil, let o = point(v[6]), let s = size(v[7]) { r.fieldFrame = CGRect(origin: o, size: s) } }
            }
            if choiceRoles.contains(role) { r.choices += 1 }
            let pressable = pressRoles.contains(role) || (!textRoles.contains(role) && actionNames(node).contains(kAXPressAction as String))
            if pressable, let n = name(node, v), want.contains(norm(n)), (v[5] as? Bool) != false {
                if !r.hits.contains(where: { CFEqual($0.el, node) }) {
                    let f = point(v[6]).flatMap { o in size(v[7]).map { CGRect(origin: o, size: $0) } }
                    r.hits.append(Hit(el: node, role: role, label: n, frame: f))
                }
            }
        }
        let visible = elements(kAXVisibleChildrenAttribute as String, of: node, limit: 300)
        for c in visible.isEmpty ? elements(kAXChildrenAttribute as String, of: node, limit: 300) : visible {
            visit(c, clip: area, depth: depth + 1, web: inWeb)
            if r.truncated { return }
        }
    }
    let screen = NSScreen.screens.reduce(CGRect.null) { $0.union($1.frame) }
    // 앞 창 하나만 읽는다: 뒤 창·다른 탭에 같은 사이트가 열려 있어도(예: claude.ai 대화) 그 페이지는 보지 않는다
    if let w = frontWindow(app), let frame = frameOf(w) {
        let clip = screen.isNull ? frame : frame.intersection(screen.insetBy(dx: -4000, dy: -4000))
        visit(w, clip: clip, depth: 0, web: false)
    }
    return r
}

// 크롬 계열은 보조 기술이 없다고 보면 웹 내용을 트리에 내놓지 않거나, 버튼에 AXPress를 달지 않는다(눌러도 무시).
// AgentsToZ(ElectronAccessibility.swift)는 AXManualAccessibility만 켠다. ego lite 등 크롬 계열 브라우저는 그 값을 받지 않아
// AXEnhancedUserInterface를 켜야 버튼이 눌렸다(2026-11-20 실기: 켜기 전 AXPress 없음·눌러도 그대로 → 켠 뒤 눌림).
// 켠 것은 돌려주는 setManual·setEUI로 알리고, 로그인 확인이 끝나면 `restore`로 되돌린다.
func settable(_ app: AXUIElement, _ name: String) -> Bool {
    var s: DarwinBoolean = false
    return AXUIElementIsAttributeSettable(app, name as CFString, &s) == .success && s.boolValue
}
func enableAccess(_ app: AXUIElement) -> (manual: Bool, eui: Bool) {
    if settable(app, "AXManualAccessibility") {
        if (attr(app, "AXManualAccessibility") as? Bool) == true { return (false, false) }
        return (AXUIElementSetAttributeValue(app, "AXManualAccessibility" as CFString, kCFBooleanTrue) == .success, false)
    }
    guard settable(app, "AXEnhancedUserInterface"), (attr(app, "AXEnhancedUserInterface") as? Bool) != true else { return (false, false) }
    _ = AXUIElementSetAttributeValue(app, "AXEnhancedUserInterface" as CFString, kCFBooleanTrue)   // 크롬은 오류를 돌려줘도 켜진다
    return (false, (attr(app, "AXEnhancedUserInterface") as? Bool) == true)
}

func defaultBrowser() -> String? {
    guard let u = URL(string: "https://example.com"), let app = NSWorkspace.shared.urlForApplication(toOpen: u) else { return nil }
    return Bundle(url: app)?.bundleIdentifier
}

// 맥이 띄우는 확인 창의 주인(암호·키체인: SecurityAgent, 권한 묻기·인터넷에서 받은 앱: UserNotificationCenter·CoreServicesUIAgent,
// Touch ID: LocalAuthentication). 이 창들에는 아무것도 누르지 않는다(protectedOverlay) — 무엇을 왜 하는지 안내만 한다.
let popupOwners: Set<String> = ["com.apple.usernotificationcenter", "com.apple.coreservices.uiagent",
    "com.apple.localauthentication.uiagent", "com.apple.authorizationhost", "com.apple.dt.commandlinetools.installondemand"]
func popupTexts(_ pid: pid_t, _ win: CGRect) -> ([String], [String]) {
    guard AXIsProcessTrusted() else { return ([], []) }
    let app = AXUIElementCreateApplication(pid)
    guard AXUIElementSetMessagingTimeout(app, 0.3) == .success else { return ([], []) }
    var texts: [String] = [], buttons: [String] = [], seen = 0
    func add(_ list: inout [String], _ t: String?) {
        guard let t = t?.trimmingCharacters(in: .whitespacesAndNewlines), !t.isEmpty, t.count < 400, !list.contains(t) else { return }
        list.append(String(t.prefix(200)))
    }
    func walk(_ el: AXUIElement, _ depth: Int) {
        guard depth < 9, seen < 260 else { return }
        seen += 1
        guard let v = attributes(el, readNames), let role = v[0] as? String else { return }
        if isSecure(role, v[1] as? String) || textRoles.contains(role) { return }      // 입력 칸(암호·아이디)은 값을 읽지 않는다
        if role == "AXStaticText" { add(&texts, (v[4] as? String) ?? (v[2] as? String)) }
        if role == "AXButton" { add(&buttons, (v[2] as? String) ?? (v[3] as? String)) }
        for c in elements(kAXChildrenAttribute as String, of: el, limit: 60) { walk(c, depth + 1) }
    }
    for w in elements(kAXWindowsAttribute as String, of: app, limit: 8) {
        if let f = frameOf(w), !f.intersects(win.insetBy(dx: -4, dy: -4)) { continue }
        walk(w, 0)
    }
    return (Array(texts.prefix(14)), Array(buttons.prefix(8)))
}

switch command {
case "popup":
    let extra = (opt("--bundles") ?? "").split(separator: ",").map { $0.trimmingCharacters(in: .whitespaces).lowercased() }
    var out: [[String: Any]] = []
    var done = Set<pid_t>()
    if let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]] {
        for w in list {
            guard let pid = w[kCGWindowOwnerPID as String] as? pid_t, !done.contains(pid),
                  let b = NSRunningApplication(processIdentifier: pid)?.bundleIdentifier?.lowercased(),
                  popupOwners.contains(b) || b.hasPrefix("com.apple.securityagent") || extra.contains(b),
                  let bd = w[kCGWindowBounds as String] as? NSDictionary,
                  let r = CGRect(dictionaryRepresentation: bd as CFDictionary), r.width >= 160, r.height >= 80,
                  (w[kCGWindowAlpha as String] as? Double ?? 1) > 0.05 else { continue }
            done.insert(pid)
            let (texts, buttons) = popupTexts(pid, r)
            out.append(["bundle": b, "rect": rectJSON(r), "texts": texts, "buttons": buttons])
        }
    }
    emit(["popups": out, "trusted": AXIsProcessTrusted()])
case "trusted":
    emit(["trusted": AXIsProcessTrusted()])
case "default-browser":
    let b = defaultBrowser()
    let pid = b.flatMap { NSRunningApplication.runningApplications(withBundleIdentifier: $0).first?.processIdentifier }
    emit(["bundle": b ?? NSNull(), "running": pid != nil])
case "restore":
    guard let b = opt("--bundle"), let pid = NSRunningApplication.runningApplications(withBundleIdentifier: b).first?.processIdentifier else { emit(["ok": false]) }
    let app = AXUIElementCreateApplication(pid)
    if flag("--manual") { _ = AXUIElementSetAttributeValue(app, "AXManualAccessibility" as CFString, kCFBooleanFalse) }
    if flag("--eui") { _ = AXUIElementSetAttributeValue(app, "AXEnhancedUserInterface" as CFString, kCFBooleanFalse) }
    emit(["ok": (attr(app, "AXManualAccessibility") as? Bool) != true && (!flag("--eui") || (attr(app, "AXEnhancedUserInterface") as? Bool) != true)])
case "consent":
    let hosts = (opt("--hosts") ?? "").split(separator: ",").map { $0.trimmingCharacters(in: .whitespaces).lowercased() }.filter { !$0.isEmpty }
    let labels = (opt("--labels") ?? "").split(separator: "|").map(String.init).filter { !$0.isEmpty }
    let paths = (opt("--paths") ?? "").split(separator: ",").map { $0.trimmingCharacters(in: .whitespaces).lowercased() }.filter { !$0.isEmpty }
    let plain = flag("--plain")
    guard !hosts.isEmpty, !labels.isEmpty else { emit(["state": "error", "reason": "usage"]) }
    guard AXIsProcessTrusted() else { emit(["state": "guard", "reason": "not-trusted"]) }
    guard let bundle = opt("--bundle") ?? defaultBrowser() else { emit(["state": "none", "reason": "no-browser"]) }
    if protectedTarget.contains(bundle.lowercased()) { emit(["state": "guard", "reason": "protected-target"]) }
    guard let target = NSRunningApplication.runningApplications(withBundleIdentifier: bundle).first else {
        emit(["state": "none", "reason": "browser-not-running", "bundle": bundle])
    }
    let pid = target.processIdentifier
    let counters = physicalCounters()
    let appEl = AXUIElementCreateApplication(pid)
    var setManual = false, setEUI = false
    func turnOn() { let t = enableAccess(appEl); setManual = setManual || t.manual; setEUI = setEUI || t.eui }
    var r = read(pid: pid, hosts: hosts, paths: paths, labels: labels)
    if r.areas == 0 {                                   // 웹 내용이 트리에 없음: 켜고 들어올 때까지 잠깐 기다린다
        turnOn()
        var waited = 0.0
        while r.areas == 0 && (setManual || setEUI) && waited < 3 {
            Thread.sleep(forTimeInterval: 0.25); waited += 0.25
            r = read(pid: pid, hosts: hosts, paths: paths, labels: labels)
        }
    }
    var out: [String: Any] = ["bundle": bundle, "areas": r.areas, "matched": r.matched, "fields": r.fields,
                              "secure": r.secure, "choices": r.choices, "buttons": r.hits.count, "truncated": r.truncated]
    func done(_ state: String, _ reason: String? = nil) -> Never {
        out["state"] = state
        out["setManual"] = setManual; out["setEUI"] = setEUI
        if let reason { out["reason"] = reason }
        emit(out)
    }
    if let h = r.host { out["host"] = h; out["path"] = r.path ?? "" }
    if let wf = frontWindow(appEl).flatMap(frameOf) { out["window"] = rectJSON(wf) }
    if r.matched == 0 { done("none", r.areas == 0 ? "no-web-content" : "other-page") }
    if !plain {
        if r.secure > 0 || r.fields > 0 {                                // 로그인·인증 코드 화면: 사람 차례
            if r.emailFields == 1 { out["fieldFrame"] = rectJSON(r.fieldFrame) }
            done("login")
        }
        if r.choices > 0 { done("choice") }                              // 고를 것이 있는 화면: 사람 차례
    }
    if r.hits.isEmpty { done("waiting") }
    if r.hits.count > 1 { done("guard", "ambiguous") }
    let hit = r.hits[0]
    out["label"] = hit.label
    out["frame"] = rectJSON(hit.frame)
    if !flag("--press") { done("ready") }
    // 누르기 바로 전에 다시 확인(ScopedElements.recheck): 같은 앱·같은 역할·켜져 있음·일반 창·지킴이
    guard owner(hit.el) == pid, let v = attributes(hit.el, [kAXRoleAttribute, kAXSubroleAttribute, kAXEnabledAttribute].map { $0 as CFString }),
          v[0] as? String == hit.role, !isSecure(hit.role, v[1] as? String) else { done("guard", "element-changed") }
    if (v[2] as? Bool) == false { done("guard", "element-disabled") }
    if let w = attr(hit.el, kAXWindowAttribute as String), CFGetTypeID(w) == AXUIElementGetTypeID(), !ordinaryWindow(w as! AXUIElement) {
        done("guard", "dialog")
    }
    if !actionNames(hit.el).contains(kAXPressAction as String) {      // 크롬 계열: 켜고 AXPress가 붙을 때까지(최대 3초)
        turnOn()
        var waited = 0.0
        while !actionNames(hit.el).contains(kAXPressAction as String) && waited < 3 { Thread.sleep(forTimeInterval: 0.25); waited += 0.25 }
        guard actionNames(hit.el).contains(kAXPressAction as String) else { done("guard", "action-unsupported") }
    }
    if let why = guardReason(counters: counters) { done("guard", why) }
    let err = AXUIElementPerformAction(hit.el, kAXPressAction as CFString)
    switch err {
    case .success: done("pressed")                  // 보낸 것까지만 확실하다(결과는 다시 읽어 확인)
    case .cannotComplete: done("unknown")           // 시간 초과: 눌렸을 수도 있다 → 다시 누르지 않는다
    default: done("guard", "press-failed")
    }
case "ui":
    // 맥 앱(Xcode 설정·개발자 도구 설치 창). 그 앱의 창(대화상자·시트 포함)만 읽는다. 글자 칸 값은 읽어 내보내지 않는다.
    guard let bundle = opt("--bundle") else { emit(["state": "error", "reason": "usage"]) }
    guard AXIsProcessTrusted() else { emit(["state": "guard", "reason": "not-trusted"]) }
    if protectedTarget.contains(bundle.lowercased()) { emit(["state": "guard", "reason": "protected-target"]) }
    guard let target = NSRunningApplication.runningApplications(withBundleIdentifier: bundle).first else {
        emit(["state": "none", "reason": "not-running", "bundle": bundle])
    }
    let pid = target.processIdentifier
    let counters = physicalCounters()
    let appEl = AXUIElementCreateApplication(pid)
    _ = AXUIElementSetMessagingTimeout(appEl, 0.3)
    var out: [String: Any] = ["bundle": bundle]
    func done(_ state: String, _ reason: String? = nil) -> Never {
        out["state"] = state
        if let reason { out["reason"] = reason }
        emit(out)
    }
    func press(_ el: AXUIElement, select: Bool = false) -> Never {
        if !flag("--press") { done("ready") }
        if let why = guardReason(counters: counters) { done("guard", why) }
        let err = select ? AXUIElementSetAttributeValue(el, kAXSelectedAttribute as CFString, kCFBooleanTrue)
                         : AXUIElementPerformAction(el, kAXPressAction as CFString)
        switch err {
        case .success: done("pressed")
        case .cannotComplete: done("unknown")
        default: done("guard", "press-failed")
        }
    }
    // ⌘+글자 메뉴(예: ⌘, = 설정…). 앱 이름 메뉴에서 단축키로 찾으니 언어와 상관없다
    if let key = opt("--menu-key") {
        guard let mb = attr(appEl, kAXMenuBarAttribute as String), CFGetTypeID(mb) == AXUIElementGetTypeID() else { done("none", "no-menu") }
        let top = elements(kAXChildrenAttribute as String, of: mb as! AXUIElement, limit: 20)
        var hit: AXUIElement? = nil
        if top.count > 1 {
            for m in elements(kAXChildrenAttribute as String, of: top[1], limit: 4) {
                for mi in elements(kAXChildrenAttribute as String, of: m, limit: 60) {
                    if (attr(mi, "AXMenuItemCmdChar") as? String) == key, (attr(mi, "AXMenuItemCmdModifiers") as? Int) == 0,
                       (attr(mi, kAXEnabledAttribute as String) as? Bool) != false { hit = mi }
                }
            }
        }
        guard let hit else { done("none", "no-menu-item") }
        press(hit)
    }
    let rowWant = Set((opt("--row") ?? "").split(separator: "|").map { norm(String($0)) }.filter { !$0.isEmpty })
    let btnWant = Set((opt("--labels") ?? "").split(separator: "|").map { norm(String($0)) }.filter { !$0.isEmpty })
    var rows: [(AXUIElement, String)] = [], buttons: [(AXUIElement, String)] = []
    var sheetFields = 0, sheetSecure = 0, visited = 0, windows = 0
    var fieldFrame: CGRect? = nil
    let deadline = ProcessInfo.processInfo.systemUptime + 2.5
    func rowText(_ el: AXUIElement) -> String? {
        for c in elements(kAXChildrenAttribute as String, of: el, limit: 6) {
            for t in [c] + elements(kAXChildrenAttribute as String, of: c, limit: 6) {
                let role = attr(t, kAXRoleAttribute as String) as? String
                if role == "AXStaticText" || role == "AXCell" || role == "AXTextField",
                   let v = (attr(t, kAXValueAttribute as String) as? String) ?? (attr(t, kAXTitleAttribute as String) as? String), !v.isEmpty {
                    return v
                }
            }
        }
        return nil
    }
    func visit(_ node: AXUIElement, depth: Int, sheet: Bool) {
        guard visited < 3000, depth <= 30, ProcessInfo.processInfo.systemUptime < deadline else { return }
        visited += 1
        guard owner(node) == pid, let role = attr(node, kAXRoleAttribute as String) as? String else { return }
        let sub = attr(node, kAXSubroleAttribute as String) as? String
        let inSheet = sheet || role == "AXSheet"
        if isSecure(role, sub) { if inSheet { sheetSecure += 1 }; return }
        if inSheet && textRoles.contains(role) {
            sheetFields += 1
            if fieldFrame == nil { fieldFrame = frameOf(node) }
            return
        }
        if role == "AXRow", !rowWant.isEmpty, let t = rowText(node), rowWant.contains(norm(t)) { rows.append((node, t)) }
        if role == "AXButton", !btnWant.isEmpty, (attr(node, kAXEnabledAttribute as String) as? Bool) != false {
            let n = [kAXTitleAttribute, kAXDescriptionAttribute].compactMap { attr(node, $0 as String) as? String }.first { !$0.isEmpty }
            if let n, btnWant.contains(norm(n)) { buttons.append((node, n)) }
        }
        for c in elements(kAXChildrenAttribute as String, of: node, limit: 300) { visit(c, depth: depth + 1, sheet: inSheet) }
    }
    for w in elements(kAXWindowsAttribute as String, of: appEl, limit: 20) where (attr(w, kAXMinimizedAttribute as String) as? Bool) != true {
        windows += 1
        visit(w, depth: 0, sheet: false)
    }
    out["windows"] = windows; out["sheetFields"] = sheetFields + sheetSecure; out["rows"] = rows.count; out["buttons"] = buttons.count
    if let fieldFrame { out["fieldFrame"] = rectJSON(fieldFrame) }
    if let w = elements(kAXWindowsAttribute as String, of: appEl, limit: 1).first.flatMap(frameOf) { out["window"] = rectJSON(w) }
    if sheetFields + sheetSecure > 0 { done("login") }       // 로그인 시트(아이디·암호 칸): 사람 차례
    if !rowWant.isEmpty {
        if rows.isEmpty { done("waiting") }
        if rows.count > 1 { done("guard", "ambiguous") }
        out["label"] = rows[0].1; out["frame"] = rectJSON(frameOf(rows[0].0))
        if (attr(rows[0].0, kAXSelectedAttribute as String) as? Bool) == true { done("selected") }
        press(rows[0].0, select: true)
    }
    if !btnWant.isEmpty {
        if buttons.isEmpty { done("waiting") }
        if buttons.count > 1 { done("guard", "ambiguous") }
        out["label"] = buttons[0].1; out["frame"] = rectJSON(frameOf(buttons[0].0))
        if !actionNames(buttons[0].0).contains(kAXPressAction as String) { done("guard", "action-unsupported") }
        press(buttons[0].0)
    }
    done(windows > 0 ? "read" : "waiting")
case "coach":
    runCoach()
default:
    emit(["state": "error", "reason": "usage"])
}
