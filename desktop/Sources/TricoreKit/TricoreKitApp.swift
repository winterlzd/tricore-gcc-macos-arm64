import SwiftUI
import UniformTypeIdentifiers

// Select the property wrapper explicitly. The macOS 27 Command Line Tools
// expose the @State macro in the SDK but omit its SwiftUIMacros plugin.
typealias ViewState<Value> = SwiftUI.State<Value>

enum AppInfo {
    static let repository = URL(string: "https://github.com/winterlzd/tricore-gcc-macos-arm64")!

    @MainActor static func showAbout(_ t: Localizer) {
        let paragraph = NSMutableParagraphStyle()
        paragraph.alignment = .center
        let link = NSAttributedString(
            string: t("GitHub 项目主页"),
            attributes: [
                .link: repository, .paragraphStyle: paragraph, .font: NSFont.systemFont(ofSize: 13),
                .foregroundColor: NSColor.linkColor, .toolTip: repository.absoluteString,
            ])
        NSApp.orderFrontStandardAboutPanel(options: [.credits: link])
    }
}

@main
struct TricoreKitApp: App {
    @ViewState private var workspace = Workspace()

    var body: some Scene {
        Window("TricoreKit", id: "main") {
            RootView(workspace: workspace)
                .task { await workspace.start() }
                .onAppear {
                    NSApp.setActivationPolicy(.regular)
                    NSApp.activate(ignoringOtherApps: true)
                }
        }
        .defaultSize(width: 1180, height: 820)
        .windowToolbarStyle(.unified(showsTitle: false))
        .windowResizability(.contentMinSize)
        .commands {
            CommandGroup(replacing: .appInfo) {
                Button(workspace.t("关于 TricoreKit")) { AppInfo.showAbout(workspace.t) }
            }
            CommandGroup(replacing: .appSettings) {
                Button(workspace.t("设置…")) { workspace.page = .settings }.keyboardShortcut(",")
            }
            CommandGroup(replacing: .newItem) {
                Button(workspace.t("新建工程…")) { workspace.creating = true }.keyboardShortcut("n").disabled(workspace.busy)
                Button(workspace.t("打开工程…")) { workspace.pickProject() }.keyboardShortcut("o").disabled(workspace.busy)
                Button(workspace.t("选择固件…")) { workspace.pickFirmware() }.keyboardShortcut("u").disabled(workspace.busy)
            }
            CommandMenu(workspace.t("工程")) {
                Button(workspace.t("编译构建")) { workspace.build() }.keyboardShortcut("b")
                    .disabled(workspace.project == nil || workspace.busy)
                Button(workspace.t("编译、烧录并运行…")) { workspace.confirmation = .cycle }.keyboardShortcut("r")
                    .disabled(
                        workspace.project == nil || workspace.busy || !workspace.supportsFlash || !workspace.canConnect)
                Divider()
                Button(workspace.t("调试")) { workspace.page = .debug }.keyboardShortcut("d")
                Button(workspace.t("串口助手")) { workspace.page = .serial }.keyboardShortcut("k")
                Button(workspace.t("刷新状态")) { Task { await workspace.refresh() } }.keyboardShortcut(
                    "r", modifiers: [.command, .shift])
            }
        }
    }
}

@MainActor
func pickURL(_ title: String, directory: Bool, types: [String] = []) -> URL? {
    let panel = NSOpenPanel()
    panel.title = title
    panel.canChooseDirectories = directory
    panel.canChooseFiles = !directory
    panel.canCreateDirectories = directory
    if !types.isEmpty { panel.allowedContentTypes = types.compactMap { UTType(filenameExtension: $0) } }
    return panel.runModal() == .OK ? panel.url : nil
}

extension Workspace {
    func pickProject() {
        if let url = pickURL(t("选择工程根目录"), directory: true) { open(url) }
    }
    func pickFirmware() {
        let types = ["elf", "bin", "hex", "ihex", "s19", "srec", "s28", "s37", "mot"]
        if let url = pickURL(t("选择固件"), directory: false, types: types) { selectFirmware(url) }
    }
}

struct RootView: View {
    @Bindable var workspace: Workspace
    @Environment(\.accessibilityReduceTransparency) private var reduceTransparency

