import SwiftUI
import UniformTypeIdentifiers

enum Page: String, CaseIterable, Identifiable {
    case home = "工作台"
    case projects = "工程管理"
    case build = "编译构建"
    case flash = "固件烧录"
    case debug = "调试"
    case serial = "串口助手"
    case settings = "设置"
    var id: Self { self }
    var icon: String {
        switch self {
        case .home: "square.grid.2x2"
        case .projects: "folder"
        case .build: "hammer"
        case .flash: "bolt"
        case .debug: "ladybug"
        case .serial: "waveform.path.ecg"
        case .settings: "gearshape"
        }
    }
}

enum Operation: String, CaseIterable, Identifiable {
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
        case .program, .cycle: "首次连接会复位，烧录将暂停应用核、备份涉及的扇区并覆盖原程序。请断开外部 GDB 并确保供电稳定。"
        default: "首次连接会复位。此操作将暂停应用核并保持暂停，请先断开外部 GDB。"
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
    let serial = SerialSession()
    let engine: Engine
    let preferences: Preferences
    var t: Localizer { preferences.text }
    var cache: PackageCache?
    var cacheError: String?
    var scanningCache = false
    var page: Page = .home
    var creating = false
    var project: Project?
    private static let recentLimit = 10
    private let defaults: UserDefaults
    var recent: [String]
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
    private var lastJob: String?
    private var duration: String?
    var failed: Bool { lastJob != nil && duration == nil }
    var finished: String {
        guard let lastJob else { return t("就绪") }
        guard let duration else { return t("%@失败", t(lastJob)) }
        return t("%@完成 · %@ s", t(lastJob), duration)
    }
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
    var buildTime: String?
    var debugELF: URL? {
        didSet { if debugELF != oldValue { watchValues = [:]; assembly = "" } }
    }
    var debugCore = 0 {
        didSet { clearDebugSnapshot() }
    }
    var watches: [String] = []
    var watchValues: [String: String] = [:]
    var assembly = ""
    var registers: [String: String] = [:]
    var changedRegisters: Set<String> = []
    var debugText = ""
    private var polling = false
    private var generation = 0

    init(engine: Engine = Engine(), defaults: UserDefaults = .standard) {
        self.engine = engine
        self.defaults = defaults
        preferences = Preferences(defaults: defaults)
        let saved = defaults.stringArray(forKey: "recentProjects") ?? []
        recent = Array(saved.prefix(Self.recentLimit))
        if saved.count > Self.recentLimit { defaults.set(recent, forKey: "recentProjects") }
    }

    var busy: Bool { job != nil }
    var board: Tools.Board? { project?.config.flatMap { tools?.boards[$0.board] } }
    var driver: String { project?.config?.example == nil ? t(board?.driver ?? "工程配置") : "iLLD" }
    var supportsDebug: Bool { tools?.devices.contains(device) == true }
    var supportsFlash: Bool { tools?.flashDevices.contains(device) == true }
    var experimental: Bool { tools?.experimentalDevices.contains(device) == true }
    var referenceLayout: Bool { monitor?.device == device && monitor?.referenceOnly == true }
    var isBin: Bool { firmware?.pathExtension.lowercased() == "bin" }
    var imageReady: Bool { firmware != nil && (!isBin || !address.isEmpty) }
    private var firmwareDate: Date? {
        guard let firmware else { return nil }
        return (try? FileManager.default.attributesOfItem(atPath: firmware.path))?[.modificationDate] as? Date
    }
    var target: Monitor.Target? { monitor?.daemon.target }
    var attached: Bool { supportsDebug && target?.device == device && target?.adapter == adapter && monitor?.daemon.protocol == 4 }
    var running: Bool { monitor?.daemon.running == true }
    var blocker: Monitor.Blocker? {
        guard supportsDebug, monitor?.device == device else { return nil }
        return monitor?.daemon.blocker
    }
    var canConnect: Bool {
        supportsDebug && monitor?.probes.count == 1 && monitor?.daemon.busy != true && blocker == nil
            && (!running || monitor?.daemon.protocol == 4)
            && (monitor?.daemon.attached != true || attached)
    }
    var connection: String {
        if tools != nil && !supportsDebug { return "离线开发" }
        if blocker != nil { return monitor?.daemon.busy == true ? "设备忙" : "端口占用" }
        if monitorError != nil { return "状态读取失败" }
        guard let monitor else { return "正在检测" }
        if monitor.daemon.busy == true { return "设备忙" }
        if running && monitor.daemon.protocol != 4 { return "请重启调试服务" }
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
            if preferences.reopenProject, project == nil, let path = recent.first,
                let previous = try? Project(URL(filePath: path, directoryHint: .isDirectory))
            {
                try load(previous)
                if firmware != nil { try await preview() }
            }
        } catch { self.error = error.localizedDescription }
        while !Task.isCancelled {
            await refresh()
            do { try await Task.sleep(for: .seconds(preferences.refreshSeconds)) } catch { return }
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
        debugCore = 0
    }

