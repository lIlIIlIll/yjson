# 七库及 Pure 性能复测证据

- 测量提交：`d8fdc9e7ca42b4f5be261072cf03a993871d8ce6`
- 宏提交：`78c7e32bc70fcf5975e7b8f704c669e655bb2e4b`
- 产品摘要：`94f8304af867674d57efbf2af5e32155bf3b92d858ed5ae3d6c069997d129ad7`
- 测量程序摘要：`54646ee9f472430782b7e7063d67b494334e5e5d11dd4ebc668e9f143185aeb3`

`seven-library-regression-batch1.tar.gz` 和 `seven-library-regression-batch2.tar.gz`
各保留 770 个原始测量单元。`seven-library-regression-harness.tar.gz` 保留源码、测量程序和导出记录。
`pure-regression-release.tar.gz` 保留对固定发布基线的 24 个用例；
`pure-regression-deep-head.tar.gz` 保留对当时 `main` 的两项独立诊断。
归档发布副本只规范化所有者字段和 gzip 头。逐项校验的结果见
[`verification.json`](verification.json)；文件摘要见 [`checksums.txt`](checksums.txt)。

结果见[七库及 Pure 复测报告](../../../../docs/performance/results/2026-11-30-regression-seven-library.md)。
在干净源码树运行 `bash scripts/ci_job.sh perf-evidence-drift strict`，可重算七库统计并核对候选输入摘要。
