// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "TricoreKit",
    platforms: [.macOS("26.0")],
    targets: [
        .executableTarget(name: "TricoreKit"),
        .testTarget(name: "TricoreKitTests", dependencies: ["TricoreKit"]),
    ]
)