    var body: some View {
        NavigationSplitView {
            VStack(alignment: .leading, spacing: 12) {
                HStack(spacing: 10) {
                    KitMark().frame(width: 34, height: 34)
                    VStack(alignment: .leading, spacing: 1) {
                        Text("TricoreKit").font(.system(size: 17, weight: .bold, design: .rounded))
                        Text("AURIX").font(.system(size: 10, weight: .medium)).tracking(2).foregroundStyle(.secondary)
                    }
                }.padding(.horizontal, 19).padding(.top, 8)
                VStack(spacing: 4) {
                    ForEach(Page.allCases) { page in
                        SidebarItem(page: page, selected: workspace.page == page) { workspace.page = page }
                    }
                }.padding(.horizontal, 10).padding(.top, 12)
                Spacer()
                VStack(alignment: .leading, spacing: 9) {
                    HStack {
                        Image(systemName: "cpu").foregroundStyle(.secondary)
                        Text(workspace.device).font(.headline)
                    }
                    Text(workspace.adapter).font(.caption)
                        .foregroundStyle(.secondary)
                    ConnectionStatus()
                }.padding(.horizontal, 20).padding(.bottom, 20)
            }
            .navigationSplitViewColumnWidth(min: 196, ideal: 210, max: 254)
        } detail: {
            VStack(spacing: 0) {
                ScrollView {
                    VStack(alignment: .leading, spacing: 18) {
                        if let message = workspace.monitorError {
                            Label(workspace.t.diagnostic(message), systemImage: "exclamationmark.triangle")
                                .foregroundStyle(.orange)
                        }
                        if let tools = workspace.tools, !tools.missing.isEmpty {
                            HStack {
                                Label(
                                    workspace.t("缺少工具  %@", tools.missing.joined(separator: workspace.t.separator)),
                                    systemImage: "arrow.down.circle")
                                Spacer()
                                Button(workspace.t("下载并准备")) { workspace.requestSetup() }.disabled(workspace.busy)
                            }.panel()
                        }
                        switch workspace.page {
                        case .home: Dashboard()
                        case .projects: ProjectsView()
                        case .build: BuildView()
                        case .flash: FlashView()
                        case .debug: DebugView()
                        case .serial: SerialView(session: workspace.serial)
                        case .settings: SettingsView()
                        }
                    }
                    .contentControls()
                    .frame(maxWidth: 1180, alignment: .leading).padding(24).frame(maxWidth: .infinity)
                }
                .id(workspace.page)
                .safeAreaInset(edge: .bottom, spacing: 0) { Footer() }
            }
            .scrollContentBackground(.hidden)
            .background(.clear)
            .navigationTitle(workspace.t(workspace.page.rawValue))
            .toolbar {
                ToolbarItem(placement: .navigation) {
                    Text(workspace.t(workspace.page.rawValue)).font(.title3.bold()).foregroundStyle(.primary)
                        .padding(.leading, 20)
                }.sharedBackgroundVisibility(.hidden)
                ToolbarSpacer(.flexible, placement: .primaryAction)
                ToolbarItem(placement: .primaryAction) {
                    Menu {
                        Button(workspace.t("新建工程…"), systemImage: "plus") { workspace.creating = true }
                        Button(workspace.t("打开工程…"), systemImage: "folder") { workspace.pickProject() }
                        if !workspace.recent.isEmpty {
                            Section(workspace.t("最近打开")) {
                                ForEach(workspace.recent, id: \.self) { path in
                                    Button {
                                        workspace.open(URL(filePath: path, directoryHint: .isDirectory))
                                    } label: {
                                        Label(
                                            URL(filePath: path).lastPathComponent,
                                            systemImage: workspace.project?.root.path == path ? "checkmark" : "folder")
                                    }
                                }
                            }
                        }
                    } label: {
                        Label(workspace.project?.name ?? workspace.t("打开工程"), systemImage: "folder").labelStyle(
                            .titleAndIcon
                        )
                        .lineLimit(1).truncationMode(.middle).frame(maxWidth: 200)
                    }.menuStyle(.automatic).menuIndicator(.visible).disabled(workspace.busy)
                }
                ToolbarSpacer(.fixed, placement: .primaryAction)
                ToolbarItemGroup(placement: .primaryAction) {
                    Button(workspace.t("编译构建"), systemImage: "hammer") { workspace.build() }
                        .disabled(workspace.busy || workspace.project == nil).help(workspace.t("编译构建") + "  ⌘B")
                    Button(workspace.t("编译、烧录并运行"), systemImage: "play.fill") { workspace.confirmation = .cycle }
                        .disabled(
                            workspace.busy || workspace.project == nil || !workspace.supportsFlash
                                || !workspace.canConnect
                        ).help(
                            workspace.t("编译、烧录并运行") + "  ⌘R")
                    Button(workspace.t("选择固件"), systemImage: "bolt") { workspace.pickFirmware() }
                        .disabled(workspace.busy).help(workspace.t("选择固件") + "  ⌘U")
                }
                ToolbarSpacer(.fixed, placement: .primaryAction)
                ToolbarItem(placement: .primaryAction) {
                    Button(workspace.t("刷新状态"), systemImage: "arrow.clockwise") { Task { await workspace.refresh() } }
                        .disabled(workspace.busy).help(workspace.t("刷新状态"))
                }
            }
        }
        // Apply the material to the window itself so the compositor blurs
        // other windows before drawing our controls, sidebar and title bar.
        .containerBackground(for: .window) {
            if reduceTransparency {
                Color(nsColor: .windowBackgroundColor)
            } else {
                Rectangle().fill(.thinMaterial)
                    .overlay(Color(nsColor: .windowBackgroundColor).opacity(0.28))
            }
        }
        .toolbarBackgroundVisibility(.hidden, for: .windowToolbar)
        .environment(workspace)
        .frame(minWidth: 1020, minHeight: 665)
        .sheet(isPresented: $workspace.creating) { NewProject().environment(workspace) }
        .sheet(isPresented: $workspace.showingSetup) {
            ToolchainSetup().environment(workspace).interactiveDismissDisabled()
        }
        .alert(
            workspace.t("操作失败"),
            isPresented: Binding(get: { workspace.error != nil }, set: { if !$0 { workspace.error = nil } })
        ) {
            Button(workspace.t("好"), role: .cancel) {}
        } message: {
            Text(workspace.t.diagnostic(workspace.error ?? ""))
        }
        .alert(item: $workspace.confirmation) { operation in
            let file = operation == .cycle ? workspace.project?.name : workspace.firmware?.lastPathComponent
            let detail = [Operation.program, .verify, .live, .cycle].contains(operation) ? "\n\(file ?? "")" : ""
            let run = operation == .program && workspace.afterReset ? "\n" + workspace.t("校验通过后将复位运行。") : ""
            let caution =
                workspace.experimental && operation != .disconnect
                ? workspace.t("实验性驱动，尚未实板验证。请核对料号、容量和启动配置，断开执行器电源。") + "\n\n" : ""
            let action = workspace.t(operation.rawValue)
            return Alert(
                title: Text(workspace.t("%@？", action)),
                message: Text(
                    "\(workspace.device)  ·  \(workspace.adapter)\(detail)\n\n\(caution)\(workspace.t(operation.warning))\(run)"
                ),
                primaryButton: .default(Text(action)) { workspace.execute(operation) },
                secondaryButton: .cancel(Text(workspace.t("取消"))))
        }
        .environment(\.locale, workspace.t.locale)
        .onReceive(NotificationCenter.default.publisher(for: NSLocale.currentLocaleDidChangeNotification)) { _ in
            workspace.preferences.refreshSystemLanguage()
        }
        .preferredColorScheme(workspace.preferences.theme.scheme)
    }
}

