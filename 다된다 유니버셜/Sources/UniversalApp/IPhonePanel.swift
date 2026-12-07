import SwiftUI
import UniversalCore

struct IPhonePanel: View {
    private struct AppList: Identifiable {
        let id: String
        let apps: [IPhoneApp]
    }

    @ObservedObject var model: DashboardModel
    @State private var appList: AppList?

    var body: some View {
        VStack(alignment: .leading, spacing: 15) {
            HStack {
                devicePanelTitle("iPhone 기기", symbol: "iphone")
                Spacer()
                Button {
                    Task { await model.refreshIPhones() }
                } label: {
                    Image(systemName: "arrow.clockwise")
                        .font(.system(size: 13, weight: .semibold))
                        .frame(width: 29, height: 29)
                        .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .foregroundStyle(Palette.accent)
                .disabled(model.iPhoneBusy)
                .accessibilityLabel("iPhone 기기 다시 검색")
                .help("기기 다시 검색")
            }

            if let error = model.iPhoneError {
                deviceStatus(error, symbol: "exclamationmark.circle", color: Palette.warning)
            } else if model.iPhones.isEmpty {
                if model.iPhoneScanFinished {
                    deviceStatus("USB에 연결된 iPhone이 없습니다", symbol: "iphone.slash", color: Palette.secondary)
                    Text("iPhone을 연결하고 ‘이 컴퓨터를 신뢰’를 선택하세요.")
                        .font(.callout)
                        .foregroundStyle(Palette.secondary)
                        .fixedSize(horizontal: false, vertical: true)
                } else {
                    ProgressView("기기 검색 중…").controlSize(.small)
                }
            } else {
                Picker("제어할 iPhone", selection: $model.iPhoneID) {
                    Text("기기를 선택하세요").tag(String?.none)
                    ForEach(model.iPhones.filter(\.isReady)) { phone in
                        Text("\(phone.name) · \(phone.id.suffix(4))").tag(Optional(phone.id))
                    }
                }
                .labelsHidden()
                .accessibilityLabel("제어할 iPhone")
                .disabled(model.iPhoneBusy)

                ForEach(model.iPhones.filter { !$0.isReady }) { phone in
                    deviceStatus("\(phone.model) · 이 컴퓨터 신뢰 필요", symbol: "exclamationmark.circle", color: Palette.warning)
                }
                if let phone = model.readyIPhone {
                    deviceStatus("\(phone.model) 연결됨", symbol: "checkmark.circle.fill", color: Palette.accent)
                }
            }

            HStack(spacing: 8) {
                actionButton("설치 앱 열기", symbol: "square.grid.2x2") {
                    guard let id = model.readyIPhone?.id else { return }
                    Task {
                        if let apps = await model.iPhoneApps(on: id) {
                            appList = AppList(id: id, apps: apps)
                        }
                    }
                }
                actionButton("화면 캡처", symbol: "camera") {
                    Task { await model.captureIPhone() }
                }
            }
            .disabled(model.readyIPhone == nil || model.iPhoneBusy)
            .opacity(model.readyIPhone == nil ? 0.65 : 1)
        }
        .padding(17)
        .background(devicePanelBackground)
        .sheet(item: $appList) { list in
            IPhoneAppPicker(apps: list.apps) { app in
                appList = nil
                Task { await model.openIPhoneApp(app, on: list.id) }
            }
        }
    }

    private func actionButton(_ title: String, symbol: String, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Label(title, systemImage: symbol)
                .font(.system(size: 12, weight: .medium))
                .lineLimit(1)
                .frame(maxWidth: .infinity)
                .frame(height: 33)
                .background(RoundedRectangle(cornerRadius: 7).strokeBorder(Palette.divider))
                .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .foregroundStyle(model.readyIPhone == nil || model.iPhoneBusy ? Palette.secondary : Palette.primary)
    }
}

private struct IPhoneAppPicker: View {
    let apps: [IPhoneApp]
    let open: (IPhoneApp) -> Void

    @Environment(\.dismiss) private var dismiss
    @State private var query = ""

    private var filteredApps: [IPhoneApp] {
        guard !query.isEmpty else { return apps }
        return apps.filter {
            $0.name.localizedStandardContains(query) || $0.id.localizedStandardContains(query)
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 13) {
            Text("iPhone에서 열 앱 선택").font(.title2.bold())
            TextField("앱 이름 또는 번들 ID 검색", text: $query)
                .textFieldStyle(.roundedBorder)
            if filteredApps.isEmpty {
                Text(apps.isEmpty ? "표시할 앱이 없습니다." : "검색 결과가 없습니다.")
                    .foregroundStyle(.secondary)
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
            } else {
                List(filteredApps) { app in
                    HStack {
                        VStack(alignment: .leading, spacing: 4) {
                            Text(app.name).lineLimit(1)
                            Text(app.id).font(.caption).foregroundStyle(.secondary).lineLimit(1)
                        }
                        Spacer()
                        Button("열기") { open(app) }
                            .accessibilityLabel("\(app.name) 열기")
                    }
                }
            }
            HStack {
                Spacer()
                Button("닫기") { dismiss() }.keyboardShortcut(.cancelAction)
            }
        }
        .padding(22)
        .frame(width: 470, height: 450)
    }
}
