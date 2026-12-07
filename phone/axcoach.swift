// 테스트폰: 사람 차례를 맥 화면 위에 알려 주는 안내 카드·화살표(phone-ax coach). axauto.swift와 함께 만든다.
//
// 표준 입력으로 JSON 줄을 받는다(한 줄에 하나, 표준 입력이 닫히면 끝난다):
//   {"op":"show","id":"claude-login","badge":"맥 · 브라우저","dark":false,"title":"Claude 로그인",
//    "headline":"…","why":"…","steps":["…"],"current":0,"progress":"…","buttons":["done","later","photo"],
//    "target":{"kind":"element","rect":[x,y,w,h]} | {"kind":"window","bundle":"com.apple.systempreferences"} | null}
//   {"op":"hide","id":"…"}   {"op":"quit"}
// 누른 버튼은 표준 출력에 {"event":"click","id":"…","button":"done"} 으로 알린다.
//
// 카드는 누를 수 있는 작은 창(앱을 앞으로 가져오지 않음), 주황 테두리·화살표는 클릭이 그대로 통과하는 투명 창이다.
// 창 위치는 접근성 없이도 보이는 창 목록(CGWindowList: 창 주인·크기만, 창 이름·내용은 읽지 않음)으로 찾는다.
// 암호·인증 창보다 낮은 층(floating)에 두어 그 창을 가리지 않는다.
import AppKit
import QuartzCore

private let orange = NSColor(srgbRed: 0.976, green: 0.451, blue: 0.086, alpha: 1)
private let ink = NSColor(srgbRed: 0.07, green: 0.07, blue: 0.08, alpha: 1)
private let sub = NSColor(srgbRed: 0.38, green: 0.39, blue: 0.42, alpha: 1)
private let line = NSColor(srgbRed: 0.88, green: 0.89, blue: 0.9, alpha: 1)

private func say(_ d: [String: Any]) {
    guard let data = try? JSONSerialization.data(withJSONObject: d, options: [.sortedKeys]) else { return }
    FileHandle.standardOutput.write(data)
    FileHandle.standardOutput.write(Data("\n".utf8))
}

// 접근성·창 목록 좌표(왼쪽 위 0, 아래로 +) → AppKit 좌표(주 화면 왼쪽 아래 0, 위로 +)
private func toAppKit(_ r: CGRect) -> CGRect {
    let h = NSScreen.screens.first?.frame.height ?? 0
    return CGRect(x: r.minX, y: h - r.maxY, width: r.width, height: r.height)
}

private func frontWindowRect(bundle: String) -> CGRect? {
    let pids = Set(NSRunningApplication.runningApplications(withBundleIdentifier: bundle).map { $0.processIdentifier })
    guard !pids.isEmpty,
          let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]] else { return nil }
    for w in list {                                     // 앞에서 뒤 순서
        guard let pid = w[kCGWindowOwnerPID as String] as? pid_t, pids.contains(pid),
              (w[kCGWindowLayer as String] as? Int) == 0,
              let b = w[kCGWindowBounds as String] as? [String: Any],
              let r = CGRect(dictionaryRepresentation: b as CFDictionary), r.width >= 160, r.height >= 120 else { continue }
        return r
    }
    return nil
}

final class Pill: NSButton {
    var onClick: (() -> Void)?
    private let primary: Bool
    init(_ title: String, primary: Bool, quiet: Bool = false) {
        self.primary = primary
        super.init(frame: .zero)
        isBordered = false
        wantsLayer = true
        layer?.cornerRadius = 8
        layer?.backgroundColor = (primary ? ink : NSColor.white).cgColor
        layer?.borderWidth = primary || quiet ? 0 : 1
        layer?.borderColor = line.cgColor
        attributedTitle = NSAttributedString(string: title, attributes: [
            .foregroundColor: primary ? NSColor.white : (quiet ? sub : ink),
            .font: NSFont.systemFont(ofSize: 13, weight: primary ? .semibold : .medium)])
        target = self
        action = #selector(fire)
        setContentHuggingPriority(.required, for: .horizontal)
    }
    required init?(coder: NSCoder) { nil }
    @objc private func fire() { onClick?() }
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
    override var intrinsicContentSize: NSSize {
        let s = attributedTitle.size()
        return NSSize(width: ceil(s.width) + 26, height: 30)
    }
}