private struct SidebarItem: View {
    @Environment(Workspace.self) private var model
    let page: Page
    let selected: Bool
    let action: () -> Void
    @ViewState private var hover = false

    var body: some View {
        Button(action: action) {
            HStack(spacing: 10) {
                Image(systemName: page.icon).frame(width: 21).foregroundStyle(
                    selected ? Color.white : Color.accentColor)
                Text(model.t(page.rawValue)).lineLimit(1).minimumScaleFactor(0.9)
                    .foregroundStyle(selected ? Color.white : Color.primary)
                Spacer()
            }.font(.system(size: 14, weight: .medium)).padding(.horizontal, 12).frame(height: 38)
                .background(
                    selected ? Color.blue : Color.primary.opacity(hover ? 0.07 : 0), in: .rect(cornerRadius: 12)
                )
                .contentShape(.rect)
        }.buttonStyle(.plain).onHover { hover = $0 }
            .accessibilityAddTraits(selected ? .isSelected : [])
    }
}

struct ToolchainSetup: View {
    @Environment(Workspace.self) private var model

    var body: some View {
        let missing = model.tools?.missing ?? []
        let cmakeOnly = missing == ["cmake"]
        VStack(alignment: .leading, spacing: 18) {
            HStack(spacing: 14) {
                Image(systemName: "arrow.down.circle.fill").font(.system(size: 38)).foregroundStyle(.blue)
                VStack(alignment: .leading, spacing: 4) {
                    Text(cmakeOnly ? model.t("下载 CMake") : model.t("下载 TriCore GCC 工具链")).font(.title2.bold())
                    Text("TricoreKit  ·  Apple Silicon").foregroundStyle(.secondary)
                }
            }
            if !cmakeOnly {
                Text(model.t("AURIX SDK 包含 TriCore GCC 13.4.1、iLLD、OpenOCD、GDB 和 USB 工具，下载约 206 MiB。"))
            }
            if missing.contains("cmake") { Text(model.t("还需下载 CMake 4.1.2，用于配置和构建工程。")) }
            Label(model.t("无需安装 aurix CLI。两者共用已校验的下载缓存。"), systemImage: "folder")
                .font(.callout).foregroundStyle(.secondary).help("~/Library/Caches/aurix/")
            if model.busy {
                if let item = model.package {
                    HStack {
                        Text(model.t(item.label)).fontWeight(.medium).fixedSize()
                        Text(item.detail).lineLimit(1).truncationMode(.middle).foregroundStyle(.secondary)
                    }
                    if let fraction = item.fraction, item.stage == "download" {
                        ProgressView(value: fraction)
                    } else {
                        ProgressView().progressViewStyle(.linear)
                    }
                    HStack {
                        if let fraction = item.fraction { Text(fraction, format: .percent.precision(.fractionLength(0))) }
                        Text(bytes(item.done) + (item.total > 0 ? " / \(bytes(item.total))" : ""))
                        Spacer()
                        if item.stage == "download", let rate = item.bytesPerSecond, rate > 0 {
                            Text("\(bytes(rate))/s")
                        }
                    }.monospacedDigit().font(.callout).foregroundStyle(.secondary)
                } else {
                    ProgressView(model.t("正在检查共享缓存…")).progressViewStyle(.linear)
                }
            } else {
                if let error = model.setupError {
                    Text(model.t.diagnostic(error)).foregroundStyle(.red).lineLimit(5).textSelection(.enabled)
                }
                HStack {
                    Spacer()
                    Button(model.t("稍后"), action: model.deferSetup).glassAction().keyboardShortcut(.cancelAction)
                    Button(model.setupError == nil ? model.t("下载并准备") : model.t("重试"), action: model.setup)
                        .primaryAction().keyboardShortcut(.defaultAction)
                }
            }
        }.padding(26).frame(width: 540).fixedSize(horizontal: false, vertical: true)
    }
}

