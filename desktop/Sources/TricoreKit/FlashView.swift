import SwiftUI

struct FlashView: View {
    @Environment(Workspace.self) private var model
    @ViewState private var dragging = false
    @ViewState private var settings = false

    var body: some View {
        @Bindable var model = model
        VStack(alignment: .leading, spacing: 16) {
            HStack {
                Heading(model.t("固件镜像"), "doc.badge.gearshape")
                Spacer()
                ConnectionStatus()
                Button(model.device, systemImage: "slider.horizontal.3") { settings = true }
                    .popover(isPresented: $settings) { TargetSettings() }
            }
            HStack(spacing: 16) {
                Image(systemName: model.firmware == nil ? "square.and.arrow.down" : "doc.fill")
                    .font(.system(size: 27)).foregroundStyle(.blue)
                VStack(alignment: .leading, spacing: 5) {
                    Text(model.firmware?.lastPathComponent ?? model.t("将固件拖到这里")).font(.title3.weight(.medium)).lineLimit(
                        1
                    )
                    .truncationMode(.middle).help(model.firmware?.lastPathComponent ?? "")
                    Text(model.firmware?.path ?? "ELF  ·  HEX  ·  BIN  ·  S19").lineLimit(1).truncationMode(.middle)
                        .foregroundStyle(.secondary).help(model.firmware?.path ?? "")
                }
                Spacer()
                Button(model.t("选择固件…")) { model.pickFirmware() }.glassAction()
            }.padding(20)
                .background(.blue.opacity(dragging ? 0.18 : 0.045), in: .rect(cornerRadius: 14))
                .overlay {
                    RoundedRectangle(cornerRadius: 14).strokeBorder(
                        .blue.opacity(0.45), style: StrokeStyle(lineWidth: 1.1, dash: [5, 4]))
                }
                .dropDestination(for: URL.self) { urls, _ in
                    guard urls.count == 1, let file = urls.first, file.isFileURL, !model.busy else { return false }
                    model.selectFirmware(file)
                    return true
                } isTargeted: {
                    dragging = $0
                }
            if model.isBin {
                HStack {
                    Text(model.t("BIN 起始地址"))
                    TextField(model.t("例如 0xA0100000"), text: $model.address)
                        .textFieldStyle(.roundedBorder).monospaced().frame(width: 185)
                        .onChange(of: model.address) { model.plan = nil }
                        .onSubmit { if model.imageReady { model.inspect() } }
                    Text(model.t("填写后请先离线预演。")).foregroundStyle(.secondary)
                }
            }
            if model.supportsFlash {
                if model.experimental {
                    Label(
                        model.t("实验性 PFlash 驱动，尚未实板验证。请先在线预演，核对固件地址和板上启动配置。不会写入 UCB。"),
                        systemImage: "exclamationmark.triangle"
                    )
                    .foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true)
                } else if model.referenceLayout {
                    Label(model.t("请先在线预演，核对固件地址和板上启动配置。不会写入 UCB。"), systemImage: "info.circle")
                        .foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                }
                HStack {
                    Text(model.t("备份目录")).foregroundStyle(.secondary).fixedSize()
                    Text(model.output.path).lineLimit(1).truncationMode(.middle).help(model.output.path)
                    Button(model.t("更改…")) {
                        if let folder = pickURL(model.t("选择备份目录"), directory: true) { model.backupFolder = folder }
                    }
                    Spacer()
                    Toggle(model.t("校验通过后复位运行"), isOn: $model.afterReset).toggleStyle(.switch).controlSize(.small)
                        .fixedSize()
                }
            }
        }.panel().disabled(model.busy)
        HStack(spacing: 10) {
            Button(model.t("离线预演"), systemImage: "doc.text.magnifyingglass") { model.inspect() }.disabled(
                !model.imageReady)
            if !model.supportsFlash {
                Text(model.t("仅按系列参考布局分析地址，暂不支持在线烧录。")).foregroundStyle(.secondary)
            } else {
                Button(model.t("在线预演…")) { model.confirmation = .live }.disabled(!model.canConnect || model.plan == nil)
                Button(model.t("校验…"), systemImage: "checkmark.shield") { model.confirmation = .verify }.disabled(
                    !model.canConnect || !model.imageReady)
                Button(model.t("全部备份…"), systemImage: "externaldrive") { model.confirmation = .backup }.disabled(
                    !model.canConnect)
                Spacer()
                Button(model.t("烧录固件…"), systemImage: "bolt.fill") { model.confirmation = .program }
                    .primaryAction().disabled(!model.canConnect || model.plan == nil)
            }
        }.padding(13).disabled(model.busy)
        if model.supportsFlash, let monitor = model.monitor, monitor.device == model.device {
            SectorErase(banks: monitor.banks).id(model.device)
        }
        if let progress = model.progress {
            VStack(alignment: .leading, spacing: 12) {
                HStack {
                    Heading(model.t(progress.label), "bolt.horizontal")
                    Text(progress.detail).lineLimit(1).truncationMode(.middle).foregroundStyle(.secondary)
                    Spacer()
                    if let speed = progress.bytesPerSecond { Text("\(bytes(speed))/s").monospacedDigit() }
                    if progress.total > 0 {
                        Text(
                            "\(bytes(progress.done)) / \(bytes(progress.total))   \(progress.done * 100 / progress.total)%"
                        ).monospacedDigit()
                    }
                }
                if progress.total > 0 {
                    ProgressView(value: Double(progress.done), total: Double(progress.total))
                } else {
                    ProgressView().progressViewStyle(.linear)
                }
            }.panel()
        }
        if let plan = model.plan {
            VStack(alignment: .leading, spacing: 16) {
                HStack {
                    Heading(plan.mode == "offline" ? model.t("离线预演") : model.t("在线结果"), "square.stack.3d.up")
                    Spacer()
                    if plan.verified == true { StatusDot(text: model.t("校验通过"), color: .green) }
                    if let seconds = plan.seconds { Text(String(format: "%.2f s", seconds)).monospacedDigit() }
                }
                HStack {
                    Metric(model.t("固件有效数据"), bytes(plan.imageBytes))
                    Metric(model.referenceLayout ? model.t("参考 PFlash 容量") : model.t("PFlash 容量"), bytes(plan.capacityBytes))
                    Metric(model.t("涉及扇区"), "\(plan.touched.count)")
                    if model.supportsFlash { Metric(model.t("写入计划"), plan.writeBytes.map(bytes) ?? "—") }
                }
                SectorBars()
                Text(model.t("涉及  %@", plan.touched.joined(separator: model.t.separator))).textSelection(.enabled)
                if let erase = plan.erase {
                    Text(model.t("擦除  %@", erase.isEmpty ? model.t("无需擦除") : erase.joined(separator: model.t.separator)))
                        .textSelection(.enabled)
                } else if plan.mode == "offline" && model.supportsFlash {
                    Text(model.t("蓝色标出固件涉及的扇区。实际擦除与写入量需在线预演确认。")).foregroundStyle(.secondary)
                }
                DisclosureGroup(
                    model.t(plan.imagePages == nil ? "镜像地址范围 (%@)" : "镜像页地址范围 (%@)", String(plan.ranges.count))
                ) {
                    ScrollView {
                        Text(plan.ranges.map { $0.joined(separator: "  →  ") }.joined(separator: "\n"))
                            .monospaced().textSelection(.enabled).frame(maxWidth: .infinity, alignment: .leading)
                    }.frame(maxHeight: 140)
                }
            }.panel()
        } else if model.supportsFlash {
            Text(model.t("离线预演无需连接。在线操作会暂停应用核，烧录前会自动备份涉及的扇区。")).foregroundStyle(.secondary)
        }
        if model.latestBackup != nil || !model.logs.isEmpty {
            VStack(alignment: .leading, spacing: 12) {
                HStack {
                    Heading(model.t("操作记录"), "list.bullet.rectangle")
                    Spacer()
                    if let backup = model.latestBackup {
                        Button(model.t("打开最近备份"), systemImage: "folder") { NSWorkspace.shared.open(backup) }
                    }
                }
                if !model.logs.isEmpty {
                    Console(text: model.logs.joined(separator: "\n"), placeholder: "", height: 150)
                }
            }.panel()
        }
    }
}

