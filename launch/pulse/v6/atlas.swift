import CoreGraphics
import CoreText
import Foundation

// Rasterises a word list into one R8 atlas for the film's WGSL passes.
// Each row, split on bars: name, font, size, xscale, tracking, stroke%, glow sigma, text.
// Text that starts with @ names a file and becomes a page of code: tracking is then the leading and stroke% the column limit.
// The first four pixels of a page row flag its patch sign: 255 for +, 128 for -.
// Each item gets a sharp mask and, when its glow sigma is positive, a blurred low-resolution copy.

struct Item {
    var name = "", font = "", text = ""
    var size = 0.0, xscale = 1.0, track = 0.0, stroke = 0.0, sigma = 0.0
    var sharp = (x: 0, y: 0, w: 0, h: 0), glow = (x: 0, y: 0, w: 0, h: 0)
    var ascent = 0.0, pad = 0.0, advance = 0.0, cap = 0.0, chars = 0, lead = 0.0, lines = 0
}

let margin = 8
let atlasWidth = CommandLine.arguments.count > 3 ? Int(CommandLine.arguments[3])! : 4096

func line(_ item: Item, scale: Double) -> (CTLine, CTFont) {
    let font = CTFontCreateWithName(item.font as CFString, item.size * scale, nil)
    let name = CTFontCopyPostScriptName(font) as String
    if name != item.font { FileHandle.standardError.write("atlas: \(item.font) resolved to \(name)\n".data(using: .utf8)!) ; exit(1) }
    var attributes: [CFString: Any] = [
        kCTFontAttributeName: font,
        kCTForegroundColorFromContextAttributeName: true,

    ]
    if item.track != 0 { attributes[kCTKernAttributeName] = item.track * scale }
    if item.stroke > 0 { attributes[kCTStrokeWidthAttributeName] = -item.stroke }
    let styled = CFAttributedStringCreate(nil, item.text as CFString, attributes as CFDictionary)!
    return (CTLineCreateWithAttributedString(styled), font)
}

// Draws the item with its pen origin at (inset, inset below the ascender line). Row 0 is the top.
func draw(_ item: Item, scale: Double, width: Int, height: Int, inset: Double) -> [UInt8] {
    var pixels = [UInt8](repeating: 0, count: width * height)
    let (text, font) = line(item, scale: scale)
    pixels.withUnsafeMutableBytes { raw in
        let pen = CGContext(data: raw.baseAddress, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width,
                            space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGImageAlphaInfo.none.rawValue)!
        pen.setShouldSmoothFonts(false)
        pen.setFillColor(gray: 1, alpha: 1)
        pen.setStrokeColor(gray: 1, alpha: 1)
        pen.translateBy(x: inset, y: Double(height) - inset - CTFontGetAscent(font))
        pen.scaleBy(x: item.xscale, y: 1)
        pen.textPosition = .zero
        CTLineDraw(text, pen)
    }
    return pixels
}

func blur(_ source: [Float], _ width: Int, _ height: Int, sigma: Double) -> [Float] {
    let radius = max(1, Int((sigma * 3).rounded(.up)))
    var kernel = (-radius...radius).map { Float(exp(-Double($0 * $0) / (2 * sigma * sigma))) }
    let total = kernel.reduce(0, +)
    kernel = kernel.map { $0 / total }
    var across = [Float](repeating: 0, count: width * height)
    for y in 0..<height {
        for x in 0..<width {
            var sum: Float = 0
            for k in -radius...radius {
                let at = x + k
                if at >= 0 && at < width { sum += source[y * width + at] * kernel[k + radius] }
            }
            across[y * width + x] = sum
        }
    }
    var out = [Float](repeating: 0, count: width * height)
    for y in 0..<height {
        for x in 0..<width {
            var sum: Float = 0
            for k in -radius...radius {
                let at = y + k
                if at >= 0 && at < height { sum += across[at * width + x] * kernel[k + radius] }
            }
            out[y * width + x] = sum
        }
    }
    return out
}

func page(_ item: Item) throws -> (pixels: [UInt8], width: Int, height: Int, lines: Int) {
    let path = String(item.text.dropFirst())
    let columns = Int(item.stroke)
    var rows = try String(contentsOfFile: path, encoding: .utf8).components(separatedBy: "\n").map { String($0.prefix(columns)) }
    if rows.last == "" { rows.removeLast() }
    let font = CTFontCreateWithName(item.font as CFString, item.size, nil)
    var glyph = CTFontGetGlyphWithName(font, "m" as CFString), step = CGSize.zero
    CTFontGetAdvancesForGlyphs(font, .horizontal, &glyph, &step, 1)
    let width = Int((Double(columns) * step.width).rounded(.up)) + 8
    let height = Int((Double(rows.count) * item.track).rounded(.up)) + 2
    var pixels = [UInt8](repeating: 0, count: width * height)
    pixels.withUnsafeMutableBytes { raw in
        let pen = CGContext(data: raw.baseAddress, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width,
                            space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGImageAlphaInfo.none.rawValue)!
        pen.setShouldSmoothFonts(false)
        pen.setFillColor(gray: 1, alpha: 1)
        let attributes: [CFString: Any] = [kCTFontAttributeName: font, kCTForegroundColorFromContextAttributeName: true]
        for (i, row) in rows.enumerated() {
            let styled = CFAttributedStringCreate(nil, row as CFString, attributes as CFDictionary)!
            pen.textPosition = CGPoint(x: 8, y: Double(height) - (Double(i) + 0.5) * item.track - item.size * 0.34)
            CTLineDraw(CTLineCreateWithAttributedString(styled), pen)
        }
    }
    for (i, row) in rows.enumerated() {
        let flag: UInt8 = row.hasPrefix("+") ? 255 : row.hasPrefix("-") ? 128 : 0
        for y in Int(Double(i) * item.track)..<min(height, Int(Double(i + 1) * item.track)) {
            for x in 0..<4 { pixels[y * width + x] = flag }
        }
    }
    return (pixels, width, height, rows.count)
}

