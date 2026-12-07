// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "DadoendaUniversal",
    platforms: [.macOS(.v13)],
    products: [.executable(name: "DadoendaUniversal", targets: ["UniversalApp"])],
    targets: [
        .target(name: "UniversalCore"),
        .executableTarget(name: "UniversalApp", dependencies: ["UniversalCore"]),
        .testTarget(name: "UniversalCoreTests", dependencies: ["UniversalCore"])
    ]
)
