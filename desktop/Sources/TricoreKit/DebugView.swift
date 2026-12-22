import SwiftUI

struct DebugView: View {
    @Environment(Workspace.self) private var model
    @ViewState private var address = "0x70000000"
    @ViewState private var length = "64"
    @ViewState private var symbol = "main"
    @ViewState private var settings = false
    @ViewState private var section = 0

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            HStack {
                Heading("\(model.device) · \(model.adapter)", "cpu")
                StatusDot(text: model.connection, color: model.connectionColor)
                Spacer()
                ConnectionButtons()
                Button("目标设置", systemImage: "slider.horizontal.3") { settings = true }
                    .glassAction().popover(isPresented: $settings) { TargetSettings() }
            }.disabled(model.busy)
            HStack(spacing: 14) {
                Text("CPU0").bold()
                CoreState(index: 0)
                Divider().frame(height: 14)
                Text("CPU1").bold()
                CoreState(index: 1)
                Spacer()
                if model.attached {
                    Text("GDB   127.0.0.1:3333").monospaced().textSelection(.enabled)
                } else {
                    Text("连接后可调试 CPU0").foregroundStyle(.secondary)
                }
            }
        }.panel()
        HStack(spacing: 10) {
            Text("CPU0").fontWeight(.semibold).padding(.trailing, 5)
            Button("暂停", systemImage: "pause.fill") { model.debug("暂停", ["halt"]) }
            Button("继续", systemImage: "play.fill") { model.debug("继续", ["continue"]) }
            Button("单步", systemImage: "forward.end.fill") { model.debug("单步", ["step"]) }
            Spacer()
            Menu("芯片复位") {
                Button("复位并暂停…") { model.confirmation = .resetHalt }
                Button("复位并运行…") { model.confirmation = .reset }
            }.fixedSize()
        }.padding(15).glassBar().disabled(!model.attached || model.busy)
        VStack(alignment: .leading, spacing: 16) {
            Picker("调试功能", selection: $section) {
                Text("寄存器").tag(0)
                Text("内存").tag(1)
                Text("符号与断点").tag(2)
                Text("异常分析").tag(3)
            }.pickerStyle(.segmented).labelsHidden().frame(maxWidth: 500)
            switch section {
            case 0:
                HStack {
                    Button("读取寄存器", systemImage: "arrow.clockwise") { model.debug("读取寄存器", ["regs"]) }
                        .disabled(!model.attached || model.busy)
                    Text("先暂停 CPU0，再读取寄存器快照。").foregroundStyle(.secondary)
                }
                if !model.registers.isEmpty {
                    LazyVGrid(columns: [GridItem(.adaptive(minimum: 155))], spacing: 6) {
                        ForEach(
                            model.registers.keys.sorted { $0.localizedStandardCompare($1) == .orderedAscending },
                            id: \.self
                        ) { name in
                            HStack {
                                Text(name.uppercased()).foregroundStyle(.secondary)
                                Spacer()
                                Text(model.registers[name] ?? "").textSelection(.enabled)
                            }.font(.system(size: 12, design: .monospaced)).padding(8)
                                .background(
                                    model.changedRegisters.contains(name)
                                        ? Color.orange.opacity(0.22) : Color.primary.opacity(0.04),
                                    in: .rect(cornerRadius: 7))
                        }
                    }
                }
            case 1:
                HStack {
                    Text("地址")
                    TextField("0x70000000", text: $address).monospaced().frame(width: 155)
                    Text("长度（1–4096 B）")
                    TextField("64", text: $length).monospaced().frame(width: 80)
                    Button("读取内存") { model.debug("读取内存", ["read", address, length]) }
                        .disabled(
                            !model.attached || model.busy || address.isEmpty || !(1...4096).contains(Int(length) ?? 0))
                }.textFieldStyle(.roundedBorder)
            case 2:
                HStack {
                    Button("选择 ELF…") {
                        if let file = pickURL("选择调试符号文件", directory: false, types: ["elf"]) { model.debugELF = file }
                    }.disabled(model.busy)
                    Text(model.debugELF?.path ?? "请选择与芯片程序匹配的 ELF")
                        .lineLimit(1).truncationMode(.middle).foregroundStyle(.secondary)
                }
                let elf = ["--elf", model.debugELF?.path ?? ""]
                HStack {
                    TextField("符号名", text: $symbol).monospaced().textFieldStyle(.roundedBorder).frame(maxWidth: 215)
                    Group {
                        Menu("硬件断点") {
                            Button("设置断点") { model.debug("设置硬件断点", ["break", symbol] + elf) }
                            Button("移除断点") { model.debug("移除硬件断点", ["unbreak", symbol] + elf) }
                        }.fixedSize()
                        Menu("写观察点") {
                            Button("设置观察点") { model.debug("设置写观察点", ["watch", symbol] + elf) }
                            Button("移除观察点") { model.debug("移除写观察点", ["unwatch", symbol] + elf) }
                        }.fixedSize()
                        Button("读取变量") { model.debug(symbol, ["variable", symbol] + elf) }
                    }.disabled(symbol.isEmpty)
                    Button("调用栈") { model.debug("调用栈", ["backtrace"] + elf) }
                }.disabled(!model.attached || model.busy || model.debugELF == nil)
                Text("调用栈通过 GDB 读取，会暂停 CPU0。变量以原始字节显示。").foregroundStyle(.secondary)
            default:
                HStack {
                    Button("读取 Trap 状态") { model.debug("Trap", ["trap"]) }
                    Button("读取复位原因") { model.debug("复位原因", ["reset-reason"]) }
                }.disabled(!model.attached || model.busy)
            }
        }.panel()
        VStack(alignment: .leading, spacing: 12) {
            HStack {
                Heading("调试输出", "terminal")
                Spacer()
                Button("清空") { model.debugText = "" }.disabled(model.debugText.isEmpty)
            }
            Console(text: model.debugText, placeholder: "读取结果和执行状态会显示在这里。", height: 195)
        }.panel()
    }
}
