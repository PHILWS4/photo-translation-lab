# 拍照翻译端云划分实验基础工程

本工程用于软件架构课程项目。Mac Python 参考客户端已能运行四种固定划分的真实 OCR 和英译中推理。移动端采用 iPhone 15 Pro Max 和 iPhone 16 Pro；iOS 0.3.0 已接入本地 OCR 与翻译，四种固定方案均已实现。两台设备均通过最终配置的 74 项功能自检；16 Pro 另有用户断网操作验证。15 Pro Max 已更新 Release / build 5 并完成独立实验批次，具体证据见 docs/HANDOFF.md 与 docs/validation。不能将 Mac 回环网络或模拟器耗时作为真机性能结论。

**iPhone 从这里开始：[安装与联调说明](docs/IOS.md)**。双击 `打开iOS工程.command` 打开工程；使用 `启动手机联调服务器.command` 提供局域网服务。以下四方案快速开始仍针对 Mac 参考客户端。

## 最终成果（2026-12-18）

[最终报告 PDF](reports/final-2026-12-18/拍照翻译计算划分最终报告.pdf) · [可编辑 Word](reports/final-2026-12-18/拍照翻译计算划分最终报告.docx) · [六分钟演示与提交检查](reports/final-2026-12-18/六分钟演示与提交检查.pdf)。报告复用 720 次正式测量，补充架构图与 AUTO 基础验证；AUTO 性能收益尚未验证。[16 Pro 两次演示复查](docs/validation/ios-build8-demo-20261218.json)单独记录，不作为新增性能实验。

## 中期成果

[中期报告更新版与数据摘要](reports/midterm-2026-11-28/README.md)：两台手机、13 张不同图片、三个完整批次共 720 次正式测量，640 次返回结果、79 次生成上限失败、1 次连接中断。含 Word/PDF、性能图表与状态异常说明；成功返回不代表译文正确。不同网络和系统的跨批次差异不能直接解释成硬件差异。[11 月 27 日版](reports/midterm-2026-11-27/README.md) 保留为历史快照。

## 第一次使用

原开发 Mac 已准备的环境位于 `.venv`，模型位于 `models/translation`。新克隆的仓库不含这些环境和模型，须先完成下方迁移步骤。无需购买云服务或填写 API Key。

**两人协作入口：[交接状态](docs/HANDOFF.md) · [GitHub 新手教程及 Windows 环境验证](docs/GITHUB_COLLABORATION.md)。** Windows 后端回环已验证。与 build 8 联调时请使用与原清单一致的镜像来源，参见 [AUTO 验收方案](docs/AUTO_CHECKS.md)。iOS 构建与真机测试继续在 Mac 上完成。

1. 双击 `启动服务器.command`，保留该终端窗口。出现 `Application startup complete` 后表示就绪。
2. 双击 `运行四种方案.command`，按提示选择默认样例或输入图片路径。
3. 终端显示识别文本、中文译文、阶段执行位置和耗时。
4. `results/runs.jsonl` 保存不含原文译文的计时日志。运行 smoke 脚本会生成 `results/smoke_report.json` 合成样例验收记录；这些运行产物默认不上传 GitHub。
5. 服务窗口按 Control+C 关闭。无需管理员权限。

如果双击无法运行，可在终端输入 `bash `（后面有空格），把对应 `.command` 文件拖入，再按回车。

## 四种方案

|方案|客户端|服务器|上传内容|
|---|---|---|---|
|S0|P O C T|无|无|
|S1|P|O C T|预处理后的 PNG|
|S2|P O C|T|JSON 文本句段|
|S3|采集与显示|P O C T|原始文件字节及其中元数据|

P 是 EXIF 方向校正、RGB 转换、最长边不超过 1600 像素、PNG 编码；O 是 RapidOCR；C 目前保留普通单栏 OCR 行顺序并去除首尾空白；T 是固定版本 OPUS 英译中 ONNX 模型。Mac 参考客户端和服务器使用同一 Python 代码、权重与贪心解码策略。iOS O 移植为 C++/ONNX Runtime，复用三份模型与字典，但推理库版本及 P 的实现不同，需单独对照验证。服务对推理请求串行排队，记录获取计算锁的等待时间。

S1 上传 PNG 可能比原始 JPEG 更大。预处理不保证压缩：此行为有意固定并记录，不能把减少尺寸直接解释为减少传输量。

## 命令行操作

在本目录打开终端：

```bash
.venv/bin/python -m uvicorn lab.server:app --host 127.0.0.1 --port 8765
```

另开一个终端，在同一目录执行：

```bash
.venv/bin/python -m lab.client data/samples/hello.png --mode all
.venv/bin/python -m lab.client data/samples/menu.png --mode S2
.venv/bin/python -m lab.client data/samples/hello.png --mode all --repeat 5
.venv/bin/python -m pytest -q
PYTHONPATH=. .venv/bin/python scripts/smoke.py
.venv/bin/python scripts/verify_models.py
```

`--repeat` 会用固定随机种子交错运行方案；它是数据采集入口，尚不是完整论文实验。首轮真实推理可能含内核首次执行开销，应另行标注和预热。CLI 先加载模型，模型加载时间不计入单次处理时间；服务端在启动时加载模型。不会在推理时联网获取模型。

## 文件导航

