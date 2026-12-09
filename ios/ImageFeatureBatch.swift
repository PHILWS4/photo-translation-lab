import Foundation

// Mac-only CLI reusing the production diagnostic extractor. Never phone timing evidence.
@main struct ImageFeatureBatch {
    struct Input: Decodable { let path: String; let sha256: String }
    static func main() throws {
        let args = CommandLine.arguments
        guard args.count == 3 else { throw ImageFeatures.Failure(text: "Usage: features manifest.json output.json") }
        let inputs = try JSONDecoder().decode([Input].self, from: Data(contentsOf: URL(fileURLWithPath: args[1])))
        guard !inputs.isEmpty, Set(inputs.map(\.sha256)).count == inputs.count else { throw ImageFeatures.Failure(text: "Empty or duplicate manifest") }
        var rows = [[String: Any]]()
        for input in inputs {
            let data = try Data(contentsOf: URL(fileURLWithPath: input.path))
            let features = try ImageFeatures.extract(data)
            guard features["input_sha256"] as? String == input.sha256 else { throw ImageFeatures.Failure(text: "Input hash mismatch") }
            rows.append(features)
        }
        let report: [String: Any] = ["environment": "mac-imageio-offline-not-phone-timing", "version": ImageFeatures.version, "features": rows]
        try JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys])
            .write(to: URL(fileURLWithPath: args[2]), options: .withoutOverwriting)
        print("Extracted \(rows.count) verified inputs on Mac")
    }
}
