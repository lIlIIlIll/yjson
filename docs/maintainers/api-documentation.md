# API 文档注释与 CI

API 站点由固定版本的 cjdoc 发行资产从发布包图生成。资产、源码提交和校验和见
[`release/cjdoc-tool.toml`](../../release/cjdoc-tool.toml)，解析限制见
[`release/cjdoc-policy.toml`](../../release/cjdoc-policy.toml)。不要用系统中恰好安装的
其他 cjdoc 版本替换这条构建链。正式站点使用 STS `1.2.1` 生成；托管示例使用产品 CI 固定的 Nightly。

`0.2.0` 文档候选固定使用官方 cjdoc `0.7.8`（tag `v0.7.8`，源码
`5c065affd2c45f61549c06808537731ce46b436b`），协议为 Doc IR v18 与 `query-result/4`。
工具资格、真实生成、平台示例和 Pages 的实际结果统一记录在
[候选实施记录](../implementation/cjdoc-020.md)。

## 写能够进入页面的注释

文档注释放在声明前；带注解的类型应放在注解前。当前固定的 cjdoc 使用
`/** ... */`。普通 `//` 注释和历史 `///` 注释不能代替可绑定的 API 文档注释。
第一段说明行为，后续段落说明约束、所有权和错误；参数使用 `@param`，非 `Unit`
函数使用 `@return`，异常使用 `@throws`。`returns` 覆盖率把字段、属性以及显式标注类型的
`static let` 也算作有返回值的声明，各需一条 `@return`，否则原生门槛不会通过。
逐入口示例放在 `@example`，声明需要执行的例子使用 `{run}`，并标明实际依赖的 profile。
示例应断言正常结果；错误示例单独验证错误码或失败行为。声明另需 `@group`，应用入口另需 `@tag`，
实现确实提供额外保证时可加裸 `@note`/`@warning`；约定见下文「标签、提示与包概述」。

```cangjie
/**
 * 返回调用方指定的节点数预算。
 *
 * @param maxNodes 必须为正数的节点数预算。
 * @return 原样返回的节点数预算。
 * @throws IllegalArgumentException 预算不为正数。
 */
public func checkedBudget(maxNodes: Int64): Int64 {
    if (maxNodes <= 0) { throw IllegalArgumentException("maxNodes must be positive") }
    maxNodes
}
```

注释应描述实际实现，不以函数名的同义改写充数。重载分别说明字符串、UTF-8 字节、
调用方流和显式 codec 的区别。流不会被库关闭，但失败的输出操作可能已经写入部分
内容。只读视图不等于底层可变节点的不可变快照。内部算法注释仍应解释不变量、
边界和取舍，不必全部作为 API 文档暴露。

## 生成与验证

从仓库根目录执行。本机使用 cjv 安装的 STS `1.2.1` 工具链与配套 dynamic stdx；
`envsetup.sh` 必须用 `source` 加载，它会设置 `cjpm` 运行所需的 `LD_LIBRARY_PATH`：

```bash
t="$HOME/.cjv/toolchains/sts-1.2.1"
source "$t/envsetup.sh"
export CANGJIE_SDK_ROOT="$t" CANGJIE_HOME="$t"
export CANGJIE_STDX_PATH="$HOME/.cjv/stdx/sts-1.2.1/dynamic/stdx"
export PATH="$t/bin:$t/tools/bin:$PATH"
ulimit -s 131072
python3 scripts/validate_cangjie_sts.py --check-installed
```

最后一条命令输出 `1.2.1`。随后运行流水线单测：

```bash
python3 scripts/test_check_cjdoc_qualification.py
python3 scripts/test_prepare_cjdoc.py
python3 scripts/test_check_api_documentation.py
python3 scripts/test_generate_api_docs.py
python3 scripts/test_api_doc_source_guide.py
python3 scripts/test_run_api_doc_examples.py
```

生成文档会写入大量产物，示例逐例编译并运行。使用磁盘临时目录，并确认空间足够：

