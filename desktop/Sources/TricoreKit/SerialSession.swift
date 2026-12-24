import Darwin
import Foundation
import Observation

enum SerialParity: String, CaseIterable {
    case none = "无", odd = "奇校验", even = "偶校验"
}

/// One owner for the nonblocking descriptor. All I/O is serialized by SerialSession.
final class SerialPort {
    private let fd: Int32
    private var original = termios()
    private var configured = false
    private var outgoing: ArraySlice<UInt8> = []

    static func devices() -> [String] {
        let names = (try? FileManager.default.contentsOfDirectory(atPath: "/dev")) ?? []
        return names.filter { $0.hasPrefix("cu.") }.map { "/dev/" + $0 }.sorted()
    }

    private static func failure() -> Error { POSIXError(POSIXErrorCode(rawValue: errno) ?? .EIO) }

    init(path: String, baud: Int, bits: Int, parity: SerialParity, stops: Int) throws {
        let sizes = [5: CS5, 6: CS6, 7: CS7, 8: CS8]
        guard let size = sizes[bits], (1...2).contains(stops), baud > 0 else { throw POSIXError(.EINVAL) }
        fd = Darwin.open(path, O_RDWR | O_NONBLOCK | O_NOCTTY | O_CLOEXEC)
        guard fd >= 0 else { throw Self.failure() }
        guard tcgetattr(fd, &original) == 0 else { throw Self.failure() }
        var options = original
        cfmakeraw(&options)
        options.c_cflag = tcflag_t(CLOCAL | CREAD) | tcflag_t(size)
        if parity != .none {
            options.c_cflag |= tcflag_t(PARENB)
            options.c_iflag |= tcflag_t(INPCK)
            if parity == .odd { options.c_cflag |= tcflag_t(PARODD) }
        }
        if stops == 2 { options.c_cflag |= tcflag_t(CSTOPB) }
        // Darwin's termios interface accepts only standard rates on some USB drivers.
        let standard = baud <= 230400
        guard cfsetspeed(&options, speed_t(standard ? baud : 115200)) == 0,
            tcsetattr(fd, TCSANOW, &options) == 0 else {
            throw Self.failure()
        }
        configured = true
        if !standard {
            var rate = speed_t(baud)
            // IOSSIOSPEED = _IOW('T', 2, speed_t) from IOKit/serial/ioss.h on arm64.
            guard ioctl(fd, 0x80085402, &rate) == 0 else { throw Self.failure() }
        }
    }

    deinit {
        if fd >= 0 {
            if configured { tcsetattr(fd, TCSANOW, &original) }
            Darwin.close(fd)
        }
    }

    func enqueue(_ bytes: [UInt8]) throws {
        guard bytes.count + outgoing.count <= 65536 else { throw POSIXError(.ENOBUFS) }
        outgoing.append(contentsOf: bytes)
    }

    func transfer() throws -> (sent: [UInt8], received: [UInt8]) {
        var sent: [UInt8] = []
        if !outgoing.isEmpty {
            let n = outgoing.withUnsafeBytes { Darwin.write(fd, $0.baseAddress, $0.count) }
            if n > 0 {
                sent = Array(outgoing.prefix(n))
                outgoing.removeFirst(n)
            } else if n < 0, errno != EAGAIN, errno != EINTR { throw Self.failure() }
        }
        var buffer = [UInt8](repeating: 0, count: 8192)
        let count = buffer.withUnsafeMutableBytes { Darwin.read(fd, $0.baseAddress, $0.count) }
        if count == 0 { throw POSIXError(.ENXIO) }
        if count < 0, errno != EAGAIN, errno != EINTR { throw Self.failure() }
        return (sent, Array(buffer.prefix(max(count, 0))))
    }
}

