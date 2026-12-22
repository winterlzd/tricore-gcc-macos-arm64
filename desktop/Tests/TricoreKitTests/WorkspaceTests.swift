import Foundation
import Testing

@testable import TricoreKit

@Test @MainActor func devicePreemption() throws {
    let model = Workspace()
    model.device = "TC387"
    model.tools = Tools(tools: [:], devices: [model.device], flashDevices: [model.device],
                        experimentalDevices: [], boards: [:], profiles: [:])
    func reading(_ service: String) throws -> Monitor {
        let json = """
            {"device":"TC387","adapter":"miniwiggler-v3","banks":[],"cores":[],"ram":{},
             "adapters":[{"usb":"058b:0043","name":"JDS"}],"daemon":\(service)}
            """
        return try JSONDecoder().decode(Monitor.self, from: Data(json.utf8))
    }
    model.monitor = try reading(#"{"running":false}"#)
    #expect(model.canConnect && model.blocker == nil)
    model.monitor = try reading("""
        {"running":true,"busy":true,"protocol":3,
         "blocker":{"id":"job","pid":101,"port":7290,"name":"Python"}}
        """)
    let original = try #require(model.blocker)
    #expect(model.connection == "设备忙" && !model.canConnect)
    model.monitor = try reading("""
        {"running":false,"blocker":{"id":"other","pid":102,"port":3336,"name":"openocd"}}
        """)
    #expect(model.connection == "端口占用" && !model.canConnect)
    #expect(model.blocker?.detail == "openocd（PID 102） · 端口 3336")
    model.preempt(original)
    #expect(model.error != nil && !model.busy)
    model.device = "TC375"
    #expect(model.blocker == nil)
}

@Test @MainActor func recentProjectLimit() throws {
    let suite = UUID().uuidString
    let defaults = try #require(UserDefaults(suiteName: suite))
    defer { defaults.removePersistentDomain(forName: suite) }
    let saved = (1...12).map { "/project-\($0)" }
    defaults.set(saved, forKey: "recentProjects")
    let model = Workspace(defaults: defaults)
    #expect(model.recent == Array(saved.prefix(10)))
    #expect(defaults.stringArray(forKey: "recentProjects") == model.recent)

    let root = FileManager.default.temporaryDirectory.appending(path: suite)
    try FileManager.default.createDirectory(at: root, withIntermediateDirectories: false)
    defer { try? FileManager.default.removeItem(at: root) }
    try Data().write(to: root.appending(path: "CMakeLists.txt"))
    model.open(root)
    model.open(root)
    #expect(model.recent == [root.standardizedFileURL.path] + saved.prefix(9))
    #expect(Workspace(defaults: defaults).recent == model.recent)
}
