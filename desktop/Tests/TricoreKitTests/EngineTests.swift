import SwiftUI
import Testing

@testable import TricoreKit

@Test @MainActor func toolchainDownload() throws {
    let decoder = JSONDecoder()
    decoder.keyDecodingStrategy = .convertFromSnakeCase
    let json = #"{"phase":"package","stage":"download","detail":"aurix-sdk.tar.gz","done":256,"total":1024,"bytes_per_second":4096}"#
    guard case .package(let item) = try decoder.decode(Update.self, from: Data(json.utf8)) else {
        Issue.record("Expected SDK download progress")
        return
    }
    #expect(item.fraction == 0.25 && item.bytesPerSecond == 4096)
    let model = Workspace()
    model.requestSetup()
    #expect(model.showingSetup && !model.busy)
    model.deferSetup()
    #expect(!model.showingSetup)
}

@Test @MainActor func offlineProgressAndPlan() async throws {
    let folder = FileManager.default.temporaryDirectory.appending(path: "固件 \(UUID())", directoryHint: .isDirectory)
    try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
    defer { try? FileManager.default.removeItem(at: folder) }
    let file = folder.appending(path: "test image.bin")
    try Data(repeating: 42, count: 1234).write(to: file)
    let engine = Engine()
    let result = try await engine.run(
        FlashReport.self, ["flash", file.path, "--address", "0xA0100000", "--dry-run"], in: folder)
    #expect(result.mode == "offline")
    #expect(result.touched == ["PF1:S0"])
    #expect(result.capacityBytes == 2_621_440)
    #expect(result.imageBytes == 1234)
    do {
        _ = try await engine.run(FlashReport.self, ["flash", file.path, "--dry-run"], in: folder)
        Issue.record("Expected missing BIN address rejection")
    } catch { #expect(error.localizedDescription.contains("--address")) }
}

@Test func progressDecoding() throws {
    let json = #"{"phase":"write","done":32,"total":256,"image_bytes":5,"capacity_bytes":2621440,"detail":"PF1:S0"}"#
    let decoder = JSONDecoder()
    decoder.keyDecodingStrategy = .convertFromSnakeCase
    let update = try decoder.decode(Update.self, from: Data(json.utf8))
    guard case .flash(let event) = update else {
        Issue.record("Expected flash progress")
        return
    }
    #expect(event.label == "写入并读回")
    #expect(event.done == 32 && event.total == 256)
    #expect(event.capacityBytes == 2_621_440 && event.imageBytes == 5)
}

@Test func problemLocation() throws {
    let issue = try #require(
        BuildIssue(index: 5, log: "/tmp/test dir/src/main.c:39:2: error: unknown type", root: .homeDirectory))
    #expect(issue.file.lastPathComponent == "main.c")
    #expect(issue.line == "39")
}

@Test @MainActor func statusAndTools() async throws {
    let engine = Engine()
    let tools = try await engine.run(Tools.self, ["doctor"])
    #expect(tools.boards["tc264"]?.adapter == "miniwiggler-v3")
    #expect(tools.boards["longqiu-tc387"]?.examples?.contains("uart") == true)
    #expect(tools.boards["tc22x"]?.examples?.contains("multicore") == false)
    let status = try await engine.run(Monitor.self, ["status", "--device", "TC264D"])
    #expect(status.peripherals?.contains("ASCLIN2_FRAMECON") == true)
    #expect(status.cores.count == 2)
    #expect(status.banks.map(\.size) == [1_048_576, 1_572_864])
    #expect(status.device == "TC264D")
}

@Test @MainActor func debugSnapshots() throws {
    let model = Workspace()
    model.registers = ["pc": "0x80000000"]
    model.changedRegisters = ["pc"]
    model.watches = ["gain"]
    model.watchValues = ["gain": "1.5"]
    model.debugText = "CPU0"
    model.debugCore = 1
    #expect(model.debugCore == 1 && model.registers.isEmpty && model.changedRegisters.isEmpty)
    #expect(model.watches == ["gain"] && model.watchValues.isEmpty && model.debugText.isEmpty)
    let decoder = JSONDecoder()
    let bytes = #"{"address":"0x70000000","data":"41 42 00 ff 61"}"#
    let memory = try decoder.decode(DebugResult.self, from: Data(bytes.utf8))
    #expect(memory.text.hasPrefix("0x70000000   41 42 00 ff 61") && memory.text.hasSuffix("AB..a"))
    let data = #"{"register":"P20_OUT","value":"0x00000200","fields":{"P10":0,"P9":1}}"#
    let fields = try decoder.decode(DebugResult.self, from: Data(data.utf8))
    #expect(fields.text.hasSuffix("P9 = 1\nP10 = 0"))
}

@Test @MainActor func familyProjectTargets() async throws {
    let model = Workspace()
    let tools = try await model.engine.run(Tools.self, ["doctor"])
    model.tools = tools
    let folder = FileManager.default.temporaryDirectory.appending(path: UUID().uuidString, directoryHint: .isDirectory)
    try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
    defer { try? FileManager.default.removeItem(at: folder) }
    try Data().write(to: folder.appending(path: "CMakeLists.txt"))
    let image = folder.appending(path: "test.bin")
    try Data(repeating: 1, count: 128).write(to: image)
    for (key, board) in tools.boards {
        #expect(tools.devices.contains(board.device))
        #expect(tools.flashDevices.contains(board.device))
        guard board.cpu != nil else { continue }
        try JSONEncoder().encode(["board": key]).write(to: folder.appending(path: "aurix.json"))
        model.project = try Project(folder)
        model.device = board.device
        await model.refresh()
        let monitor = try #require(model.monitor)
        #expect(monitor.device == board.device)
        #expect(model.supportsDebug && model.supportsFlash && model.referenceLayout)
        #expect(model.experimental == (board.device != "TC387"))
        #expect(!monitor.cores.isEmpty)
        if board.device == "TC375" { #expect(monitor.cores.count == 3) }
        model.configure(device: "TC264DA", adapter: "seekfree")
        #expect(!model.busy && model.device == board.device)
        let report = try await model.engine.run(
            FlashReport.self,
            ["flash", image.path, "--address", "0x80000000", "--dry-run"] + model.targetArgs, in: folder)
        #expect(report.device == board.device && report.capacityBytes == monitor.capacity)
        #expect(report.ranges == [["0xa0000000", "0xa0000080"]])
        #expect(report.imagePages == nil && report.writeBytes == nil)
    }
}
