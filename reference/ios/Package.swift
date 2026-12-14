// swift-tools-version: 5.9
import PackageDescription
let package = Package(
    name: "UDASIOSAdapter",
    platforms: [.iOS(.v13)],
    products: [.library(name: "UDASIOSAdapter", targets: ["UDASIOSAdapter"])],
    targets: [
        .target(name: "UDASIOSAdapter", path: "Sources/UDASIOSAdapter"),
        .testTarget(name: "UDASIOSAdapterTests", dependencies: ["UDASIOSAdapter"], path: "Tests/UDASIOSAdapterTests")
    ]
)
