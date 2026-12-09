import Foundation

struct AutoProfile: Codable {
    struct Prior: Codable {
        let outside_http_ms: Double
        let server_ms: Double
        let request_residual_ms: Double
        let reference_health_ms: Double
    }
    let version: String
    let source_phase: String
    let source_batch: String
    let source_sha256: String
    let hardware: String
    let environment: String
    let model: [String:String]
    let plans: [String:Prior]
    let input_min: Int
    let input_max: Int
    let calibration_inputs: [String:String]
    func validate() throws {
        guard version == "auto-health-ratio-dev-v1", ["pilot","formal"].contains(source_phase),
              input_min > 0, input_max >= input_min, !calibration_inputs.isEmpty,
              Set(plans.keys) == Set(["S0","S1","S2","S3"]) else { throw AutoPolicyError.invalid }
        for (mode,p) in plans {
            guard [p.outside_http_ms,p.server_ms,p.request_residual_ms,p.reference_health_ms].allSatisfy({$0.isFinite && $0 >= 0}) else { throw AutoPolicyError.invalid }
            if mode != "S0" && p.reference_health_ms <= 0 { throw AutoPolicyError.invalid }
            if mode == "S0" && (p.server_ms != 0 || p.request_residual_ms != 0 || p.reference_health_ms != 0) { throw AutoPolicyError.invalid }
        }
    }
}
enum AutoPolicyError: Error { case invalid }
struct AutoCandidate: Codable {
    let mode: String
    let predicted_ms: Double?
    let reason: String
    let health_ratio: Double?
}
struct AutoDecision: Codable {
    let method: String
    let selected: String?
    let candidates: [AutoCandidate]
    let decision_ms: Double
}
enum AutoPolicy {
    static func choose(_ profile: AutoProfile, healthMS: Double?, serverMatches: Bool,
                       localOCR: Bool, localTranslation: Bool, decisionMS: Double) throws -> AutoDecision {
        try profile.validate()
        guard decisionMS.isFinite && decisionMS >= 0 else { throw AutoPolicyError.invalid }
        if let h=healthMS, !h.isFinite || h <= 0 { throw AutoPolicyError.invalid }
        let candidates = ["S0","S1","S2","S3"].map { mode -> AutoCandidate in
            let p=profile.plans[mode]!
            var reason=""
            if (mode == "S0" || mode == "S2") && !localOCR { reason="local_ocr_unavailable" }
            if mode == "S0" && !localTranslation { reason="local_translation_unavailable" }
            if mode != "S0" && (healthMS == nil || !serverMatches) { reason="server_unavailable_or_model_mismatch" }
            if !reason.isEmpty { return AutoCandidate(mode:mode,predicted_ms:nil,reason:reason,health_ratio:nil) }
            // This scales the observed HTTP residual (including queue/HTTP costs), not a physical bandwidth term.
            let ratio = mode == "S0" ? 1 : healthMS! / p.reference_health_ms
            let total = p.outside_http_ms + p.server_ms + p.request_residual_ms * ratio + (mode == "S0" ? 0 : healthMS!) + decisionMS
            guard total.isFinite else { return AutoCandidate(mode:mode,predicted_ms:nil,reason:"prediction_overflow",health_ratio:nil) }
            return AutoCandidate(mode:mode,predicted_ms:total,reason:"empirical_health_ratio_heuristic",health_ratio:ratio)
        }
        let best=candidates.filter{$0.predicted_ms != nil}.min { a,b in
            a.predicted_ms! == b.predicted_ms! ? a.mode < b.mode : a.predicted_ms! < b.predicted_ms!
        }
        return AutoDecision(method:profile.version,selected:best?.mode,candidates:candidates,decision_ms:decisionMS)
    }
}
