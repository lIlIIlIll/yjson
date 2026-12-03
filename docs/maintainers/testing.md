# 测试 yjson

本页列出测试分类和发布要求。每次运行的提交、SDK、运行器、日志、用例数和校验和写入
对应 `release/<version>/evidence.md`，不能回填到通用说明。

## 测试分类

| 分类 | 验证内容 | 入口 |
| --- | --- | --- |
| 核心包 | 解析器、写入器、codec、AST、GC 管理的文档、增量流处理、预算 | `cjpm test` |
| 外部 codec 使用方测试 | 调用方宏、enum、多态、显式 codec | `packages/codec_integration` |
| 算法与标准 | Pointer、Patch、Path、Schema、固定语料 | `packages/yjson_algorithms` / 标准运行器 |
| 可选格式 | libidn2 provider 和可选 Schema 语料 | `packages/yjson_schema_formats` |
| 后端 | 命名入口、视图、关闭和读取并发、整份文档读写 | Native/yyjson 包测试 |
| 加速 | Pure/Native 实现选择、ABI、并发、故障和性能验证 | `runtime-freeze` 和发布性能脚本 |
| Native C | 编译警告、ASan、UBSan、LSan、差分模糊测试、符号隔离 | Native 发布脚本 |
| 打包 | 仅含源码的暂存目录、九包发布图、隔离的使用方测试、许可证 | 发布脚本 |
| API 文档 | cjdoc 发行资产资格、九包统一站点、Doc IR v18、中文契约与可执行示例 | `api-docs` |
| 覆盖率 | 项目及改动的行和分支覆盖率 | `scripts/coverage.sh` + 改动覆盖率检查器 |
| 性能 | 固定 CPU 的交替/反转 A/B、校验和、RSS、跨性能配置 | 发布性能脚本 |

基准测试不能替代正确性测试；根包白盒测试通过也不能替代暂存发布版的外部使用方测试。

## 快速结构检查

不依赖 Cangjie 编译的检查包括：

```terminal
python3 scripts/check_api_inventory.py
python3 scripts/test_stage_source_tree.py
python3 scripts/test_release_temp_tree.py
python3 scripts/test_prepare_cjdoc.py
python3 scripts/test_check_cjdoc_qualification.py
python3 scripts/test_generate_api_docs.py
```

这些命令验证 API 快照、仅含源码的暂存、发布文件清单完整性和 cjdoc 限制清单，但
不能替代核心包、使用方测试、标准或 Native 测试。

## 工具链选择

