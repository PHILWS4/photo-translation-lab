import Foundation
@main struct Checks {
 static func main() throws {
  let profile=try JSONDecoder().decode(AutoProfile.self,from:Data(contentsOf:URL(fileURLWithPath:CommandLine.arguments[1])))
  try profile.validate()
  func pick(_ h:Double?,_ matches:Bool=true,_ o:Bool=true,_ t:Bool=true) throws -> AutoDecision {
    try AutoPolicy.choose(profile,healthMS:h,serverMatches:matches,localOCR:o,localTranslation:t,decisionMS:17)
  }
  let offline=try pick(nil);assert(offline.selected == "S0")
  let mismatch=try pick(10,false);assert(mismatch.selected == "S0")
  let unavailable=try pick(nil,true,false,false);assert(unavailable.selected == nil)
  let fast=try pick(0.001)
  let expectedFast=profile.plans.map { mode,p -> (String,Double) in
   let network = mode == "S0" ? 0.0 : 0.001 * (1 + p.request_residual_ms / p.reference_health_ms)
   return (mode,p.outside_http_ms + p.server_ms + network)
  }.min { a,b in a.1 == b.1 ? a.0 < b.0 : a.1 < b.1 }
  assert(fast.selected == expectedFast?.0)
  let slow=try pick(1e9);assert(slow.selected == "S0")
  let remote=try pick(1,true,false,false);assert(["S1","S3"].contains(remote.selected!))
  let first=try pick(5)
  let second=try AutoPolicy.choose(profile,healthMS:5,serverMatches:true,localOCR:true,localTranslation:true,decisionMS:24)
  assert(first.selected == second.selected)
  for (a,b) in zip(first.candidates,second.candidates) {assert(abs(b.predicted_ms!-a.predicted_ms!-7)<0.0001)}
  for bad in [Double.nan,Double.infinity,-1,0] {
   do { _=try pick(bad);fatalError("Invalid health accepted") } catch AutoPolicyError.invalid {}
  }
  print("AUTO pure-policy checks passed; synthetic network scenarios, not device performance")
 }
}
