import SwiftUI
import UniformTypeIdentifiers

enum Page: String, CaseIterable, Identifiable {
    case home = "工作台"
    case projects = "工程管理"
    case build = "编译构建"
    case flash = "固件烧录"
    case debug = "调试"
    var id: Self { self }
    var icon: String {
        switch self {
        case .home: "square.grid.2x2"
        case .projects: "folder"
        case .build: "hammer"
        case .flash: "bolt"
        case .debug: "ladybug"
        }
    }
}

enum Operation: String, Identifiable {
    case attach = "连接芯片"
    case disconnect = "停止调试服务"
    case capacity = "检查扇区"
    case live = "在线预演"
    case program = "烧录固件"
    case cycle = "编译、烧录并运行"
    case verify = "校验固件"
    case backup = "备份全部 PFlash"
    case reset = "复位并运行"
    case resetHalt = "复位并暂停"
    var id: Self { self }
    var warning: String {
        switch self {
        case .disconnect: "将关闭共享的 OpenOCD 和 GDB 会话，其他客户端也会断开。"
        case .attach: "首次连接将硬件复位，可能启动原有程序。请确认外设处于安全状态。"
        case .reset, .resetHalt: "将复位目标芯片。请确认允许改变当前运行状态。"
        case .program, .cycle: "首次连接会复位，烧录将暂停双核、备份涉及的扇区并覆盖原程序。请断开外部 GDB 并确保供电稳定。"
        default: "首次连接会复位。此操作将暂停双核并保持暂停，请先断开外部 GDB。"
        }
    }
}

func bytes(_ n: Int) -> String {
    if n < 1024 { return "\(n) B" }
    let mib = n >= 1_048_576
    let value = Double(n) / (mib ? 1_048_576 : 1024)
    return value.formatted(.number.precision(.fractionLength(0...2))) + (mib ? " MiB" : " KiB")
}

struct Project {
    let root: URL
    let config: ProjectConfig?
    var name: String { root.lastPathComponent }
    var elf: URL { root.appending(path: "build/firmware.elf") }

    init(_ url: URL) throws {
        root = url.standardizedFileURL
        guard FileManager.default.fileExists(atPath: root.appending(path: "CMakeLists.txt").path) else {
            throw EngineError("所选目录缺少 CMakeLists.txt，请选择工程根目录。")
        }
        let info = root.appending(path: "aurix.json")
        config =
            FileManager.default.fileExists(atPath: info.path)
            ? try JSONDecoder().decode(ProjectConfig.self, from: Data(contentsOf: info)) : nil
    }
}

struct BuildIssue: Identifiable {
    let id: Int
    let file: URL
    let line, message: String

    init?(index: Int, log: String, root: URL) {
        guard let match = log.firstMatch(of: /^(.+?):(\d+):(?:\d+:)?\s*((?:fatal )?error:.*|warning:.*)/) else {
            return nil
        }
        id = index
        file = URL(fileURLWithPath: String(match.1), relativeTo: root).standardizedFileURL
        line = String(match.2)
        message = String(match.3)
    }
}

@Observable @MainActor
final class Workspace {
    let engine: Engine
    var page: Page = .home
    var creating = false
    var project: Project?
    var recent = UserDefaults.standard.stringArray(forKey: "recentProjects") ?? []
    var tools: Tools?
    var monitor: Monitor?
    var updated: Date?
    var monitorError: String?
    var device = "TC264DA"
    var adapter = "miniwiggler-v3"
    var occupancy: Occupancy?
    var measured: Date?
    var firmware: URL?
    var address = ""
    var plan: FlashReport?
    private var previewDate: Date?
    var afterReset = false
    var backupFolder: URL?
    var latestBackup: URL?
    var job: String?
    var started = Date.now
    var finished: String?
    var error: String?
    var confirmation: Operation?
    var progress: FlashProgress?
    var package: PackageProgress?
    var showingSetup = false
    var setupError: String?
    private var afterSetup: (() -> Void)?
    var logs: [String] = []
    var buildLogs: [String] = []
    var issues: [BuildIssue] = []
    var buildPercent: Int?
    var buildStatus: String?
    var debugELF: URL?
    var registers: [String: String] = [:]
    var changedRegisters: Set<String> = []
    var debugText = ""
    private var polling = false
    private var generation = 0

