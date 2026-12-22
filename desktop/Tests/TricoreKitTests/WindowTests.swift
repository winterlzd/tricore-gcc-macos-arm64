import SwiftUI
import Testing

@testable import TricoreKit

/// Optional local review of macOS materials and layout using only our own views.
@Test(.enabled(if: ProcessInfo.processInfo.environment["TRICOREKIT_SNAPSHOTS"] != nil))
@MainActor func renderPages() async throws {
    let output = URL(filePath: try #require(ProcessInfo.processInfo.environment["TRICOREKIT_SNAPSHOTS"]))
    try FileManager.default.createDirectory(at: output, withIntermediateDirectories: true)
    _ = NSApplication.shared
    let model = Workspace()
    model.recent = []
    model.tools = try await model.engine.run(Tools.self, ["doctor"])
    if let path = ProcessInfo.processInfo.environment["TRICOREKIT_PROJECT"] {
        let project = try Project(URL(filePath: path, directoryHint: .isDirectory))
        model.project = project
        if let board = model.board {
            model.device = board.device
            if let adapter = board.adapter { model.adapter = adapter }
        }
        model.firmware = project.elf
        model.plan = try await model.engine.run(FlashReport.self, ["flash", "--dry-run"], in: project.root)
    }
    await model.refresh()
    #expect(model.monitor?.device == model.device)
    let window = NSWindow(
        contentRect: NSRect(x: -4000, y: -4000, width: 1150, height: 800),
        styleMask: [.titled, .resizable, .closable], backing: .buffered, defer: false)
    window.isReleasedWhenClosed = false
    window.contentView = NSHostingView(rootView: RootView(workspace: model))
    window.orderBack(nil)
    defer { window.close() }
    let view = try #require(window.contentView)
    for mode in [NSAppearance.Name.aqua, .darkAqua] {
        window.appearance = NSAppearance(named: mode)
        for page in Page.allCases {
            model.page = page
            try await Task.sleep(for: .milliseconds(230))
            view.layoutSubtreeIfNeeded()
            let bitmap = try #require(view.bitmapImageRepForCachingDisplay(in: view.bounds))
            view.cacheDisplay(in: view.bounds, to: bitmap)
            let png = try #require(bitmap.representation(using: .png, properties: [:]))
            try png.write(to: output.appending(path: "\(mode.rawValue)-\(page.rawValue).png"))
        }
    }
}
