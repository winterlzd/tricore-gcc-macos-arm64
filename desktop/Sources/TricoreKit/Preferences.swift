import SwiftUI

enum AppLanguage: String, CaseIterable {
    case system
    case chinese = "zh-Hans"
    case english = "en"
    case japanese = "ja"

    func resolved(preferred: [String] = Locale.preferredLanguages) -> Self {
        guard self == .system else { return self }
        for identifier in preferred {
            switch Locale.Language(identifier: identifier).languageCode?.identifier {
            case "zh": return .chinese
            case "ja": return .japanese
            case "en": return .english
            default: continue
            }
        }
        return .english
    }
}

enum AppTheme: String {
    case system, light, dark

    var scheme: ColorScheme? {
        switch self {
        case .system: nil
        case .light: .light
        case .dark: .dark
        }
    }
}

/// Use the same table for SwiftUI, AppKit panels, menu commands and task status.
struct Localizer {
    let locale: Locale
    let bundle: Bundle

    init(_ language: AppLanguage) {
        let code = language.resolved().rawValue
        locale = Locale(identifier: code)
        let resources =
            Bundle.main.url(forResource: "TricoreKit_TricoreKit", withExtension: "bundle")
            .flatMap(Bundle.init(url:)) ?? Bundle.module
        let table =
            resources.url(forResource: code, withExtension: "lproj")
            ?? resources.url(forResource: code.lowercased(), withExtension: "lproj")
        bundle = table.flatMap(Bundle.init(url:)) ?? resources
    }

    func callAsFunction(_ key: String, _ arguments: String...) -> String {
        let value = bundle.localizedString(forKey: key, value: key, table: nil)
        return arguments.isEmpty ? value : String(format: value, locale: locale, arguments: arguments)
    }

    var separator: String { locale.language.languageCode?.identifier == "en" ? ", " : "、" }

    func diagnostic(_ message: String) -> String {
        if let match = message.wholeMatch(of: /后端已退出（(-?\d+)）/) {
            return self("后端已退出（%@）", String(match.1))
        }
        if let match = message.wholeMatch(of: /端口 (\d+) (已被其他进程占用。|仍被占用，请手动关闭占用程序。)/) {
            return self("端口 %@ " + match.2, String(match.1))
        }
        if let match = message.wholeMatch(of: /Outside (\w+)( reference)? PFlash: (.+)/) {
            let key = match.2 == nil ? "Outside %@ PFlash: %@" : "Outside %@ reference PFlash: %@"
            return self(key, String(match.1), String(match.3))
        }
        if let match = message.wholeMatch(of: /CMake exited with (-?\d+)/) {
            return self("CMake exited with %@", String(match.1))
        }
        // Preserve paths, addresses and compiler output verbatim.
        if let split = message.range(of: ": ") {
            let key = String(message[..<split.lowerBound])
            let translation = self(key)
            if translation != key { return translation + "  " + message[split.upperBound...] }
        }
        return self(message)
    }
}

@Observable @MainActor
final class Preferences {
    static let intervals = [1, 2, 5, 10]
    static let maxJobs = max(1, ProcessInfo.processInfo.activeProcessorCount)
    private let defaults: UserDefaults
    private(set) var text: Localizer
    var language: AppLanguage {
        didSet {
            text = Localizer(language)
            defaults.set(language.rawValue, forKey: "language")
        }
    }
    var theme: AppTheme { didSet { defaults.set(theme.rawValue, forKey: "theme") } }
    var reopenProject: Bool { didSet { defaults.set(reopenProject, forKey: "reopenProject") } }
    var refreshSeconds: Int { didSet { defaults.set(refreshSeconds, forKey: "refreshSeconds") } }
    var buildJobs: Int { didSet { defaults.set(buildJobs, forKey: "buildJobs") } }

    func refreshSystemLanguage() {
        if language == .system { text = Localizer(.system) }
    }

    init(defaults: UserDefaults) {
        self.defaults = defaults
        let saved = AppLanguage(rawValue: defaults.string(forKey: "language") ?? "") ?? .system
        language = saved
        text = Localizer(saved)
        theme = AppTheme(rawValue: defaults.string(forKey: "theme") ?? "") ?? .system
        reopenProject = defaults.object(forKey: "reopenProject") as? Bool ?? true
        let interval = defaults.integer(forKey: "refreshSeconds")
        refreshSeconds = Self.intervals.contains(interval) ? interval : 2
        let jobs = defaults.integer(forKey: "buildJobs")
        buildJobs = (0...Self.maxJobs).contains(jobs) ? jobs : 0
    }
}