final class CardPanel: NSPanel {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { false }
}

private func label(_ text: String, size: CGFloat, weight: NSFont.Weight = .regular, color: NSColor = ink, width: CGFloat) -> NSTextField {
    let t = NSTextField(wrappingLabelWithString: text)
    t.font = NSFont.systemFont(ofSize: size, weight: weight)
    t.textColor = color
    t.isSelectable = false
    t.preferredMaxLayoutWidth = width
    t.widthAnchor.constraint(equalToConstant: width).isActive = true
    return t
}

final class Card: NSObject, NSWindowDelegate {
    let id: String
    var data: [String: Any] = [:]
    let panel: CardPanel
    let overlay: NSWindow
    let ring = CAShapeLayer(), arrow = CAShapeLayer(), head = CAShapeLayer()
    var userMoved = false, moving = false, hidden = false
    let width: CGFloat = 344

    init(id: String) {
        self.id = id
        panel = CardPanel(contentRect: NSRect(x: 0, y: 0, width: 344, height: 160), styleMask: [.borderless, .nonactivatingPanel],
                          backing: .buffered, defer: false)
        overlay = NSWindow(contentRect: .zero, styleMask: .borderless, backing: .buffered, defer: false)
        super.init()
        for w in [panel as NSWindow, overlay] {
            w.isOpaque = false
            w.backgroundColor = .clear
            w.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]
            w.isReleasedWhenClosed = false
            w.appearance = NSAppearance(named: .aqua)
        }
        panel.level = NSWindow.Level(rawValue: NSWindow.Level.floating.rawValue + 1)
        panel.hasShadow = true
        panel.isMovableByWindowBackground = true
        panel.hidesOnDeactivate = false
        panel.becomesKeyOnlyIfNeeded = true
        panel.delegate = self
        overlay.level = .floating
        overlay.ignoresMouseEvents = true
        overlay.hasShadow = false
        let v = NSView()
        v.wantsLayer = true
        overlay.contentView = v
        for l in [ring, arrow, head] {
            l.strokeColor = orange.cgColor
            l.fillColor = NSColor.clear.cgColor
            l.lineCap = .round
            l.lineJoin = .round
            l.shadowColor = orange.cgColor
            l.shadowOpacity = 0.55
            l.shadowRadius = 6
            l.shadowOffset = .zero
            v.layer?.addSublayer(l)
        }
        head.fillColor = orange.cgColor
        let pulse = CABasicAnimation(keyPath: "opacity")
        pulse.fromValue = 1.0
        pulse.toValue = 0.35
        pulse.duration = 0.75
        pulse.autoreverses = true
        pulse.repeatCount = .infinity
        ring.add(pulse, forKey: "pulse")
    }

    func windowDidMove(_ notification: Notification) { if !moving { userMoved = true } }

    func render(_ d: [String: Any], click: @escaping (String) -> Void) {
        data = d
        let w = width - 32
        let box = NSView()
        box.wantsLayer = true
        box.layer?.backgroundColor = NSColor.white.cgColor
        box.layer?.cornerRadius = 14
        box.layer?.borderWidth = 1
        box.layer?.borderColor = line.cgColor
        let stack = NSStackView()
        stack.orientation = .vertical
        stack.alignment = .leading
        stack.spacing = 10
        stack.edgeInsets = NSEdgeInsets(top: 14, left: 16, bottom: 14, right: 16)
        stack.translatesAutoresizingMaskIntoConstraints = false

        // 머리: 어느 기기에서 할 일인지 · 제목 · 닫기
        let head = NSStackView()
        head.orientation = .horizontal
        head.spacing = 8
        let badge = NSTextField(labelWithString: (d["badge"] as? String) ?? "맥 화면")
        badge.font = NSFont.systemFont(ofSize: 11.5, weight: .semibold)
        let dark = (d["dark"] as? Bool) == true
        badge.textColor = dark ? .white : ink
        badge.wantsLayer = true
        badge.drawsBackground = false
        let badgeBox = NSView()
        badgeBox.wantsLayer = true
        badgeBox.layer?.cornerRadius = 6
        badgeBox.layer?.backgroundColor = (dark ? ink : NSColor(srgbRed: 0.95, green: 0.95, blue: 0.96, alpha: 1)).cgColor
        badge.translatesAutoresizingMaskIntoConstraints = false
        badgeBox.addSubview(badge)
        NSLayoutConstraint.activate([badge.leadingAnchor.constraint(equalTo: badgeBox.leadingAnchor, constant: 7),
                                     badge.trailingAnchor.constraint(equalTo: badgeBox.trailingAnchor, constant: -7),
                                     badge.topAnchor.constraint(equalTo: badgeBox.topAnchor, constant: 3),
                                     badge.bottomAnchor.constraint(equalTo: badgeBox.bottomAnchor, constant: -3)])
        let title = NSTextField(labelWithString: (d["title"] as? String) ?? "")
        title.font = NSFont.systemFont(ofSize: 13, weight: .semibold)
        title.textColor = sub
        title.lineBreakMode = .byTruncatingTail
        let close = Pill("닫기", primary: false, quiet: true)
        close.onClick = { [weak self] in self?.hidden = true; self?.panel.orderOut(nil); self?.overlay.orderOut(nil); click("close") }
        let spacer = NSView()
        spacer.setContentHuggingPriority(.defaultLow, for: .horizontal)
        head.addArrangedSubview(badgeBox)
        head.addArrangedSubview(title)
        head.addArrangedSubview(spacer)
        head.addArrangedSubview(close)
        head.widthAnchor.constraint(equalToConstant: w).isActive = true
        stack.addArrangedSubview(head)

        if let h = d["headline"] as? String, !h.isEmpty {
            stack.addArrangedSubview(label(h, size: 15.5, weight: .semibold, width: w))
        }
        if let why = d["why"] as? String, !why.isEmpty {        // 왜 하는지 한 문장(처음 하는 사람이 뜬 창을 이해하게)
            stack.addArrangedSubview(label("왜: " + why, size: 12, color: sub, width: w))
        }
        let steps = (d["steps"] as? [String]) ?? []
        let cur = d["current"] as? Int
        if !steps.isEmpty {
            let list = NSStackView()
            list.orientation = .vertical
            list.alignment = .leading
            list.spacing = 5
            for (i, s) in steps.prefix(5).enumerated() {
                let on = cur == i
                list.addArrangedSubview(label("\(i + 1).  \(s)", size: 12.5, weight: on ? .semibold : .regular, color: on ? ink : sub, width: w))
            }
            stack.addArrangedSubview(list)
        }
        if let p = d["progress"] as? String, !p.isEmpty {
            let row = NSStackView()
            row.orientation = .horizontal
            row.alignment = .top
            row.spacing = 8
            let spin = NSProgressIndicator()
            spin.style = .spinning
            spin.controlSize = .small
            spin.startAnimation(nil)
            row.addArrangedSubview(spin)
            row.addArrangedSubview(label(p, size: 12.5, color: sub, width: w - 26))
            stack.addArrangedSubview(row)
        }
        let names = ["done": "다 했어요", "later": "나중에 하기", "photo": "사진으로 보기", "guide": "자세히 보기", "ok": "확인"]
        let btns = ((d["buttons"] as? [String]) ?? ["done", "later", "photo"]).filter { names[$0] != nil }
        if !btns.isEmpty {
            let row = NSStackView()
            row.orientation = .horizontal
            row.spacing = 8
            for (i, b) in btns.enumerated() {
                let p = Pill(names[b]!, primary: i == 0, quiet: b == "photo" || b == "guide")
                p.onClick = { [weak self] in
                    if b == "ok" { self?.hidden = true; self?.panel.orderOut(nil); self?.overlay.orderOut(nil) }   // 알림만: 닫기와 같다
                    click(b)
                }
                row.addArrangedSubview(p)
            }
            stack.addArrangedSubview(row)
        }
        box.addSubview(stack)
        NSLayoutConstraint.activate([stack.leadingAnchor.constraint(equalTo: box.leadingAnchor),
                                     stack.trailingAnchor.constraint(equalTo: box.trailingAnchor),
                                     stack.topAnchor.constraint(equalTo: box.topAnchor),
                                     stack.bottomAnchor.constraint(equalTo: box.bottomAnchor)])
        panel.contentView = box
        let size = box.fittingSize
        var f = panel.frame
        f.origin.y += f.height - size.height                 // 위쪽 끝을 그대로 두고 높이만 바꾼다
        f.size = NSSize(width: width, height: size.height)
        moving = true
        panel.setFrame(f, display: true)
        moving = false
    }

    /// 표적(요소·창)의 AppKit 좌표. 없으면 nil.
    func targetRect() -> (CGRect, Bool)? {
        guard let t = data["target"] as? [String: Any] else { return nil }
        if (t["kind"] as? String) == "element", let r = t["rect"] as? [Double], r.count == 4, r[2] > 0, r[3] > 0 {
            return (toAppKit(CGRect(x: r[0], y: r[1], width: r[2], height: r[3])), true)
        }
        if (t["kind"] as? String) == "window", let b = t["bundle"] as? String, let r = frontWindowRect(bundle: b) {
            return (toAppKit(r), false)
        }
        return nil
    }
}

