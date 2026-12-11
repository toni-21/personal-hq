import AppKit

guard CommandLine.arguments.count == 2 else {
    fputs("usage: make-icon.swift <output.png>\n", stderr)
    exit(2)
}

let output = CommandLine.arguments[1]
let side: CGFloat = 1024
let image = NSImage(size: NSSize(width: side, height: side))
image.lockFocus()

let inset: CGFloat = 64
let tile = NSRect(x: inset, y: inset, width: side - inset * 2, height: side - inset * 2)
let shape = NSBezierPath(roundedRect: tile, xRadius: 210, yRadius: 210)
NSColor(calibratedRed: 0.435, green: 0.549, blue: 1.0, alpha: 1).setFill()
shape.fill()

let text = "HQ" as NSString
let attributes: [NSAttributedString.Key: Any] = [
    .font: NSFont.systemFont(ofSize: 400, weight: .bold),
    .foregroundColor: NSColor.white,
]
let size = text.size(withAttributes: attributes)
text.draw(
    at: NSPoint(x: (side - size.width) / 2, y: (side - size.height) / 2),
    withAttributes: attributes
)
image.unlockFocus()

guard
    let tiff = image.tiffRepresentation,
    let bitmap = NSBitmapImageRep(data: tiff),
    let png = bitmap.representation(using: .png, properties: [:])
else {
    fputs("could not encode the icon\n", stderr)
    exit(1)
}
try png.write(to: URL(fileURLWithPath: output))