```bash
install -d -m 0700 "$HOME/.cache/agent-tmp"
findmnt -T "$HOME/.cache/agent-tmp"
df -h "$HOME/.cache/agent-tmp"
doc_task=$(mktemp -d -p "$HOME/.cache/agent-tmp" yjson-docs-078.XXXXXX)
export TMPDIR="$doc_task" TMP="$doc_task" TEMP="$doc_task"
export PYTHONDONTWRITEBYTECODE=1
```

安装并自检工具资格。安装器只读取发行资产，不再构建工具源码：

```bash
cjdoc_path=$(python3 scripts/prepare_cjdoc.py --cache-dir "$doc_task/cjdoc")
python3 scripts/check_cjdoc_qualification.py --binary "$cjdoc_path"
"$cjdoc_path" --version
sha256sum "$cjdoc_path"
```

输出依次为缓存内 `<cache>/0.7.8-5c065affd2c4-<配置摘要前 16 位>/bin/cjdoc` 的绝对路径、
`cjdoc qualification passed ...`、`cjdoc 0.7.8` 与二进制摘要
`ca90421a3eb07c25c5089f1207c1e17445bde3467e10c76e1e21f6b06efe363c`。缓存命中时安装器
直接用同一份 `bin/qualification.json` 复验并返回，不重复下载。离线复验时用
`--archive <本地 tar.gz>` 代替下载；资产仍须匹配配置中记录的全部摘要。

生成、执行与检查分三步，均以同一环境变量运行：

```bash
python3 scripts/generate_api_docs.py --cjdoc "$cjdoc_path" --output "$doc_task/site"
python3 scripts/run_api_doc_examples.py "$doc_task/site"
python3 scripts/check_api_documentation.py "$doc_task/site"
```

第一步打印 `API documentation generated: <site>`，第二步按 `example-execution.json` 逐例落盘，
结束时打印 `Doc IR examples: <N> records, 0 failures`，第三步打印
`API documentation contract passed: ...` 并写出 `documentation-coverage.json` 与离线包。

目标 `site` 必须不存在。检查命令成功后，从生成目录根部的 `index.html` 打开统一站点。
重跑时另建任务目录，不覆盖已有结果。保留诊断所需失败日志，清理时只删除本次创建的任务目录。

三步分别完成生成、真实消费方执行、完整检查与离线打包。只运行生成命令不会得到已经
验收的示例或最终下载包。

### 工具资格

资格记录为 [`release/cjdoc-tool.toml`](../../release/cjdoc-tool.toml) 的 schema 5 发行条目，
安装器 `scripts/prepare_cjdoc.py` 按以下顺序核对，任一步不符即失败，不写入缓存：

1. 配置本身：`distribution = "release"`、`platform = "linux-x64"`、官方 release 下载 URL、
   全部摘要为小写 64 位十六进制，`binary_path`/`manifest_path` 是 `source_directory` 内的安全相对路径。
2. 发行资产 `cjdoc-0.7.8-linux-x64.tar.gz` 的 SHA-256 等于 `release_asset_sha256`
   （`032002656b5ec5ff85873c49b9e2a4656a4664aad562101360f8faa67902b91c`）。
3. 解包后核对 `release-manifest.json`（`cjdoc.release-package/4`）：`releaseTag`、`sourceCommit`、
   `sourceTree`、`version`、`platform` 与配置一致，`runtime.sdkVersion` 为 `1.2.0`，
   清单列出的 33 个文件逐个核对摘要与字节数。
4. 核对 `release-candidate.json`（`cjdoc.release-candidate/1`）：来源提交与干净标记、
   `toolchain` 的 stdx 摘要与 SDK/stdx 归档摘要、`binary` 的摘要、大小与版本输出；
   收据本身由清单的 `candidateReceiptSha256` 绑定。
5. 二进制摘要等于 `binary_sha256`，且实跑 `--version` 输出包含 `cjdoc 0.7.8`。

