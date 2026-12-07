import AppKit
import SwiftUI
import UniformTypeIdentifiers
import UniversalCore

struct ShortcutEditor: View {
    let original: Shortcut?
    let save: (Shortcut) throws -> Void

    @Environment(\.dismiss) private var dismiss
    @State private var kind: Shortcut.Kind = .website
    @State private var name = ""
    @State private var address = ""
    @State private var message: String?

    init(original: Shortcut?, save: @escaping (Shortcut) throws -> Void) {
        self.original = original
        self.save = save
        _kind = State(initialValue: original?.kind ?? .website)
        _name = State(initialValue: original?.name ?? "")
        _address = State(initialValue: original?.address ?? "")
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 22) {
            Text(original == nil ? "바로가기 추가" : "바로가기 편집")
                .font(.title2.bold())

            Picker("대상 유형", selection: $kind) {
                ForEach(Shortcut.Kind.allCases) { option in
                    Text(option.title).tag(option)
                }
            }
            .pickerStyle(.segmented)
            .labelsHidden()
            .accessibilityLabel("대상 유형")
            .onChange(of: kind) { newKind in
                address = newKind == original?.kind ? original?.address ?? "" : ""
                message = nil
            }

            VStack(alignment: .leading, spacing: 8) {
                Text("이름").font(.headline)
                TextField("바로가기 이름", text: $name)
                    .textFieldStyle(.roundedBorder)
                    .accessibilityLabel("바로가기 이름")
            }

            VStack(alignment: .leading, spacing: 8) {
                Text(kind == .website ? "웹 주소" : "열 대상").font(.headline)
                if kind == .website {
                    TextField("https://example.com", text: $address)
                        .textFieldStyle(.roundedBorder)
                        .accessibilityLabel("웹 주소")
                } else {
                    HStack(spacing: 10) {
                        Text(address.isEmpty ? "선택한 대상이 없습니다" : address)
                            .lineLimit(1)
                            .truncationMode(.middle)
                            .foregroundStyle(.secondary)
                        Spacer(minLength: 0)
                        Button(kind == .app ? "앱 선택…" : "파일·폴더 선택…", action: pickFile)
                    }
                }
            }

            if let message {
                Label(message, systemImage: "exclamationmark.circle")
                    .font(.callout)
                    .foregroundStyle(Palette.warning)
            }

            HStack {
                Spacer()
                Button("취소") { dismiss() }
                    .keyboardShortcut(.cancelAction)
                Button("저장", action: commit)
                    .keyboardShortcut(.defaultAction)
                    .disabled(name.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty || address.isEmpty)
            }
        }
        .padding(26)
        .frame(width: 460)
    }

    private func pickFile() {
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = false
        panel.canChooseDirectories = kind == .file
        if kind == .app {
            panel.allowedContentTypes = [.applicationBundle]
            panel.directoryURL = URL(fileURLWithPath: "/Applications", isDirectory: true)
        }
        guard panel.runModal() == .OK, let url = panel.url else { return }
        address = url.path
        if name.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
            name = FileManager.default.displayName(atPath: url.path)
        }
    }

    private func commit() {
        do {
            var shortcut = Shortcut(
                id: original?.id ?? UUID(),
                name: name.trimmingCharacters(in: .whitespacesAndNewlines),
                kind: kind,
                address: address
            )
            let url = try shortcut.destination()
            shortcut.address = kind == .website ? url.absoluteString : url.path
            try save(shortcut)
            dismiss()
        } catch {
            message = error.localizedDescription
        }
    }
}
