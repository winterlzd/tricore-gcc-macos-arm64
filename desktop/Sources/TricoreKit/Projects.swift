import SwiftUI

struct NewProject: View {
    @Environment(Workspace.self) private var model
    @Environment(\.dismiss) private var dismiss
    @ViewState private var name = "MyProject"
    @ViewState private var parent = URL.documentsDirectory
    @ViewState private var chip = "TC264DA"
    @ViewState private var board = "tc264"
    @ViewState private var library = false
    @ViewState private var example = ""
    private let names = ["blink": "LED 闪灯", "gpio": "GPIO 按键输入", "uart": "UART 串口通信",
                         "stm": "STM 定时器", "pwm": "PWM 输出", "adc": "ADC 采集",
                         "can": "CAN 内部回环", "multicore": "多核通信"]

    private var destination: URL { parent.appending(path: name, directoryHint: .isDirectory) }
    private var chips: [String] {
        guard let tools = model.tools else { return [chip] }
        return Set(tools.boards.values.map(\.device)).sorted()
    }
    private var templates: [String] {
        guard let tools = model.tools else { return [board] }
        return tools.boards.keys.filter { tools.boards[$0]?.device == chip }.sorted()
    }
    private var chipSelection: Binding<String> {
        Binding(
            get: { chip },
            set: { selected in
                chip = selected
                board = templates.first { $0.hasPrefix("tc") } ?? ""
                if model.tools?.boards[board]?.examples?.contains(example) != true { example = "" }
                library = false
            })
    }
    private var invalid: Bool {
        ["", ".", ".."].contains(name.trimmingCharacters(in: .whitespacesAndNewlines)) || name.contains("/")
            || name.contains(":")
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 20) {
            HStack(spacing: 12) {
                KitMark().frame(width: 36, height: 36)
                VStack(alignment: .leading, spacing: 3) {
                    Text(model.t("新建工程")).font(.title2.bold())
                    Text("AURIX  ·  TriCore GCC").font(.callout).foregroundStyle(.secondary)
                }
            }
            Grid(alignment: .leading, horizontalSpacing: 16, verticalSpacing: 14) {
                GridRow {
                    Text(model.t("工程名称"))
                    TextField(model.t("名称"), text: $name).textFieldStyle(.roundedBorder)
                }
                GridRow {
                    Text(model.t("保存位置"))
                    HStack {
                        Text(parent.path).lineLimit(1).truncationMode(.middle).help(parent.path)
                        Spacer()
                        Button(model.t("选择…")) {
                            if let url = pickURL(model.t("选择上级目录"), directory: true) { parent = url }
                        }
                    }
                }
                GridRow {
                    Text(model.t("目标芯片"))
                    Picker(model.t("目标芯片"), selection: chipSelection) {
                        ForEach(["TC2", "TC3", "TC4"], id: \.self) { series in
                            Section(series + "xx") {
                                ForEach(chips.filter { $0.hasPrefix(series) }, id: \.self) { name in
                                    Text(name).tag(name)
                                }
                            }
                        }
                    }.labelsHidden().pickerStyle(.menu)
                }
                if templates.count > 1 {
                    GridRow {
                        Text(model.t("开发板"))
                        Picker(model.t("开发板"), selection: $board) {
                            ForEach(templates, id: \.self) { key in
                                Text(key == "tc264" ? model.t("通用 TC264 · iLLD") : key).tag(key)
                            }
                        }.labelsHidden().pickerStyle(.menu)
                    }
                }
                if let selected = model.tools?.boards[board] {
                    GridRow {
                        Text(model.t("示例"))
                        Picker(model.t("示例"), selection: $example) {
                            Text(model.t("默认工程")).tag("")
                            ForEach(selected.examples ?? [], id: \.self) { key in
                                Text(model.t(names[key] ?? key)).tag(key)
                            }
                        }.labelsHidden().pickerStyle(.menu)
                    }
                    GridRow {
                        Text(model.t("编译配置"))
                        Text("\(selected.compiler)  ·  \(example.isEmpty ? model.t(selected.driver) : "iLLD")").monospaced().foregroundStyle(
                            .secondary)
                    }
                    if let adapter = selected.adapter {
                        GridRow {
                            Text(model.t("调试配置"))
                            Text(model.t("%@  ·  20 MHz 晶振", adapter)).foregroundStyle(.secondary)
                        }
                    }
                    if let vendor = selected.library {
                        GridRow {
                            Color.clear.frame(width: 1, height: 1)
                            Toggle(model.t("包含 %@ 板级库", vendor), isOn: $library)
                        }
                    }
                }
            }
            if model.tools?.experimentalDevices.contains(chip) == true {
                Label(model.t("在线调试和 PFlash 烧录为实验性功能，尚未实板验证。请按具体料号核对容量与启动配置。"), systemImage: "info.circle")
                    .font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            } else {
                Text(model.t("将在独立目录中创建 CMake 工程。首次创建时会下载缺少的依赖。"))
                    .font(.callout).foregroundStyle(.secondary)
            }
            HStack {
                if invalid {
                    Text(model.t("请输入有效的目录名")).foregroundStyle(.orange)
                } else if FileManager.default.fileExists(atPath: destination.path) {
                    Text(model.t("目录已存在")).foregroundStyle(.orange)
                }
                Spacer()
                Button(model.t("取消")) { dismiss() }.glassAction().keyboardShortcut(.cancelAction)
                Button(model.t("创建工程")) {
                    model.create(destination, board: board, library: library, example: example)
                    dismiss()
                }.primaryAction().keyboardShortcut(.defaultAction).disabled(
                    invalid || FileManager.default.fileExists(atPath: destination.path) || model.busy
                        || model.tools?.boards[board]?.device != chip)
            }
        }.padding(26).frame(width: 575).fixedSize(horizontal: false, vertical: true).contentControls().background(
            .thinMaterial)
    }
}