通过后写入 `bin/qualification.json`（`yjson.cjdoc-release-qualification/1`），字段为
`schemaVersion`、`version`、`releaseTag`、`assetSha256`、`binarySha256`、`sourceRevision`、
`sourceTree`、实测 `versionOutput`、`runtimeDeclared`、`manifestFilesVerified` 与本机
`cjc`/`cjpm` 版本行，全部确定性、无时间戳。
`scripts/check_cjdoc_qualification.py` 重新校验二进制非符号链接、可执行、
摘要与父目录收据逐字段相等，并重跑 `--version`。本地编译器摘要不再作为资格 pin：
本机 `cjc` 和 `cjpm` 必须为 STS `1.2.1`。生成器核对 `CANGJIE_STDX_PATH` 并记录实际摘要。
发行资产的 `1.2.0` 构建身份和摘要保留，安装时仍与包内清单逐项核对。

同一资产不需要改 CI：`api-docs` 与 `cjdoc-qualification` job 调用同名脚本，
`prepare_cjdoc.py` 的 `--cache-dir`/`--archive` 参数由 `scripts/ci_job.sh` 传入，
生成与检查命令不变。

缓存目录名由版本、提交前缀和配置摘要组成，因此改动配置会得到新目录。收据绑定本机的
`cjc`/`cjpm` 版本行；换了工具链后旧缓存会复验失败，安装器报
`invalid cjdoc cache exists at <path>` 并要求删除该确切目录后再装，不要手工改收据字段。

### 先行检查与原生覆盖率门槛

生成器把九包复制成 workspace（不改写产品 manifest），在模板中写入：

```toml
[coverage]
symbols = 100
parameters = 100
returns = 100
```

随后在复制 standard 配置之前先运行 `<cjdoc> check --project <workspace>`，要求退出码 0。
该步同时校验配置合法性、诊断与三项原生覆盖率门槛；任何非零退出（含 2）都使生成失败，
失败信息带 stderr 尾部。标准配置随后由生成器复制成两份：`quality-standard` 保留默认
standard lint 收集完整诊断，完整站点配置只在末尾追加 `[lint] severity = "off"`。

三项门槛由 cjdoc 原生执行，不是统计脚本的结果。`severity = "off"` 只是展示配置，
不改变覆盖率分子分母；只有 `--lint-profile off` 会让计数归零，因此流水线始终使用
`--lint-profile standard`。当前九包实测 `symbols 1052/1052`、`parameters 1080/1080`、
`returns 651/651`。字段、属性与显式类型的 `static let` 也进入 `returns` 分母，需要各自写
`@return`；本次为原生报告补了 64 条字段返回值说明。反例的形态是：在临时副本中删掉一条 `@param`
后 `cjdoc check` 退出 1，并报告 `global parameters coverage 99% is below 100%`。

## 候选产物与注释覆盖

生成器从发布图构造九包 workspace。统一站点要求跨包搜索、指南与 API 双向链接，并生成
HTML、Markdown、Doc IR v18、质量报告和 `--agent-full` 完整离线包。新产物不适配旧 URL、
旧 Doc IR 或旧目录布局。当前工具消费方应同步更新。

| 产物路径 | 用途 |
| --- | --- |
| `index.html` | yjson 入口、源码索引、示例和下载导航 |
| `html/index.html` | cjdoc 统一 API 参考与指南 |
| `docs.json`、`markdown/`、`coverage/` | 完整站点的 Doc IR v18、Markdown 和展示报告 |
| `quality-standard/`、`standard-quality-evidence.json`、`quality-inputs/` | 原生 standard lint 完整诊断、质量报告及同源绑定证据 |
| `html/agent/manifest.json` | 完整站点的离线 query 与 stdio MCP 入口 |
| `html/llms.txt`、`html/llms-full.txt`、`html/symbol-index.json` | Agent 摘要索引、全文与符号索引；全是生成后必检产物 |
| `examples/`、`example-execution.json`、`example-mapping.json` | 逐入口消费方源码、依赖清单、实际执行和重载对应记录 |
| `consumer-sources/` | 固定的产品、宏、Native 构建输入、profile 和许可证，不包含旧 target |
| `downloads/yjson-api-docs-offline.zip` | 完整检查通过后生成的离线包，附 SHA-256 文件 |