- `lab/core.py`：可复用的 P/O/C/T 实现与模型加载。
- `lab/client.py`：四种方案执行、HTTP 调用、结果显示和日志。
- `lab/server.py`：FastAPI 服务与输入校验。
- `contracts/openapi.json`：从实际服务代码导出的移动端接口定义。
- `docs/IOS.md`：当前 iPhone 安装、联调、测量口径与未完成范围。
- `docs/BENCHMARK.md`：真机批量采集、预热/失败区分及结果核验。
- `ios/`：SwiftUI 工程、HTTP 客户端及本地引擎接口。
- `docs/ANDROID.md`：原 Android 接入约定，保留作历史参考。
- `docs/EXPERIMENTS.md`：测量口径、实验记录和后续工作。
- `scripts/`：模型下载、校验、样例生成、真实链路验收。
- `tests/`：方向处理、接口输入校验等针对性检查。
- `models/translation/manifest.json`：固定模型版本、下载来源与 SHA256。

## 迁移到另一台电脑

`.venv` 不能复制到另一台电脑直接使用。以下为 Mac 命令；Windows 见协作教程。安装 Python 3.12 后，在本目录执行：

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock.txt
.venv/bin/python scripts/download_models.py
.venv/bin/python scripts/verify_models.py
```

模型默认从 Hugging Face 下载。主站不可达时，可显式使用 `MODEL_ENDPOINT=https://hf-mirror.com` 运行下载脚本。镜像来源记录在清单中。本地 SHA256 用于检查文件是否改变，不等于上游签名认证。不要运行来源不明的自定义模型代码。

## 已知范围与后续工作

12 月 5 日新增 [调度成本预测与独立链路探测](docs/SCHEDULING.md)：JSON 命令行可运行，iOS build 6 新增独立测量入口和日志，Mac 可双击 `启动链路探测服务.command`。本机实际 HTTP 传输、拟合及故障处理已验证；每台手机的验收进度见 HANDOFF。12 月 9 日已接入 [iOS AUTO 开发原型](docs/AUTO.md)，本地检查与 Release 编译通过，已安装到 16 Pro，降温后三项基础功能检查通过；尚未验证全部故障分支或动态性能收益。原四方案和模型保持不变。

12 月 8 日已完成 [独立校准集试跑](docs/INDEPENDENT_DATASET.md)：16 Pro、10 图、四方案共 40 次预热和 40 次试跑，全部返回结果，80 条前后状态均正常，完整日志核验通过。7 图存在跨方案输出差异，成功返回不代表翻译准确；尚未进行 10 次重复正式校准，评测集仍未运行。

最新质量实验见 [翻译诊断与候选验收条件](docs/TRANSLATION_DIAGNOSIS.md)：已完成 16 条解码对照与 85 个不同 OCR 句段的标点对照。两项候选都存在质量局限或新回归，尚未接入生产；不能把候选返回结果当作翻译正确。

另已完成 13 图的 C 阶段组合候选对照：保留源行追溯，修复两类误合并，但完整英文仍存在模型误译。候选仅用于 Mac 开发诊断，参考草稿待人工确认，尚未作为手机新版发布。

12 月 4 日已核查实际提交稿并启动输出质量诊断，见 [核查结果与下一阶段工作](docs/SUBMITTED_REPORT_REVIEW.md)。离线复核使用 `python scripts/audit_output_quality.py 批次目录 --output results/quality-review.json`；多个完整批次可连续传入。输出含真实文本，默认留本机。句段失败定位使用 `PYTHONPATH=. .venv/bin/python scripts/diagnose_translation_segments.py 图片路径 --output results/segment-diagnosis.json`；只用于 Mac 诊断，不作为手机性能数据。这两项均不修改固定方案或模型。

- 第一版只支持英文印刷体到中文，不支持复杂多栏、手写或准确译文覆盖原图。
- 翻译采用逐行、无 KV 缓存的贪心解码；为便于移植与验证，优先正确性和明确边界。单句超过 256 输入 token 或生成超过 128 token 会明确报错，不静默截断。
- 当前有 AUTO 动态选择开发原型，尚未验证真机收益；没有网络整形和能耗测量。iPhone 本地翻译已接入。手机本地 OCR 已接入；Mac 四种固定方案继续作为参考。
- HTTP 请求失败会记录 ERROR，不偷偷回退改变实际方案，避免污染固定划分实验。
- 原启动脚本只监听本机；新增手机联调脚本监听局域网接口。没有公网认证、TLS、限流等部署措施；不要直接暴露到公网。
- 正式实验需补充真实拍摄样本、人工标注、校准/评测分组以及多次重复统计。附带两张合成图片仅验证流程，不代表模型整体准确率。

## 模型来源

- OCR：RapidAI / RapidOCR，当前固定 `rapidocr-onnxruntime==1.4.4`，ONNX 权重随该包安装。https://github.com/RapidAI/RapidOCR
- 翻译：Xenova/opus-mt-en-zh，固定 revision `046f55aec303cdee3e0318604406d4df20f1e8ea`，基于 Helsinki-NLP/opus-mt-en-zh。https://huggingface.co/Xenova/opus-mt-en-zh
- ONNX Android 推理参考：https://onnxruntime.ai/docs/get-started/with-mobile.html

本工程不重新声明上游模型许可。分发模型前核对各上游仓库许可证与模型卡，并保留相应声明。

## 0.3.0 翻译执行配置

端、云翻译统一使用 CPU、ORT_DISABLE_ALL（关闭图优化）及确定性计算，标识 `cpu-unfused-deterministic-v1`。此前默认图优化会造成平台间量化生成差异；权重和贪心解码规则未改变。旧版译文及耗时不能直接混入新实验批次。iOS 依赖准备需额外执行 `pip install -r requirements-ios-build.txt` 和 `scripts/prepare_ios_translation.py`，详见 docs/IOS.md。