struct ProjectsView: View {
    @Environment(Workspace.self) private var model
    var body: some View {
        HStack(spacing: 12) {
            Button(model.t("新建工程"), systemImage: "plus") { model.creating = true }.primaryAction()
            Button(model.t("打开工程"), systemImage: "folder") { model.pickProject() }.glassAction()
            Spacer()
            Text("CMake  ·  TriCore GCC").foregroundStyle(.secondary)
        }.disabled(model.busy)
        if let current = model.project {
            VStack(alignment: .leading, spacing: 16) {
                HStack {
                    Heading(current.name, "folder.fill").layoutPriority(-1)
                    Spacer()
                    Button(model.t("在访达中打开"), systemImage: "arrow.up.forward.square") {
                        NSWorkspace.shared.open(current.root)
                    }
                    Button(model.t("编译构建"), systemImage: "hammer") { model.build() }.disabled(model.busy)
                }
                Text(current.root.path).textSelection(.enabled).foregroundStyle(.secondary)
                    .lineLimit(1).truncationMode(.middle).help(current.root.path)
                HStack {
                    Metric(model.t("工程模板"), current.config?.board ?? "CMake")
                    if let example = current.config?.example { Metric(model.t("示例"), example) }
                    Metric(model.t("目标型号"), model.device)
                    Metric(model.t("驱动库"), current.config?.library ?? model.driver)
                }
                Divider()
                ProjectFiles(root: current.root)
            }.panel()
        } else {
            ContentUnavailableView(
                model.t("选择一个工程"), systemImage: "folder.badge.plus",
                description: Text(model.t("打开包含 CMakeLists.txt 的工程目录，或选择目标芯片创建工程。"))
            )
            .frame(minHeight: 175).panel()
        }
        VStack(alignment: .leading, spacing: 14) {
            Heading(model.t("最近打开"), "clock")
            if model.recent.isEmpty { Text(model.t("打开的工程会列在这里。")).foregroundStyle(.secondary) }
            ForEach(model.recent, id: \.self) { path in
                let url = URL(filePath: path, directoryHint: .isDirectory)
                HStack(spacing: 12) {
                    Image(systemName: "folder").font(.title2).foregroundStyle(.tint)
                    Button {
                        model.open(url)
                    } label: {
                        VStack(alignment: .leading, spacing: 4) {
                            Text(url.lastPathComponent).fontWeight(.medium).lineLimit(1).truncationMode(.middle)
                            Text(path).font(.caption).foregroundStyle(.secondary).lineLimit(1).truncationMode(.middle)
                        }.frame(maxWidth: .infinity, alignment: .leading).contentShape(.rect)
                    }.buttonStyle(.plain).disabled(model.busy)
                    if model.project?.root.path == path { Text(model.t("当前")).foregroundStyle(.secondary) }
                    Button(model.t("从最近列表移除"), systemImage: "xmark.circle") { model.forget(path) }
                        .labelStyle(.iconOnly).buttonStyle(.borderless).help(model.t("从最近列表移除，保留磁盘文件"))
                }
            }
        }.panel()
    }
}

