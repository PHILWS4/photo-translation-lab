# AUTO 故障验收与精简对比

## 真机功能检查

仅使用匹配配置的 iPhone 16 Pro（iPhone17,1，iOS 27.2.1）和 build 8。由 Mac 端确认签名、安装与日志导出。15 Pro Max 缺少匹配先验。每项仅运行一次打包的 Hello 样例，保持前台、正常温度、关闭低电量模式。异常时记录并停止。先用正常服务核对 /health 的 model 与 auto-profile.json 完全一致。

以下为隔离的测试服务。仅在可信局域网运行，把 IP 替换为电脑的局域网 IPv4。按需逐条启动，用 Ctrl+C 关闭。正常服务继续使用 8765。故障服务只返回测试错误，禁止用于性能测量。

```powershell
.\.venv\Scripts\python.exe -X utf8 -m uvicorn scripts.auto_fault_server:model_mismatch --host <电脑IP> --port 8878
.\.venv\Scripts\python.exe -X utf8 -m uvicorn scripts.auto_fault_server:post_failure --host <电脑IP> --port 8879
```

在 Xcode 用启动参数 `--auto-check-address http://电脑IP:端口` 指向对应服务。每次只连一台手机。保留各次 Documents/auto-runs/<UUID>/decision.json、ios-runs.jsonl 和对应服务访问记录，分享前去除地址、个人信息和错误正文中的敏感内容。

| 场景 | 预期与判据 |
| --- | --- |
| 8878 指纹不符 | 一次 health 后 server_check 为 model_mismatch，远端全部排除。两项本地准备成功时选择并执行 S0，零流水线上传，服务无 POST。 |
| 8879 选定后失败 | 三次探测成功，若选 S1–S3，流水线再检查一次 health，随后唯一一次 POST 返回 503。decision.selected 与唯一流水线记录的 mode 相同，两处均 ERROR，流水线 error 为 TASK_FAILED，决策含 total_to_error_ms、无 total_to_result_ms，无改用 S0 的第二条记录。若选 S0 或 POST 未到达，标记未覆盖，不强制改策略。 |
| 物理断网 | 保留有效服务器地址，关闭蜂窝、Wi-Fi 和其他网络通道，确认没有 USB 网络共享。探测失败且本地可用时选 S0。记录等待时间，结束后恢复网络。 |

build 8 在 runner 抛错时尚未回填 pipeline_task_id 和 actual_mode。此时依据同一 UUID 目录、唯一流水线记录及服务请求交叉核对，缺少日志则标为证据不足。成功时另核对任务 ID。Windows 测试只覆盖服务行为。

## 精简性能对比（待批准，未运行）

先完成故障验收，冻结配置、服务器和网络。换用 Windows 服务器需重新校准。固定方案在 Mac 端补齐与 AUTO 等价的外层单调时钟，从收到图片字节到返回结果，包含准备和健康检查，排除选图、渲染和最终日志写入。保留原 duration_ms。未补齐时仅检查功能，不能据此计算加速。

从未参与拟合的独立图片中预先按字节数选小、中、大各一张并登记哈希。一个稳定网络下，五种模式各预热一次并单列。每图三轮，每轮各运行 AUTO、S0、S1、S2、S3 一次，用固定种子 42 打乱轮内次序并保存次序。共 45 次正式请求和 5 次预热。原 400 次计划保持暂停。

逐图逐轮配对，以 S0 为预设主基线，报告 AUTO 完整耗时减各固定方案完整耗时的中位数和原始差值。单列失败、异常状态、实际选择、决策开销及输出差异。只比较同轮双方成功、状态正常且输出可比的样本，列明有效分母，不补跑替换失败。三轮只能作探索性描述。