    init(engine: Engine = Engine()) { self.engine = engine }

    var busy: Bool { job != nil }
    var board: Tools.Board? { project?.config.flatMap { tools?.boards[$0.board] } }
    var buildOnly: Bool { project?.config != nil && board?.buildOnly != false }
    var isBin: Bool { firmware?.pathExtension.lowercased() == "bin" }
    var imageReady: Bool { firmware != nil && (!isBin || !address.isEmpty) }
    private var firmwareDate: Date? {
        guard let firmware else { return nil }
        return (try? FileManager.default.attributesOfItem(atPath: firmware.path))?[.modificationDate] as? Date
    }
    var target: Monitor.Target? { monitor?.daemon.target }
    var attached: Bool { !buildOnly && target?.device == device && target?.adapter == adapter }
    var running: Bool { monitor?.daemon.running == true }
    var canConnect: Bool {
        !buildOnly && monitor?.probes.count == 1 && monitor?.daemon.busy != true
            && (!running || monitor?.daemon.protocol == 2)
            && (monitor?.daemon.attached != true || attached)
    }
    var connection: String {
        if buildOnly { return "离线开发" }
        if monitorError != nil { return "状态读取失败" }
        guard let monitor else { return "正在检测" }
        if monitor.daemon.busy == true { return "设备忙" }
        if running && monitor.daemon.protocol != 2 { return "请重启调试服务" }
        if monitor.probes.count > 1 { return "请仅接入一个探头" }
        if monitor.probes.isEmpty { return "未检测到探头" }
        if monitor.daemon.attached == true && !attached { return "请断开原会话" }
        return attached ? "已连接" : "探头就绪"
    }
    var connectionColor: Color { attached ? .green : canConnect ? .blue : .secondary }
    var targetArgs: [String] { ["--device", device, "--adapter", adapter] }
    var output: URL {
        backupFolder ?? project?.root.appending(path: "build/backups")
            ?? URL.documentsDirectory.appending(path: "TricoreKit/Backups")
    }
    var imageArgs: [String] {
        guard let firmware else { return [] }
        return [firmware.path] + (isBin ? ["--address", address] : [])
    }

    func start() async {
        do {
            tools = try await engine.run(Tools.self, ["doctor"])
            if tools?.missing.isEmpty == false { requestSetup() }
            if project == nil, let path = recent.first,
                let previous = try? Project(URL(filePath: path, directoryHint: .isDirectory))
            {
                try load(previous)
                if firmware != nil { try await preview() }
            }
        } catch { self.error = error.localizedDescription }
        while !Task.isCancelled {
            await refresh()
            do { try await Task.sleep(for: .seconds(2)) } catch { return }
        }
    }

    func refresh() async {
        guard !polling, !busy else { return }
        polling = true
        defer { polling = false }
        let version = generation
        do {
            let reading = try await engine.run(Monitor.self, ["status"] + targetArgs)
            guard version == generation, !busy else { return }
            if (target != nil && reading.daemon.target?.chipId != target?.chipId) || reading.probes.isEmpty {
                clearTarget()
            }
            monitor = reading
            updated = .now
            monitorError = reading.daemon.monitorError
            if plan != nil, firmwareDate != previewDate {
                plan = nil
                if firmwareDate != nil { inspect() }
            }
        } catch {
            guard version == generation else { return }
            monitor = nil
            clearTarget()
            monitorError = error.localizedDescription
        }
    }

    private func clearTarget() {
        occupancy = nil
        registers = [:]
        changedRegisters = []
        debugText = ""
    }

    private func perform(_ title: String, body: @escaping @MainActor () async throws -> Void) {
        guard !busy else { return }
        generation += 1
        job = title
        started = .now
        progress = nil
        finished = nil
        logs = []
        Task {
            do {
                try await body()
                finished = "\(title)完成 · \(String(format: "%.2f", Date.now.timeIntervalSince(started))) s"
            } catch {
                self.error = error.localizedDescription
                logs.append(error.localizedDescription)
                finished = "\(title)失败"
            }
            job = nil
            progress = nil
            package = nil
            await refresh()
        }
    }

