import Darwin
import Foundation
import Testing

@testable import TricoreKit

@Test func serialCodec() throws {
    #expect(try SerialFormat.hex.encode("AA 01\nff") == [170, 1, 255])
    #expect(SerialFormat.hex.render([0, 254]) == "00 FE")
    #expect(throws: EngineError.self) { try SerialFormat.hex.encode("0 1A") }
    #expect(throws: EngineError.self) { try SerialFormat.hex.encode("0G") }
    #expect(throws: EngineError.self) { try SerialFormat.hex.encode("AB ＦＦ") }
    #expect(throws: EngineError.self) { try SerialFormat.ascii.encode("测") }
    #expect(try ScopeDecoder.parameter(channel: 1, value: 1) == [85, 32, 1, 53, 0, 0, 128, 63])
    #expect(throws: EngineError.self) { try ScopeDecoder.parameter(channel: 0, value: 1) }
    #expect(throws: EngineError.self) { try ScopeDecoder.parameter(channel: 2, value: .nan) }
}

@Test func fragmentedFrames() {
    var legacy = ScopeDecoder(.legacy)
    let packet: [UInt8] = [255, 255, 12, 0, 212, 254, 255, 127, 88, 220]
    #expect(legacy.feed([1, 2, 3] + packet.dropLast()).isEmpty)
    #expect(legacy.feed([220]) == [[-1, 12, -300, 32767]])
    var detector = ScopeDecoder(.detector)
    let good: [UInt8] = [170, 18, 167, 12, 0, 0, 192, 63, 0, 0, 32, 192]
    var bad = good
    bad[2] = 0
    #expect(detector.feed([170, 255] + bad + good.prefix(6)).isEmpty)
    #expect(detector.feed(good.suffix(6) + good) == [[1.5, -2.5], [1.5, -2.5]])
    var text = ScopeDecoder(.text)
    #expect(text.feed(Array("x=1,".utf8)).isEmpty)
    #expect(text.feed(Array("y=-2.5\r\nNaN\n3 4\n".utf8)) == [[1, -2.5], [3, 4]])
    #expect(text.feed([UInt8](repeating: 49, count: 1025) + [10, 50, 10]) == [[2]])
}

@Test @MainActor func serialHotplug() {
    let session = SerialSession()
    session.scan(["/dev/cu.Bluetooth-Incoming-Port"])
    session.scan(["/dev/cu.Bluetooth-Incoming-Port", "/dev/cu.usbserial-A"])
    #expect(session.path == "/dev/cu.usbserial-A")
    session.scan([])
    #expect(session.path.isEmpty)
}

@Test @MainActor func serialPseudoTerminal() async throws {
    var master: Int32 = -1
    var slave: Int32 = -1
    var path = [CChar](repeating: 0, count: 256)
    try #require(openpty(&master, &slave, &path, nil, nil) == 0)
    defer { close(master); close(slave) }
    try #require(fcntl(master, F_SETFL, O_NONBLOCK) == 0)
    let name = String(decoding: path.prefix { $0 != 0 }.map { UInt8(bitPattern: $0) }, as: UTF8.self)
    let session = SerialSession()
    session.scan([name])
    session.connect()
    defer { session.disconnect() }
    try #require(session.connected)
    session.send("hello", newline: true)
    let input = Array("1,2\r\n".utf8)
    try #require(input.withUnsafeBytes { Darwin.write(master, $0.baseAddress, $0.count) } == input.count)
    for _ in 0..<30 {
        if session.received == input.count && session.sent == 7 { break }
        try await Task.sleep(for: .milliseconds(10))
    }
    var output = [UInt8](repeating: 0, count: 7)
    #expect(Darwin.read(master, &output, 7) == 7)
    #expect(output == Array("hello\r\n".utf8))
    #expect(session.samples == [[1, 2]])
    let file = FileManager.default.temporaryDirectory.appending(path: UUID().uuidString)
    defer { try? FileManager.default.removeItem(at: file) }
    session.save(to: file)
    let log = try String(contentsOf: file, encoding: .utf8)
    #expect(log.contains("] RX  1,2") && log.contains("] TX  hello"))
    session.scan([])
    #expect(!session.connected && session.message != nil)
}
