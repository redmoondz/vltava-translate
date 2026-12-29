import AppKit

// The two strokes of the V trace a river bend.
let output = URL(fileURLWithPath: CommandLine.arguments[1])
for size in [16, 32, 128, 256, 512] {
    for scale in [1, 2] {
        let pixels = size * scale
        let image = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: pixels, pixelsHigh: pixels, bitsPerSample: 8,
            samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
        NSGraphicsContext.saveGraphicsState()
        let context = NSGraphicsContext(bitmapImageRep: image)!
        NSGraphicsContext.current = context
        context.cgContext.scaleBy(x: CGFloat(pixels)/1024, y: CGFloat(pixels)/1024)
        let bounds = NSRect(x: 86, y: 86, width: 852, height: 852)
        let base = NSBezierPath(roundedRect: bounds, xRadius: 202, yRadius: 202)
        NSGradient(colors: [
            NSColor(srgbRed: 0.18, green: 0.67, blue: 1, alpha: 1),
            NSColor(srgbRed: 0.06, green: 0.33, blue: 0.87, alpha: 1),
            NSColor(srgbRed: 0.12, green: 0.11, blue: 0.53, alpha: 1)
        ])!.draw(in: base, angle: -62)
        let arc = NSBezierPath()
        arc.move(to: NSPoint(x: 261,y: 722))
        arc.curve(to: NSPoint(x: 496,y: 296), controlPoint1: NSPoint(x: 334,y: 716), controlPoint2: NSPoint(x: 374,y: 321))
        arc.curve(to: NSPoint(x: 762,y: 722), controlPoint1: NSPoint(x: 608,y: 278), controlPoint2: NSPoint(x: 655,y: 584))
        arc.lineWidth = 112
        arc.lineCapStyle = .round
        NSColor.white.setStroke()
        arc.stroke()
        let wave = NSBezierPath()
        wave.move(to: NSPoint(x: 513,y: 573))
        wave.curve(to: NSPoint(x: 601,y: 759), controlPoint1: NSPoint(x: 562,y: 625), controlPoint2: NSPoint(x: 561,y: 700))
        wave.lineWidth = 53
        wave.lineCapStyle = .round
        NSColor(srgbRed: 0.42,green: 0.99,blue: 0.89,alpha: 1).setStroke()
        wave.stroke()
        NSGraphicsContext.restoreGraphicsState()
        let suffix = scale == 1 ? "" : "@2x"
        try image.representation(using: .png, properties: [:])!.write(to: output.appendingPathComponent("icon_\(size)x\(size)\(suffix).png"))
    }
}
