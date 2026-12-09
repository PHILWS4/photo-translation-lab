import Foundation
import ImageIO
import CoreGraphics

@main struct ImageFeatureChecks {
    static func main() throws {
        let white = ImageFeatures.statistics(rgba: Array(repeating: 255, count: 16), width: 2, height: 2)
        precondition(white["luma_mean"] as? Double == 1 && white["dark_fraction"] as? Double == 0)
        precondition(white["luma_stddev"] as? Double == 0 && white["entropy_bits_16bins"] as? Double == 0)
        let edge = ImageFeatures.statistics(rgba: [0,0,0,255,255,255,255,255], width: 2, height: 1)
        precondition(edge["dark_fraction"] as? Double == 0.5 && edge["horizontal_edge_mean"] as? Double == 1)
        precondition(edge["vertical_edge_mean"] as? Double == 0 && edge["entropy_bits_16bins"] as? Double == 1)
        do { _ = try ImageFeatures.extract(Data("invalid".utf8)); preconditionFailure("Invalid image accepted") }
        catch is ImageFeatures.Failure { }
        let cg = CGContext(data: nil, width: 2, height: 3, bitsPerComponent: 8, bytesPerRow: 8,
                           space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
        cg.clear(CGRect(x: 0, y: 0, width: 2, height: 3))
        for type in ["public.png", "public.jpeg"] {
            let encoded = NSMutableData()
            let destination = CGImageDestinationCreateWithData(encoded, type as CFString, 1, nil)!
            CGImageDestinationAddImage(destination, cg.makeImage()!, [kCGImagePropertyOrientation: 6] as CFDictionary)
            precondition(CGImageDestinationFinalize(destination))
            let f = try ImageFeatures.extract(encoded as Data)
            if type == "public.jpeg" {
                precondition(f["exif_orientation"] as? Int == 6)
                precondition(f["oriented_width"] as? Int == 3 && f["oriented_height"] as? Int == 2)
            } else {
                precondition(f["luma_mean"] as? Double == 1 && f["dark_fraction"] as? Double == 0)
            }
        }
        print("PASS: JPEG EXIF orientation and transparent PNG white background")
        let args = CommandLine.arguments
        if args.count == 3 {
            let root = URL(fileURLWithPath: args[1])
            var rows = [[String: Any]]()
            for url in try FileManager.default.contentsOfDirectory(at: root, includingPropertiesForKeys: nil).filter({ $0.pathExtension == "bin" }).sorted(by: { $0.path < $1.path }) {
                let bytes = try Data(contentsOf: url)
                var first = try ImageFeatures.extract(bytes); var second = try ImageFeatures.extract(bytes)
                first.removeValue(forKey: "extraction_ms"); second.removeValue(forKey: "extraction_ms")
                precondition(NSDictionary(dictionary: first).isEqual(to: second))
                rows.append(["sample": url.deletingPathExtension().lastPathComponent, "features": first])
            }
            try JSONSerialization.data(withJSONObject: ["environment": "mac-reference-not-mobile", "cases": rows], options: [.prettyPrinted, .sortedKeys]).write(to: URL(fileURLWithPath: args[2]), options: .withoutOverwriting)
            print("PASS: deterministic extraction for \(rows.count) existing fixtures")
        }
        print("PASS: analytical uniform/edge fixtures and invalid input")
    }
}
