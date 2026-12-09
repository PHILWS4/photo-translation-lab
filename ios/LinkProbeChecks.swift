import Foundation

@main struct LinkProbeChecks {
    static func main() async throws {
        func trials(_ f: (Int) -> Double) -> [LinkProbe.Trial] {
            LinkProbe.sizes.flatMap { n in (1...5).map {
                LinkProbe.Trial(repetition: $0, direction: "upload", bodyBytes: n, elapsedMS: f(n))
            } }
        }
        let valid = try LinkProbe.estimate(trials { 10 + Double($0) / 1000 })
        precondition(abs((valid["application_effective_Bps"] as! Double) - 1_000_000) < 0.01)
        let negative = try LinkProbe.estimate(trials { 2000 - Double($0) / 1000 })
        precondition(negative["reason"] as? String == "nonpositive_or_invalid_slope")
        let intercept = try LinkProbe.estimate(trials { Double($0) / 1000 - 0.5 })
        precondition(intercept["reason"] as? String == "negative_intercept")
        let noisy = try LinkProbe.estimate(trials { $0 == 262144 ? 2000 : 1 })
        precondition(noisy["status"] as? String == "UNRESOLVED")
        for input in [[], Array(trials { Double($0) }.dropLast(5)), trials { _ in .nan }] {
            do { _ = try LinkProbe.estimate(input); preconditionFailure("Invalid fit accepted") }
            catch is LinkProbe.Failure { }
        }
        for address in ["ftp://localhost", "http://user:password@localhost", "http://localhost/probe", "http://localhost?x=1"] {
            do { _ = try LinkProbe.baseURL(address); preconditionFailure("Invalid URL accepted") }
            catch is LinkProbe.Failure { }
        }
        _ = try LinkProbe.baseURL("http://127.0.0.1:8877/")
        let cancelled = Task { () -> [String: Any] in
            withUnsafeCurrentTask { $0?.cancel() }
            return await LinkProbe.collect(address: "http://127.0.0.1:8877")
        }
        let failed = await cancelled.value
        precondition(failed["status"] as? String == "CANCELLED" && failed["directions"] is NSNull)
        print("Swift fit, validation, cancellation checks passed")
        let args = CommandLine.arguments
        if args.count == 3 || args.count == 4 {
            var result = await LinkProbe.collect(address: args[1])
            result["environment"] = "mac-swift-integration-not-mobile"
            try JSONSerialization.data(withJSONObject: result, options: [.prettyPrinted, .sortedKeys])
                .write(to: URL(fileURLWithPath: args[2]), options: .withoutOverwriting)
            let expected = args.count == 4 ? args[3] : "COMPLETE"
            guard result["status"] as? String == expected else { throw LinkProbe.Failure(text: String(describing: result["error"])) }
            if expected == "ERROR" { precondition(result["directions"] is NSNull) }
            print("Swift HTTP integration: \(expected)")
        }
    }
}
