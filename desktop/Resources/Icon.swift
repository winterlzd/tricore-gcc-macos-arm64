import AppKit

let folder = URL(fileURLWithPath: CommandLine.arguments[1])
for points in [16, 32, 128, 256, 512] {
    for scale in [1, 2] {
        let pixels = points * scale
        let bitmap = NSBitmapImageRep(
            bitmapDataPlanes: nil, pixelsWide: pixels, pixelsHigh: pixels,
            bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
            colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: bitmap)!
        let factor = CGFloat(pixels) / 1024
        NSGraphicsContext.current!.cgContext.scaleBy(x: factor, y: factor)
        let body = NSBezierPath(
            roundedRect: NSRect(x: 100, y: 100, width: 824, height: 824), xRadius: 192, yRadius: 192)
        NSGradient(colors: [
            NSColor(red: 0.13, green: 0.86, blue: 1, alpha: 1), NSColor(red: 0.06, green: 0.4, blue: 0.98, alpha: 1),
            NSColor(red: 0.14, green: 0.09, blue: 0.53, alpha: 1),
        ])!.draw(in: body, angle: -55)
        NSColor.white.withAlphaComponent(0.55).setStroke()
        body.lineWidth = 6
        body.stroke()
        NSColor.white.setStroke()
        for inset in [300.0, 395.0] {
            let chip = NSBezierPath(
                roundedRect: NSRect(x: inset, y: inset, width: 1024 - 2 * inset, height: 1024 - 2 * inset), xRadius: 56,
                yRadius: 56)
            chip.lineWidth = 40
            chip.stroke()
        }
        for i in -2...2 {
            let x = CGFloat(i * 72 + 512)
            let line = NSBezierPath()
            line.lineCapStyle = .round
            line.lineWidth = 32
            for (start, end) in [(300.0, 223.0), (724.0, 801.0)] {
                line.move(to: CGPoint(x: x, y: start))
                line.line(to: CGPoint(x: x, y: end))
                line.move(to: CGPoint(x: start, y: x))
                line.line(to: CGPoint(x: end, y: x))
            }
            line.stroke()
        }
        NSGraphicsContext.restoreGraphicsState()
        let name = "icon_\(points)x\(points)" + (scale == 2 ? "@2x" : "") + ".png"
        try bitmap.representation(using: .png, properties: [:])!.write(to: folder.appending(path: name))
    }
}