private func screenFor(_ r: CGRect?) -> NSScreen {
    let all = NSScreen.screens
    if let r {
        let c = CGPoint(x: r.midX, y: r.midY)
        if let s = all.first(where: { $0.frame.contains(c) }) { return s }
        if let s = all.max(by: { $0.frame.intersection(r).width * $0.frame.intersection(r).height < $1.frame.intersection(r).width * $1.frame.intersection(r).height }) { return s }
    }
    return all.first ?? NSScreen.main!
}

/// 사각형 a의 가장자리에서 b 쪽으로 나가는 점
private func edgePoint(_ a: CGRect, toward p: CGPoint) -> CGPoint {
    let c = CGPoint(x: a.midX, y: a.midY)
    let dx = p.x - c.x, dy = p.y - c.y
    if dx == 0 && dy == 0 { return c }
    let sx = dx == 0 ? CGFloat.infinity : (a.width / 2) / abs(dx)
    let sy = dy == 0 ? CGFloat.infinity : (a.height / 2) / abs(dy)
    let s = min(sx, sy)
    return CGPoint(x: c.x + dx * s, y: c.y + dy * s)
}

final class Coach: NSObject, NSApplicationDelegate {
    var cards: [String: Card] = [:]
    var order: [String] = []
    var timer: Timer?

