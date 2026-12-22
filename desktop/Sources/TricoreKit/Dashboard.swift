import SwiftUI

struct Dashboard: View {
    @Environment(Workspace.self) private var model
    @ViewState private var settings = false
    var body: some View {
        VStack(spacing: 16) {
            ZStack(alignment: .leading) {
                LinearGradient(
                    colors: [
                        Color(red: 0.035, green: 0.105, blue: 0.25), Color(red: 0.055, green: 0.25, blue: 0.54),
                        Color(red: 0.035, green: 0.39, blue: 0.57),
                    ], startPoint: .leading, endPoint: .trailing)
                GeometryReader { geometry in
                    ProcessorArt().frame(width: geometry.size.width * 0.53)
                        .frame(maxWidth: .infinity, alignment: .trailing)
                }
                VStack(alignment: .leading, spacing: 10) {
                    HStack(spacing: 12) {
                        Text(model.attached ? model.t("已连接芯片") : model.t("目标配置")).foregroundStyle(.white.opacity(0.8))
                        ConnectionStatus(color: model.attached ? .mint : .cyan)
                    }.font(.system(size: 12, weight: .medium)).foregroundStyle(.white)
                    Text(model.device).font(.system(size: 36, weight: .semibold, design: .rounded)).foregroundStyle(
                        .white)
                    Text(targetLine).font(.system(size: 13, design: .monospaced)).foregroundStyle(.white.opacity(0.84))
                    HStack(spacing: 10) {
                        ConnectionButtons().environment(\.colorScheme, .dark)
                        Button(model.t("目标设置"), systemImage: "slider.horizontal.3") { settings = true }
                            .glassAction().environment(\.colorScheme, .dark)
                            .popover(isPresented: $settings) { TargetSettings() }
                    }.padding(.top, 7).disabled(model.busy)
                }.padding(.horizontal, 26)
            }.frame(height: 198).clipShape(.rect(cornerRadius: 22))
            HStack(alignment: .top, spacing: 16) {
                VStack(alignment: .leading, spacing: 17) {
                    HStack {
                        Heading(model.t("程序存储器"), "memorychip")
                        Spacer()
                        if !model.supportsFlash {
                            Text(model.t("系列参考布局")).foregroundStyle(.secondary)
                        } else {
                            Button(model.t("检查扇区…")) { model.confirmation = .capacity }
                                .disabled(!model.canConnect || model.busy)
                                .help(model.t("硬件空白检查会暂停应用核"))
                        }
                    }
                    HStack {
                        Metric(
                            model.referenceLayout ? model.t("参考 PFlash 容量") : model.t("PFlash 总容量"),
                            model.monitor.map { bytes($0.capacity) } ?? "—")
                        Metric(model.t("固件有效数据"), model.plan.map { bytes($0.imageBytes) } ?? "—")
                        if !model.supportsFlash {
                            Metric(model.t("涉及扇区"), model.plan.map { String($0.touched.count) } ?? "—")
                        } else {
                            Metric(model.t("非空扇区容量"), model.occupancy.map { bytes($0.bytes) } ?? model.t("未检查"))
                        }
                    }
                    SectorBars()
                    HStack {
                        StatusDot(text: model.t("固件涉及"), color: .blue)
                        if model.supportsFlash { StatusDot(text: model.t("非空扇区"), color: .teal) }
                        Spacer()
                        if model.occupancy != nil, let date = model.measured {
                            Text(
                                model.t(
                                    "检查于 %@", date.formatted(.dateTime.locale(model.t.locale).hour().minute().second()))
                            ).font(.caption)
                                .foregroundStyle(.secondary)
                        } else if model.supportsFlash {
                            Text(model.t("灰色表示未检查")).font(.caption).foregroundStyle(.secondary)
                        }
                    }
                }.panel()
                VStack(alignment: .leading, spacing: 20) {
                    if model.experimental, !model.attached, let board = model.board {
                        Heading(model.t("构建目标"), "cpu")
                        Metric(model.t("编译器参数"), board.compiler)
                        Metric(model.t("开发环境"), model.t(board.driver))
                        Text(model.t("在线调试和烧录尚未实板验证。请按具体料号核对容量和启动配置。"))
                            .foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                    } else {
                        Heading(model.t("处理器"), "cpu")
                        ForEach(Array((model.monitor?.cores ?? []).enumerated()), id: \.offset) { index, core in
                            VStack(alignment: .leading, spacing: 8) {
                                HStack {
                                    Text(core.name).font(.system(size: 17, weight: .semibold, design: .rounded))
                                    Spacer()
                                    CoreState(index: index)
                                }
                                let ram = model.monitor?.ram["dsram\(index)"]?.size
                                Text(core.architecture + (ram.map { "   ·   DSPR \(bytes($0))" } ?? "")).font(.callout)
                                    .foregroundStyle(.secondary)
                            }
                            Divider()
                        }
                        HStack {
                            Text("Chip ID").foregroundStyle(.secondary)
                            Spacer()
                            Text(model.attached ? model.target?.chipId ?? "—" : "—").monospaced().textSelection(
                                .enabled)
                        }
                    }
                }.panel().frame(width: 274)
            }
            HStack(spacing: 16) {
                VStack(alignment: .leading, spacing: 10) {
                    Heading(model.t("当前工程"), "folder")
                    Text(model.project?.name ?? model.t("尚未打开工程")).font(.title3.weight(.medium)).lineLimit(1)
                    HStack {
                        if model.project == nil {
                            Button(model.t("新建工程…"), systemImage: "plus") { model.creating = true }
                            Button(model.t("打开工程…")) { model.pickProject() }
                        } else {
                            Button(model.t("编译"), systemImage: "hammer") { model.build() }
                            Button(model.t("查看工程")) { model.page = .projects }
                        }
                    }.disabled(model.busy)
                }.panel()
                VStack(alignment: .leading, spacing: 10) {
                    Heading(model.t("当前固件"), "doc.badge.gearshape")
                    Text(model.firmware?.lastPathComponent ?? model.t("尚未选择固件")).font(.title3.weight(.medium)).lineLimit(
                        1)
                    HStack {
                        Button(model.t("选择固件…")) { model.pickFirmware() }.disabled(model.busy)
                        Button(model.supportsFlash ? model.t("烧录面板") : model.t("固件分析"), systemImage: "arrow.right") {
                            model.page = .flash
                        }
                    }
                }.panel()
            }
        }
    }