Doc IR v18 允许用 `[[source.repositories]]` 注册仓库，但本流水线有意不注册：统一 workspace
同时包含主仓与独立宏仓，机器投影里的单一仓库 URL 会把两个仓库的声明指向同一地址。
生成器先收集真实声明位置，再生成普通源码指南，最后由 cjdoc 正常生成所有投影。
`html/concepts/guides/api-source-index.html` 提供逐声明、精确提交和行号的两仓链接；
机器 Doc IR 保留源码路径、位置和模块，`project.repository` 保持 `null`，检查器对此断言。
这是维护者的固定策略，不是 v18 的能力限制；启用注册需要同时解决两仓归属并同步检查器。
不得事后替换生成的 JSON、HTML、Markdown 或所有权摘要来修补链接。
逐声明源码指南按完整声明分页，每页最多 32 KiB；分页不能省略声明或截断签名。

已注册指南之间的链接保留为站内导航。README 和指南中指向发布记录、维护文档等
未收录材料的仓库相对链接，在生成前转换为对应仓库精确提交的 HTTPS 链接；宏仓材料
使用独立宏仓的提交。生成器先核对目标属于固定源码，再使用冻结的链接目录转换
workspace Markdown，生成后检查 HTML 中的本地文件链接。
这些补充材料需要联网访问；成为外链目标不会使其正文额外进入生成或编译输入。
已有许可证和发布清单仍按原闭包保留。离线包完整保留已注册指南、API、源码索引、
消费方源码和示例；不要把仓库外链描述为离线资源。

质量检查保留两次未经改写的 cjdoc 输出。第一次使用默认 standard lint 收集完整诊断；
第二次加入源码指南，保留 standard 标签绑定，并在展示配置中关闭重复的诊断输出，
以遵守 Doc IR 对象预算。检查器比较两份输出中全部声明的身份、签名、源码位置、
注释和参数，只排除可选语法高亮字段，再校验原生质量报告和配置的摘要。
注释门禁消费 `quality-standard/coverage/quality.json`，不能以展示报告代替完整质量报告。
所有可见声明均须有中文摘要、绑定参数与适用返回说明，并通过原生占位注释检查。
分组门禁直接解析 v0.7.8 生成的标记：分组徽章是 `data-cjdoc-declaration-group` 的 `span`，
包页声明行位于 `tr.cj-decl-table__row[data-cjdoc-member][data-member-name]` 内的
`a.cj-decl-table__link`，包 representation 的 JSON 位于 `html/agent/packages/package-<slug>.json`。
工具升级改变标记时必须同步 `scripts/check_api_documentation.py`，不能放宽逐成员分组断言。

八个应用包为 `yjson`、`yjson_macros`、`yjson_algorithms`、`yjson_backends`、
`yjson_native_accel`、`yjson_native`、`yjson_yyjson` 和 `yjson_schema_formats`。
`yjson_native_primitives` 的第一方内部接口与生成代码 SPI 同样纳入可见声明注释目标。
可执行示例仍覆盖应用入口；生成代码 SPI、第一方内部接口和 C ABI 按实际用途分类。

[`release/api-documentation-required.json`](../../release/api-documentation-required.json)
与生成结果共同约束必需声明。九包全部可见声明的摘要、参数和适用返回说明覆盖要求为 100%，
应用入口另要求可执行示例覆盖为 100%，
必须按实际 AST 与 Doc IR 核对，不能只统计源码里的注释符号：