    func applicationDidFinishLaunching(_ n: Notification) {
        timer = Timer.scheduledTimer(withTimeInterval: 0.5, repeats: true) { [weak self] _ in self?.layout() }
    }

    func handle(_ m: [String: Any]) {
        switch m["op"] as? String {
        case "show":
            guard let id = m["id"] as? String else { return }
            let fresh = cards[id] == nil
            let c = cards[id] ?? Card(id: id)
            if fresh { cards[id] = c; order.append(id) }
            let changed = fresh || (c.data["headline"] as? String) != (m["headline"] as? String) || (c.data["title"] as? String) != (m["title"] as? String)
            if changed { c.hidden = false }                      // 할 일이 바뀌면 닫았던 카드도 다시 띄운다
            c.render(m) { b in say(["event": "click", "id": id, "button": b]) }
            if fresh {
                c.panel.alphaValue = 0
                if let snd = NSSound(named: "Glass") { snd.volume = 0.35; snd.play() }   // 새 차례: 한 번 알림
            }
            layout()
            if fresh { NSAnimationContext.runAnimationGroup { ctx in ctx.duration = 0.25; c.panel.animator().alphaValue = 1 } }
        case "hide":
            guard let id = m["id"] as? String, let c = cards.removeValue(forKey: id) else { return }
            order.removeAll { $0 == id }
            c.panel.orderOut(nil)
            c.overlay.orderOut(nil)
            layout()
        case "quit":
            NSApp.terminate(nil)
        default:
            break
        }
    }

