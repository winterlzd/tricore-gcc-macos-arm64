import SwiftUI

struct SerialView: View {
    @Environment(Workspace.self) private var model
    @Bindable var session: SerialSession

    private var t: Localizer { model.t }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack {
                Circle().fill(session.connected ? Color.green : Color.secondary).frame(width: 9, height: 9)
                Picker(t("串口"), selection: $session.path) {
                    if session.devices.isEmpty { Text(t("未检测到串口")).tag("") }
                    ForEach(session.devices, id: \.self) { Text(verbatim: $0).tag($0) }
                }.disabled(session.connected || session.devices.isEmpty)
                Button(t("刷新"), systemImage: "arrow.clockwise") { session.scan() }.labelStyle(.iconOnly)
                if session.connected {
                    Button(t("关闭串口"), systemImage: "stop.fill") { session.disconnect() }.glassAction()
                } else {
                    Button(t("打开串口"), systemImage: "cable.connector") { session.connect() }
                        .primaryAction().disabled(session.path.isEmpty)
                }
            }
            HStack(spacing: 16) {
                Picker(t("波特率"), selection: $session.baud) {
                    ForEach([1200, 2400, 4800, 9600, 19200, 38400, 57600, 115200, 230400, 460800, 921600], id: \.self) {
                        Text(String($0)).tag($0)
                    }
                }
                Picker(t("数据位"), selection: $session.bits) {
                    ForEach(5...8, id: \.self) { Text(String($0)).tag($0) }
                }
                Picker(t("校验位"), selection: $session.parity) {
                    ForEach(SerialParity.allCases, id: \.self) { Text(t($0.rawValue)).tag($0) }
                }
                Picker(t("停止位"), selection: $session.stops) { Text("1").tag(1); Text("2").tag(2) }
            }.disabled(session.connected)
            if let message = session.message {
                Label(t(message), systemImage: "exclamationmark.triangle").foregroundStyle(.orange)
            }
        }.panel().task {
            while !Task.isCancelled {
                if !session.connected { session.scan() }
                do { try await Task.sleep(for: .seconds(1)) } catch { return }
            }
        }
        terminal
        scope
    }

    private var terminal: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack {
                format("RX", $session.rx)
                Toggle(t("时间戳"), isOn: $session.timestamps)
                Spacer()
                Text(verbatim: "RX \(bytes(session.received))   TX \(bytes(session.sent))")
                    .font(.caption.monospacedDigit()).foregroundStyle(.secondary)
                Button(t("保存日志…"), systemImage: "square.and.arrow.down") {
                    let panel = NSSavePanel()
                    panel.nameFieldStringValue = "aurix-serial.log"
                    if panel.runModal() == .OK, let url = panel.url { session.save(to: url) }
                }.disabled(session.log.isEmpty)
                Button(t("清空")) { session.clear() }
            }
            Console(text: session.log, placeholder: t("打开串口后，收发记录会显示在这里。"), height: 155)
            if session.truncated { Text(t("日志超过 4 MiB，已移除最早的记录。")).foregroundStyle(.orange) }
            HStack {
                format("TX", $session.tx)
                TextField(session.tx == .ascii ? "ASCII" : "AA 01 FF", text: $session.input)
                    .monospaced().textFieldStyle(.roundedBorder)
                    .onSubmit { if session.connected { session.send(session.input, newline: session.newline) } }
                if session.tx == .ascii { Toggle("CRLF", isOn: $session.newline) }
                Button(t("发送"), systemImage: "paperplane.fill") { session.send(session.input, newline: session.newline) }
                    .disabled(!session.connected || session.input.isEmpty)
            }
        }.panel()
    }

    private func format(_ label: String, _ binding: Binding<SerialFormat>) -> some View {
        Picker(label, selection: binding) {
            ForEach(SerialFormat.allCases, id: \.self) { Text($0.rawValue).tag($0) }
        }.pickerStyle(.segmented).fixedSize()
    }

    private var scope: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack {
                Heading(t("实时曲线"), "waveform.path.ecg")
                Spacer()
                Picker(t("协议"), selection: $session.mode) {
                    ForEach(ScopeMode.allCases, id: \.self) { Text(t($0.rawValue)).tag($0) }
                }.labelsHidden().pickerStyle(.segmented).fixedSize()
                Button(t(session.paused ? "继续" : "暂停")) { session.paused.toggle() }
            }
            ScopePlot(rows: session.samples, hint: session.mode == .text ? t("每行 1–8 个数值，用逗号或空格分隔。") : t("等待有效数据帧…"))
            Divider()
            HStack {
                Text(t("逐飞调参")).bold()
                Picker(t("通道"), selection: $session.channel) {
                    ForEach(1...8, id: \.self) { Text("CH\($0)").tag($0) }
                }.labelsHidden().fixedSize()
                TextField("Float32", text: $session.parameterText).textFieldStyle(.roundedBorder).frame(maxWidth: 130)
                Button(t("发送参数")) { session.parameter(channel: session.channel, value: session.parameterText) }
                    .disabled(!session.connected)
                Spacer()
                Text("55 20 · Float32 LE").font(.caption.monospaced()).foregroundStyle(.secondary)
            }
        }.panel()
    }
}