- 收录重载、隐式接口成员、构造器、属性、运算符、枚举项和适用的 protected 成员；继承项按来源去重。
- 说明实际行为、参数、返回值，以及适用的错误、预算、所有权、流处理和资源生命周期。
- 每个应用可调用入口或语义相同的重载组绑定可执行示例；共用示例实际调用全部标记覆盖的重载。
- 从 Doc IR 提取 `@example` 的同一份正文，按明确的依赖、导入和平台配置构造外部消费方。
  页面代码、预期输出和执行记录必须对应同一示例，不能另写一份只供测试的替代代码。
- 校验文档标签的实际绑定、声明完整性与执行结果。失败或未执行的例子不能记为覆盖通过。

源码注释通过 cjdoc 的 `@group` 标注使用对象，检查器核对标签与分类清单一致：

| 分类 | 源码标签 |
| --- | --- |
| 应用 API | `@group 10-application 应用 API` |
| 生成代码 SPI | `@group 20-generated-spi 生成代码 SPI` |
| 第一方内部接口 | `@group 30-first-party-internal 第一方内部接口` |

每条可见声明独立标注，包括类型内与类型用途不同的成员。分组不改变公开面、声明身份、
搜索或 Agent 收录范围。宏展开到消费方包中，需要公开访问生成代码支持接口；独立后端也会
跨包使用桥接类型。不能只按名称或当前应用是否直接调用，判断一个声明能否取消 `public`。
收窄公开面应单独说明受影响调用与迁移，并同步机器清单、配对宏和外部消费方验证。

### 标签、提示与包概述

应用 API 声明在 `@group 10-application 应用 API` 行之后加**恰好一个** `@tag`，取值为 13 个
封闭 ID 之一。词表与站点标题在 `scripts/generate_api_docs.py` 的 `DOCUMENTATION_TAGS` 中定义，
生成器将同一份词表写入 workspace 根及每个成员模块自己的 `cjdoc.toml` 的 `[[metadata.tags]]`，
HTML 据此提供标签筛选。cjdoc 的元数据按 module 读取，workspace 根定义不会自动传给成员；
仅在根配置标题会使子包退回显示原始 ID，不能据根包页面判断九包标题已经生效。

| 标签 | 标题 | 适用声明 |
| --- | --- | --- |
| `parse` | 解析 | `YJson.fromJson*`、reader 家族等读入 JSON 的入口 |
| `serialize` | 序列化 | `toJson*`、writer 家族等写出 JSON 的入口 |
| `value` | 可变树 | `JsonNode`、`JsonKind`、`JsonLocation` 等可变树与位置类型 |
| `document` | 只读文档 | `JsonDocument` 及其只读视图 |
| `codec` | 编解码 | `JsonCodec` 契约与内置编解码 |
| `stream` | 流式 | 流式读写类型 |
| `schema` | Schema | JSON Schema 校验与 formats |
| `pointer` | Pointer | JSON Pointer |
| `jsonpath` | JSONPath | JSONPath |
| `patch` | Patch | JSON Patch |
| `native` | Native | 加速后端与桥接入口 |
| `options` | 选项 | 读写选项与资源限制类型 |
| `macro` | 宏 | 四个公开宏（位于独立宏仓） |

归类按声明的主导读者任务，同组重载取同一标签；单一职责类型与其成员保持一致。
`YJson` 跨越多个任务，门面类型用 `parse`，`fromJson*` 用 `parse`，
`toJson*`/`toJsonBytes*`/`writeJson*` 用 `serialize`，`parseDocument*` 用 `document`。
`enumCase` 种类的声明不加，枚举项随所属枚举的上下文筛选。
只有 `application` 分类的声明使用该词表；生成代码 SPI 与第一方内部接口不加。
当前 459 条 application 声明中扣除 20 个枚举项，共 439 条带标签。四个宏的注释在独立宏仓，
它们的 `@tag macro` 只能随该仓的新提交生效；此时主仓的 manifest、lock 与 gitlink 必须同步指向
新提交，源码指南也改用该提交的链接。

