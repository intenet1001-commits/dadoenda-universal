import Foundation

public struct Shortcut: Codable, Identifiable, Equatable {
    public enum Kind: String, Codable, CaseIterable, Identifiable {
        case app, file, website

        public var id: Self { self }
        public var title: String {
            switch self {
            case .app: "Mac 앱"
            case .file: "파일·폴더"
            case .website: "웹사이트"
            }
        }
        public var symbol: String {
            switch self {
            case .app: "macwindow"
            case .file: "folder"
            case .website: "globe"
            }
        }
    }

    public var id: UUID
    public var name: String
    public var kind: Kind
    public var address: String

    public init(id: UUID = UUID(), name: String, kind: Kind, address: String) {
        self.id = id
        self.name = name
        self.kind = kind
        self.address = address
    }

    public func destination() throws -> URL {
        if kind == .website {
            let trimmed = address.trimmingCharacters(in: .whitespacesAndNewlines)
            guard !trimmed.isEmpty, !trimmed.contains(where: \.isWhitespace) else {
                throw ShortcutError.invalidWebsite
            }
            let source = trimmed.contains("://") ? trimmed : "https://" + trimmed
            guard let parts = URLComponents(string: source),
                  let scheme = parts.scheme?.lowercased(), ["https", "http"].contains(scheme),
                  let host = parts.host, !host.isEmpty, parts.user == nil, parts.password == nil,
                  let url = parts.url else {
                throw ShortcutError.invalidWebsite
            }
            return url
        }

        guard address.hasPrefix("/"), kind != .app || URL(fileURLWithPath: address).pathExtension.lowercased() == "app" else {
            throw ShortcutError.invalidFile
        }
        return URL(fileURLWithPath: address).standardizedFileURL
    }
}

public enum ShortcutError: LocalizedError {
    case invalidWebsite, invalidFile

    public var errorDescription: String? {
        switch self {
        case .invalidWebsite: "유효한 웹 주소를 입력하세요. 예: https://example.com"
        case .invalidFile: "열려는 앱이나 파일을 다시 선택하세요."
        }
    }
}

public struct ShortcutStore {
    private let file: URL

    public init(file: URL) {
        self.file = file
    }

    public func load() throws -> [Shortcut]? {
        do {
            return try JSONDecoder().decode([Shortcut].self, from: Data(contentsOf: file))
        } catch let error as CocoaError where error.code == .fileReadNoSuchFile {
            return nil
        }
    }

    public func save(_ shortcuts: [Shortcut]) throws {
        try FileManager.default.createDirectory(at: file.deletingLastPathComponent(), withIntermediateDirectories: true)
        try JSONEncoder().encode(shortcuts).write(to: file, options: .atomic)
    }
}