    private var targetLine: String {
        let speed = model.tools?.profiles[model.adapter]?.khz ?? 0
        let mhz = (Double(speed) / 1000).formatted()
        return "\(model.adapter)  ·  IFX DAP  ·  \(mhz) MHz"
    }
}

struct CoreState: View {
    @Environment(Workspace.self) private var model
    let index: Int
    var body: some View {
        let states = model.target?.states ?? []
        let state = model.attached && states.indices.contains(index) ? states[index] : model.t("未连接")
        switch state {
        case "running": StatusDot(text: model.t("运行中"), color: .green)
        case "halted": StatusDot(text: model.t("已暂停"), color: .orange)
        default: StatusDot(text: state, color: .secondary)
        }
    }
}

struct TargetSettings: View {
    @Environment(Workspace.self) private var model
    @Environment(\.dismiss) private var dismiss
    @ViewState private var device = ""
    @ViewState private var adapter = ""
    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Heading(model.t("目标设置"), "slider.horizontal.3")
            Picker(model.t("目标型号"), selection: $device) {
                ForEach(model.tools?.devices ?? [model.device], id: \.self) { Text($0).tag($0) }
            }.disabled(model.board != nil)
            Picker(model.t("调试配置"), selection: $adapter) {
                ForEach(model.tools?.profiles.keys.sorted() ?? [model.adapter], id: \.self) { Text($0).tag($0) }
            }
            Text(model.monitor?.probes.first?.name ?? model.t("USB 未连接")).font(.callout).foregroundStyle(.secondary)
            if model.monitor?.daemon.attached == true {
                Label {
                    Text(model.t("更换配置前请先停止调试服务。"))
                } icon: {
                    Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(.orange)
                }
            }
            HStack {
                Spacer()
                Button(model.t("取消")) { dismiss() }
                Button(model.t("应用")) {
                    model.configure(device: device, adapter: adapter)
                    dismiss()
                }.keyboardShortcut(.defaultAction).disabled(
                    model.monitor?.daemon.attached == true || device.isEmpty || adapter.isEmpty)
            }
        }
        .frame(width: 340).padding(20)
        // Keep the popover's native blur while softening the colors behind it.
        .background(Color(nsColor: .windowBackgroundColor).opacity(0.55).ignoresSafeArea())
        .onAppear {
            device = model.device
            adapter = model.adapter
        }
    }
}

struct ConnectionButtons: View {
    @Environment(Workspace.self) private var model
    var body: some View {
        if !model.attached {
            Button(model.t("连接芯片"), systemImage: "cable.connector") { model.confirmation = .attach }
                .primaryAction().disabled(!model.canConnect)
        }
        if model.running {
            Button(model.t("停止服务"), systemImage: "stop.circle") { model.confirmation = .disconnect }
                .glassAction().disabled(model.monitor?.daemon.busy == true)
        }
    }
}

struct SectorBars: View {
    @Environment(Workspace.self) private var model
    var body: some View {
        ForEach(model.monitor?.banks ?? [], id: \.name) { bank in
            VStack(spacing: 7) {
                HStack {
                    Text(bank.name).font(.system(size: 12, weight: .semibold, design: .monospaced))
                    Text(bank.base).font(.system(size: 11, design: .monospaced)).foregroundStyle(.secondary)
                    Spacer()
                    Text(model.t("%@ 扇区  ·  %@", String(bank.logical.count), bytes(bank.size))).font(.caption)
                        .foregroundStyle(.secondary)
                }
                GeometryReader { geometry in
                    let gap = min(2, geometry.size.width / CGFloat(bank.logical.count * 3))
                    let available = geometry.size.width - gap * CGFloat(bank.logical.count - 1)
                    HStack(spacing: gap) {
                        ForEach(bank.logical.indices, id: \.self) { index in
                            let key = "\(bank.name):S\(index)"
                            let occupied = model.occupancy?.banks.first { $0.name == bank.name }?.occupied.contains(
                                index)
                            let touched = model.plan?.touched.contains(key) == true
                            let state = occupied.map { $0 ? model.t("非空") : model.t("已擦除") } ?? model.t("未检查")
                            let color: Color =
                                touched
                                ? .blue : occupied == true ? .teal : .secondary.opacity(occupied == false ? 0.12 : 0.29)
                            RoundedRectangle(cornerRadius: 2.5).fill(color.gradient)
                                .overlay(alignment: .bottom) {
                                    if touched && occupied == true { Rectangle().fill(.teal).frame(height: 4) }
                                }
                                .frame(width: max(1, available * CGFloat(bank.logical[index]) / CGFloat(bank.size)))
                                .help(
                                    "\(key)  ·  \(bytes(bank.logical[index]))  ·  \(state)"
                                        + (touched ? "  ·  " + model.t("固件涉及") : ""))
                        }
                    }
                }.frame(height: 16)
            }
        }
    }
}