GitHub 产品 CI 固定使用 [nightly `1.3.0-alpha.20261129001031`](https://gitcode.com/Cangjie/nightly_build/releases/tag/1.3.0-alpha.20261129001031)
与同批 stdx。`release/cjdoc-tool.toml` 的 `[ci_sdk]` 保存编译器、包管理器版本和三平台的
SDK、stdx 归档 SHA-256。`workflow_dispatch` 的输入只能确认此固定版本，不能选 `latest`。
`scripts/cangjie_ci_sdk.py` 校验归档后才安装并导出环境，产品门禁还检查实际执行的工具。

本地发布资格与 cjdoc 资格使用 STS `1.2.1`；历史性能记录保留测量时的 SDK。Linux `api-docs` 先用
STS 生成并冻结 Doc IR，再切换到 nightly 执行全部示例、核对消费方 SDK 身份并生成离线包。
默认本地发布路径不会接受 nightly，CI 结果不代替 STS 发布证据。

cjdoc 使用官方 `v0.7.8` Linux x64 发行资产。安装器核对归档摘要、包内 33 个文件的清单、
发行方声明的 SDK/stdx 身份和可执行文件摘要，并实测 `--version`。
本地 `cjc` 和 `cjpm` 均需报告 STS `1.2.1`；cjdoc 发行资产声明的构建 SDK 仍是 `1.2.0`。

Linux 测试矩阵和 Windows/macOS Pure 矩阵均显式使用 `-O2`，不自动降级为 `-O1`。
各平台须记录实际工具链、命令、退出码和首次失败；本地结果不代表托管三平台通过。
显式优化级别覆盖只用于单独诊断，不改变发布资格要求。

固定 nightly 会把内置 Float codec 的接口调用错误绑定到测试包的手写 codec。
Linux `core`、本地 `registry-rehearsal` 和 Windows/macOS Pure 门禁仅为根测试包加
`--fno-chir-devirtualization`，继续使用 `-O2` 并执行全部用例。
库、其他测试包、消费方示例及 STS 验证不使用此开关。换用其他 nightly 时不自动沿用。

托管 Linux `core` 在 Ubuntu 22.04 上运行，时限为 90 分钟。任务创建并清理 16 GiB 临时
swap，在干净发布源树的诊断副本上核对 API 清单并执行完整 `-O2` 根测试。
编译命令和每 30 秒采集的内存、swap、磁盘及编译进程信息写入任务日志。
独立的 `registry-rehearsal` 门禁仍须从干净源树重建九包、核对包的可重现性并验证实际消费方。
两项均须通过；其余 Linux matrix job 为 45 分钟。本地脚本不调整宿主机 swap。
Windows Pure 分开记录根测试包编译（75 分钟）、运行（10 分钟）和算法测试（30 分钟）。
根测试运行复用同一 job 的编译产物，不重新构建；三步均须成功。macOS Pure 仍限 45 分钟。

checkout、setup、Codecov 和 Pages Action 使用完整 commit SHA。发布证据还要记录 SDK
归档与安装回执摘要、cjc/cjpm 摘要、stdx 安装清单摘要、运行器镜像、工作流运行 ID 和产物校验和。

## 候选文档与升级验证

`0.2.0` 文档候选要求九包全部可见声明的中文摘要、参数、适用返回说明和源码分组绑定完整。
八个应用包的应用入口另要求可执行示例覆盖率达到 100%。
示例从实际 Doc IR 提取，以独立消费方编译运行，验证声明绑定、正常输出、错误和资源释放。
Linux 验证全部适用示例与真实 Native 链接；Windows/macOS 验证 Pure 示例。
进程级加速初始化分别放入独立进程。下载 Agent 包后断网验证 `query` 与 stdio MCP 查询。

`0.x` patch 和 minor 不保证旧 API、ABI、生成代码或旧 SDK 兼容。升级验证使用当前候选的
配对依赖和重新编译的消费方；不再把冻结旧二进制跨版本链接矩阵设为未来发布要求。
当前生成协议、ABI 错配检查、预算、错误及资源生命周期的回归测试仍须通过。

Pure 性能基线为 STS `1.2.0` 迁移后、旧包装清理前的源码，与候选使用同一 SDK 和测量程序。
24 个用例各跑 11 轮，保留 5% 回退门槛；七库重新执行两批各 770 个单元。
历史 SDK 的测量仅供查阅，不证明新候选性能通过。

## CI 任务对应关系

GitHub Actions `CI` 工作流在推送到 `main` 或 `dev`、提交目标为 `main` 的 PR，
以及定时和手工触发时运行。

Linux x86_64 的 `tests` 矩阵包含：

- `api-inventory`、`cjdoc-qualification`、`runtime-freeze`、`core`；
- `standards-conformance`、`schema-formats-conformance`；
- `examples`、`macro-consumer`、`algorithms-consumer`、`registry-rehearsal`；
- `custom-native`、`yyjson-native`、Clang/GCC、sanitizer、short fuzz、yyjson co-link。

`pure-platforms` 在 Windows Server 2022 x64 和 macOS 15 arm64 上运行核心包与算法的 Pure 检查，
不构建 Native 包。Windows 和 macOS 的 `api-doc-examples-pure` 下载同一冻结源码，用 nightly
运行适用示例；Linux 示例由 `api-docs` 执行。正式 Pages 只从通过全部门禁的 `main` push 更新，
Nightly 预览使用同一站点的 `/daily/`，见 [Daily 预览](api-documentation.md#daily-预览)。
`coverage`、七库性能证据检查和流性能证据检查各自独立运行。

`generated-change-risk` 是独立的源码变更检查。PR 或推送修改
`packages/yjson_macros/`、`generated_support.v1` 或直接读写接口或 codec 时，同一变更集
必须增加 `packages/codec_integration/src/*_test.cj` 外部运行时测试。`macro-consumer` 随后同时
执行该包的 `cjpm test` 和可执行程序冒烟测试。宏源码不纳入核心包行覆盖率分母；
生成代码能否编译、运行和往返转换由外部使用方行为测试证明。

在本地 Linux 上验证新候选副本：

```terminal
scripts/ci_fresh_checkout.sh
```

本地结果不能代表 Windows 或 macOS 的托管 CI 结果。托管工作流未执行时，平台状态必须写
`NOT RUN`，不能从源码可移植性推断 PASS。

## 覆盖率

`scripts/coverage.sh` 在临时源码目录中以 `-O0` 编译核心库，采集根包测试、
`codec_integration` 外部 codec 消费方、运行时实现选择和 Native 加速场景，
合并为 `coverage/lcov.info`。`coverage/cjcov` 的 HTML、JSON、XML 保留根包原始结果；
门禁使用合并后的 LCOV，只统计 `src/lib_*.cj` 产品源码。消费方生成代码与宏实现不进入核心覆盖率分母。

[`coverage-baseline.toml`](../../coverage-baseline.toml) 固定：

| 范围 | 行 | 分支 |
| --- | ---: | ---: |
| 项目 | 80% | 70% |
| 改动 | 90% | 80% |

项目覆盖率检查始终阻止不达标的改动。PR 只有在基线分支已包含覆盖率配置时，才检查改动
覆盖率；首次引入配置也不能跳过项目检查。LCOV 以 `core` flag 上传 Codecov，上传失败阻断工作流。

### Codecov flags

`codecov.yml` 为五组源码定义独立 flag，每组都有项目检查（自动目标，0.1% 容差）
与改动检查（90% 行覆盖率）：

| Flag | 路径 | 说明 |
| --- | --- | --- |
| `core` | `src/lib_*.cj` | 根包产品源码，沿用原有规则 |
| `algorithms` | `packages/yjson_algorithms/src/` | Pointer/Patch/Path/Schema |
| `native` | `packages/yjson_native{,_primitives,_accel}/src/` | 扫描器、第一方 provider 接口与后端入口 |
| `yyjson` | `packages/yjson_yyjson/src/` | yyjson Compact 后端 |
| `schema-formats` | `packages/yjson_schema_formats/src/` | 可选国际化格式扩展 |

每个 flag 的 lcov 文件由覆盖收集器按包生成（`coverage/lcov.<flag>.info`），CI 上传步骤在
文件不存在时跳过，避免未收集阶段误报失败。宏源码（`packages/yjson_macros/`）继续排除在
所有 flag 之外：声明宏的展开产物由外部使用方行为测试验证
（`packages/codec_integration`），编译期代码无法用行覆盖率有意义地衡量。

## 功能与执行方式

| 公开行为 | Pure | Native 加速 | Native/yyjson 独立入口 | 验证方式 |
| --- | ---: | ---: | ---: | ---: |
| 生成的 class/struct/enum | 主实现 | 同一 codec/语义实现 | 同一 `JsonCodec<T>` 约定 | codec 使用方测试 |
| 字符串、字节数组和流 | 主实现 | 替换底层操作 | 整份文档缓冲 | 使用方测试和包测试 |
| 可变 `JsonNode` | 是 | 不改变 | 转换为 AST 后 | 核心包和示例 |
| GC 管理的 `JsonDocument` | 是 | 临时 Native 资源已释放 | n/a | 核心包和运行时实现选择测试 |
| `BackendJsonDocument` 生命周期 | n/a | n/a | 显式资源 | 关闭与读取竞争测试 |
| 选项和错误语义 | 主实现 | 相同 | 相同 | 差分测试用例 |
| Pointer/Patch/Path/Schema | `JsonValueView` | 相同视图 | 相同视图 | 算法和标准测试 |
| API 参考文档 | 九包 cjdoc | 第一方接口标记 | 高级包文档 | API 文档检查 |

## 专项测试

- 字符串、字节数组、分块流和后端 tape 复用合法和非法的语义测试用例，比较值、
  UTF-8、转义、数字、错误码、路径和位置。
- 流读取器覆盖跨块字符串、转义、数字和结构 token；一次性字节输入
  不能替代这项证明。
- 写入器对比字符串、字节数组、流和视图，并覆盖非法状态、循环引用、深度、输出预算和
  非有限浮点。
- 生成代码的外部使用方测试检查协议 v1、递归容器、自定义 codec、枚举和多态重放。
  集合字段矩阵覆盖顶层与字段、空与非空、compact 与 pretty，以及 Array、ArrayList、
  HashMap 的嵌套组合。
- 加速实现的生命周期覆盖 Pure 和 Native 的实现选择、幂等、晚初始化、并发竞争、缺库、
  ABI/协议错误和重入调用；故障不得静默回退。
- 后端文档覆盖打开期并发读、与关闭的并发执行顺序，以及关闭后的根视图。
- Schema 证明 resolver 只在构造时调用，格式注册表和正则表达式在已编译的 Schema 中固定。
- JSONPath 证明创建游标时不遍历，预算在 `next()` 时消耗，`first()` 提前停止。

## 测试要求

- 每个用例必须有确定的预期，不能将“接受或拒绝均可”作为通过条件。
- 优先验证公开结果、错误码、生命周期、包边界和兼容性。
- 外部语料固定版本与预期用例数，不依赖未固定版本的检出目录。
- 可执行程序必须传播应用异常；shell 退出码为 0 但输出含未处理异常仍是失败。
- 性能只提供性能证据，不证明语义正确。

标准运行器的预期用例数为必测 Schema 1299、JSONPath CTS 703、JSON Patch
108；可选格式扩展增加 964 个适用用例。每次 PASS 都应记录对应的提交、工具链和运行条件。

CI 对 `standards-conformance` 和 `schema-formats-conformance` 任务先执行一次 `--prefetch`（下载并 SHA-256 校验固定
版本的官方测试集归档），结果作为缓存产物复用；运行检查时显式传
`--offline`（`YJSON_STANDARDS_OFFLINE=1`），只使用缓存，缓存缺失即失败并打印预取命令。
本地开发者可以预先下载测试集，在无网络时加 `--offline` 运行。
使用磁盘上的缓存目录，例如 `--cache "$HOME/.cache/yjson-standards-suites"`，并保留固定归档的校验和。
