import Foundation
import ImageIO
import CoreGraphics
import CryptoKit

// Diagnostic only. Does not call OCR/translation or modify the production P stage.
enum ImageFeatures {
    static let version = "imageio-srgb-thumb128-features-v1"
    struct Failure: LocalizedError {
        let text: String
        var errorDescription: String? { text }
    }
    static func extract(_ data: Data) throws -> [String: Any] {
        let start = ProcessInfo.processInfo.systemUptime
        guard !data.isEmpty, data.count <= 12 * 1024 * 1024,
              let source = CGImageSourceCreateWithData(data as CFData, [kCGImageSourceShouldCache: false] as CFDictionary),
              let type = CGImageSourceGetType(source) as String?, ["public.png", "public.jpeg"].contains(type),
              let props = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any],
              let width = props[kCGImagePropertyPixelWidth] as? Int,
              let height = props[kCGImagePropertyPixelHeight] as? Int,
              width > 0, height > 0, width <= 20_000_000 / height else {
            throw Failure(text: "特征输入须为不超过 12 MiB / 2000 万像素的 JPEG 或 PNG")
        }
        let orientation = props[kCGImagePropertyOrientation] as? Int ?? 1
        guard (1...8).contains(orientation), let thumb = CGImageSourceCreateThumbnailAtIndex(source, 0, [
            kCGImageSourceCreateThumbnailFromImageAlways: true,
            kCGImageSourceCreateThumbnailWithTransform: true,
            kCGImageSourceThumbnailMaxPixelSize: 128,
            kCGImageSourceShouldCacheImmediately: true
        ] as CFDictionary) else { throw Failure(text: "图像缩略图生成失败") }
        let w = thumb.width, h = thumb.height
        guard w > 0, h > 0, w <= 128, h <= 128 else { throw Failure(text: "缩略图尺寸异常") }
        var rgba = [UInt8](repeating: 0, count: w * h * 4)
        let rendered = rgba.withUnsafeMutableBytes { buffer -> Bool in
            guard let color = CGColorSpace(name: CGColorSpace.sRGB),
                  let context = CGContext(data: buffer.baseAddress, width: w, height: h, bitsPerComponent: 8,
                    bytesPerRow: w * 4, space: color,
                    bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue | CGBitmapInfo.byteOrder32Big.rawValue) else { return false }
            context.setFillColor(red: 1, green: 1, blue: 1, alpha: 1)
            context.fill(CGRect(x: 0, y: 0, width: w, height: h))
            context.draw(thumb, in: CGRect(x: 0, y: 0, width: w, height: h))
            return true
        }
        guard rendered else { throw Failure(text: "缩略图颜色转换失败") }
        var values = statistics(rgba: rgba, width: w, height: h)
        let rotated = (5...8).contains(orientation)
        values["version"] = version
        values["input_sha256"] = SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
        values["input_bytes"] = data.count; values["format"] = type
        values["encoded_width"] = width; values["encoded_height"] = height
        values["oriented_width"] = rotated ? height : width
        values["oriented_height"] = rotated ? width : height
        values["exif_orientation"] = orientation
        values["thumbnail_width"] = w; values["thumbnail_height"] = h
        values["extraction_ms"] = (ProcessInfo.processInfo.systemUptime - start) * 1000
        return values
    }
    static func statistics(rgba: [UInt8], width: Int, height: Int) -> [String: Any] {
        precondition(width > 0 && height > 0 && rgba.count == width * height * 4)
        var gray = [Int](), bins = [Int](repeating: 0, count: 16)
        var sum = 0.0, squares = 0.0, dark = 0, horizontal = 0, vertical = 0
        for i in stride(from: 0, to: rgba.count, by: 4) {
            let y = (77 * Int(rgba[i]) + 150 * Int(rgba[i+1]) + 29 * Int(rgba[i+2]) + 128) >> 8
            gray.append(y); bins[y / 16] += 1
            sum += Double(y); squares += Double(y*y); if y < 128 { dark += 1 }
        }
        for y in 0..<height { for x in 0..<width {
            let i = y * width + x
            if x > 0 { horizontal += abs(gray[i] - gray[i-1]) }
            if y > 0 { vertical += abs(gray[i] - gray[i-width]) }
        } }
        let n = Double(gray.count), mean = sum / n
        let entropy = bins.filter { $0 > 0 }.map { count -> Double in
            let p = Double(count) / n; return -p * log2(p)
        }.reduce(0, +)
        return ["luma_mean": mean / 255, "luma_stddev": sqrt(max(0, squares/n - mean*mean)) / 255,
                "dark_fraction": Double(dark)/n, "entropy_bits_16bins": entropy,
                "horizontal_edge_mean": width > 1 ? Double(horizontal)/Double(height*(width-1))/255 : 0.0,
                "vertical_edge_mean": height > 1 ? Double(vertical)/Double(width*(height-1))/255 : 0.0]
    }
}