    private func receive(_ update: Update) {
        switch update {
        case .log(let line): logs.append(line)
        case .package(let event): package = event
        case .flash(let event):
            if event.phase != progress?.phase || event.phase == "backup" || event.done == event.total {
                let count = event.total == 0 ? "" : "  \(bytes(event.done)) / \(bytes(event.total))"
                logs.append("\(event.label)\(count)  \(event.detail)")
            }
            if event.phase == "backup", !event.detail.isEmpty { latestBackup = URL(filePath: event.detail) }
            progress = event
        }
    }

    func requestSetup(then action: (() -> Void)? = nil) {
        guard !busy else { return }
        afterSetup = action
        setupError = nil
        showingSetup = true
    }

    func deferSetup() {
        afterSetup = nil
        showingSetup = false
    }

    func setup() {
        guard !busy else { return }
        setupError = nil
        generation += 1
        job = "准备工具链"
        started = .now
        Task {
            defer { package = nil }
            do {
                let ready = try await engine.run(Tools.self, ["setup"], progress: receive)
                tools = ready
                guard ready.missing.isEmpty else {
                    throw EngineError("仍缺少 \(ready.missing.joined(separator: "、"))")
                }
                job = nil
                finished = "工具链已就绪"
                let next = afterSetup
                deferSetup()
                next?()
                await refresh()
            } catch {
                job = nil
                setupError = error.localizedDescription
            }
        }
    }

    func configure(device: String, adapter: String) {
        guard !busy, !buildOnly else { return }
        self.device = device
        self.adapter = adapter
        clearTarget()
        plan = nil
        perform("更新配置") { if self.imageReady { try await self.preview() } }
    }

    func open(_ url: URL) {
        guard !busy else { return }
        do {
            try load(Project(url))
            page = .projects
            if imageReady { inspect() }
        } catch { self.error = error.localizedDescription }
    }

    private func load(_ next: Project) throws {
        let profile = next.config.flatMap { tools?.boards[$0.board] }
        if let config = next.config, profile == nil {
            throw EngineError("无法识别工程模板 \(config.board)，请检查 aurix.json 和工具链配置。")
        }
        generation += 1
        project = next
        recent = [next.root.path] + recent.filter { $0 != next.root.path }.prefix(9)
        UserDefaults.standard.set(recent, forKey: "recentProjects")
        monitor = nil
        device = profile?.device ?? "TC264DA"
        adapter = profile?.adapter ?? "miniwiggler-v3"
        clearTarget()
        buildStatus = nil
        buildLogs = []
        issues = []
        latestBackup = nil
        backupFolder = nil
        plan = nil
        debugELF = FileManager.default.fileExists(atPath: next.elf.path) ? next.elf : nil
        firmware = debugELF
        address = ""
    }

    func forget(_ path: String) {
        recent.removeAll { $0 == path }
        UserDefaults.standard.set(recent, forKey: "recentProjects")
    }

    func create(_ url: URL, board: String, library: Bool) {
        guard tools?.missing.isEmpty == true else {
            requestSetup { [weak self] in self?.create(url, board: board, library: library) }
            return
        }
        perform("创建工程") {
            let args = ["new", url.path, "--board", board] + (library ? [] : ["--no-board-library"])
            _ = try await self.engine.run(Acknowledged.self, args, progress: self.receive)
            self.tools = try await self.engine.run(Tools.self, ["doctor"])
            try self.load(Project(url))
            self.page = .projects
        }
    }

    func build(run: Bool = false) {
        guard let project, !run || !buildOnly else { return }
        guard tools?.missing.isEmpty == true else {
            requestSetup { [weak self] in self?.build(run: run) }
            return
        }
        page = .build
        perform("编译构建") {
            self.buildLogs = []
            self.issues = []
            self.buildPercent = nil
            self.buildStatus = "正在配置 CMake"
            if self.firmware?.path == project.elf.path { self.plan = nil }
            let built: BuildResult
            do {
                built = try await self.engine.run(BuildResult.self, ["build"], in: project.root) { update in
                    guard case .log(let line) = update else { self.receive(update); return }
                    self.package = nil
                    self.buildLogs.append(line)
                    if let issue = BuildIssue(index: self.buildLogs.count, log: line, root: project.root) {
                        self.issues.append(issue)
                    }
                    if let match = line.firstMatch(of: /^\[\s*(\d+)%\]/) {
                        self.buildPercent = Int(match.1)
                        self.buildStatus = "正在编译"
                    }
                }
            } catch {
                self.buildStatus = "编译失败"
                self.buildLogs.append(error.localizedDescription)
                throw error
            }
            self.buildStatus = "编译成功 · \(String(format: "%.2f", Date.now.timeIntervalSince(self.started))) s"
            self.firmware = URL(filePath: built.elf)
            self.debugELF = self.firmware
            self.tools = try await self.engine.run(Tools.self, ["doctor"])
            try await self.preview()
            if run {
                self.page = .flash
                self.job = Operation.cycle.rawValue
                try await self.flash(.cycle)
            }
        }
    }