    private func clearDebugSnapshot() {
        watchValues = [:]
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
        lastJob = nil
        duration = nil
        logs = []
        Task {
            do {
                try await body()
                duration = String(format: "%.2f", Date.now.timeIntervalSince(started))
            } catch {
                self.error = error.localizedDescription
                logs.append(t.diagnostic(error.localizedDescription))
            }
            lastJob = job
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
                logs.append("\(t(event.label))\(count)  \(event.detail)")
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
                    throw EngineError(t("仍缺少 %@", ready.missing.joined(separator: t.separator)))
                }
                job = nil
                lastJob = "准备工具链"
                duration = String(format: "%.2f", Date.now.timeIntervalSince(started))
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
        guard !busy, tools?.devices.contains(device) == true, board == nil || board?.device == device else { return }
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
            throw EngineError(t("无法识别工程模板 %@，请检查 aurix.json 和工具链配置。", config.board))
        }
        generation += 1
        project = next
        watches = []
        assembly = ""
        recent = [next.root.path] + recent.filter { $0 != next.root.path }.prefix(Self.recentLimit - 1)
        defaults.set(recent, forKey: "recentProjects")
        monitor = nil
        device = profile?.device ?? "TC264DA"
        adapter = profile?.adapter ?? "miniwiggler-v3"
        clearTarget()
        buildStatus = nil
        buildTime = nil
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
        defaults.set(recent, forKey: "recentProjects")
    }

    func create(_ url: URL, board: String, library: Bool, example: String = "") {
        guard tools?.missing.isEmpty == true else {
            requestSetup { [weak self] in self?.create(url, board: board, library: library, example: example) }
            return
        }
        perform("创建工程") {
            var args = ["new", url.path, "--board", board] + (library ? [] : ["--no-board-library"])
            if !example.isEmpty { args += ["--example", example] }
            _ = try await self.engine.run(Acknowledged.self, args, progress: self.receive)
            self.tools = try await self.engine.run(Tools.self, ["doctor"])
            try self.load(Project(url))
            self.page = .projects
        }
    }

    func build(run: Bool = false) {
        guard let project, !run || supportsFlash else { return }
        guard tools?.missing.isEmpty == true else {
            requestSetup { [weak self] in self?.build(run: run) }
            return
        }
        page = .build
        perform("编译构建") {
            self.buildLogs = []
            self.issues = []
            self.buildPercent = nil
            self.buildTime = nil
            self.buildStatus = "正在配置 CMake"
            if self.firmware?.path == project.elf.path { self.plan = nil }
            let built: BuildResult
            do {
                built = try await self.engine.run(
                    BuildResult.self, ["build"], in: project.root, buildJobs: self.preferences.buildJobs
                ) { update in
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
                self.buildLogs.append(self.t.diagnostic(error.localizedDescription))
                throw error
            }
            self.buildStatus = "编译成功"
            self.buildTime = String(format: "%.2f", Date.now.timeIntervalSince(self.started))
            self.firmware = URL(filePath: built.elf)
            self.assembly = ""
            self.watchValues = [:]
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

    func eraseSector(bank: String, index: Int) {
        guard supportsFlash, canConnect, let monitor, monitor.device == device,
            let selected = monitor.banks.first(where: { $0.name == bank }),
            selected.logical.indices.contains(index), bank != monitor.banks.first?.name || index != 0
        else { return }
        perform("擦除扇区") {
            self.occupancy = nil
            self.plan = nil
            let args = ["erase", "--bank", bank, "--sector", String(index), "--output", self.output.path]
            let result = try await self.engine.run(
                FlashReport.self, args + self.targetArgs, in: self.project?.root, progress: self.receive)
            if let path = result.backup { self.latestBackup = URL(filePath: path) }
            guard result.verified == true else { throw EngineError("未确认扇区已擦除。") }
            self.logs.append(self.t("%@ 已通过空白检查", "\(bank):S\(index)"))
        }
    }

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
            logs.append(t("已复位并运行"))
        }
    }

    func execute(_ operation: Operation) {
        switch operation {
        case .disconnect: break
        case .attach, .reset, .resetHalt: guard supportsDebug else { return }
        default: guard supportsFlash else { return }
        }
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
                self.clearDebugSnapshot()
                self.debugText = result.text
            default: try await self.flash(operation)
            }
        }
    }

    func preempt(_ owner: Monitor.Blocker) {
        guard !busy else { return }
        guard blocker?.id == owner.id else {
            error = "设备或端口占用已变化，请重新确认。"
            return
        }
        perform("抢占设备") {
            let args = ["preempt", "--device", self.device, "--owner", owner.id]
            _ = try await self.engine.run(Acknowledged.self, args)
            self.clearTarget()
            self.monitor = nil
            self.logs.append(self.t("已释放端口 %@ · %@（PID %@）", String(owner.port), owner.name, String(owner.pid)))
        }
    }

    func disassemble(_ location: String) {
        guard let elf = debugELF else { return }
        perform("反汇编") {
            self.assembly = ""
            let result = try await self.engine.run(DebugResult.self, ["disassemble", location, "--elf", elf.path])
            self.assembly = result.text
        }
    }

    func refreshWatches() {
        guard attached, let elf = debugELF else { return }
        perform("Watch") {
            for expression in self.watches {
                let args = ["evaluate", "--core", String(self.debugCore), "--elf", elf.path]
                    + self.targetArgs + ["--", expression]
                do {
                    let result = try await self.engine.run(DebugResult.self, args, in: self.project?.root)
                    self.watchValues[expression] = result.value
                } catch { self.watchValues[expression] = error.localizedDescription }
            }
        }
    }

    func debug(_ title: String, _ args: [String]) {
        guard attached else { return }
        perform(title) {
            let core = args.first == "reset-reason" ? [] : ["--core", String(self.debugCore)]
            let command = args + self.targetArgs + core
            let cwd = self.project?.root
            if args.first == "regs" {
                let values = try await self.engine.run([String: String].self, command, in: cwd)
                self.changedRegisters = Set(self.registers.keys.filter { values[$0] != self.registers[$0] })
                self.registers = values
                self.debugText = self.t("寄存器快照 · %@ 项", String(values.count))
                if let elf = self.debugELF, let pc = values["pc"],
                    let location = try? await self.engine.run(SourceLocation.self, ["locate", pc, "--elf", elf.path])
                {
                    self.debugText += "\nPC  \(pc)  \(location.function)\n\(location.location)"
                }
            } else {
                let result = try await self.engine.run(DebugResult.self, command, in: cwd)
                if args.first == "continue" || args.first == "step" { self.watchValues = [:] }
                self.debugText = "\(self.t(title))\n\(result.text)"
            }
        }
    }

    func scanCache() async {
        guard !scanningCache, !busy else { return }
        scanningCache = true
        cacheError = nil
        defer { scanningCache = false }
        do {
            cache = try await engine.run(PackageCache.self, ["cache"])
        } catch {
            cache = nil
            cacheError = error.localizedDescription
        }
    }

    func removePackage(_ package: PackageCache.Item) {
        guard !scanningCache, !running, cache?.packages.contains(package) == true else { return }
        perform("清理缓存") {
            self.cache = try await self.engine.run(PackageCache.self, ["cache", "--remove", package.name])
            self.tools = try await self.engine.run(Tools.self, ["doctor"])
        }
    }
}
