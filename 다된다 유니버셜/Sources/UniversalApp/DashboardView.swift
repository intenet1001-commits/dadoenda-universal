import SwiftUI
import UniversalCore

enum Palette {
    static let background = Color(red: 0.06, green: 0.08, blue: 0.08)
    static let rail = Color(red: 0.08, green: 0.11, blue: 0.10)
    static let panel = Color(red: 0.10, green: 0.14, blue: 0.13)
    static let divider = Color(red: 0.20, green: 0.26, blue: 0.23)
    static let primary = Color(red: 0.94, green: 0.96, blue: 0.93)
    static let secondary = Color(red: 0.66, green: 0.73, blue: 0.68)
    static let accent = Color(red: 0.79, green: 0.97, blue: 0.60)
    static let warning = Color(red: 1, green: 0.72, blue: 0.56)
}

struct DashboardView: View {
    private enum Section: String, CaseIterable, Identifiable {
        case all = "대시보드"
        case shortcuts = "바로가기"
        case phones = "휴대폰"

        var id: Self { self }
        var symbol: String {
            switch self {
            case .all: "square.grid.2x2"
            case .shortcuts: "bolt"
            case .phones: "iphone"
            }
        }
    }

    private struct EditorRequest: Identifiable {
        let id = UUID()
        var original: Shortcut?
    }

    @ObservedObject var model: DashboardModel
    @StateObject private var setupServer = ConnectionSetupServer()
    @State private var section: Section = .all
    @State private var editor: EditorRequest?
    @State private var showingSetup = false

