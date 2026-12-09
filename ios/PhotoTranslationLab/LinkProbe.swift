import Foundation
import CryptoKit
import Security

// Independent diagnostic: no OCR, translation, or scheduler side effects.
enum LinkProbe {
    static let wireProtocol = "photo-lab-link-probe-v1"
    static let sizes = [1024, 262144, 1048576]
    struct Failure: LocalizedError {
        let text: String
        var errorDescription: String? { text }
    }
    struct Trial {
        let repetition: Int
        let direction: String
        let bodyBytes: Int
        let elapsedMS: Double
        var json: [String: Any] {
            ["repetition": repetition, "direction": direction,
             "body_bytes": bodyBytes, "elapsed_ms": elapsedMS]
        }
    }
    private final class NoRedirect: NSObject, URLSessionTaskDelegate {
        func urlSession(_ session: URLSession, task: URLSessionTask,
                        willPerformHTTPRedirection response: HTTPURLResponse,
                        newRequest request: URLRequest,
                        completionHandler: @escaping (URLRequest?) -> Void) {
            completionHandler(nil)
        }
    }
    static func median(_ values: [Double]) -> Double {
        let v = values.sorted(), n = v.count
        precondition(n > 0)
        return n % 2 == 0 ? (v[n / 2 - 1] + v[n / 2]) / 2 : v[n / 2]
    }
    static func estimate(_ rows: [Trial]) throws -> [String: Any] {
        guard Set(rows.map(\.bodyBytes)) == Set(sizes),
              rows.allSatisfy({ $0.elapsedMS.isFinite && $0.elapsedMS > 0 }) else {
            throw Failure(text: "探测样本不完整或时间无效")
        }
        let xs = sizes.map(Double.init)
        let ys = sizes.map { n in median(rows.filter { $0.bodyBytes == n }.map(\.elapsedMS)) }
        let xbar = xs.reduce(0, +) / 3, ybar = ys.reduce(0, +) / 3
        let slope = zip(xs, ys).map { ($0 - xbar) * ($1 - ybar) }.reduce(0, +)
            / xs.map { pow($0 - xbar, 2) }.reduce(0, +)
        let intercept = ybar - slope * xbar
        let variance = ys.map { pow($0 - ybar, 2) }.reduce(0, +)
        let residual = zip(xs, ys).map { pow($1 - (intercept + slope * $0), 2) }.reduce(0, +)
        let r2 = variance > 0 ? 1 - residual / variance : 0
        let reason: String?
        if !slope.isFinite || slope <= 0 { reason = "nonpositive_or_invalid_slope" }
        else if r2 < 0.8 { reason = "weak_size_latency_relationship" }
        else if intercept < 0 { reason = "negative_intercept" }
        else { reason = nil }
        return ["median_by_size": zip(sizes, ys).map { ["body_bytes": $0, "elapsed_ms": $1] as [String: Any] },
                "fit_r2": r2, "intercept_ms": intercept, "slope_ms_per_byte": slope,
                "application_effective_Bps": reason == nil ? 1000 / slope as Any : NSNull(),
                "status": reason == nil ? "ESTIMATED" : "UNRESOLVED", "reason": reason as Any? ?? NSNull()]
    }
    static func baseURL(_ address: String) throws -> URL {
        guard let parts = URLComponents(string: address.trimmingCharacters(in: .whitespacesAndNewlines)),
              ["http", "https"].contains(parts.scheme?.lowercased() ?? ""),
              let host = parts.host, !host.isEmpty, parts.user == nil, parts.password == nil,
              parts.query == nil, parts.fragment == nil, ["", "/"].contains(parts.path),
              let url = parts.url else { throw Failure(text: "请填写 http://电脑IP:8877，不要附加路径") }
        return url
    }
    private static func hash(_ data: Data) -> String {
        SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
    }
    static func collect(address: String, rounds: Int = 5,
                        check: @escaping () async throws -> Void = {}) async -> [String: Any] {
        let start = ProcessInfo.processInfo.systemUptime
        var rows = [Trial](), warmup = [[String: Any]](), pings = [Double]()
        var report: [String: Any] = ["protocol": wireProtocol, "endpoint": address, "rounds": rounds,
            "connection": "ephemeral pooled HTTP; warmup excluded from fits; cellular disabled; redirects rejected",
            "scope": "HTTP application round-trip/throughput estimates; includes server and client overhead, not pure link RTT/capacity"]
        let config = URLSessionConfiguration.ephemeral
        config.urlCache = nil; config.requestCachePolicy = .reloadIgnoringLocalCacheData
        config.timeoutIntervalForRequest = 15; config.timeoutIntervalForResource = 20
        config.allowsCellularAccess = false; config.waitsForConnectivity = false
        config.httpMaximumConnectionsPerHost = 1
        let session = URLSession(configuration: config, delegate: NoRedirect(), delegateQueue: nil)
        defer { session.invalidateAndCancel() }
        do {
            guard (3...20).contains(rounds) else { throw Failure(text: "探测轮数须为 3–20") }
            let base = try baseURL(address)
            var bytes = [UInt8](repeating: 0, count: sizes.last!)
            guard SecRandomCopyBytes(kSecRandomDefault, bytes.count, &bytes) == errSecSuccess else {
                throw Failure(text: "无法生成随机探测内容")
            }
            let payloads = Dictionary(uniqueKeysWithValues: sizes.map { ($0, Data(bytes.prefix($0))) })
            let hashes = payloads.mapValues(hash)
            func request(_ path: String, body: Data? = nil, size: Int? = nil) async throws -> (Data, HTTPURLResponse, Double) {
                try Task.checkCancellation(); try await check()
                var parts = URLComponents(url: base.appendingPathComponent(path), resolvingAgainstBaseURL: false)!
                if let size { parts.queryItems = [URLQueryItem(name: "size", value: String(size))] }
                var req = URLRequest(url: parts.url!)
                req.setValue("identity", forHTTPHeaderField: "Accept-Encoding")
                req.setValue("no-store", forHTTPHeaderField: "Cache-Control")
                if let body {
                    req.httpMethod = "POST"; req.httpBody = body
                    req.setValue("application/octet-stream", forHTTPHeaderField: "Content-Type")
                }
                let begin = ProcessInfo.processInfo.systemUptime
                let (data, response) = try await session.data(for: req)
                let elapsed = (ProcessInfo.processInfo.systemUptime - begin) * 1000
                try Task.checkCancellation(); try await check()
                guard let http = response as? HTTPURLResponse, http.statusCode == 200 else {
                    throw Failure(text: "探测 HTTP 状态异常：\((response as? HTTPURLResponse)?.statusCode ?? -1)")
                }
                return (data, http, elapsed)
            }
            func ping() async throws -> Double {
                let (data, _, elapsed) = try await request("probe/ping")
                let json = try JSONSerialization.jsonObject(with: data) as? [String: Any]
                guard json?["protocol"] as? String == wireProtocol else { throw Failure(text: "探测服务协议不匹配") }
                return elapsed
            }
            func transfer(_ direction: String, _ n: Int, _ repetition: Int) async throws -> Trial {
                let (data, response, elapsed) = try await request("probe/\(direction)",
                    body: direction == "upload" ? payloads[n] : nil, size: direction == "download" ? n : nil)
                let valid: Bool
                if direction == "upload" {
                    let ack = try JSONSerialization.jsonObject(with: data) as? [String: Any]
                    valid = ack?["protocol"] as? String == wireProtocol && ack?["received_bytes"] as? Int == n
                        && ack?["sha256"] as? String == hashes[n]
                } else {
                    valid = data.count == n && response.value(forHTTPHeaderField: "X-Probe-Protocol") == wireProtocol
                        && hash(data) == response.value(forHTTPHeaderField: "X-Payload-SHA256")
                        && (response.value(forHTTPHeaderField: "Content-Encoding") ?? "identity") == "identity"
                }
                guard valid else { throw Failure(text: "探测长度、SHA256 或编码校验失败") }
                return Trial(repetition: repetition, direction: direction, bodyBytes: n, elapsedMS: elapsed)
            }
            warmup.append(["kind": "ping", "elapsed_ms": try await ping()])
            for d in ["upload", "download"] { warmup.append(try await transfer(d, sizes[0], 0).json) }
            for r in 0..<rounds {
                pings.append(try await ping())
                for n in r % 2 == 0 ? sizes : Array(sizes.reversed()) {
                    for d in r % 2 == 0 ? ["upload", "download"] : ["download", "upload"] {
                        rows.append(try await transfer(d, n, r + 1))
                    }
                }
            }
            report["directions"] = try Dictionary(uniqueKeysWithValues: ["upload", "download"].map { d in
                (d, try estimate(rows.filter { $0.direction == d }))
            })
            report["http_ping_median_ms"] = median(pings)
            report["status"] = "COMPLETE"
        } catch {
            report["status"] = Task.isCancelled ? "CANCELLED" : "ERROR"
            report["error"] = error.localizedDescription
            report["directions"] = NSNull(); report["http_ping_median_ms"] = NSNull()
        }
        report["recorded_at_utc"] = ISO8601DateFormatter().string(from: Date())
        report["probe_total_ms"] = (ProcessInfo.processInfo.systemUptime - start) * 1000
        report["warmup"] = warmup; report["trials"] = rows.map(\.json); report["http_ping_samples_ms"] = pings
        return report
    }
}
