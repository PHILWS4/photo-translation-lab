import SwiftUI
import Darwin

struct LinkProbeView: View {
    @Binding var busy: Bool
    let serverAddress: String
    let environment: String
    @Environment(\.scenePhase) private var scenePhase
    @AppStorage("probeAddress") private var address = ""
    @State private var status = "独立测量，不运行识别或翻译。"
    @State private var logURL: URL?
    @State private var task: Task<Void, Never>?
    @State private var launched = false

    var body: some View {
        Section("4 · 链路测量（调度准备）") {
            TextField("http://电脑IP:8877", text: $address)
                .textInputAutocapitalization(.never).autocorrectionDisabled().keyboardType(.URL).disabled(busy)
            Button("使用翻译服务器的电脑地址（端口 8877）") {
                if var parts = URLComponents(string: serverAddress), parts.host != nil {
                    parts.port = 8877; parts.path = ""; parts.query = nil; parts.fragment = nil
                    address = parts.string ?? ""
                } else { status = "请先填写正确的翻译服务器地址。" }
            }.disabled(busy)
            Button("测量上下行与请求耗时（5 轮）") { start() }.disabled(busy)
            if task != nil { Button("取消测量", role: .cancel) { task?.cancel() } }
            Text(status).textSelection(.enabled)
            Text("电脑需另开 8877 探测服务。约传输 13 MiB 随机数据，不上传照片或文字；保持应用在前台。结果包含 HTTP 与设备开销，不是物理带宽，也不会自动切换 S0–S3。")
                .font(.caption).foregroundStyle(.secondary)
            if let logURL { ShareLink("导出本次链路日志", item: logURL) }
        }
        .onChange(of: scenePhase) { _, phase in
            if phase != .active { task?.cancel() }
        }
        .task {
            let args = ProcessInfo.processInfo.arguments
            guard !launched, let index = args.firstIndex(of: "--probe-address"), index + 1 < args.count else { return }
            launched = true; address = args[index + 1]
            for _ in 0..<40 where UIApplication.shared.applicationState != .active {
                try? await Task.sleep(nanoseconds: 500_000_000)
            }
            if !busy { start() }
        }
    }
    @MainActor private func start() {
        guard !busy else { return }
        busy = true; logURL = nil; status = "正在测量，请保持前台…"
        let endpoint = address
        task = Task { @MainActor in
            let idle = UIApplication.shared.isIdleTimerDisabled
            let battery = UIDevice.current.isBatteryMonitoringEnabled
            UIApplication.shared.isIdleTimerDisabled = true
            UIDevice.current.isBatteryMonitoringEnabled = true
            defer {
                UIApplication.shared.isIdleTimerDisabled = idle
                UIDevice.current.isBatteryMonitoringEnabled = battery
                busy = false; task = nil
            }
            let before = BenchmarkRunner.conditions()
            var report = await LinkProbe.collect(address: endpoint) {
                try await MainActor.run {
                    guard UIApplication.shared.applicationState == .active else {
                        throw LinkProbe.Failure(text: "应用离开前台，测量无效")
                    }
                    guard !ProcessInfo.processInfo.isLowPowerModeEnabled,
                          ProcessInfo.processInfo.thermalState == .nominal else {
                        throw LinkProbe.Failure(text: "请关闭低电量模式并等待手机降温后测量")
                    }
                }
            }
            var system = utsname(); uname(&system)
            let hardware = withUnsafePointer(to: &system.machine) {
                $0.withMemoryRebound(to: CChar.self, capacity: 1) { String(cString: $0) }
            }
            report["environment"] = environment; report["device_hardware"] = hardware
            report["app_version"] = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString")
            report["app_build"] = Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion")
            report["conditions_before"] = before; report["conditions_after"] = BenchmarkRunner.conditions()
            do {
                let directory = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
                    .appendingPathComponent("link-probes")
                try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
                let url = directory.appendingPathComponent("probe-\(UUID().uuidString).json")
                try JSONSerialization.data(withJSONObject: report, options: [.sortedKeys, .prettyPrinted]).write(to: url, options: .withoutOverwriting)
                logURL = url
                if report["status"] as? String == "COMPLETE" {
                    let ping = report["http_ping_median_ms"] as? Double ?? 0
                    let fits = report["directions"] as? [String: [String: Any]] ?? [:]
                    func rate(_ d: String) -> String {
                        guard let value = fits[d]?["application_effective_Bps"] as? Double else { return "无法可靠估计" }
                        return String(format: "%.2f MB/s（应用层）", value / 1_000_000)
                    }
                    status = String(format: "30 次传输校验通过；HTTP 往返中位数 %.2f ms。", ping)
                        + "\n上传：\(rate("upload"))\n下载：\(rate("download"))\n日志已保存。"
                } else {
                    status = "测量未完成：\(report["error"] as? String ?? "已取消")。失败日志已保存，未生成速率估计。"
                }
            } catch { status = "日志保存失败：\(error.localizedDescription)" }
        }
    }
}
