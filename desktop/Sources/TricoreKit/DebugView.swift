import SwiftUI

struct DebugView: View {
    @Environment(Workspace.self) private var model
    @ViewState private var address = "0x70000000"
    @ViewState private var length = "64"
    @ViewState private var symbol = "main"
    @ViewState private var settings = false
    @ViewState private var section = 0
    @ViewState private var expression = ""
    @ViewState private var location = "main"
    @ViewState private var peripheral = "ASCLIN0_FRAMECON"

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            HStack {
                Heading("\(model.device) · \(model.adapter)", "cpu")
                ConnectionStatus()
                Spacer()
            }
            HStack {
                ConnectionButtons()
                Button(model.t("目标设置"), systemImage: "slider.horizontal.3") { settings = true }
                    .glassAction().popover(isPresented: $settings) { TargetSettings() }
            }.disabled(model.busy)
            if model.experimental {
                Label(model.t("实验性调试，尚未实板验证。连接时校验芯片系列和 CPU ID，具体料号请自行核对。"), systemImage: "info.circle")
                    .foregroundStyle(.secondary)
            }
            LazyVGrid(columns: [GridItem(.adaptive(minimum: 165), alignment: .leading)], alignment: .leading, spacing: 10)
            {
                ForEach(Array((model.monitor?.cores ?? []).enumerated()), id: \.offset) { index, core in
                    HStack {
                        Text(core.name).bold()
                        CoreState(index: index)
                    }
                }
            }
            HStack {
                if model.attached {
                    Text(verbatim: "GDB   127.0.0.1:\(3333 + model.debugCore)").monospaced().textSelection(.enabled)
                } else {
                    Text(model.t("连接后可选择调试核")).foregroundStyle(.secondary)
                }
            }
        }.panel()
        HStack(spacing: 10) {
            Picker(model.t("调试核"), selection: Binding(get: { model.debugCore }, set: model.selectCore)) {
                ForEach(0..<max(1, model.monitor?.cores.count ?? 0), id: \.self) { Text("CPU\($0)").tag($0) }
            }.labelsHidden().fixedSize()
            Button(model.t("暂停"), systemImage: "pause.fill") { model.debug("暂停", ["halt"]) }
            Button(model.t("继续"), systemImage: "play.fill") { model.debug("继续", ["continue"]) }
            Button(model.t("单步"), systemImage: "forward.end.fill") { model.debug("单步", ["step"]) }
            Spacer()
            Menu(model.t("芯片复位")) {
                Button(model.t("复位并暂停…")) { model.confirmation = .resetHalt }
                Button(model.t("复位并运行…")) { model.confirmation = .reset }
            }.fixedSize()
        }.padding(15).disabled(!model.attached || model.busy)
        VStack(alignment: .leading, spacing: 16) {
            Picker(model.t("调试功能"), selection: $section) {
                Text(model.t("寄存器")).tag(0)
                Text(model.t("内存")).tag(1)
                Text(model.t("符号与断点")).tag(2)
                Text(model.t("异常分析")).tag(3)
                Text("Watch").tag(4)
                Text(model.t("外设")).tag(5)
                Text(model.t("反汇编")).tag(6)
            }.pickerStyle(.segmented).labelsHidden()
            if [2, 4, 6].contains(section) { elfPicker }
            switch section {
            case 0:
                HStack {
                    Button(model.t("读取寄存器"), systemImage: "arrow.clockwise") { model.debug("读取寄存器", ["regs"]) }
                        .disabled(!model.attached || model.busy)
                    Text(model.t("请先暂停所选内核。")).foregroundStyle(.secondary)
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
                    Text(model.t("地址"))
                    TextField("0x70000000", text: $address).monospaced().frame(width: 155)
                    Text(model.t("长度（1–4096 B）"))
                    TextField("64", text: $length).monospaced().frame(width: 80)
                    Button(model.t("读取内存")) { model.debug("读取内存", ["read", address, length]) }
                        .disabled(
                            !model.attached || model.busy || address.isEmpty || !(1...4096).contains(Int(length) ?? 0))
                }.textFieldStyle(.roundedBorder)
            case 2:
                let elf = ["--elf", model.debugELF?.path ?? ""]
                TextField(model.t("符号名"), text: $symbol).monospaced().textFieldStyle(.roundedBorder)
                    .frame(maxWidth: 340).disabled(!model.attached || model.busy || model.debugELF == nil)
                HStack {
                    Group {
                        Menu(model.t("硬件断点")) {
                            Button(model.t("设置断点")) { model.debug("设置硬件断点", ["break", symbol] + elf) }
                            Button(model.t("移除断点")) { model.debug("移除硬件断点", ["unbreak", symbol] + elf) }
                        }.fixedSize()
                        Menu(model.t("写观察点")) {
                            Button(model.t("设置观察点")) { model.debug("设置写观察点", ["watch", symbol] + elf) }
                            Button(model.t("移除观察点")) { model.debug("移除写观察点", ["unwatch", symbol] + elf) }
                        }.fixedSize()
                        Button(model.t("读取变量")) { model.debug(symbol, ["variable", symbol] + elf) }
                    }.disabled(symbol.isEmpty)
                    Button(model.t("调用栈")) { model.debug("调用栈", ["backtrace"] + elf) }
                }.disabled(!model.attached || model.busy || model.debugELF == nil)
                Text(model.t("GDB 会暂停所选内核，请先断开外部 GDB。")).foregroundStyle(.secondary)
            case 4: watchPanel
            case 5:
                HStack {
                    Picker(model.t("外设寄存器"), selection: $peripheral) {
                        ForEach(model.monitor?.peripherals ?? [peripheral], id: \.self) {
                            Text(verbatim: $0).tag($0)
                        }
                    }.fixedSize().onChange(of: model.device) { peripheral = "ASCLIN0_FRAMECON" }
                    Button(model.t("读取寄存器")) { model.debug(peripheral, ["peripheral", peripheral]) }
                        .disabled(!model.attached || model.busy)
                }
            case 6:
                HStack {
                    TextField(model.t("函数名或十六进制地址"), text: $location).monospaced().textFieldStyle(.roundedBorder)
                    if let pc = model.registers["pc"] {
                        Button("PC") { location = pc; model.disassemble(pc) }
                    }
                    Button(model.t("反汇编")) { model.disassemble(location) }.disabled(location.isEmpty)
                }.disabled(model.debugELF == nil || model.busy)
                ScrollView([.horizontal, .vertical]) {
                    Text(verbatim: model.assembly).font(.system(size: 12, design: .monospaced)).textSelection(.enabled)
                }.frame(maxWidth: .infinity, minHeight: 210, maxHeight: 340, alignment: .topLeading)
            default:
                HStack {
                    Button(model.device == "TC4Dx" ? model.t("读取 Trap 状态（HRA）") : model.t("读取 Trap 状态")) {
                        model.debug("Trap", ["trap"])
                    }
                    Button(model.t("读取复位原因")) { model.debug("复位原因", ["reset-reason"]) }
                }.disabled(!model.attached || model.busy)
            }
        }.panel()
        VStack(alignment: .leading, spacing: 12) {
            HStack {
                Heading(model.t("调试输出"), "terminal")
                Spacer()
                Button(model.t("清空")) { model.debugText = "" }.disabled(model.debugText.isEmpty)
            }
            Console(text: model.debugText, placeholder: model.t("读取结果和执行状态会显示在这里。"), height: 195)
        }.panel()
    }

    private var elfPicker: some View {
        HStack {
            Button(model.t("选择 ELF…")) {
                if let file = pickURL(model.t("选择调试符号文件"), directory: false, types: ["elf"]) {
                    model.debugELF = file
                }
            }.disabled(model.busy)
            Text(model.debugELF?.path ?? model.t("请选择与芯片程序匹配的 ELF"))
                .lineLimit(1).truncationMode(.middle).foregroundStyle(.secondary)
        }
    }

    @ViewBuilder private var watchPanel: some View {
        let value = expression.trimmingCharacters(in: .whitespaces)
        HStack {
            TextField("heartbeat[0] + 1", text: $expression).monospaced().textFieldStyle(.roundedBorder)
            Button(model.t("添加"), systemImage: "plus") {
                model.watches.append(value)
                expression = ""
            }.disabled(model.busy || value.isEmpty || model.watches.contains(value))
            Button(model.t("刷新"), systemImage: "arrow.clockwise") { model.refreshWatches() }
                .disabled(model.busy || !model.attached || model.debugELF == nil || model.watches.isEmpty)
        }
        ForEach(model.watches, id: \.self) { item in
            HStack {
                Text(verbatim: item).bold()
                Spacer()
                Text(verbatim: model.watchValues[item] ?? "—").textSelection(.enabled)
                Button(model.t("移除"), systemImage: "minus.circle") {
                    model.watches.removeAll { $0 == item }
                    model.watchValues[item] = nil
                }.labelStyle(.iconOnly).disabled(model.busy)
            }.monospaced()
        }
        Text(model.t("GDB 会暂停所选内核，请先断开外部 GDB。")).foregroundStyle(.secondary)
    }
}