private struct SectorErase: View {
    @Environment(Workspace.self) private var model
    let banks: [Monitor.Bank]
    @ViewState private var bankName = ""
    @ViewState private var index = -1
    @ViewState private var confirming = false

    var body: some View {
        DisclosureGroup(model.t("单扇区擦除")) {
            VStack(alignment: .leading, spacing: 12) {
                let bank = banks.first(where: { $0.name == bankName })
                HStack {
                    Picker("Bank", selection: $bankName) {
                        Text(model.t("请选择")).tag("")
                        ForEach(banks, id: \.name) { Text($0.name).tag($0.name) }
                    }.frame(width: 160).onChange(of: bankName) { index = -1 }
                    if let bank {
                        Picker(model.t("扇区"), selection: $index) {
                            Text(model.t("请选择")).tag(-1)
                            ForEach(bank.logical.indices, id: \.self) { i in
                                Text("S\(i) · \(bytes(bank.logical[i]))").tag(i)
                                    .disabled(i == 0 && bank.name == banks.first?.name)
                            }
                        }.frame(width: 215)
                    }
                }
                if let bank, bank.logical.indices.contains(index), let base = UInt32(bank.base.dropFirst(2), radix: 16) {
                    let start = base + UInt32(bank.logical.prefix(index).reduce(0, +))
                    let range = String(format: "0x%08X – 0x%08X", start, start + UInt32(bank.logical[index]) - 1)
                    HStack {
                        Text(range).monospaced().font(.caption)
                        Spacer()
                        Button(model.t("备份并擦除…"), role: .destructive) { confirming = true }
                            .disabled(!model.canConnect || (index == 0 && bank.name == banks.first?.name))
                            .alert(model.t("擦除 %@ %@？", model.device, "\(bank.name):S\(index)"), isPresented: $confirming)
                        {
                            Button(model.t("取消"), role: .cancel) {}
                            Button(model.t("备份并擦除"), role: .destructive) {
                                model.eraseSector(bank: bank.name, index: index)
                            }
                        } message: {
                            Text(range + "\n" + model.t("首次连接会复位，随后暂停应用核。将备份并清空整个扇区，可能导致程序无法启动。请断开执行器电源和 GDB。"))
                        }
                    }
                }
            }.padding(.top, 8)
        }.disabled(model.busy).panel()
    }
}