    func layout() {
        var stackY: CGFloat? = nil
        for id in order {
            guard let c = cards[id] else { continue }
            if c.hidden { c.panel.orderOut(nil); c.overlay.orderOut(nil); continue }
            let size = c.panel.frame.size
            let t = c.targetRect()
            let scr = screenFor(t?.0)
            let vis = scr.visibleFrame
            var frame = c.panel.frame
            if !c.userMoved {
                var placed: CGRect? = nil
                if let (r, element) = t {
                    let gap: CGFloat = element ? 64 : 28
                    let cands = [CGRect(x: r.maxX + gap, y: r.midY - size.height / 2, width: size.width, height: size.height),
                                 CGRect(x: r.minX - gap - size.width, y: r.midY - size.height / 2, width: size.width, height: size.height),
                                 CGRect(x: r.midX - size.width / 2, y: r.minY - gap - size.height, width: size.width, height: size.height),
                                 CGRect(x: r.midX - size.width / 2, y: r.maxY + gap, width: size.width, height: size.height)]
                    for var cand in cands {
                        cand.origin.y = min(max(cand.minY, vis.minY + 12), vis.maxY - size.height - 12)
                        cand.origin.x = min(max(cand.minX, vis.minX + 12), vis.maxX - size.width - 12)
                        if vis.contains(cand) && !cand.insetBy(dx: -8, dy: -8).intersects(r) { placed = cand; break }
                    }
                    if placed == nil {                            // 창이 화면을 다 덮음: 오른쪽 아래 구석(로그인 칸은 보통 가운데)
                        placed = CGRect(x: vis.maxX - size.width - 20, y: vis.minY + 20, width: size.width, height: size.height)
                    }
                } else {                                          // 표적 없음(폰에서 할 일 등): 오른쪽 위부터 차례로 쌓는다
                    let top = stackY ?? (vis.maxY - 16)
                    placed = CGRect(x: vis.maxX - size.width - 16, y: top - size.height, width: size.width, height: size.height)
                    stackY = top - size.height - 12
                }
                if let p = placed, p.origin != frame.origin { frame.origin = p.origin; c.moving = true; c.panel.setFrame(frame, display: true); c.moving = false }
            }
            if !c.panel.isVisible { c.panel.orderFrontRegardless() }
            // 테두리·화살표
            guard let (r, element) = t else { c.overlay.orderOut(nil); continue }
            if c.overlay.frame != scr.frame { c.overlay.setFrame(scr.frame, display: false) }
            let o = scr.frame.origin
            let local = r.offsetBy(dx: -o.x, dy: -o.y).insetBy(dx: element ? -7 : -3, dy: element ? -7 : -3)
            c.ring.lineWidth = element ? 4 : 3
            c.ring.path = CGPath(roundedRect: local, cornerWidth: element ? 9 : 12, cornerHeight: element ? 9 : 12, transform: nil)
            let card = c.panel.frame.offsetBy(dx: -o.x, dy: -o.y)
            if !card.insetBy(dx: -6, dy: -6).intersects(local) {
                let target = CGPoint(x: local.midX, y: local.midY)
                let from = edgePoint(card, toward: target)
                let to = edgePoint(local.insetBy(dx: -6, dy: -6), toward: CGPoint(x: card.midX, y: card.midY))
                let p = CGMutablePath()
                p.move(to: from)
                p.addLine(to: to)
                c.arrow.lineWidth = 4
                c.arrow.path = p
                let ang = atan2(to.y - from.y, to.x - from.x), len: CGFloat = 16, wing: CGFloat = 0.5
                let h = CGMutablePath()
                h.move(to: to)
                h.addLine(to: CGPoint(x: to.x - len * cos(ang - wing), y: to.y - len * sin(ang - wing)))
                h.addLine(to: CGPoint(x: to.x - len * cos(ang + wing), y: to.y - len * sin(ang + wing)))
                h.closeSubpath()
                c.head.path = h
                c.head.lineWidth = 2
            } else {
                c.arrow.path = nil
                c.head.path = nil
            }
            if !c.overlay.isVisible { c.overlay.orderFrontRegardless() }
            if !c.panel.isVisible { c.panel.orderFrontRegardless() }
        }
    }
}

func runCoach() -> Never {
    let app = NSApplication.shared
    app.setActivationPolicy(.accessory)
    let coach = Coach()
    app.delegate = coach
    Thread.detachNewThread {
        while let l = readLine() {
            guard let d = l.data(using: .utf8), let m = (try? JSONSerialization.jsonObject(with: d)) as? [String: Any] else { continue }
            DispatchQueue.main.async { coach.handle(m) }
        }
        DispatchQueue.main.async { NSApp.terminate(nil) }       // 부른 쪽이 끝나면 카드도 같이 사라진다
    }
    app.run()
    exit(0)
}