let arguments = CommandLine.arguments
guard arguments.count >= 3 else { print("usage: atlas text.tsv OUT_STEM [WIDTH]"); exit(2) }
let rows = try String(contentsOfFile: arguments[1], encoding: .utf8).split(separator: "\n")
var items: [Item] = []
for row in rows where !row.hasPrefix("#") {
    let f = row.split(separator: "|", maxSplits: 7, omittingEmptySubsequences: false).map(String.init)
    guard f.count == 8 else { print("atlas: bad row \(row)"); exit(1) }
    items.append(Item(name: f[0], font: f[1], text: f[7], size: Double(f[2])!, xscale: Double(f[3])!,
                      track: Double(f[4])!, stroke: Double(f[5])!, sigma: Double(f[6])!))
}

var atlas = [UInt8](repeating: 0, count: atlasWidth * 8192)
var shelfX = 2, shelfY = 4, shelfHeight = 0

func place(_ pixels: [UInt8], _ width: Int, _ height: Int) -> (x: Int, y: Int, w: Int, h: Int) {
    if shelfX + width + 2 > atlasWidth { shelfX = 2; shelfY += shelfHeight + 2; shelfHeight = 0 }
    for y in 0..<height {
        let row = (shelfY + y) * atlasWidth + shelfX
        atlas.replaceSubrange(row..<row + width, with: pixels[y * width..<(y + 1) * width])
    }
    let at = (shelfX, shelfY, width, height)
    shelfX += width + 2
    shelfHeight = max(shelfHeight, height)
    return at
}

for i in items.indices {
    var item = items[i]
    if item.text.hasPrefix("@") {
        let sheet = try page(item)
        item.sharp = place(sheet.pixels, sheet.width, sheet.height)
        item.lead = item.track
        item.lines = sheet.lines
        items[i] = item
        continue
    }
    let (text, font) = line(item, scale: 1)
    var ascent: CGFloat = 0, descent: CGFloat = 0, leading: CGFloat = 0
    let advance = CTLineGetTypographicBounds(text, &ascent, &descent, &leading) * item.xscale
    let width = Int(advance.rounded(.up)) + 2 * margin
    let height = Int((CTFontGetAscent(font) + CTFontGetDescent(font)).rounded(.up)) + 2 * margin
    item.sharp = place(draw(item, scale: 1, width: width, height: height, inset: Double(margin)), width, height)
    item.ascent = Double(CTFontGetAscent(font)) + Double(margin)
    item.advance = advance
    item.cap = Double(CTFontGetCapHeight(font))
    item.chars = item.text.count
    if item.sigma > 0 {
        let step = item.sigma >= 12 ? 4 : 2
        let pad = Int((item.sigma * 2.8 / Double(step)).rounded(.up)) * step
        let gw = (width + 2 * pad + step - 1) / step, gh = (height + 2 * pad + step - 1) / step
        let scale = 1 / Double(step)
        let small = draw(item, scale: scale, width: gw, height: gh, inset: Double(margin + pad) * scale).map { Float($0) / 255 }
        let tight = blur(small, gw, gh, sigma: max(0.6, item.sigma * 0.3 * scale))
        let wide = blur(small, gw, gh, sigma: item.sigma * scale)
        let mixed = (0..<gw * gh).map { UInt8(min(255, (0.55 * tight[$0] + 0.9 * wide[$0]) * 255)) }
        item.glow = place(mixed, gw, gh)
        item.pad = Double(pad)
    }
    items[i] = item
}

let atlasHeight = (shelfY + shelfHeight + 3) & ~1
try Data(atlas[0..<atlasWidth * atlasHeight]).write(to: URL(fileURLWithPath: arguments[2] + ".r8"))
var wgsl = "// Generated by atlas.swift from a word list.\n"
for (i, item) in items.enumerated() { wgsl += "const T_\(item.name):i32=\(i);\n" }
wgsl += "fn item(i:i32)->vec4f {\nvar all=array<vec4f,\(items.count * 4)>(\n"
for item in items {
    wgsl += "vec4f(\(item.sharp.x),\(item.sharp.y),\(item.sharp.w),\(item.sharp.h)),"
    wgsl += "vec4f(\(item.glow.x),\(item.glow.y),\(item.glow.w),\(item.glow.h)),"
    wgsl += String(format: "vec4f(%.2f,%.1f,%d.,%.2f),vec4f(%d.,%.2f,%.3f,%d.),\n", item.ascent, item.pad, margin, item.advance, item.chars, item.cap, item.lead, item.lines)
}
wgsl += ");\nreturn all[i];\n}\n"
try wgsl.write(toFile: arguments[2] + ".wgsl", atomically: true, encoding: .utf8)
print("\(atlasWidth) \(atlasHeight)")
