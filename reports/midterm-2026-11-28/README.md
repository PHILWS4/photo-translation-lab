# 中期报告更新版

[Word 报告](拍照翻译计算划分中期报告_更新版.docx) · [PDF 报告](拍照翻译计算划分中期报告_更新版.pdf)

截至 2026-11-28，10 页，包含两台手机、13 张不同图片、三个完整批次共 720 次正式测量与 72 次预热。640 次返回结果、79 次生成上限失败、1 次连接中断；SUCCESS 不等于译文正确。学号尚未提供，封面仅保留四位成员姓名。

A：16 Pro 原五图 200 次；B：15 Pro Max 原五图 200 次；C：15 Pro Max 新增八图 320 次。不同网络和系统环境使跨批次结果不能单独说明硬件性能差异。B 的三条运行状态变化保留在主表，并提供事后敏感性说明；中断批次不拼接。

`summaries.json` 按 A/B/C 保存经原始日志校验的聚合结果；`error-counts.json` 保存逐条错误分类。图片来源与哈希见 `sources.json`，其中 images 路径指向本机完整数据附件，本目录不含原照片或 OCR/译文全文。原始日志保存在实验 Mac 的中期实验及扩展实验目录。

`python build_report.py` 使用 python-docx 和本目录图片重建 Word。`python plot_results.py` 使用 ReportLab 重建图表 PDF；PNG 为已核对的数据图，重画后需重新导出 PNG 并检查 Word/PDF 排版。字体为 Songti SC / Heiti SC，不同电脑字体替换可能改变布局。当前已交付的 Word/PDF 已逐页检查。

[11 月 27 日报告](../midterm-2026-11-27/README.md) 保留为历史快照。
