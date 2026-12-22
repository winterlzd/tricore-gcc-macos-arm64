import SwiftUI

struct FlashView: View {
    @Environment(Workspace.self) private var model
    @ViewState private var dragging = false
    @ViewState private var settings = false

    var body: some View {
        @Bindable var model = model
        VStack(alignment: .leading, spacing: 16) {
            HStack {
                Heading("固件镜像", "doc.badge.gearshape")
                Spacer()
                StatusDot(text: model.connection, color: model.connectionColor)
                if model.buildOnly {
                    Text(model.device).fontWeight(.medium)
                } else {
                    Button(model.device, systemImage: "slider.horizontal.3") { settings = true }
                        .popover(isPresented: $settings) { TargetSettings() }
                }
            }
            HStack(spacing: 16) {
                Image(systemName: model.firmware == nil ? "square.and.arrow.down" : "doc.fill")
                    .font(.system(size: 27)).foregroundStyle(.blue)
                VStack(alignment: .leading, spacing: 5) {
                    Text(model.firmware?.lastPathComponent ?? "将固件拖到这里").font(.title3.weight(.medium)).lineLimit(1)
                    Text(model.firmware?.path ?? "ELF  ·  HEX  ·  BIN  ·  S19").lineLimit(1).truncationMode(.middle)
                        .foregroundStyle(.secondary).help(model.firmware?.path ?? "")
                }
                Spacer()
                Button("选择固件…") { model.pickFirmware() }.glassAction()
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
                    Text("BIN 起始地址")
                    TextField("例如 0xA0100000", text: $model.address)
                        .textFieldStyle(.roundedBorder).monospaced().frame(width: 185)
                        .onChange(of: model.address) { model.plan = nil }
                        .onSubmit { if model.imageReady { model.inspect() } }
                    Text("填写后请先离线预演。").foregroundStyle(.secondary)
                }
            }
            if !model.buildOnly {
                HStack {
                    Text("备份目录").foregroundStyle(.secondary)
                    Text(model.output.path).lineLimit(1).truncationMode(.middle).help(model.output.path)
                    Button("更改…") {
                        if let folder = pickURL("选择备份目录", directory: true) { model.backupFolder = folder }
                    }
                    Spacer()
                    Toggle("校验通过后复位运行", isOn: $model.afterReset).toggleStyle(.switch).controlSize(.small)
                }
            }
        }.panel().disabled(model.busy)
        HStack(spacing: 10) {
            Button("离线预演", systemImage: "doc.text.magnifyingglass") { model.inspect() }.disabled(!model.imageReady)
            if model.buildOnly {
                Text("仅按系列参考布局分析地址，不连接硬件。 ").foregroundStyle(.secondary)
            } else {
                Button("在线预演…") { model.confirmation = .live }.disabled(!model.canConnect || model.plan == nil)
                Button("校验…", systemImage: "checkmark.shield") { model.confirmation = .verify }.disabled(
                    !model.canConnect || !model.imageReady)
                Button("全部备份…", systemImage: "externaldrive") { model.confirmation = .backup }.disabled(
                    !model.canConnect)
                Spacer()
                Button("烧录固件…", systemImage: "bolt.fill") { model.confirmation = .program }
                    .primaryAction().disabled(!model.canConnect || model.plan == nil)
            }
        }.padding(13).glassBar().disabled(model.busy)
        if let progress = model.progress {
            VStack(alignment: .leading, spacing: 12) {
                HStack {
                    Heading(progress.label, "bolt.horizontal")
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
                    Heading(plan.mode == "offline" ? "离线预演" : "在线结果", "square.stack.3d.up")
                    Spacer()
                    if plan.verified == true { StatusDot(text: "校验通过", color: .green) }
                    if let seconds = plan.seconds { Text(String(format: "%.2f s", seconds)).monospacedDigit() }
                }
                HStack {
                    Metric("固件有效数据", bytes(plan.imageBytes))
                    Metric(model.buildOnly ? "参考 PFlash 容量" : "PFlash 容量", bytes(plan.capacityBytes))
                    Metric("涉及扇区", "\(plan.touched.count)")
                    if !model.buildOnly { Metric("写入计划", plan.writeBytes.map(bytes) ?? "—") }
                }
                SectorBars()
                Text("涉及  \(plan.touched.joined(separator: "、"))").textSelection(.enabled)
                if let erase = plan.erase {
                    Text("擦除  \(erase.isEmpty ? "无需擦除" : erase.joined(separator: "、"))").textSelection(.enabled)
                } else if plan.mode == "offline" && !model.buildOnly {
                    Text("蓝色标出固件涉及的扇区。实际擦除与写入量需在线预演确认。").foregroundStyle(.secondary)
                }
                DisclosureGroup("\(model.buildOnly ? "镜像" : "镜像页")地址范围 (\(plan.ranges.count))") {
                    ScrollView {
                        Text(plan.ranges.map { $0.joined(separator: "  →  ") }.joined(separator: "\n"))
                            .monospaced().textSelection(.enabled).frame(maxWidth: .infinity, alignment: .leading)
                    }.frame(maxHeight: 140)
                }
            }.panel()
        } else if !model.buildOnly {
            Text("离线预演无需连接。在线操作会暂停双核，烧录前会自动备份涉及的扇区。").foregroundStyle(.secondary)
        }
        if model.latestBackup != nil || !model.logs.isEmpty {
            VStack(alignment: .leading, spacing: 12) {
                HStack {
                    Heading("操作记录", "list.bullet.rectangle")
                    Spacer()
                    if let backup = model.latestBackup {
                        Button("打开最近备份", systemImage: "folder") { NSWorkspace.shared.open(backup) }
                    }
                }
                if !model.logs.isEmpty {
                    Console(text: model.logs.joined(separator: "\n"), placeholder: "", height: 150)
                }
            }.panel()
        }
    }
}