提示块用在实现确实提供、且注释已记载的契约上，当前共 8 处，均为无属性的裸
`@note`/`@warning`（不写 `[id=]`/`[lang=]` 之类属性）：

| 位置 | 形式 | 要点 |
| --- | --- | --- |
| `YJson.writeJson` 流式入口 | `@warning` | 流归调用方，库不关闭；预算或 I/O 失败时可能已写入部分字节且不回滚 |
| `JsonWriteOptions.maxOutputBytes` | `@note` | 内存目标在完成阶段检查预算，流目标在追加时检查 |
| `JsonDocument.root` | `@note` | 根视图自身保留底层存储，需要独立可变树时调用 `materialize` |
| `JsonValueView` 派生读取 | `@warning` | 视图不是可变树快照；资源后端视图随文档关闭失效 |
| `JsonReadOptions.duplicateKeyPolicy` | `@note` | 默认 `Reject`，`LastWins` 的顺序语义由调用方承担 |
| `JsonReadOptions.maxStringBytes` | `@note` | 字符串预算在扫描该字符串时立即报错，可能先于更靠后的语法错误 |
| `BackendJsonDocument` | `@warning` | 文档拥有后端资源，须由取得它的调用方关闭 |
| `YJsonNativeAccel.initialize` | `@note` | 进程级状态，须在首次普通 `YJson` 调用前显式执行且不可更换 provider |

新增提示前先核对实现与该承诺一致；没有额外保证的声明不要加提示，不要用提示代替正文。

九个包各有一份概述 `docs/package-overviews/<package>.md`（中文，约 10–12 行：适用场景、
核心类型、典型调用流程、资源生命周期、常见误用），内容取自架构文档、包 README 与现有指南。
`create_workspace` 把这些文件复制进 workspace，并逐个注册：

```toml
[docs.packages.yjson_native]
overview = "docs/package-overviews/yjson_native.md"
```

概述会渲染进 cjdoc 自动生成的包页面，不需要另建 `[[docs.pages]]` 条目，也不改变包的声明集合。

Linux 验证全部适用示例和真实 Native 链接；Windows/macOS 验证 Pure 示例。
Linux 消费方要求 131072 KiB OS 栈；macOS 保留继承的 OS 栈限制，并记录实际限制和
运行时线程栈配置。准备检查开始前重建当前平台的执行收据；输入、SDK、栈或源码准备
失败时记录该平台失败，不得把下载件中的 Linux 结果当成另一个平台的执行证明。
进程级加速初始化示例分别在独立进程运行。下载 Agent 包后，还要断网执行真实 `query`
和 stdio MCP 查询，检查跨包检索与指南链接；包内使用说明记录已验证的启动命令。

runner 从同份 Doc IR 与冻结源码构建消费方，记录 profile、prelude、实际依赖产物、
SDK、退出码和输出。每个例子结束后保存记录；编译失败、超时或中断不能留下全量通过状态。
负例必须在自己的示例源码中产生所要求的编译错误，依赖编译失败不能替代负例通过。
每次运行从空 target 开始，仅同一 profile、相同清单字节的正例复用本次冻结依赖。
不同清单及每个 `must-fail` 例使用独立项目，防止参数变化或预期失败污染后续编译。
构建使用 `cjpm build --incremental --verbose`，记录实际命令；每份正文仍经过真实编译和
适用的运行断言。每例构建前只移除该消费者的可执行文件和 `.cjo`，保留依赖与 runtime
库，避免增量判断复用旧主程序。不跨运行缓存，也不在失败后自动重试或降级。子进程输出按严格 UTF-8
解码；非法字节不能替换成通过结果。
离线包中的消费方清单使用 `<modules>` 和 `<project>` 占位符；分别替换为
`consumer-sources` 中对应的包目录和独立消费方目录后编译，不复用下载前的构建缓存。

