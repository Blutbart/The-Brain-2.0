// Zeichnet das App-Symbol (1024 × 1024 PNG) aus dem SF-Symbol „brain“.
// Aufruf: swift mac/icon.swift ZIEL.png
import AppKit

let size: CGFloat = 1024
let out = CommandLine.arguments.count > 1 ? CommandLine.arguments[1] : "icon.png"
let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: Int(size), pixelsHigh: Int(size), bitsPerSample: 8,
                           samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB,
                           bytesPerRow: 0, bitsPerPixel: 0)!
NSGraphicsContext.saveGraphicsState()
NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)

let inset: CGFloat = 100
let rect = NSRect(x: inset, y: inset, width: size - 2 * inset, height: size - 2 * inset)
let shape = NSBezierPath(roundedRect: rect, xRadius: 185, yRadius: 185)
let gradient = NSGradient(starting: NSColor(calibratedRed: 0.20, green: 0.33, blue: 0.68, alpha: 1),
                          ending: NSColor(calibratedRed: 0.11, green: 0.17, blue: 0.38, alpha: 1))!
gradient.draw(in: shape, angle: -90)

let config = NSImage.SymbolConfiguration(pointSize: 470, weight: .regular)
    .applying(NSImage.SymbolConfiguration(paletteColors: [NSColor(calibratedWhite: 0.97, alpha: 1)]))
if let symbol = NSImage(systemSymbolName: "brain", accessibilityDescription: nil)?.withSymbolConfiguration(config) {
    let s = symbol.size
    let r = NSRect(x: (size - s.width) / 2, y: (size - s.height) / 2, width: s.width, height: s.height)
    symbol.draw(in: r)
}
NSGraphicsContext.restoreGraphicsState()
try! rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: out))
