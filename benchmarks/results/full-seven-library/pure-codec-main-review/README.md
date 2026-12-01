# Pure 集合编解码重构：性能证据

- 测量提交：`cc87faadcbec1941919adfad61b94fc3d489ddbc`
- 宏提交：`78c7e32bc70fcf5975e7b8f704c669e655bb2e4b`
- 产品摘要：`02b9eed2466add6041bc2d8f9d6ac9aff824362e108eff0b251a635a37400609`
- 测量程序摘要：`54646ee9f472430782b7e7063d67b494334e5e5d11dd4ebc668e9f143185aeb3`

两个七库批次各保留 770 个测量单元，另附与 GitHub `main` 比较的 Deep Nested 诊断和对固定发布基线的 Pure 门禁。
发布副本用占位符替换运行机绝对路径，重算后统计结果不变；测量程序归档保持逐字节一致。
[`path-projection.json`](path-projection.json) 记录各归档的原始和发布摘要、文件数及路径替换次数。
[`verification.json`](verification.json) 记录发布归档的内容扫描和重算结果；[`checksums.txt`](checksums.txt) 是发布文件清单。

见[七库及 Pure 复测报告](../../../../docs/performance/results/pure-codec-main-review-seven-library.md)。
在干净的源码树运行 `bash scripts/ci_job.sh perf-evidence-drift strict` 可重算七库统计并核对候选输入摘要。
