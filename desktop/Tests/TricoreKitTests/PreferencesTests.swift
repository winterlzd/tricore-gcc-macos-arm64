import SwiftUI
import Testing

@testable import TricoreKit

@Test func languageResolution() {
    #expect(AppLanguage.system.resolved(preferred: ["zh-Hans-CN"]) == .chinese)
    #expect(AppLanguage.system.resolved(preferred: ["zh-TW"]) == .chinese)
    #expect(AppLanguage.system.resolved(preferred: ["fr-FR", "ja-JP"]) == .japanese)
    #expect(AppLanguage.system.resolved(preferred: ["en-GB", "ja"]) == .english)
    #expect(AppLanguage.system.resolved(preferred: ["de"]) == .english)
    #expect(AppLanguage.japanese.resolved(preferred: ["en"]) == .japanese)
}

@Test func localizationResources() throws {
    var reference: [String: Int]?
    for language in AppLanguage.allCases where language != .system {
        let t = Localizer(language)
        let url = try #require(t.bundle.url(forResource: "Localizable", withExtension: "strings"))
        let strings = try PropertyListDecoder().decode([String: String].self, from: Data(contentsOf: url))
        let counts = strings.mapValues { $0.components(separatedBy: "%@").count - 1 }
        if let reference { #expect(counts == reference) } else { reference = counts }
        for page in Page.allCases { #expect(strings[page.rawValue]?.isEmpty == false) }
        for operation in Operation.allCases {
            #expect(strings[operation.rawValue]?.isEmpty == false)
            #expect(strings[operation.warning]?.isEmpty == false)
        }
        #expect(t("%@完成 · %@ s", "100%", "1.23").contains("100%"))
    }
    #expect(Localizer(.chinese)("设置") == "设置")
    #expect(Localizer(.english)("设置") == "Settings")
    #expect(Localizer(.japanese)("设置") == "設定")
    let zh = Localizer(.chinese)
    #expect(zh.diagnostic("Missing firmware: /test/100%.elf") == "找不到固件  /test/100%.elf")
    #expect(zh.diagnostic("Outside TC264DA PFlash: 0x0") == "超出 TC264DA PFlash 范围，地址为 0x0")
    #expect(zh.diagnostic("main.c:14: error: invalid expression") == "main.c:14: error: invalid expression")
    #expect(Localizer(.english).diagnostic("端口 7290 已被其他进程占用。") == "Port 7290 is now used by another process.")
}

@Test @MainActor func persistedPreferences() throws {
    let suite = UUID().uuidString
    let defaults = try #require(UserDefaults(suiteName: suite))
    defer { defaults.removePersistentDomain(forName: suite) }
    let model = Workspace(defaults: defaults)
    let prefs = model.preferences
    #expect(prefs.language == .system && prefs.theme.scheme == nil)
    #expect(prefs.reopenProject && prefs.refreshSeconds == 2 && prefs.buildJobs == 0)
    prefs.language = .japanese
    prefs.theme = .dark
    prefs.reopenProject = false
    prefs.refreshSeconds = 5
    prefs.buildJobs = 1
    #expect(model.t("设置") == "設定")
    let restored = Workspace(defaults: defaults).preferences
    #expect(restored.language == .japanese && restored.theme.scheme == .dark)
    #expect(!restored.reopenProject && restored.refreshSeconds == 5 && restored.buildJobs == 1)
    restored.language = .system
    restored.theme = .light
    defaults.set(-2, forKey: "refreshSeconds")
    defaults.set(Int.max, forKey: "buildJobs")
    let checked = Preferences(defaults: defaults)
    #expect(checked.language == .system && checked.theme.scheme == .light)
    #expect(checked.refreshSeconds == 2 && checked.buildJobs == 0)
}

@Test @MainActor func parallelismAppliesOnlyToBuilds() async throws {
    let script = FileManager.default.temporaryDirectory.appending(path: UUID().uuidString)
    defer { try? FileManager.default.removeItem(at: script) }
    let source = #"""
        #!/bin/sh
        printf '{"result":"%s"}\n' "${CMAKE_BUILD_PARALLEL_LEVEL:-auto}"
        """#
    try source.write(to: script, atomically: true, encoding: .utf8)
    try FileManager.default.setAttributes([.posixPermissions: 0o700], ofItemAtPath: script.path)
    let engine = Engine(executable: script)
    let inherited = try await engine.run(String.self, ["build"])
    let build = try await engine.run(String.self, ["build"], buildJobs: 3)
    let status = try await engine.run(String.self, ["status"], buildJobs: 3)
    #expect(build == "3")
    #expect(inherited == status)
}