private struct ScopePlot: View {
    let rows: [[Double]]
    let hint: String
    private let colors: [Color] = [.blue, .orange, .green, .pink, .purple, .teal, .indigo, .brown]

    var body: some View {
        Canvas { context, size in
            let rect = CGRect(x: 68, y: 12, width: max(1, size.width - 80), height: size.height - 24)
            let values = rows.joined()
            let lo = values.min() ?? 0
            let hi = values.max() ?? 1
            let scale = max(1, abs(lo), abs(hi))
            let lower = lo / scale
            let upper = hi / scale
            let bottom = lower - (lower == upper ? 0.1 : 0)
            let top = upper + (lower == upper ? 0.1 : 0)
            for i in 0...4 {
                let y = rect.minY + rect.height * Double(i) / 4
                var grid = Path()
                grid.move(to: CGPoint(x: rect.minX, y: y))
                grid.addLine(to: CGPoint(x: rect.maxX, y: y))
                context.stroke(grid, with: .color(.secondary.opacity(0.22)), lineWidth: 0.75)
                let label = (top - (top - bottom) * Double(i) / 4) * scale
                context.draw(Text(String(format: "%.3g", label)).font(.caption2.monospacedDigit()).foregroundStyle(.secondary),
                             at: CGPoint(x: rect.minX - 8, y: y), anchor: .trailing)
            }
            for channel in colors.indices {
                var trace = Path()
                var drawing = false
                for (i, row) in rows.enumerated() {
                    guard channel < row.count else { drawing = false; continue }
                    let x = rect.minX + Double(i) * rect.width / Double(max(1, rows.count - 1))
                    let y = rect.minY + rect.height * (top - row[channel] / scale) / (top - bottom)
                    if drawing { trace.addLine(to: CGPoint(x: x, y: y)) }
                    else { trace.move(to: CGPoint(x: x, y: y)) }
                    drawing = true
                }
                context.stroke(trace, with: .color(colors[channel]), lineWidth: 1.5)
            }
        }.frame(height: 150).background(.primary.opacity(0.04), in: .rect(cornerRadius: 10))
            .overlay { if rows.isEmpty { Text(hint).foregroundStyle(.secondary) } }
        if let latest = rows.last {
            LazyVGrid(columns: [GridItem(.adaptive(minimum: 115), alignment: .leading)]) {
                ForEach(latest.indices, id: \.self) { i in
                    Text(verbatim: "CH\(i + 1)  " + String(format: "%.5g", latest[i]))
                        .font(.caption.monospaced()).foregroundStyle(colors[i])
                }
            }
        }
    }
}