struct Footer: View {
    @Environment(Workspace.self) private var model
    var body: some View {
        HStack(spacing: 10) {
            if let item = model.package {
                Text(model.t(item.label)).fixedSize()
                Text(item.detail).lineLimit(1).truncationMode(.middle)
                Spacer()
                ProgressView(value: item.fraction).progressViewStyle(.linear).frame(width: 130)
                Text(bytes(item.done) + (item.total > 0 ? " / \(bytes(item.total))" : "")).monospacedDigit()
            } else if let job = model.job {
                ProgressView().controlSize(.small)
                Text(model.t(model.progress?.label ?? job)).fontWeight(.medium).lineLimit(1)
                if let progress = model.progress, progress.total > 0 {
                    ProgressView(value: Double(progress.done), total: Double(progress.total)).frame(width: 130)
                    Text("\(bytes(progress.done)) / \(bytes(progress.total))")
                } else if let line = model.logs.last {
                    Text(line).lineLimit(1).truncationMode(.middle)
                }
                Spacer()
                Text(model.started, style: .timer).monospacedDigit().fixedSize()
            } else {
                StatusDot(
                    text: model.finished, color: model.failed ? .orange : .green)
                Spacer()
                Text(model.running ? model.t("调试服务运行中") : model.t("调试服务未启动")).foregroundStyle(.secondary)
                if let date = model.updated {
                    Divider().frame(height: 12)
                    Text(date, format: .dateTime.hour().minute().second()).monospacedDigit().foregroundStyle(.secondary)
                }
            }
        }.font(.caption).padding(.horizontal, 24).frame(height: 34)
            .background(.bar).overlay(alignment: .top) { Divider() }
    }
}
