import Foundation
import UIKit
import CryptoKit
import Darwin

enum ImageFeatureSelfTest {
    @MainActor static func run(environment: String) async -> (String, URL?) {
        let idle = UIApplication.shared.isIdleTimerDisabled
        let battery = UIDevice.current.isBatteryMonitoringEnabled
        UIApplication.shared.isIdleTimerDisabled = true; UIDevice.current.isBatteryMonitoringEnabled = true
        defer { UIApplication.shared.isIdleTimerDisabled = idle; UIDevice.current.isBatteryMonitoringEnabled = battery }
        var rows = [[String: Any]](), errors = [String]()
        let start = ProcessInfo.processInfo.systemUptime
        do {
            for _ in 0..<40 where UIApplication.shared.applicationState != .active {
                try await Task.sleep(nanoseconds: 500_000_000)
            }
            let root = Bundle.main.resourceURL!.appendingPathComponent("Fixtures")
            let ref = try JSONSerialization.jsonObject(with: Data(contentsOf: root.appendingPathComponent("reference.json"))) as! [String: Any]
            let cases = ref["cases"] as! [[String: Any]]
            for fixture in cases {
                let name = fixture["name"] as! String
                let readStart = ProcessInfo.processInfo.systemUptime
                let data = try Data(contentsOf: root.appendingPathComponent(name + ".bin"))
                let readMS = (ProcessInfo.processInfo.systemUptime - readStart) * 1000
                guard SHA256.hash(data: data).map({ String(format: "%02x", $0) }).joined() == fixture["input_sha256"] as? String else {
                    throw ImageFeatures.Failure(text: "内置图片哈希不匹配")
                }
                for repetition in 0...5 {
                    try Task.checkCancellation()
                    let before = BenchmarkRunner.conditions()
                    guard UIApplication.shared.applicationState == .active,
                          ProcessInfo.processInfo.thermalState == .nominal,
                          !ProcessInfo.processInfo.isLowPowerModeEnabled else {
                        throw ImageFeatures.Failure(text: "需保持前台、正常温度及非低电量模式")
                    }
                    // Run outside the main actor; diagnostics do not block UI interaction.
                    let features = try await Task.detached { try ImageFeatures.extract(data) }.value
                    let after = BenchmarkRunner.conditions()
                    let valid = UIApplication.shared.applicationState == .active
                        && ProcessInfo.processInfo.thermalState == .nominal && !ProcessInfo.processInfo.isLowPowerModeEnabled
                    rows.append(["sample": name, "repetition": repetition,
                                 "phase": repetition == 0 ? "first_per_image" : "repeat",
                                 "features": features, "before": before, "after": after,
                                 "input_read_ms_once": repetition == 0 ? readMS : 0, "valid_conditions": valid])
                    guard valid else { throw ImageFeatures.Failure(text: "测量中运行状态变化，保留记录但不算通过") }
                }
            }
        } catch { errors.append(error.localizedDescription) }
        var sys = utsname(); uname(&sys)
        let hardware = withUnsafePointer(to: &sys.machine) { $0.withMemoryRebound(to: CChar.self, capacity: 1) { String(cString: $0) } }
        let report: [String: Any] = ["status": errors.isEmpty && rows.count == 48 ? "COMPLETE" : "ERROR",
            "environment": environment, "device_hardware": hardware, "app_build": Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") ?? "unknown",
            "feature_version": ImageFeatures.version, "recorded_at_utc": ISO8601DateFormatter().string(from: Date()),
            "diagnostic_total_ms": (ProcessInfo.processInfo.systemUptime - start) * 1000,
            "scope": "Bundled synthetic fixture feature/cost check only; no OCR, translation, network or AUTO; feature timer includes hash, excludes file read and report serialization",
            "cases": rows, "errors": errors]
        do {
            let root = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0].appendingPathComponent("feature-checks")
            try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
            let url = root.appendingPathComponent("features-\(UUID().uuidString).json")
            try JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys]).write(to: url, options: .withoutOverwriting)
            return ("图像特征自检：\(report["status"]!)，\(rows.count) 条记录。\(errors.joined(separator: "；"))", url)
        } catch { return ("特征报告保存失败：\(error.localizedDescription)", nil) }
    }
}
