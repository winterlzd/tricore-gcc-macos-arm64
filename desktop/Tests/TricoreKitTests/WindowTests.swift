import SwiftUI
import Testing

@testable import TricoreKit

/// Optional local review of macOS materials and layout using only our own views.
@Test(.enabled(if: ProcessInfo.processInfo.environment["TRICOREKIT_SNAPSHOTS"] != nil))
@MainActor func renderPages() async throws {
    let output = URL(filePath: try #require(ProcessInfo.processInfo.environment["TRICOREKIT_SNAPSHOTS"]))
    try FileManager.default.createDirectory(at: output, withIntermediateDirectories: true)
    _ = NSApplication.shared
    let suite = UUID().uuidString
    let defaults = try #require(UserDefaults(suiteName: suite))
    defer { defaults.removePersistentDomain(forName: suite) }
    let model = Workspace(defaults: defaults)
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
        contentRect: NSRect(x: -4000, y: -4000, width: 1020, height: 800),
        styleMask: [.titled, .resizable, .closable], backing: .buffered, defer: false)
    window.isReleasedWhenClosed = false
    window.contentView = NSHostingView(
        rootView: RootView(workspace: model).background(Color(nsColor: .windowBackgroundColor)))
    window.orderBack(nil)
    defer { window.close() }
    let view = try #require(window.contentView)
    func capture(_ view: NSView, _ name: String) async throws {
        try await Task.sleep(for: .milliseconds(300))
        view.layoutSubtreeIfNeeded()
        let bitmap = try #require(view.bitmapImageRepForCachingDisplay(in: view.bounds))
        view.cacheDisplay(in: view.bounds, to: bitmap)
        let png = try #require(bitmap.representation(using: .png, properties: [:]))
        try png.write(to: output.appending(path: "\(name).png"))
    }
    for language in AppLanguage.allCases where language != .system {
        model.preferences.language = language
        for theme in [AppTheme.light, .dark] {
            model.preferences.theme = theme
            window.appearance = NSAppearance(named: theme == .light ? .aqua : .darkAqua)
            for page in Page.allCases {
                model.page = page
                try await capture(view, "\(language.rawValue)-\(theme.rawValue)-\(page.rawValue)")
                #expect(view.bounds.width <= 1020)
            }
            for (name, sheet) in [
                ("new", AnyView(NewProject())), ("setup", AnyView(ToolchainSetup())),
                ("target", AnyView(TargetSettings())),
            ] {
                let content = NSHostingView(
                    rootView: sheet.environment(model).environment(\.locale, model.t.locale).background(
                        Color(nsColor: .windowBackgroundColor)))
                let panel = NSWindow(contentViewController: NSViewController())
                panel.isReleasedWhenClosed = false
                panel.appearance = window.appearance
                panel.contentView = content
                panel.setContentSize(content.fittingSize)
                panel.setFrameOrigin(NSPoint(x: -4000, y: -4000))
                panel.orderBack(nil)
                defer { panel.close() }
                try await capture(content, "\(language.rawValue)-\(theme.rawValue)-\(name)")
            }
        }
    }
}
