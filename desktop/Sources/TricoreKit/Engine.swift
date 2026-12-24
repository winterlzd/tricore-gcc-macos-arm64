import Foundation

struct EngineError: LocalizedError {
    let message: String
    init(_ message: String) { self.message = message }
    var errorDescription: String? { message }
}

struct FlashProgress: Decodable {
    let phase: String
    let done, total, imageBytes, capacityBytes: Int
    let bytesPerSecond: Int?
    let detail: String
    var label: String {
        switch phase {
        case "halt": "暂停应用核"
        case "scan": "扫描扇区 · 1/2"
        case "rescan": "复核扇区 · 2/2"
        case "backup": "备份原始数据"
        case "erase": "擦除扇区"
        case "write": "写入并读回"
        case "verify": "校验固件"
        default: phase
        }
    }
}

struct PackageProgress: Decodable {
    let stage, detail: String
    let done, total: Int
    let bytesPerSecond: Int?
    var label: String {
        switch stage {
        case "checksum": "正在校验 SHA-256"
        case "extract": "正在解压"
        default: "正在下载"
        }
    }
    var fraction: Double? { total > 0 ? min(1, Double(done) / Double(total)) : nil }
}

enum Update: Decodable {
    case log(String)
    case flash(FlashProgress)
    case package(PackageProgress)
    init(from decoder: Decoder) throws {
        let value = try decoder.singleValueContainer()
        if let line = try? value.decode(String.self) {
            self = .log(line)
        } else if let event = try? value.decode(PackageProgress.self) {
            self = .package(event)
        } else {
            self = .flash(try value.decode(FlashProgress.self))
        }
    }
}

private struct Event<Value: Decodable>: Decodable {
    let progress: Update?
    let result: Value?
    let error: String?
}

/// The app carries its own Python backend. SwiftPM development runs use this checkout.
struct Engine: Sendable {
    let executable: URL

