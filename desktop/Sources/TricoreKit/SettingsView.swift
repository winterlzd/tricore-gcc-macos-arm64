import SwiftUI

struct PackageCache: Decodable {
    struct Item: Decodable, Identifiable, Equatable {
        let name: String
        let size: Int
        var id: String { name }
    }
    let path: String
    let packages: [Item]
    var total: Int { packages.reduce(0) { $0 + $1.size } }
}

struct SettingsView: View {
    @Environment(Workspace.self) private var model

    var body: some View {
        @Bindable var preferences = model.preferences
        let t = model.t
        VStack(alignment: .leading, spacing: 16) {
            Heading(t("语言与外观"), "globe")
            LabeledContent(t("界面语言")) {
                Picker(t("界面语言"), selection: $preferences.language) {
                    Text(t("跟随系统")).tag(AppLanguage.system)
                    Text("简体中文").tag(AppLanguage.chinese)
                    Text("English").tag(AppLanguage.english)
                    Text("日本語").tag(AppLanguage.japanese)
                }.labelsHidden().frame(maxWidth: .infinity, alignment: .trailing)
            }
            Divider()
            LabeledContent(t("主题")) {
                Picker(t("主题"), selection: $preferences.theme) {
                    Text(t("跟随系统")).tag(AppTheme.system)
                    Text(t("浅色")).tag(AppTheme.light)
                    Text(t("深色")).tag(AppTheme.dark)
                }.labelsHidden().pickerStyle(.segmented).fixedSize().frame(maxWidth: .infinity, alignment: .trailing)
            }
        }.panel()
        VStack(alignment: .leading, spacing: 16) {
            Heading(t("开发设置"), "hammer")
            LabeledContent(t("启动时打开上次的工程")) {
                Toggle(t("启动时打开上次的工程"), isOn: $preferences.reopenProject).toggleStyle(.switch)
                    .labelsHidden().frame(maxWidth: .infinity, alignment: .trailing)
            }
            Divider()
            LabeledContent(t("设备状态刷新间隔")) {
                Picker(t("设备状态刷新间隔"), selection: $preferences.refreshSeconds) {
                    ForEach(Preferences.intervals, id: \.self) { seconds in
                        Text(t("%@ 秒", String(seconds))).tag(seconds)
                    }
                }.labelsHidden().frame(maxWidth: .infinity, alignment: .trailing)
            }
            Divider()
            LabeledContent(t("并行编译任务数")) {
                Picker(t("并行编译任务数"), selection: $preferences.buildJobs) {
                    Text(t("自动")).tag(0)
                    ForEach(1...Preferences.maxJobs, id: \.self) { count in
                        Text(String(count)).tag(count)
                    }
                }.labelsHidden().frame(maxWidth: .infinity, alignment: .trailing)
            }
        }.panel()
        CacheSettings()
        HStack {
            Text(t("GitHub 项目主页")).foregroundStyle(.secondary).fixedSize()
            Spacer()
            Link(destination: AppInfo.repository) {
                Label(AppInfo.repository.absoluteString, systemImage: "arrow.up.right.square")
            }.buttonStyle(.link).lineLimit(1).truncationMode(.middle).help(AppInfo.repository.absoluteString)
        }.padding(.horizontal, 20)
    }
}

private struct CacheSettings: View {
    @Environment(Workspace.self) private var model
    @ViewState private var removal: PackageCache.Item?

    var body: some View {
        let t = model.t
        VStack(alignment: .leading, spacing: 14) {
            HStack {
                Heading(t("缓存管理"), "internaldrive")
                if let cache = model.cache {
                    Text(bytes(cache.total)).monospacedDigit().foregroundStyle(.secondary)
                }
                Spacer()
                if model.scanningCache { ProgressView().controlSize(.small) }
                Button(t("刷新"), systemImage: "arrow.clockwise") { Task { await model.scanCache() } }
                    .disabled(model.scanningCache || model.busy)
            }
            if let error = model.cacheError {
                Label(t(error), systemImage: "exclamationmark.triangle").foregroundStyle(.orange)
            }
            if let cache = model.cache {
                HStack {
                    Text(cache.path).lineLimit(1).truncationMode(.middle).help(cache.path).textSelection(.enabled)
                        .foregroundStyle(.secondary)
                    Spacer()
                    Button(t("在访达中打开"), systemImage: "folder") {
                        NSWorkspace.shared.open(URL(filePath: cache.path, directoryHint: .isDirectory))
                    }.disabled(!FileManager.default.fileExists(atPath: cache.path))
                }
                if cache.packages.isEmpty {
                    Text(t("暂无可清理的依赖包。")).foregroundStyle(.secondary)
                }
                ForEach(cache.packages) { item in
                    Divider()
                    HStack(spacing: 16) {
                        Text(item.name).monospaced().lineLimit(1).truncationMode(.middle).help(item.name)
                        Spacer()
                        Text(bytes(item.size)).monospacedDigit().foregroundStyle(.secondary).fixedSize()
                        Button(t("清理…"), role: .destructive) { removal = item }
                            .disabled(model.busy || model.running || model.scanningCache)
                    }
                }
                if model.running {
                    HStack {
                        Text(t("清理前请先停止调试服务。")).foregroundStyle(.orange)
                        Spacer()
                        Button(t("停止服务")) { model.confirmation = .disconnect }
                            .disabled(model.busy || model.monitor?.daemon.busy == true)
                    }
                }
                Text(t("仅列出当前版本与 aurix CLI 共用的依赖包。清理后，下次使用时需重新下载。"))
                    .font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            }
        }.panel()
            .task(id: model.busy) { await model.scanCache() }
            .alert(item: $removal) { item in
                Alert(
                    title: Text(t("清理缓存？")),
                    message: Text(t("将移除 %@（%@）。请先结束命令行构建。工程、固件和备份会保留。", item.name, bytes(item.size))),
                    primaryButton: .destructive(Text(t("清理缓存"))) { model.removePackage(item) },
                    secondaryButton: .cancel(Text(t("取消"))))
            }
    }
}
