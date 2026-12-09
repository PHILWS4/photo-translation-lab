# 动态调度：当前基础模块与运行方法

更新日期：2026-12-09。已实现成本预测、命令行入口、独立 HTTP 链路探测；另新增 [iOS AUTO 开发原型](AUTO.md)，已通过本地检查与编译，已装到 16 Pro，降温后通过服务器超时、空地址和热点连通三项基础功能检查；未完成全部故障分支验收，也未做性能比较或网络整形实验。S0–S3 生产行为和模型保持不变。

AUTO 首版采用单独命名的 health 比例启发式，复用 12 月 8 日完整校准试跑，不把下方理论模型中的缺失费用填成零。下文各日期记录为此前预测研究，不能当成当前 AUTO 实现或收益证据。

## 分阶段预测与排序敏感性（12 月 6 日）

新增 lab/stage_prediction.py 的 stage-log-ridge-v1：P 用原始字节数/像素数的对数，O 用 max1600 近似处理像素数、暗像素比例和双向邻接差，T 再增加熵，C 用训练图像中位数。输入均在 OCR 前可取得，不使用识别文本、输出 token 数或测试阶段耗时。每方案、每阶段单独训练；目标为 log1p(ms)，训练均方误差加固定 10 倍系数平方惩罚，截距不惩罚。训练集标准化，常数特征忽略；输出限制在训练阶段耗时范围内，范围外特征/预测截断均记入诊断，不能将范围当置信区间。固定参数未按留图结果调优，载荷模型维持常数基线。

```bash
PYTHONPATH=. .venv/bin/python scripts/calibrate_scheduler.py /完整批次目录 --method stage-log-ridge-v1 --features /features.json --output results/stage-new
```

三批计算耗时相对误差中位数为 65.7% / 65.3% / 18.1%，常数基线为 32.1% / 32.2% / 16.5%；平均绝对误差同样没有改善。P 的阶段平均绝对误差三批均下降，新八图 O 从约 70.3 ms 降至 63.0 ms，但 T 未改善。因此暂不替换基线。逐图、逐阶段结果与训练系数在 results/stage-prediction-20261206，汇总 docs/validation/stage-prediction-20261206.json。

另外新增 scripts/compare_prediction_ranks.py：离线比较“预测计算耗时最小方案”与“实际计算耗时最小方案”。保持整图留出，实际值仅用于事后评分；必须四方案都存在正常成功比较才计入。16 Pro 可比较 4 图，基线选对 2 图、分阶段模型 3 图；15 Pro Max 原图均 3/4，新八图均 6/8。两个设备的原五图有重合，不能把这些计数当独立图像准确率；失败图不算成功比较。结果见 docs/validation/compute-rank-sensitivity-20261206.json。

```bash
.venv/bin/python scripts/compare_prediction_ranks.py /基线leave-image-out.json /新模型leave-image-out.json --output results/rank-new.json
```

**排序检查排除了传输、排队、编解码、健康检查和决策费用，不是 AUTO 或端到端收益。** 它说明绝对误差与方案选择需分别评估；后续优先补独立输入、同网络下的完整四方案校准与完整成本验证，避免继续在同一 13 图上反复挑模型。手机仍为 build 7，本轮未修改 App、正式报告或推送。

最新进展：build 7 已在 16 Pro 验证决策前图像统计特征提取，8 个内置合成样例共 48 条记录通过，特征与 Mac 参考一致；重复提取中位数 2.384 ms。特征包含尺寸、亮度/对比度、暗像素比例、熵与邻接差，不包含 OCR 文字。详见 docs/IOS.md 和 docs/validation/ios-build7-image-features-iphone16pro.json。真实图片的预测对照见下文；该合成样例耗时不能直接外推大照片，也不能忽略线程调度等完整决策开销。

随后已完成 13 张历史真实图的 Mac 特征提取和内容近邻开发对照（下文）。真实图片的手机提取时间、独立评测与在线 AUTO 仍未完成。

## 真实图内容特征对照

新增 Mac 工具 ios/ImageFeatureBatch.swift，复用手机 ImageFeatures.swift；scripts/build_feature_manifest.py 按批次 config 中的哈希寻找输入，不按相似文件名挑图。已核对并提取 13 张真实图片：原图 02 使用 02-printed.jpg，04 使用 04-rules.jpg；同目录同编号候选不能替代。原始图片未修改或重新发布，特征文件在 results/content-prediction-20261205/features.json；其中 extraction_ms 是 Mac 测量，不能当手机开销。

