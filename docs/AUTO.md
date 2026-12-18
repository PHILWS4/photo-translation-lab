# AUTO 第一版开发原型

build 8 已随 3006875 发布。后文“未推送”描述的是历史状态。Windows 故障服务、真机验收步骤与精简对比设计见 [AUTO 验收方案](AUTO_CHECKS.md)。

2026-12-09，iOS build 8 源码新增独立的“自动选择并翻译”入口，固定 S0–S3 枚举、批量入口、生产推理和计时实现保持原样。本地策略检查、iOS Release 编译和签名安装已完成。16 Pro 降温后完成服务器超时→S0、空地址→S0、热点可达→S3 三项单次样例检查；均返回成功。基本选择流程已验证，尚未验证所有故障分支或性能收益。

## 使用与行为

选图、填写服务器地址后点击 AUTO。它先校验图片与配置，准备本地模型，检查设备状态，再对翻译服务器做 3 次真实 health 请求，取耗时中位数。选择一个可用方案后调用原 `PipelineRunner`，显示相同的 OCR/译文结果。不读取该图片当前任务的 OCR 结果、实际耗时或事后最快方案来选择。

没有服务器地址、连接失败或服务器模型不匹配时，远端方案不可选；仅本地 OCR/翻译准备成功且指纹匹配时才可选 S0。本地模块准备失败分别排除依赖它们的方案。无可用方案明确报错；已选方案执行失败不会悄悄改用另一方案。执行后再次核对模型标识，变化则结果标记无效。AUTO 可能上传原图、预处理图或文字，界面已说明；普通日志不保存这些正文。

配置目前仅适配 pilot-05 的 iPhone17,1 / iOS 27.2.1。其他机型、系统不匹配会拒绝运行；15 Pro Max 不能借用这份先验。这不是系统最低版本限制，而是校准适用范围限制。服务器检查只能验证现有 health 返回的模型标识，尚不能验证服务器硬件/负载变化，因此换服务器也应重新校准。

## 首版预测口径

已安装的独立带宽探测尚无与 pilot-05 对应的参考结果，无法直接拼成完整物理传输模型。AUTO 本版使用 `auto-health-ratio-dev-v1`，与 `lab/scheduling.py` 的理论费用公式分开命名，不能混写。

来源为完整校准试跑 pilot-05：只取 40 条 pilot，保留 source_phase=pilot，预热不参与拟合。每图先取中位数，再对图片取中位数，各方案分别估计：

- `outside_http_ms = duration_ms - request_ms`，含客户端计算和请求外开销。
- `server_ms = 服务器 trace 阶段之和`。
- `request_residual_ms = request_ms - server_ms`，包含传输、排队、HTTP/序列化等混合开销，不能当纯网络时间。
- `reference_health_ms` 为该方案历史健康请求耗时中位数。

远端方案预测为：`outside_http + server + request_residual × 当前health中位数/参考health + 当前health中位数 + 已付决策耗时`。最后单独的 health 项对应原流水线执行时仍会进行的健康检查；前面的三个探测及模型准备已计入共同决策耗时。S0 预测仅为其 `outside_http + 已付决策耗时`。没有重复加入 request_ms 与 server_ms。

**比例缩放是未经独立验证的启发式**，health 不等于物理 RTT，health 比例也不等于带宽比例；历史排队变化、图片文字量和当前服务器负载均可能使预测失准。各方案采用常数先验，不假装具有准确的内容工作量预测。输入超过校准字节范围及命中校准图片会写入日志。此前的预测误差与跨方案识别差异仍然存在，不能用训练图片选择效果宣称泛化或加速。

## 日志与费用

每次创建 `Documents/auto-runs/<UUID>/decision.json`，选定后、执行前先保存决策；生产日志放在同一目录的 ios-runs.jsonl。记录候选、排除理由、预测值、health 样本、配置哈希、来源阶段、实际方案和 task_id，成功和错误均保存。模型准备、探测、配置读取、选择等已付成本在 decision_ms 中，total_to_result_ms 从 AUTO 开始到返回结果，包含执行阶段的模型准备/健康检查；最终日志编码和 UI 渲染不在该指标内。不能直接拿它与排除这些开销的固定方案 duration_ms 比较并声称收益。

同目录固定方案日志中 mode 仍为实际 S0/S1/S2/S3；AUTO 记录另有 requested_mode=AUTO。错误时不虚构结果耗时；保存 total_to_error_ms。开始前及决策前要求前台、正常温度、非低电量；执行结束再记录状态，状态异常结果不可声称正常性能样本。期间禁用自动锁屏，结束后恢复原值。

## 验证和后续

本地纯 Swift 检查覆盖快/慢网络选择切换、无网络、模型不匹配、本地模块缺失、无可用方案、无效值及决策开销计入。网络数字为测试情景，不是真机结果。Python 导出器检查图片等权、预热排除、负值/NaN/异常状态拒绝，全套测试 74 项通过；模型及打包 Hello 字节校验通过。

```bash
PYTHONPATH=. .venv/bin/python scripts/build_auto_profile.py /完整批次目录 --output /新配置.json
xcrun swiftc -module-cache-path results/auto-dev/cache ios/PhotoTranslationLab/AutoPolicy.swift ios/AutoPolicyChecks.swift -o results/auto-dev/policy-checks
results/auto-dev/policy-checks ios/PhotoTranslationLab/auto-profile.json
```

下一步只做少量真机功能验收：正常网络、空地址本地选择、不可达服务器、执行失败保留日志；核对实际模式与完整开销后，再冻结策略并用独立图片评价。按用户最新安排，暂停原 400 次正式采集，后续可采用每组 3 次重复；评测集尚未用于开发。

## 12 月 9 日真机尝试记录

build 8 已安装到 16 Pro。单次功能验收可用启动参数 `--auto-check-address http://电脑地址:8765`，或用 `--auto-check-address none` 仅考虑本地；参数只影响这次验收，不修改保存的服务器地址。入口复用同一 AUTO 执行函数、原始打包 Hello 样例，只运行一次，日志标记 validation_input；不是性能批次。

本次两次启动均未进入选择或推理。第二次记录 before/after thermal=1、application_state=0、low_power=false；首次缺细分状态，不能倒推其具体原因。证据见 validation/ios-build8-auto-attempt-20261209.json。用户已暂停，不自动重试。正常网络、空地址、服务器不可达三项仍待验证；空地址验证也不能替代物理断网验证。

## 降温后基础功能验收通过

2026-12-09 恢复后，上述三项检查均通过。原始 Hello PNG、profile 哈希、实际方案、task_id、P/O/C/T 位置、预测公式、计时关系和前后设备状态逐条核对。摘要见 [基础验收证据](validation/ios-build8-auto-basic-20261209.json)。总耗时分别为超时选择 S0 11621.97 ms、空地址 S0 1276.22 ms、热点 S3 1255.64 ms；每种仅一次，不是性能比较。

超时等待保留在 AUTO 完整耗时内。空地址没有 health 请求，两次 S0 的流水线均未上传图片/文字；超时场景仍有决策 health 请求，不能说 AUTO 全流程零网络。尚未做物理断网、选定后执行失败和模型不符的真机验收。评测集未使用，报告未改，AUTO 未推送。
