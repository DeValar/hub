// swift-tools-version: 5.9
import PackageDescription

// What the phone app decides without a screen: the window's address policy, the loopback proxy's rules and HTTP, the
// device's certificate request, the hub's pushes. The app target uses it; `swift test` checks it on the Mac against the
// tables the Android side checks too (mobile/test).
let package = Package(
    name: "HubKit",
    platforms: [.iOS(.v17), .macOS(.v14)],
    products: [.library(name: "HubKit", targets: ["HubKit"])],
    targets: [
        .target(name: "HubKit", linkerSettings: [.linkedLibrary("z")]),   // the system's zlib: the packed stream (GzipBody)
        .testTarget(name: "HubKitTests", dependencies: ["HubKit"]),
    ]
)