实验方法 nearest-content-zscore-v1 位于 lab/content_features.py：固定 9 个决策前特征（文件大小/宽/高的对数、亮度均值/标准差、暗像素比例、熵、水平/垂直邻接差），按各方案的有效训练图片均值和总体标准差标准化，再取等权平方距离最近的 1 张图；常数特征不参与距离，单独标记。参考图哈希、标准化参数和超出训练范围的特征均记录。没有使用待测图片标签或其他图片的特征来计算训练尺度，也没有搜索权重或近邻数量。缺特征、版本错误或字节数不一致显式拒绝。

三批继续采用相同的整图留出和成功/状态过滤。内容近邻的计算耗时相对误差中位数分别为 267.2%（16 Pro 原五图）、266.0%（15 Pro Max 原五图）、15.8%（新八图）；对应平均绝对误差约 3394.7、3476.3、229.4 ms。新八图的中位数比常数基线 16.5% 略低，但平均绝对误差从 202.7 ms 增至 229.4 ms，不能宣称总体改善。其余两批明显恶化，所以不晋升生产。

按阶段分解绝对误差，T 占各阶段绝对误差总和约 78.8%、78.3%、54.9%。这只是该开发集的误差来源分析，不是端到端误差的可加百分比，也不是因果或显著性结论。汇总见 docs/validation/content-prediction-20261205.json，逐图对照和来源哈希保存在本机。下一步应分别改进 OCR/翻译工作量估计、记录预测不确定性，并补独立图片；不通过反复调整同一开发集的特征权重来宣称泛化能力。

复验流程（路径替换为实际目录，输出均须不存在）：

```bash
.venv/bin/python scripts/build_feature_manifest.py --batches /完整批次目录 --images /原图目录 --output results/content-new/manifest.json
xcrun swiftc -O -module-cache-path results/content-new/cache -parse-as-library ios/PhotoTranslationLab/ImageFeatures.swift ios/ImageFeatureBatch.swift -o results/content-new/extract
results/content-new/extract results/content-new/manifest.json results/content-new/features.json
PYTHONPATH=. .venv/bin/python scripts/calibrate_scheduler.py /完整批次目录 --method nearest-content-zscore-v1 --features results/content-new/features.json --output results/content-new/evaluation
```

## 成本预测

### 历史校准基线（12 月 5 日新增）

`lab/calibration.py` 与 `scripts/calibrate_scheduler.py` 已实现单个完整 iOS 批次的阶段耗时/请求体大小先验。它是用于发现预测问题的开发基线，**不是已经可执行的 AUTO 配置，也不能直接作为 lab.scheduling CLI 的完整输入**。未测得的网络、编解码、排队、后续健康检查费用保持缺失，不补零。

```bash
PYTHONPATH=. .venv/bin/python scripts/calibrate_scheduler.py /完整批次目录 --output results/calibration-new
```

输入目录需包含 config.json、metadata.json、progress.json、trials.jsonl、ios-runs.jsonl。先复用批次审计器检查完整性与原始日志一致性；输出目录必须不存在。输出 calibration.json 和 leave-image-out.json，不含识别原文和译文。

- 每批独立，不混合两台手机或不同网络批次。记录设备、系统、模型、客户端版本和预处理；上下文不匹配时拒绝复用。服务器硬件/运行库及当前就绪状态仍需另外核对。
- 每个方案分别保留 P/O/C/T 先验，避免将 S3 与端侧预处理导致的不同工作量混为同一阶段均值。S0 的 model.preprocess 与其他方案不同是既有协议事实，单独记录 preprocess_by_plan，并拒绝同一方案内预处理标识变化。
- 同一图片先对重复次数取中位数，再对图片取中位数，避免重复多的图片占据更大权重。S1/S2 载荷暂用常数中位数；S3 使用决策时已知的原始字节数加历史 multipart 开销。没有免费使用本次任务执行 OCR 后才知道的文本量。
- ERROR/NO_TEXT 和状态异常不用于成功耗时拟合，仍计数保留。该预测以成功返回为条件，不预测失败概率，也不证明译文正确。
- 留一图检查会移除该图的全部方案及全部重复记录，再预测被留出的图片；不将同图的 10 次重复随机分成训练和测试。既有图片已用于诊断，所以这仍是开发检查，不能当最终独立评测。

三批共 720 条正式记录，639 条成功且前后状态正常的记录用于拟合；80 条失败及 1 条成功但温度变化的记录单列。留一图可比较的图片×方案单元分别为 16 Pro 16 个、15 Pro Max 原五图 16 个、新八图 32 个；计算阶段总耗时相对误差中位数分别约 32.1%、32.2%、16.5%，最大约 84.8%、85.9%、59.8%。这些误差不是端到端延迟收益；失败图不能构造成功耗时真值。