    var body: some View {
        HStack(spacing: 0) {
            sidebar
            Rectangle().fill(Palette.divider).frame(width: 1)
            VStack(spacing: 0) {
                header
                ScrollView {
                    Group {
                        switch section {
                        case .all:
                            HStack(alignment: .top, spacing: 18) {
                                shortcutsPanel.frame(maxWidth: .infinity)
                                VStack(spacing: 18) {
                                    androidPanel
                                    IPhonePanel(model: model)
                                }
                                .frame(width: 290)
                            }
                        case .shortcuts:
                            shortcutsPanel.frame(maxWidth: 660)
                        case .phones:
                            HStack(alignment: .top, spacing: 18) {
                                androidPanel.frame(maxWidth: .infinity)
                                IPhonePanel(model: model).frame(maxWidth: .infinity)
                            }
                        }
                    }
                    .frame(maxWidth: 970, alignment: .leading)
                    .padding(.horizontal, 26)
                    .padding(.vertical, 24)
                    .frame(maxWidth: .infinity, alignment: .leading)
                }
                if let notice = model.notice {
                    Label(notice.text, systemImage: notice.isError ? "exclamationmark.circle" : "checkmark.circle")
                        .font(.callout)
                        .foregroundStyle(notice.isError ? Palette.warning : Palette.accent)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .padding(.horizontal, 26)
                        .padding(.vertical, 12)
                        .background(Palette.rail)
                        .accessibilityIdentifier("dashboard-notice")
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
        .foregroundStyle(Palette.primary)
        .background(Palette.background)
        .task { await model.refreshAndroid() }
        .task { await model.refreshIPhones() }
        .sheet(item: $editor) { request in
            ShortcutEditor(original: request.original, save: model.save)
        }
        .sheet(isPresented: $showingSetup, onDismiss: refreshPhones) {
            ConnectionSetupView(server: setupServer)
        }
    }

    private func refreshPhones() {
        Task {
            async let android: Void = model.refreshAndroid()
            async let iPhone: Void = model.refreshIPhones()
            _ = await (android, iPhone)
        }
    }

    private var sidebar: some View {
        VStack(alignment: .leading, spacing: 24) {
            HStack(spacing: 9) {
                Image(systemName: "command")
                    .font(.system(size: 17, weight: .semibold))
                    .frame(width: 34, height: 34)
                    .foregroundStyle(Palette.background)
                    .background(Palette.accent, in: RoundedRectangle(cornerRadius: 9))
                    .accessibilityHidden(true)
                Text("다된다 유니버셜").font(.system(size: 14, weight: .bold))
                    .lineLimit(1)
            }
            VStack(spacing: 5) {
                ForEach(Section.allCases) { item in
                    Button {
                        section = item
                    } label: {
                        Label(item.rawValue, systemImage: item.symbol)
                            .font(.system(size: 13, weight: section == item ? .semibold : .medium))
                            .frame(maxWidth: .infinity, alignment: .leading)
                            .padding(.horizontal, 11)
                            .frame(height: 38)
                            .foregroundStyle(section == item ? Palette.accent : Palette.secondary)
                            .background(section == item ? Palette.accent.opacity(0.10) : Color.clear, in: RoundedRectangle(cornerRadius: 8))
                            .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .accessibilityAddTraits(section == item ? .isSelected : [])
                }
                Button {
                    showingSetup = true
                } label: {
                    Label("연결 준비", systemImage: "cable.connector")
                        .font(.system(size: 13, weight: .medium))
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .padding(.horizontal, 11)
                        .frame(height: 38)
                        .foregroundStyle(Palette.secondary)
                        .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
            }
            Spacer()
        }
        .padding(.top, 24)
        .padding(.horizontal, 13)
        .frame(width: 170)
        .frame(maxHeight: .infinity, alignment: .topLeading)
        .background(Palette.rail)
    }

    private var header: some View {
        VStack(alignment: .leading, spacing: 7) {
            Text(section.rawValue)
                .font(.system(size: 30, weight: .bold))
                .accessibilityAddTraits(.isHeader)
            Text(headerDescription)
                .font(.system(size: 13))
                .foregroundStyle(Palette.secondary)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(.horizontal, 26)
        .padding(.top, 27)
        .padding(.bottom, 21)
        .overlay(alignment: .bottom) { Rectangle().fill(Palette.divider).frame(height: 1) }
    }

    private var headerDescription: String {
        switch section {
        case .all: "자주 쓰는 앱과 링크를 열고, 연결된 기기를 제어하세요."
        case .shortcuts: "Mac 앱, 파일, 폴더, 웹사이트를 모아 두세요."
        case .phones: "Android 또는 iPhone을 연결하고 제어할 기기를 선택하세요."
        }
    }

    private var shortcutsPanel: some View {
        VStack(alignment: .leading, spacing: 17) {
            HStack {
                devicePanelTitle(section == .shortcuts ? "저장한 대상" : "바로가기", symbol: "bolt")
                Spacer()
                Button {
                    editor = EditorRequest()
                } label: {
                    Label("추가", systemImage: "plus")
                        .font(.system(size: 13, weight: .semibold))
                        .foregroundStyle(Palette.background)
                        .padding(.horizontal, 11)
                        .frame(height: 30)
                        .background(Palette.accent, in: RoundedRectangle(cornerRadius: 7))
                        .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .keyboardShortcut("n", modifiers: .command)
                .accessibilityLabel("바로가기 추가")
                .disabled(model.storageError != nil)
                .opacity(model.storageError == nil ? 1 : 0.5)
            }
            if let error = model.storageError {
                Text(error).font(.callout).foregroundStyle(Palette.warning)
            } else if model.shortcuts.isEmpty {
                Text("추가를 눌러 첫 바로가기를 저장하세요.")
                    .font(.callout)
                    .foregroundStyle(Palette.secondary)
                    .padding(.vertical, 14)
            } else {
                VStack(spacing: 0) {
                    ForEach(model.shortcuts) { shortcut in
                        shortcutRow(shortcut)
                        if shortcut.id != model.shortcuts.last?.id {
                            Rectangle().fill(Palette.divider).frame(height: 1)
                        }
                    }
                }
            }
        }
        .padding(17)
        .background(devicePanelBackground)
    }

    private func shortcutRow(_ shortcut: Shortcut) -> some View {
        HStack(spacing: 9) {
            Button {
                Task { await model.open(shortcut) }
            } label: {
                HStack(spacing: 11) {
                    Image(systemName: shortcut.kind.symbol)
                        .font(.system(size: 15, weight: .medium))
                        .frame(width: 33, height: 33)
                        .foregroundStyle(Palette.accent)
                        .background(Palette.accent.opacity(0.08), in: RoundedRectangle(cornerRadius: 8))
                    VStack(alignment: .leading, spacing: 4) {
                        Text(shortcut.name).font(.system(size: 13, weight: .semibold))
                            .lineLimit(1)
                        Text(shortcut.kind.title).font(.system(size: 11)).foregroundStyle(Palette.secondary)
                    }
                    Spacer(minLength: 4)
                    Image(systemName: "arrow.up.right")
                        .font(.system(size: 10, weight: .semibold))
                        .foregroundStyle(Palette.secondary)
                }
                .padding(.vertical, 8)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityLabel("\(shortcut.name) 열기")
            .help(shortcut.address)

            Menu {
                Button("편집") { editor = EditorRequest(original: shortcut) }
                Button("바로가기 삭제", role: .destructive) { model.remove(shortcut) }
            } label: {
                Image(systemName: "ellipsis.circle")
                    .font(.system(size: 15))
                    .foregroundStyle(Palette.secondary)
            }
            .fixedSize()
            .menuStyle(.borderlessButton)
            .menuIndicator(.hidden)
            .accessibilityLabel("\(shortcut.name) 관리")
        }
    }

    private var androidPanel: some View {
        VStack(alignment: .leading, spacing: 15) {
            HStack {
                devicePanelTitle("Android 기기", symbol: "iphone")
                Spacer()
                Button {
                    Task { await model.refreshAndroid() }
                } label: {
                    Image(systemName: "arrow.clockwise")
                        .font(.system(size: 13, weight: .semibold))
                        .frame(width: 29, height: 29)
                        .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .foregroundStyle(Palette.accent)
                .disabled(model.androidBusy)
                .accessibilityLabel("Android 기기 다시 검색")
                .help("기기 다시 검색")
            }

            if let error = model.androidError {
                deviceStatus(error, symbol: "exclamationmark.circle", color: Palette.warning)
            } else if model.devices.isEmpty {
                if model.deviceScanFinished {
                    deviceStatus("연결된 Android 기기가 없습니다", symbol: "iphone.slash", color: Palette.secondary)
                    Text("데이터 케이블로 연결하고, 휴대폰에서 USB 디버깅을 허용한 뒤 다시 검색하세요.")
                        .font(.callout)
                        .foregroundStyle(Palette.secondary)
                        .fixedSize(horizontal: false, vertical: true)
                    Button("Android 연결 준비") { showingSetup = true }
                } else {
                    ProgressView("기기 검색 중…").controlSize(.small)
                }
            } else {
                Picker("제어할 기기", selection: $model.serial) {
                    Text("기기를 선택하세요").tag(String?.none)
                    ForEach(model.devices.filter(\.isReady)) { device in
                        Text("\(device.name) · \(device.id)").tag(Optional(device.id))
                    }
                }
                .labelsHidden()
                .accessibilityLabel("제어할 Android 기기")
                .disabled(model.androidBusy)

                ForEach(model.devices.filter { !$0.isReady }) { device in
                    deviceStatus("\(device.name) · \(device.statusTitle)", symbol: "exclamationmark.circle", color: Palette.warning)
                }

                if let device = model.readyDevice {
                    deviceStatus("\(device.name) 연결됨", symbol: "checkmark.circle.fill", color: Palette.accent)
                }
            }

            LazyVGrid(columns: [GridItem(.flexible()), GridItem(.flexible())], spacing: 8) {
                ForEach(AndroidAction.allCases) { action in
                    Button {
                        Task { await model.perform(action) }
                    } label: {
                        Label(action.title, systemImage: action.symbol)
                            .font(.system(size: 12, weight: .medium))
                            .lineLimit(1)
                            .frame(maxWidth: .infinity)
                            .frame(height: 33)
                            .background(
                                RoundedRectangle(cornerRadius: 7)
                                    .strokeBorder(Palette.divider)
                            )
                            .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .disabled(model.readyDevice == nil || model.androidBusy)
                    .foregroundStyle(model.readyDevice == nil || model.androidBusy ? Palette.secondary : Palette.primary)
                    .opacity(model.readyDevice == nil ? 0.65 : 1)
                }
            }
        }
        .padding(17)
        .background(devicePanelBackground)
    }

}

extension View {
    func devicePanelTitle(_ title: String, symbol: String) -> some View {
        HStack(spacing: 8) {
            Image(systemName: symbol).foregroundStyle(Palette.accent).accessibilityHidden(true)
            Text(title).accessibilityAddTraits(.isHeader)
        }
        .font(.system(size: 15, weight: .semibold))
    }

    func deviceStatus(_ text: String, symbol: String, color: Color) -> some View {
        Label(text, systemImage: symbol)
            .font(.system(size: 12, weight: .medium))
            .foregroundStyle(color)
            .fixedSize(horizontal: false, vertical: true)
    }

    var devicePanelBackground: some View {
        RoundedRectangle(cornerRadius: 13)
            .fill(Palette.panel)
            .overlay { RoundedRectangle(cornerRadius: 13).strokeBorder(Palette.divider) }
    }
}