@Observable @MainActor
final class SerialSession {
    var devices: [String] = []
    var path = ""
    var baud = 115200
    var bits = 8
    var stops = 1
    var parity = SerialParity.none
    var tx = SerialFormat.ascii
    var rx = SerialFormat.ascii
    var input = ""
    var newline = false
    var channel = 1
    var parameterText = "1.0"
    var timestamps = true
    var mode = ScopeMode.text {
        didSet { decoder = ScopeDecoder(mode); samples = [] }
    }
    var paused = false
    var message: String?
    private(set) var samples: [[Double]] = []
    private(set) var log = ""
    private(set) var received = 0
    private(set) var sent = 0
    private(set) var truncated = false
    private var port: SerialPort?
    @ObservationIgnored private var task: Task<Void, Never>?
    @ObservationIgnored private var decoder = ScopeDecoder(.text)
    @ObservationIgnored private var lines: [String] = []
    @ObservationIgnored private var logSize = 0
    @ObservationIgnored private let clock: DateFormatter = {
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.dateFormat = "HH:mm:ss.SSS"
        return formatter
    }()
    var connected: Bool { port != nil }

    func scan(_ paths: [String] = SerialPort.devices()) {
        if paths == devices { return }
        devices = paths
        let preferred = paths.first { !$0.contains("Bluetooth") && !$0.contains("debug-console") }
        if !paths.contains(path) {
            if connected { disconnect(); message = "串口已拔出。" }
            path = preferred ?? paths.first ?? ""
        } else if !connected, let preferred, path.contains("Bluetooth") || path.contains("debug-console") {
            path = preferred
        }
    }

    func connect() {
        guard !connected, !path.isEmpty else { return }
        do {
            port = try SerialPort(path: path, baud: baud, bits: bits, parity: parity, stops: stops)
            decoder = ScopeDecoder(mode)
            samples = []
            message = nil
            task = Task { [weak self] in
                var tick = 1
                while !Task.isCancelled {
                    if tick == 0 { self?.scan() }
                    guard self?.connected == true else { return }
                    self?.pump()
                    tick = (tick + 1) % 40
                    do { try await Task.sleep(for: .milliseconds(25)) } catch { return }
                }
            }
        } catch { message = error.localizedDescription }
    }

    func disconnect() {
        task?.cancel()
        task = nil
        port = nil
    }

    private func pump() {
        do {
            guard let batch = try port?.transfer() else { return }
            if !batch.sent.isEmpty {
                sent += batch.sent.count
                append("TX", bytes: batch.sent, format: tx)
            }
            if !batch.received.isEmpty {
                received += batch.received.count
                append("RX", bytes: batch.received, format: rx)
                let rows = decoder.feed(batch.received)
                if !paused, !rows.isEmpty {
                    samples = Array((samples + rows).suffix(400))
                }
            }
        } catch {
            disconnect()
            message = error.localizedDescription
        }
    }

    func send(_ text: String, newline: Bool) {
        do {
            let bytes = try tx.encode(text) + (tx == .ascii && newline ? [13, 10] : [])
            try port?.enqueue(bytes)
            message = nil
        } catch { message = (error as? EngineError)?.message ?? error.localizedDescription }
    }

    func parameter(channel: Int, value: String) {
        do {
            guard let number = Float(value) else { throw EngineError("参数无效。") }
            try port?.enqueue(ScopeDecoder.parameter(channel: channel, value: number))
            message = nil
        } catch { message = (error as? EngineError)?.message ?? error.localizedDescription }
    }

    private func append(_ direction: String, bytes: [UInt8], format: SerialFormat) {
        let timestamp = timestamps ? "[\(clock.string(from: .now))] " : ""
        let line = "\(timestamp)\(direction)  \(format.render(bytes))\n"
        lines.append(line)
        logSize += line.utf8.count
        if logSize > 4 * 1024 * 1024 {
            let count = max(1, lines.count / 4)
            logSize -= lines.prefix(count).reduce(0) { $0 + $1.utf8.count }
            lines.removeFirst(count)
            truncated = true
        }
        let tail = (log + line).utf8.suffix(8192)
        log = String(decoding: tail, as: UTF8.self)
    }

    func save(to url: URL) {
        do { try lines.joined().write(to: url, atomically: true, encoding: .utf8) }
        catch { message = error.localizedDescription }
    }

    func clear() {
        lines.removeAll()
        samples.removeAll()
        decoder = ScopeDecoder(mode)
        log = ""
        logSize = 0
        truncated = false
        received = 0
        sent = 0
    }
}
