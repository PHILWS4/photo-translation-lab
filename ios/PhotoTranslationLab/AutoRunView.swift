import SwiftUI
import CryptoKit
import Darwin

struct AutoRunView: View {
    @Binding var busy: Bool
    let imageData: Data?
    let address: String
    let environment: String
    let deviceLabel: String
    @Binding var output: RunOutput?
    @Binding var message: String
    @State private var checkStarted = false
    @State private var autoLog: URL?
    @State private var detail = "开发原型：根据校准先验和当前请求延迟选择方案，尚未验证加速效果。"
    var body: some View {
        Section("AUTO · 自动选择（实验原型）") {
            Text(detail).font(.caption)
            Text("AUTO 可能上传原图、预处理图片或文字；清空服务器地址时只考虑本地方案。").font(.caption).foregroundStyle(.secondary)
            Button("自动选择并翻译") {
                guard let data=imageData else { return }
                busy=true; output=nil; message="AUTO 正在检查模型与网络…"
                Task { await run(data) }
            }.disabled(busy || imageData == nil)
            if let autoLog { ShareLink("导出 AUTO 决策日志",item:autoLog) }
        }
        .task {
            guard !checkStarted, ProcessInfo.processInfo.arguments.contains("--auto-check-address") else { return }
            checkStarted = true
            for _ in 0..<40 where UIApplication.shared.applicationState != .active {
                try? await Task.sleep(nanoseconds: 500_000_000)
            }
            guard !busy else { return }
            do {
                guard let sample = Bundle.main.url(forResource: "hello-sample", withExtension: "bin") else { throw LabError.message("缺少内置样例") }
                let data = try Data(contentsOf: sample)
                busy = true; output = nil; message = "AUTO 内置样例功能验收…"
                await run(data)
            } catch { message = error.localizedDescription }
        }
    }
    @MainActor private func run(_ data: Data) async {
        let started=ProcessInfo.processInfo.systemUptime
        let documents=FileManager.default.urls(for:.documentDirectory,in:.userDomainMask)[0]
        let folder=documents.appendingPathComponent("auto-runs/\(UUID().uuidString)")
        let report=folder.appendingPathComponent("decision.json")
        var log:[String:Any] = ["status":"PREPARING", "requested_mode":"AUTO", "execution_environment":environment,
            "input_sha256":SHA256.hash(data:data).map{String(format:"%02x",$0)}.joined(),
            "input_bytes":data.count,"recorded_at_utc":ISO8601DateFormatter().string(from:Date()),
            "app_build":Bundle.main.infoDictionary?["CFBundleVersion"] as? String ?? "unknown"]
        if ProcessInfo.processInfo.arguments.contains("--auto-check-address") { log["validation_input"] = "bundled-hello-functional-check" }
        let oldIdle=UIApplication.shared.isIdleTimerDisabled
        UIApplication.shared.isIdleTimerDisabled=true
        defer { busy=false; UIApplication.shared.isIdleTimerDisabled=oldIdle }
        func save() throws {
            try FileManager.default.createDirectory(at:folder,withIntermediateDirectories:true)
            try JSONSerialization.data(withJSONObject:log,options:[.sortedKeys]).write(to:report,options:.atomic)
            autoLog=report
        }
        func checkState() throws {
            guard UIApplication.shared.applicationState == .active,
                  ProcessInfo.processInfo.thermalState == .nominal,
                  !ProcessInfo.processInfo.isLowPowerModeEnabled else {
                throw LabError.message("AUTO 状态不满足：前台=\(UIApplication.shared.applicationState == .active)，温度=\(ProcessInfo.processInfo.thermalState.rawValue)（需 0），低电量模式=\(ProcessInfo.processInfo.isLowPowerModeEnabled)。")
            }
            try Task.checkCancellation()
        }
        do {
            log["before_thermal_state"]=ProcessInfo.processInfo.thermalState.rawValue
            log["before_application_state"]=UIApplication.shared.applicationState.rawValue
            log["before_low_power_mode"]=ProcessInfo.processInfo.isLowPowerModeEnabled
            try checkState(); _ = try ImageInput.source(data)
            var system=utsname();uname(&system)
            let machineSize=MemoryLayout.size(ofValue:system.machine)
            let hardware=withUnsafePointer(to:&system.machine){p in p.withMemoryRebound(to:CChar.self,capacity:machineSize){String(cString:$0)}}
            let resource: String
            switch hardware {
            case "iPhone16,2": resource = "auto-profile-15pm"
            case "iPhone17,1": resource = "auto-profile"
            default: throw LabError.message("当前机型尚未校准，建议手动选择 S3。")
            }
            log["profile_resource"] = resource
            guard let file=Bundle.main.url(forResource:resource,withExtension:"json") else { throw LabError.message("缺少 AUTO 校准配置。") }
            let bytes=try Data(contentsOf:file)
            let profile=try JSONDecoder().decode(AutoProfile.self,from:bytes);try profile.validate()
            guard hardware == profile.hardware, environment == profile.environment else { throw LabError.message("此 AUTO 配置不适用于当前机型或系统，需要单独校准。") }
            log["profile_sha256"]=SHA256.hash(data:bytes).map{String(format:"%02x",$0)}.joined()
            log["calibration_source_phase"]=profile.source_phase;log["calibration_batch"]=profile.source_batch
            log["input_seen_in_calibration"]=profile.calibration_inputs.values.contains(log["input_sha256"] as! String)
            log["outside_calibration_byte_range"]=data.count < profile.input_min || data.count > profile.input_max
            log["device_hardware"]=hardware
            #if NATIVE_OCR
            let local: any LocalInference = NativeLocalInference()
            #else
            let local: any LocalInference = PendingLocalInference()
            #endif
            var ocr=false;var translation=false
            do { let id=try await local.prepareOCR();ocr=id["ocr_manifest_sha256"] == profile.model["ocr_manifest_sha256"] }
            catch { log["local_ocr_error"]=error.localizedDescription }
            do { let id=try await local.prepareTranslation();translation=id["translation_manifest_sha256"] == profile.model["translation_manifest_sha256"] && id["translation_execution"] == profile.model["translation_execution"] }
            catch { log["local_translation_error"]=error.localizedDescription }
            let runner=PipelineRunner(local:local,logDirectory:folder)
            var samples:[Double]=[];var matches=false
            if !address.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty {
                for _ in 0..<3 {
                    try checkState()
                    let t=ProcessInfo.processInfo.systemUptime
                    do {
                        let health=try await runner.health(address)
                        matches=health.model == profile.model
                        if !matches { log["server_check"]="model_mismatch";break }
                        samples.append((ProcessInfo.processInfo.systemUptime-t)*1000)
                    } catch { log["server_check"]=error.localizedDescription;matches=false;break }
                }
            } else { log["server_check"]="no_server_address" }
            try checkState()
            let healthMS=matches && samples.count == 3 ? samples.sorted()[1] : nil
            let decision=try AutoPolicy.choose(profile,healthMS:healthMS,serverMatches:matches,localOCR:ocr,localTranslation:translation,decisionMS:(ProcessInfo.processInfo.systemUptime-started)*1000)
            log["local_ocr_available"]=ocr;log["local_translation_available"]=translation
            log["server_model_matches"]=matches
            log["health_samples_ms"]=samples
            log["decision"]=try JSONSerialization.jsonObject(with:JSONEncoder().encode(decision))
            guard let selected=decision.selected,let mode=Partition(rawValue:selected) else { throw LabError.message("AUTO 当前没有可用方案，详情已记录。") }
            log["status"]="SELECTED";try save()
            message="AUTO 已选择 \(selected)，正在执行…"
            let result=try await runner.run(data:data,mode:mode,address:address,environment:environment,deviceLabel:deviceLabel)
            log["status"]=result.measurement.status;log["actual_mode"]=result.measurement.mode.rawValue
            log["pipeline_task_id"]=result.measurement.task_id;log["pipeline_duration_ms"]=result.measurement.duration_ms
            let keys = mode == .S0 ? ["ocr_manifest_sha256", "translation_manifest_sha256", "translation_execution"] : Array(profile.model.keys)
            guard keys.allSatisfy({result.measurement.model[$0] == profile.model[$0]}) else { throw LabError.message("执行期间模型标识发生变化，本次 AUTO 结果无效。") }
            log["total_to_result_ms"]=(ProcessInfo.processInfo.systemUptime-started)*1000
            log["after_thermal_state"]=ProcessInfo.processInfo.thermalState.rawValue
            log["after_application_state"]=UIApplication.shared.applicationState.rawValue
            log["after_low_power_mode"]=ProcessInfo.processInfo.isLowPowerModeEnabled
            try save();output=result
            detail="选择 \(selected)；总耗时 \(String(format:"%.0f",log["total_to_result_ms"] as! Double)) ms（含准备、决策和执行）。该估计尚未独立验证。"
            message="AUTO \(selected)：\(result.measurement.status)"
        } catch {
            log["status"]="ERROR";log["error"]=error.localizedDescription
            log["after_thermal_state"]=ProcessInfo.processInfo.thermalState.rawValue
            log["after_application_state"]=UIApplication.shared.applicationState.rawValue
            log["after_low_power_mode"]=ProcessInfo.processInfo.isLowPowerModeEnabled
            log["total_to_error_ms"]=(ProcessInfo.processInfo.systemUptime-started)*1000
            do { try save() } catch { message="AUTO 日志保存失败：\(error.localizedDescription)";return }
            message="AUTO 停止：\(error.localizedDescription)";detail="失败记录已保存；没有自动换方案重跑。"
        }
    }
}
