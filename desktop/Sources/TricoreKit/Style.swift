import SwiftUI

extension View {
    func panel() -> some View {
        padding(20)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(.thinMaterial, in: .rect(cornerRadius: 20))
            .overlay { RoundedRectangle(cornerRadius: 20).strokeBorder(.white.opacity(0.14)) }
    }

    func primaryAction() -> some View {
        buttonStyle(.glassProminent).controlSize(.large)
    }

    func glassAction() -> some View {
        buttonStyle(.glass).controlSize(.large)
    }

    func contentControls() -> some View {
        buttonStyle(.glass).buttonBorderShape(.capsule)
    }

    func glassBar() -> some View {
        GlassEffectContainer(spacing: 6) { self }
    }
}

struct KitMark: View {
    var body: some View {
        ZStack {
            RoundedRectangle(cornerRadius: 10).fill(
                LinearGradient(colors: [.cyan, .blue, .indigo], startPoint: .topLeading, endPoint: .bottomTrailing))
            Image(systemName: "cpu.fill").font(.system(size: 21, weight: .medium)).foregroundStyle(.white)
        }
    }
}

struct Heading: View {
    let title: String
    let icon: String
    init(_ title: String, _ icon: String) {
        self.title = title
        self.icon = icon
    }
    var body: some View {
        HStack(spacing: 8) {
            Image(systemName: icon).foregroundStyle(.tint)
            Text(title).fontWeight(.semibold)
        }.font(.system(size: 15))
    }
}

struct StatusDot: View {
    let text: String
    let color: Color
    var body: some View {
        HStack(spacing: 8) {
            Circle().fill(color).frame(width: 7, height: 7).background(Circle().fill(color.opacity(0.16)).padding(-3))
            Text(text).lineLimit(1)
        }.font(.system(size: 12, weight: .medium))
    }
}

struct Metric: View {
    let title, value: String
    init(_ title: String, _ value: String) {
        self.title = title
        self.value = value
    }
    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(title).font(.caption).foregroundStyle(.secondary)
            Text(value).font(.system(size: 20, weight: .semibold, design: .rounded))
                .monospacedDigit().lineLimit(1).minimumScaleFactor(0.7).textSelection(.enabled)
        }.frame(maxWidth: .infinity, alignment: .leading)
    }
}

struct Console: View {
    let text, placeholder: String
    var height: CGFloat = 225
    var body: some View {
        ScrollViewReader { reader in
            ScrollView([.horizontal, .vertical]) {
                VStack(alignment: .leading, spacing: 0) {
                    Text(verbatim: text.isEmpty ? placeholder : text)
                        .textSelection(.enabled).font(.system(size: 12, design: .monospaced)).lineSpacing(4)
                        .foregroundStyle(text.isEmpty ? .secondary : .primary)
                    Color.clear.frame(width: 1, height: 1).id("end")
                }.padding(15)
            }
            .frame(maxWidth: .infinity, minHeight: height, maxHeight: height, alignment: .topLeading)
            .background(.primary.opacity(0.045), in: .rect(cornerRadius: 11))
            .onChange(of: text) { reader.scrollTo("end", anchor: .bottomLeading) }
        }
    }
}

/// Vector artwork stays crisp when the window moves between displays.
struct ProcessorArt: View {
    var body: some View {
        Canvas { context, size in
            context.translateBy(x: size.width * 0.56, y: size.height * 0.50)
            let scale = size.height / 194
            context.scaleBy(x: scale, y: 0.63 * scale)
            context.rotate(by: .degrees(-34))
            for side in 0..<4 {
                var layer = context
                layer.rotate(by: .degrees(Double(side * 90)))
                for i in -9...9 {
                    let y = CGFloat(i) * 6.3
                    let bend: Int = (i + 11) * 13 + side * 7
                    let x = CGFloat(104 + bend % 44)
                    let offset = y * 0.8
                    let length: Int = 25 + ((i + 12) * 31) % 110
                    let stop = x + abs(offset) + CGFloat(length)
                    var trace = Path()
                    trace.move(to: CGPoint(x: 78, y: y))
                    trace.addLine(to: CGPoint(x: x, y: y))
                    trace.addLine(to: CGPoint(x: x + abs(offset), y: y + offset))
                    trace.addLine(to: CGPoint(x: stop, y: y + offset))
                    let ink = Color.cyan.opacity(i.isMultiple(of: 4) ? 0.68 : 0.29)
                    layer.stroke(trace, with: .color(ink), lineWidth: 1.1)
                    layer.fill(
                        Path(ellipseIn: CGRect(x: stop - 2.6, y: y + offset - 2.6, width: 5.2, height: 5.2)),
                        with: .color(ink))
                    let pin = CGRect(x: 65, y: y - 1.8, width: 20, height: 3.6)
                    layer.fill(
                        Path(roundedRect: pin, cornerRadius: 1),
                        with: .linearGradient(
                            Gradient(colors: [.blue, .white, .cyan]), startPoint: CGPoint(x: 65, y: 0),
                            endPoint: CGPoint(x: 85, y: 0)))
                }
            }
            let chip = Path(roundedRect: CGRect(x: -71, y: -71, width: 142, height: 142), cornerRadius: 11)
            context.fill(chip, with: .color(Color(red: 0.025, green: 0.07, blue: 0.19)))
            context.stroke(chip, with: .color(.cyan.opacity(0.65)), lineWidth: 1.5)
            context.translateBy(x: 7, y: -10)
            context.fill(
                chip,
                with: .linearGradient(
                    Gradient(colors: [
                        Color(red: 0.21, green: 0.38, blue: 0.65), Color(red: 0.065, green: 0.14, blue: 0.31),
                        Color(red: 0.02, green: 0.09, blue: 0.21),
                    ]), startPoint: CGPoint(x: -70, y: -70), endPoint: CGPoint(x: 65, y: 65)))
            context.stroke(chip, with: .color(.white.opacity(0.45)), lineWidth: 1.8)
            context.fill(Path(ellipseIn: CGRect(x: -57, y: -57, width: 7, height: 7)), with: .color(.cyan))
            context.draw(
                Text("AURIX").font(.system(size: 24, weight: .bold, design: .rounded)).tracking(1).foregroundColor(
                    .white), at: .init(x: 0, y: -5))
            context.draw(
                Text("TRICORE").font(.system(size: 10, weight: .medium, design: .monospaced)).tracking(2)
                    .foregroundColor(.cyan), at: .init(x: 0, y: 16))
        }.accessibilityHidden(true).allowsHitTesting(false)
    }
}