从完整离线包解压后的根目录启动查询：

```bash
export cjHeapSize=2GB
ulimit -s 131072
cjdoc query --snapshot html/agent/manifest.json --request offline-search-request.json
cjdoc mcp --snapshot html/agent/manifest.json
```

上述 stack 设置适用于 Linux。使用工具资格中记录的 cjdoc 版本，以及包内
`offline-usage.txt` 和生成清单记录的资源条件。完整候选包的实际读取验证使用 2 GB 堆，
逐页检查源码指南全文和 stdio MCP 响应；默认堆下的 OOM 和崩溃不记为通过。
最后一条命令通过 stdio 等待 MCP 客户端请求。不要只复制 manifest，查询需要包内列出的
实际文档资源。`agent-reading-check.json` 保留真实命令、请求、响应和输入未变检查。

静态收集宏的签名、参数、返回类型和注释，保留未展开状态。不执行宏，也不推测生成成员。
无法处理的结构明确报告；不得通过隐藏声明或放宽清单检查制造通过结果。

## CI 产物与发布

现有 `API Documentation` job 在 PR、主分支和开发分支构建中运行共享生成命令。
每次成功生成并通过注释门禁后，上传
`yjson-api-docs-<run-id>-<run-attempt>` 普通 Actions artifact，配置保留 30 天；
最终保留时长仍受仓库与组织策略约束。构建不依赖 PR 拥有 Pages 部署权限。
Linux job 在切换到 Nightly 前保留实际的 STS SDK 收据。离线包验收分别核对生成收据和完整的
Linux Nightly 示例执行记录；Windows/macOS 的平台记录不能代替。

Windows/macOS 的 Pure 示例 job 下载同次 Linux 生成的文档 artifact，执行适用于该平台的
例子。各平台记录实际使用的固定 Nightly 工具链摘要，不复用 Linux 的可执行文件或 SDK 摘要。
零条执行或 profile 名称错误不能通过。

正式站点的根目录只从 `main` push 更新。部署要求 `api-docs` 和 `ci-required` 都成功，
并在发布前再次确认源码提交仍是 `main` HEAD。PR 文档构建不触发部署。

### Daily 预览

[Daily API Documentation](../../.github/workflows/daily-docs.yml) 每天 05:43 UTC
从默认分支生成九包 API 文档，也可在 Actions 中手动运行。它读取上游最新 Nightly SDK 版本，
选择使用该 SDK 构建的最新 cjdoc Linux x64 预发行包，再按该包声明的 stdx 版本安装配套组件。
若当日配套 cjdoc 尚未发布，任务失败并保留此前的成功产物，不回退到较旧 SDK。

Daily 发布到 [Pages 的 `/daily/`](https://liliilill.github.io/yjson/daily/)。根目录的
STS 文档不变；正式部署也保留此前发布的 `/daily/`。两个发布任务共用 `pages-main` 队列，
从当前成功部署的精确运行和尝试下载整站快照，再只替换需要更新的部分。

首次启用时，等 `main` 的正式部署生成首份组合快照。若 Daily 源码提交尚无已部署的
STS 文档，Daily 只上传预览产物，不部署。组合快照保留 90 天，受仓库策略上限约束；
若已部署的快照无法下载，发布失败，现有站点保持不变。

成功构建的 **Artifacts** 仍可下载 `yjson-api-docs-daily-<run-id>-<run-attempt>`。
在解压目录运行 `python3 -m http.server --bind localhost 8000`，再打开
<http://localhost:8000/html/>。`daily-build.json` 记录两仓提交、工具版本、归档摘要及
Doc IR 收集状态，部分收集的诊断保留在 `docs.json`。Daily 不执行发布版示例验收。

只修改注释也应运行贡献指南要求的 API 清单和源码暂存测试；更改生成链时还必须
完成真实的九包生成。不要将 `target/api-docs` 或临时生成脚本提交到源码仓库。