本机结果在 results/calibration-20261205；可审阅汇总见 docs/validation/calibration-baseline-20261205.json。当前常数先验误差偏大，不晋升手机 AUTO。下一步应比较只用决策前可获取图像特征的预测方法、保留预测不确定性，并补独立图片；本次不把 11 月的耗时与 12 月热点速率拼成新实验结果。

### 文件大小近邻对照（未晋升生产）

校准结构 v2 另存逐图中位数与输入字节数，默认仍是 constant-v1。指定 `--method nearest-log-bytes-v1` 可用训练图片中 `abs(log(待测字节数 / 训练字节数))` 最小的 1 张图作为参考，分别估计各方案的计算阶段与载荷；距离相同按输入哈希确定顺序。S3 仍使用本次实际输入字节数加历史封装开销。记录参考图哈希及是否超出该方案训练字节数范围；该标志不是经过校准的置信区间。固定使用 1 个近邻，未根据留出结果挑选邻居数。

```bash
PYTHONPATH=. .venv/bin/python scripts/calibrate_scheduler.py /完整批次目录 --method nearest-log-bytes-v1 --output results/calibration-nearest-new
```

同一留图划分、同一有效状态过滤下，三批计算耗时相对误差中位数从常数基线的 32.1% / 32.2% / 16.5% 变为近邻的 260.3% / 260.4% / 45.4%；平均绝对误差也均增大。结果见 docs/validation/calibration-estimator-comparison-20261205.json，逐图证据位于 results/calibration-20261205/comparison。只基于文件大小的近邻方法没有改善该开发集，不用于手机 AUTO；也不把单个图片×方案误差改善当总体显著性证据。下一步需比较决策前可获得的图像内容特征，单独计入特征提取开销，并在独立输入上验证。

`lab/scheduling.py` 是无网络、无推理副作用的纯计算模块。输入各阶段在端/云的预计耗时、预计请求/响应体大小、上下行速率、往返时间、排队、编解码、探活与决策开销，返回每个方案的费用分解、不可用原因和最低预计耗时方案。没有可用方案时返回 NO_FEASIBLE_PLAN，不盲目强制 S0。

成本口径：

`总预测 ms = 方案内 P/O/C/T 时长之和 + 上传 B / 上行 Bps × 1000 + 下载 B / 下行 Bps × 1000 + RTT + 排队 + 编解码 + 后续探活 + 已付决策开销`

- S0 无上传/下载、请求 RTT、远端排队及后续探活费用，但已经花掉的决策/探测成本不能抹去。
- `decision_ms` 是所有选择都已支付的成本；如果链路探测已完成，应将整个 probe_total_ms 纳入其中。`health_ms` 只填之后仍需执行的远端健康检查，避免重复计费。
- S2 比 S0 多的是文本上传和译文下载，不能使用“图片大小减文本大小”。
- 单位为 B/s 而不是 bit/s；4 Mbps = 500000 B/s。上下行分别填写。
- 缺少阶段、载荷、网络估计时排除依赖它的方案，不把缺失值变成零。拒绝负值、NaN、无穷、零带宽。
- 本地翻译不可用不影响 S2；本地 OCR 不可用时 S0/S2 不可选。服务器不可用或模型不匹配时禁用远程方案。
- 当前假设模型已准备、每个远程任务一次推理请求、无并行重叠。冷启动、输入尺寸/句段上限等仍由调用方校验，尚未包含自动失败回退。

命令行示例：

```bash
.venv/bin/python -m lab.scheduling docs/examples/scheduler-synthetic.json --output results/synthetic-choice.json
```

该 JSON 是**人工构造的算术示例**，不是手机数据；结果明确标记 prediction_not_measurement 并携带来源说明和输入哈希。示例选择 S2，预计 255 ms；S0 614 ms，仅用于核对单位和费用项，不能放入实验结果表。

接入真实调度前，阶段与载荷预测必须来自本次任务开始前可获得的信息。不能事后读取该任务的四方案日志选最快，再声称在线调度；也不能免费使用还未执行 OCR 才能知道的字符数或行数。

## 独立链路测量

使用 `lab/probe_server.py` 开独立端口，不改原翻译服务或其 OpenAPI 契约，不加载模型、不保存上传内容。仅在可信本机/局域网运行。

电脑终端 1：

```bash
.venv/bin/python -m uvicorn lab.probe_server:app --host 127.0.0.1 --port 8877
```

电脑终端 2：

```bash
.venv/bin/python -m lab.link_probe http://127.0.0.1:8877 --rounds 5 --output results/link-loopback.json
```

跨设备时服务改为 `--host 0.0.0.0`，客户端填电脑的实际局域网 IP。iOS build 6 已新增独立 Swift 客户端和界面入口，见 [IOS.md](IOS.md)；Mac 可双击 `启动链路探测服务.command`。只有取得手机日志并核对环境/硬件后，才能计入真机数据；Windows 尚未实测。