private struct ProjectFiles: View {
    @Environment(Workspace.self) private var model
    let root: URL
    @ViewState private var files: [URL] = []
    var body: some View {
        LazyVGrid(columns: [GridItem(.adaptive(minimum: 180), alignment: .leading)], alignment: .leading, spacing: 12) {
            ForEach(files, id: \.self) { file in
                Button(file.lastPathComponent, systemImage: "doc.text") { NSWorkspace.shared.open(file) }
                    .buttonStyle(.link).lineLimit(1).help(model.t("使用默认应用打开 %@", file.lastPathComponent))
            }
        }.task(id: root) {
            files =
                (try? FileManager.default.contentsOfDirectory(
                    at: root, includingPropertiesForKeys: nil, options: .skipsHiddenFiles))?
                .filter {
                    ["c", "h", "cpp", "s", "ld", "cmake", "json", "txt"].contains($0.pathExtension.lowercased())
                }
                .sorted { $0.lastPathComponent < $1.lastPathComponent } ?? []
        }
    }
}

struct BuildView: View {
    @Environment(Workspace.self) private var model
    @ViewState private var issues = false
    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            HStack {
                Heading(model.project?.name ?? model.t("尚未打开工程"), "hammer").layoutPriority(-1)
                Spacer()
                if model.project == nil {
                    Button(model.t("打开工程…")) { model.pickProject() }.glassAction()
                    Button(model.t("新建工程…")) { model.creating = true }.primaryAction()
                } else {
                    if model.supportsFlash {
                        Button(model.t("编译、烧录并运行"), systemImage: "play.fill") { model.confirmation = .cycle }
                            .glassAction().disabled(!model.canConnect)
                    }
                    Button(model.t("编译构建"), systemImage: "hammer.fill") { model.build() }.primaryAction()
                }
            }.disabled(model.busy)
            if let project = model.project {
                Text(project.root.path).foregroundStyle(.secondary).textSelection(.enabled)
                    .lineLimit(1).truncationMode(.middle).help(project.root.path)
                HStack {
                    Text(model.t(model.buildStatus ?? "等待编译") + (model.buildTime.map { " · \($0) s" } ?? ""))
                        .fontWeight(.medium)
                    Spacer()
                    if FileManager.default.fileExists(atPath: project.elf.path) {
                        Button(model.t("显示 ELF"), systemImage: "folder") {
                            NSWorkspace.shared.activateFileViewerSelecting([project.elf])
                        }
                        Button(model.supportsFlash ? model.t("用于烧录") : model.t("分析固件"), systemImage: "bolt") {
                            model.selectFirmware(project.elf)
                        }.disabled(
                            model.busy || model.buildStatus == "编译失败")
                    }
                }
                if model.job == "编译构建" {
                    if let value = model.buildPercent {
                        ProgressView(value: Double(value), total: 100)
                    } else {
                        ProgressView().progressViewStyle(.linear)
                    }
                }
            }
        }.panel()
        VStack(alignment: .leading, spacing: 14) {
            HStack {
                Picker(model.t("视图"), selection: $issues) {
                    Text(model.t("构建输出")).tag(false)
                    Text(model.t("问题 (%@)", String(model.issues.count))).tag(true)
                }.labelsHidden().pickerStyle(.segmented).frame(width: 300)
                Spacer()
                Button(model.t("复制日志"), systemImage: "doc.on.doc") {
                    NSPasteboard.general.clearContents()
                    NSPasteboard.general.setString(model.buildLogs.joined(separator: "\n"), forType: .string)
                }.disabled(model.buildLogs.isEmpty)
            }
            if issues {
                if model.issues.isEmpty { Text(model.t("暂无编译器诊断")).foregroundStyle(.secondary) }
                ForEach(model.issues) { issue in
                    Button {
                        NSWorkspace.shared.open(issue.file)
                    } label: {
                        HStack {
                            Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(.orange)
                            Text("\(issue.file.lastPathComponent):\(issue.line)").monospaced().foregroundStyle(.tint)
                            Text(issue.message).lineLimit(3)
                        }
                    }.buttonStyle(.plain).help(issue.file.path)
                }
            } else {
                Console(
                    text: model.buildLogs.joined(separator: "\n"), placeholder: model.t("使用 ⌘B 构建工程。配置、编译和链接日志会实时显示在这里。"),
                    height: 300)
            }
        }.panel()
        if let tools = model.tools {
            VStack(alignment: .leading, spacing: 12) {
                Heading(model.t("工具链"), "wrench.and.screwdriver")
                ForEach(["cmake", "gcc", "illd", "objcopy"], id: \.self) { tool in
                    HStack {
                        Text(tool).font(.body.monospaced()).frame(width: 68, alignment: .leading)
                        Text((tools.tools[tool] ?? nil) ?? model.t("未准备")).lineLimit(1).truncationMode(.middle)
                            .foregroundStyle(
                                .secondary
                            ).textSelection(.enabled)
                    }
                }
            }.panel()
        }
    }
}
