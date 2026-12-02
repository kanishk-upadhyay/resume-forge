// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "ResumeForgeStudio",
    platforms: [
        .macOS(.v14)
    ],
    products: [
        .executable(name: "ResumeForgeStudio", targets: ["ResumeForgeStudio"])
    ],
    targets: [
        .target(
            name: "ResumeForgeStudioCore",
            path: "Sources/ResumeForgeStudio"
        ),
        .executableTarget(
            name: "ResumeForgeStudio",
            dependencies: ["ResumeForgeStudioCore"],
            path: "Sources/ResumeForgeStudioApp"
        ),
        .testTarget(
            name: "ResumeForgeStudioTests",
            dependencies: ["ResumeForgeStudioCore"],
            path: "Tests/ResumeForgeStudioTests"
        )
    ]
)