    func selectFirmware(_ url: URL) {
        guard !busy else { return }
        firmware = url
        if url.pathExtension.lowercased() == "elf" { debugELF = url }
        address = ""
        plan = nil
        page = .flash
        if !isBin { inspect() }
    }

    private func preview() async throws {
        plan = nil
        guard imageReady else { throw EngineError("请选择固件并填写有效的 BIN 起始地址。") }
        previewDate = firmwareDate
        plan = try await engine.run(
            FlashReport.self, ["flash", "--dry-run"] + imageArgs + targetArgs, in: project?.root)
    }

    func inspect() { perform("离线预演") { try await self.preview() } }

    private func flash(_ operation: Operation) async throws {
        if operation != .backup && operation != .verify {
            guard plan != nil, previewDate != nil, firmwareDate == previewDate else {
                plan = nil
                throw EngineError("固件已更改，请重新预演后再操作。")
            }
        }
        if operation == .verify { previewDate = firmwareDate }
        let args: [String]
        switch operation {
        case .live: args = ["flash", "--dry-run", "--live"] + imageArgs
        case .verify: args = ["verify"] + imageArgs
        case .backup: args = ["backup", "--output", output.path]
        default:
            occupancy = nil
            args = ["flash", "--output", output.path] + imageArgs
        }
        let result = try await engine.run(FlashReport.self, args + targetArgs, in: project?.root, progress: receive)
        if operation != .backup { plan = result }
        if let path = result.backup { latestBackup = URL(filePath: path) }
        if operation == .cycle || (operation == .program && afterReset) {
            guard result.verified == true else { throw EngineError("未通过校验，已取消复位。") }
            progress = nil
            _ = try await engine.run(Acknowledged.self, ["reset"] + targetArgs, in: project?.root)
            logs.append("已复位并运行")
        }
    }

    func execute(_ operation: Operation) {
        guard !buildOnly || operation == .disconnect else { return }
        if operation == .cycle {
            build(run: true)
            return
        }
        perform(operation.rawValue) {
            switch operation {
            case .attach:
                _ = try await self.engine.run(Acknowledged.self, ["debug"] + self.targetArgs, in: self.project?.root)
            case .disconnect:
                _ = try await self.engine.run(Acknowledged.self, ["daemon", "stop"])
                self.clearTarget()
            case .capacity:
                self.occupancy = try await self.engine.run(
                    Occupancy.self, ["capacity"] + self.targetArgs, in: self.project?.root)
                self.measured = .now
            case .reset, .resetHalt:
                let args = operation == .resetHalt ? ["reset", "--halt"] : ["reset"]
                let result = try await self.engine.run(DebugResult.self, args + self.targetArgs, in: self.project?.root)
                self.debugText = result.text
            default: try await self.flash(operation)
            }
        }
    }

    func debug(_ title: String, _ args: [String]) {
        guard attached else { return }
        perform(title) {
            let command = args + self.targetArgs
            let cwd = self.project?.root
            if args.first == "regs" {
                let values = try await self.engine.run([String: String].self, command, in: cwd)
                self.changedRegisters = Set(self.registers.keys.filter { values[$0] != self.registers[$0] })
                self.registers = values
                self.debugText = "寄存器快照 · \(values.count) 项"
                if let elf = self.debugELF, let pc = values["pc"],
                    let location = try? await self.engine.run(SourceLocation.self, ["locate", pc, "--elf", elf.path])
                {
                    self.debugText += "\nPC  \(pc)  \(location.function)\n\(location.location)"
                }
            } else {
                let result = try await self.engine.run(DebugResult.self, command, in: cwd)
                self.debugText = "\(title)\n\(result.text)"
            }
        }
    }
}