探测使用随机字节，三档大小 1 KiB、256 KiB、1 MiB，默认 5 轮。交替大小与上传/下载顺序；连接预热单列，长度与 SHA256 必须匹配，下载禁用缓存/压缩。上传超过 1 MiB、空请求或非法下载大小均拒绝。Python CLI 出错保存 ERROR、estimates=null 并以非零退出，不产生有效速率。Swift 在 ERROR/CANCELLED 时 directions 与 http_ping_median_ms 为 null，同时保留已经完整校验的样本供排查，不以部分结果拟合。

Swift 使用临时 URLSession、禁用缓存与蜂窝请求、拒绝重定向；以单调时钟测量请求到完整响应体的耗时，SHA256/JSON 校验在单次 elapsed_ms 之外，全部初始化/预热/校验开销仍计入 probe_total_ms。手机记录硬件、系统、App 构建号及前后状态；每个请求前后检查前台、nominal 温度与非低电量状态，界面离开前台会取消任务。它不是后台监控或 AUTO 决策器。

每方向按各大小的请求时长中位数拟合“耗时 = 截距 + 字节数 × 斜率”；返回 `1000 / slope` 作为应用层有效速率估计。斜率非正、拟合 R² < 0.8 或负截距时返回 UNRESOLVED，不伪造带宽。这一阈值是当前诊断规则，未由独立网络实验校准。

**解释边界：** HTTP ping 是应用请求往返耗时，不是纯链路 RTT；有效速率包含客户端/服务端读写、复制、上传哈希等开销，不能当物理带宽。它不能直接证明 4/8 Mbps 网络整形生效，也不应无校准地填入成本模型再重复叠加同一开销。测量间存在系统抖动，R² 高不保证对另一网络准确；手机和真实 Wi-Fi/热点需独立验证。该诊断服务器不反映翻译服务的推理队列等待。

## 已完成验证与待办

- 16 Pro / build 6 真机入口已于 2026-12-05 16:40:48（北京时间）通过一次个人热点环境下的功能验收：30 次有效传输、3 条预热、5 次 ping，HTTP 往返中位数 15.3389 ms，总探测耗时 802.7495 ms。原始组合完整、前后台/温度/低电量状态正常，拟合经 Python 独立重算一致。摘要见 docs/validation/ios-build6-link-probe-iphone16pro.json。仅一次功能验收，数据线仍连接且未独立识别物理传输接口；不能据此宣称 Wi-Fi 带宽、跨网络稳定性或调度收益。旧网络超时和温度拒绝记录独立保留。

- 2026-12-05 已实际启动本机 127.0.0.1:8877，完成 5 轮 × 3 大小 × 2 方向，共 30 次传输及 ping/预热；字节校验通过，服务在验证后自动停止。
- 该结果保存在 results/network-20261205/loopback.json，标记 Mac loopback integration only；不能用作手机 Wi-Fi 性能或论文实验数据。
- 失败路径已保存一次沙箱拒绝访问的 ERROR（unreachable.json，原因 Operation not permitted），估计值为 null；这不等于真机超时验收。
- 总计 38 项测试通过，涵盖成本单位、离线、不匹配、缺估计、无可用方案、链路尺寸/哈希/限额及异常拟合。原模型校验通过。
- Swift 本地拟合、非法输入、取消检查通过；真实 Mac HTTP 联调 30 次传输通过，同一批原始时长用 Python 重算，拟合状态、斜率、截距、R² 一致。这仍是 Mac 联调，不算手机测量。
- 临时本机故障服务验证错误协议、HTTP 重定向和下载 SHA256 不匹配均返回 ERROR，不产生有效估计；中途哈希失败保留此前 1 条已验证正式样本。复验脚本是 scripts/check_swift_probe_transport.py，不是手机故障实验。
- 下一步：扩展链路条件和失败/取消边界验收、阶段/载荷预测与校准数据、独立评测集；之后才能接入 AUTO 与比较四个固定方案。保留失败类型，防止把更快失败算成性能收益。

Swift 基础复验（Mac / Xcode，不依赖模型）：

```bash
mkdir -p results/link-checks
xcrun swiftc -module-cache-path results/link-checks/module-cache -parse-as-library ios/PhotoTranslationLab/LinkProbe.swift ios/LinkProbeChecks.swift -o results/link-checks/checks
results/link-checks/checks
.venv/bin/python scripts/check_swift_probe_transport.py results/link-checks/checks
# 探测服务已启动时，额外进行真实 HTTP 联调；输出文件须尚不存在
results/link-checks/checks http://127.0.0.1:8877 results/link-checks/mac.json
```
