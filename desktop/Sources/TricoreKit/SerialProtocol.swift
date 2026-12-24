import Foundation

enum SerialFormat: String, CaseIterable {
    case ascii = "ASCII", hex = "HEX"

    func encode(_ text: String) throws -> [UInt8] {
        if self == .ascii {
            guard text.utf8.allSatisfy({ $0 < 128 }) else { throw EngineError("请输入 ASCII 字符。") }
            return Array(text.utf8)
        }
        let digits = text.filter { !$0.isWhitespace }
        guard !digits.isEmpty, digits.count.isMultiple(of: 2), digits.allSatisfy({ $0.isASCII && $0.isHexDigit }) else {
            throw EngineError("请输入完整的十六进制字节。")
        }
        var result: [UInt8] = []
        var iterator = digits.makeIterator()
        while let a = iterator.next(), let b = iterator.next(), let byte = UInt8(String([a, b]), radix: 16) {
            result.append(byte)
        }
        return result
    }

    private static let hexTable = (0...255).map { String(format: "%02X", $0) }

    func render(_ bytes: [UInt8]) -> String {
        if self == .hex { return bytes.map { Self.hexTable[Int($0)] }.joined(separator: " ") }
        return String(decoding: bytes.map { (32...126).contains($0) || [9, 10, 13].contains($0) ? $0 : 46 }, as: UTF8.self)
    }
}

enum ScopeMode: String, CaseIterable {
    case text = "CSV", legacy = "逐飞 · Int16", detector = "逐飞 · Float32"
}

/// Seekfree zf_device_virtual_oscilloscope and zf_device_detector wire formats.
struct ScopeDecoder {
    let mode: ScopeMode
    private var pending: [UInt8] = []
    private var overflow = false

    init(_ mode: ScopeMode) { self.mode = mode }

    static func parameter(channel: Int, value: Float) throws -> [UInt8] {
        guard (1...8).contains(channel), value.isFinite else { throw EngineError("参数无效。") }
        var frame: [UInt8] = [0x55, 0x20, UInt8(channel), 0]
        withUnsafeBytes(of: value.bitPattern.littleEndian) { frame.append(contentsOf: $0) }
        frame[3] = frame.reduce(0, &+)
        return frame
    }

    private static func crc(_ bytes: ArraySlice<UInt8>) -> UInt16 {
        var crc: UInt16 = 0xffff
        for byte in bytes {
            crc ^= UInt16(byte)
            for _ in 0..<8 { crc = (crc >> 1) ^ (crc & 1 == 0 ? 0 : 0xa001) }
        }
        return crc
    }

    mutating func feed(_ bytes: [UInt8]) -> [[Double]] {
        var rows: [[Double]] = []
        for byte in bytes {
            pending.append(byte)
            switch mode {
            case .text:
                if byte == 10 || byte == 13 {
                    defer { pending.removeAll(keepingCapacity: true); overflow = false }
                    guard !overflow else { continue }
                    let line = String(decoding: pending, as: UTF8.self)
                    let tokens = line.split { $0 == "," || $0.isWhitespace }
                    let row = tokens.compactMap { Double($0.split(separator: "=").last ?? "") }
                    if (1...8).contains(row.count), row.count == tokens.count, row.allSatisfy(\.isFinite) {
                        rows.append(row)
                    }
                } else if pending.count > 1024 { pending.removeAll(); overflow = true }
            case .legacy:
                guard pending.count == 10 else { continue }
                let check = UInt16(pending[8]) | UInt16(pending[9]) << 8
                if Self.crc(pending[0..<8]) == check {
                    rows.append(stride(from: 0, to: 8, by: 2).map { i in
                        let bits = UInt16(pending[i]) | UInt16(pending[i + 1]) << 8
                        return Double(Int16(bitPattern: bits))
                    })
                    pending.removeAll(keepingCapacity: true)
                } else { pending.removeFirst() }
            case .detector:
                while !pending.isEmpty {
                    guard pending[0] == 0xaa else { pending.removeFirst(); continue }
                    guard pending.count >= 4 else { break }
                    let count = Int(pending[1] & 15)
                    let length = count * 4 + 4
                    guard pending[1] >> 4 == 1, (1...8).contains(count), Int(pending[3]) == length else {
                        pending.removeFirst(); continue
                    }
                    guard pending.count >= length else { break }
                    let sum = pending.prefix(length).reduce(0, &+) &- pending[2]
                    guard sum == pending[2] else { pending.removeFirst(); continue }
                    let row = pending.withUnsafeBytes { buffer in
                        (1...count).map { i in
                            let bits = buffer.loadUnaligned(fromByteOffset: 4 * i, as: UInt32.self)
                            return Double(Float(bitPattern: UInt32(littleEndian: bits)))
                        }
                    }
                    if row.allSatisfy(\.isFinite) { rows.append(row) }
                    pending.removeFirst(length)
                }
            }
        }
        return rows
    }
}