    init(executable: URL? = nil) {
        let source = URL(fileURLWithPath: #filePath)
            .deletingLastPathComponent().deletingLastPathComponent()
            .deletingLastPathComponent().deletingLastPathComponent()
        let bundled = Bundle.main.resourceURL?.appending(path: "Backend/bin/aurix")
        self.executable =
            executable ?? bundled.flatMap {
                FileManager.default.isExecutableFile(atPath: $0.path) ? $0 : nil
            } ?? source.appending(path: "bin/aurix")
    }

    private func lines(_ arguments: [String], in directory: URL?, buildJobs: Int) -> AsyncThrowingStream<Data, Error> {
        AsyncThrowingStream { stream in
            DispatchQueue.global(qos: .userInitiated).async {
                let process = Process()
                let pipe = Pipe()
                process.executableURL = executable
                process.arguments = ["--events"] + arguments
                process.currentDirectoryURL = directory ?? FileManager.default.homeDirectoryForCurrentUser
                var environment = ProcessInfo.processInfo.environment
                environment["PATH"] = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
                environment["PYTHONDONTWRITEBYTECODE"] = "1"
                environment["PYTHONNOUSERSITE"] = "1"
                if arguments.first == "build", buildJobs > 0 {
                    environment["CMAKE_BUILD_PARALLEL_LEVEL"] = String(buildJobs)
                }
                environment.removeValue(forKey: "PYTHONPATH")
                process.environment = environment
                process.standardInput = FileHandle.nullDevice
                process.standardOutput = pipe
                process.standardError = pipe
                do {
                    try process.run()
                    var buffer = Data()
                    while true {
                        let data = pipe.fileHandleForReading.availableData
                        if data.isEmpty { break }
                        buffer.append(data)
                        while let end = buffer.firstIndex(of: 10) {
                            stream.yield(buffer.prefix(upTo: end))
                            buffer.removeSubrange(...end)
                        }
                    }
                    if !buffer.isEmpty { stream.yield(buffer) }
                    process.waitUntilExit()
                    if process.terminationStatus != 0 {
                        throw ProcessExit(code: process.terminationStatus)
                    }
                    stream.finish()
                } catch { stream.finish(throwing: error) }
            }
        }
    }

    @MainActor
    func run<Value: Decodable>(
        _ type: Value.Type, _ arguments: [String], in directory: URL? = nil,
        buildJobs: Int = 0, progress: (Update) -> Void = { _ in }
    ) async throws -> Value {
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        var result: Value?
        var diagnostic: String?
        do {
            for try await data in lines(arguments, in: directory, buildJobs: buildJobs) {
                guard data.first == 123 else {
                    let message = String(decoding: data, as: UTF8.self)
                    diagnostic = message
                    progress(.log(message))
                    continue
                }
                let event = try decoder.decode(Event<Value>.self, from: data)
                if let message = event.error { throw EngineError(message) }
                if let update = event.progress { progress(update) }
                if let value = event.result { result = value }
            }
        } catch let exit as ProcessExit {
            throw EngineError(diagnostic ?? "后端已退出（\(exit.code)）")
        }
        guard let result else { throw EngineError("后端没有返回结果") }
        return result
    }
}

private struct ProcessExit: Error { let code: Int32 }

struct Tools: Decodable {
    struct Board: Decodable {
        let device: String
        let adapter, library, cpu, illd: String?
        let examples: [String]?
        var compiler: String { cpu == "tc162" ? "-mtc162" : "-mcpu=\(cpu ?? "tc26xx")" }
        var driver: String { illd.map { "iLLD · \($0)" } ?? (cpu == nil ? "iLLD · TC26B" : "裸机 C") }
    }
    struct Profile: Decodable { let khz: Int }
    let tools: [String: String?]
    let devices: [String]
    let flashDevices: [String]
    let experimentalDevices: [String]
    let boards: [String: Board]
    let profiles: [String: Profile]
    var missing: [String] { tools.compactMap { $0.value == nil ? $0.key : nil }.sorted() }
}

struct Monitor: Decodable {
    struct USB: Decodable { let usb, name: String }
    struct Core: Decodable { let name, architecture: String }
    struct Memory: Decodable { let size: Int }
    struct Bank: Decodable {
        let name, base: String
        let size: Int
        let logical: [Int]
    }
    struct Target: Decodable {
        let device, adapter, chipId, product: String
        let speedKhz: Int
        let states: [String]
    }
    struct Blocker: Decodable, Identifiable {
        let id, name: String
        let pid, port: Int
        var detail: String { "\(name)（PID \(pid)） · 端口 \(port)" }
    }
    struct Service: Decodable {
        let running: Bool
        let attached, busy: Bool?
        let blocker: Blocker?
        let monitorError: String?
        let target: Target?
        let `protocol`: Int?
    }
    let device, adapter: String
    let referenceOnly: Bool?
    let adapters: [USB]
    let daemon: Service
    let banks: [Bank]
    let cores: [Core]
    let peripherals: [String]?
    let ram: [String: Memory]
    var probes: [USB] { adapters.filter { $0.usb == "058b:0043" } }
    var capacity: Int { banks.reduce(0) { $0 + $1.size } }
}

struct Occupancy: Decodable {
    struct Bank: Decodable {
        let name: String
        let occupiedBytes: Int
        let occupied: [Int]
    }
    let banks: [Bank]
    var bytes: Int { banks.reduce(0) { $0 + $1.occupiedBytes } }
}

struct FlashReport: Decodable {
    let device, mode: String
    let imageBytes, capacityBytes: Int
    let touched: [String]
    let imagePages, imageRanges: [[String]]?
    var ranges: [[String]] { imageRanges ?? imagePages ?? [] }
    let writeBytes: Int?
    let erase: [String]?
    let verified: Bool?
    let seconds: Double?
    let backup: String?
}

struct BuildResult: Decodable { let elf: String }
struct ProjectConfig: Decodable {
    let board: String
    let library: String?
    let example: String?
}
struct Acknowledged: Decodable {}
struct SourceLocation: Decodable { let function, location: String }

struct DebugResult: Decodable {
    let state, output, command, frames, address, data, symbol: String?
    let register, value: String?
    let fields: [String: Int]?
    let flags, evidence: [String]?
    let DSTR, PSTR, DEADD, RSTSTAT: String?

    var text: String {
        if let register, let value, let fields {
            let names = fields.keys.sorted { $0.localizedStandardCompare($1) == .orderedAscending }
            return "\(register)  \(address ?? "")  \(value)\n" + names.map {
                "\($0) = \(fields[$0] ?? 0)"
            }.joined(separator: "\n")
        }
        if let frames { return frames }
        if let data, let address, let start = UInt32(address.dropFirst(2), radix: 16) {
            let bytes = data.split(separator: " ")
            return stride(from: 0, to: bytes.count, by: 16).map { offset in
                let slice = bytes[offset..<min(offset + 16, bytes.count)]
                let ascii = slice.compactMap { UInt8($0, radix: 16) }.map { (32...126).contains($0) ? $0 : 46 }
                let hex = slice.joined(separator: " ").padding(toLength: 47, withPad: " ", startingAt: 0)
                return String(format: "0x%08X   ", start + UInt32(offset)) + hex + "   " + String(decoding: ascii, as: UTF8.self)
            }.joined(separator: "\n")
        }
        if let RSTSTAT { return "RSTSTAT  \(RSTSTAT)\n" + (flags ?? []).joined(separator: " · ") }
        if let DSTR {
            return "DSTR   \(DSTR)\nPSTR   \(PSTR ?? "—")\nDEADD  \(DEADD ?? "—")\n"
                + (evidence ?? []).joined(separator: " · ")
        }
        return [command, state, output, symbol, address].compactMap { $0 }.filter { !$0.isEmpty }.joined(
            separator: "  ")
    }
}
