# 代码检视索引

盘点基线：主仓 `8bb99561392fc3fe68088aac958ef9cdabf0f732`，宏仓
`e9d48318779823290e38811267ab72995ac5bd3c`。主仓基线的 tree 与普通提交
`5e8e0dd6cd96959dc98eb6f6aba8c02f59c22ec9` 相同。

表格覆盖主仓 53 个、宏仓 9 个第一方产品文件。行数按锁定提交中的文件执行 `wc -l`，含空行和注释。
清单来自 `git ls-tree -r --name-only <commit>`：主仓取 `src/lib_*.cj`、`native/yjson*.[ch]`、
八个应用或内部包中纳入 Git 的 `src/**/*.cj`、`build.cj` 和 `native/*.[ch]`；宏仓单独取 `src/**/*.cj`。
排除 `*_test.cj`。这是文件职责索引，不是对每个函数体的语义审计；集合解码相关的完整函数体核对另列在下方。
不按文件行数、函数行数或注释率设门禁，也不以缩短文件为拆分理由。

## Pure 运行时（21 个文件）

| 基线路径 | 行 | 职责与维护边界 |
| --- | ---: | --- |
| `src/lib_json_bind.cj` | 288 | 绑定注解元数据；与实际读写逻辑分开。 |
| `src/lib_json_builtin_codecs.cj` | 245 | 数字范围、Rune 和浮点读取；以标量共用操作为边界。 |
| `src/lib_json_compact_document.cj` | 1349 | 构建 GC 管理的紧凑文档并提供视图；位置索引与存储布局共用不变量，先保留。 |
| `src/lib_json_direct_codec.cj` | 5826 | 读写接口、V1 状态、工厂、集合实现和 `YJson` 入口；本轮只移出集合实现。 |
| `src/lib_json_direct_reader.cj` | 847 | 语义读取、路径状态和节点回放；由读取器拥有上下文。 |
| `src/lib_json_direct_writer.cj` | 4344 | 写入状态机、缓冲区目标、流目标和写出原语；`DirectStreamWriterTarget`（1760）与 `JsonDirectWriter`（2197）的状态边界值得单独整理。 |
| `src/lib_json_document.cj` | 130 | 文档接口和 Pure 紧凑文档入口；不依赖可选后端。 |
| `src/lib_json_fast_reader.cj` | 3005 | 字节快读、路径与紧凑整数容器；`tryReadRawInt64MapCompactBody`（1162）与 `tryReadRawInt64ArrayMapCompactBody`（1290）需分别核对键扫描和游标回退。 |
| `src/lib_json_generated_support_v1.cj` | 2923 | V1 读写能力、cursor 状态、分派和语义适配；协议与路径归属一起核对，本轮不搬动公开接口。 |
| `src/lib_json_native_scanner.cj` | 948 | 第一方 provider 接口和 Pure 回退；把激活决策留给运行时。 |
| `src/lib_json_node_semantics.cj` | 227 | 节点复制、等价、循环检测及预算；跟随可变节点图语义。 |
| `src/lib_json_parser.cj` | 15 | 内存输入解析入口；语法实现留在 parser core。 |
| `src/lib_json_parser_core.cj` | 1253 | 字节和流窗口、语义语法及位置；共享语法，不分成两套解析器。 |
| `src/lib_json_resource_limits.cj` | 283 | 输入资源预检与错误转换；独立于类型选择。 |
| `src/lib_json_runtime.cj` | 223 | provider 注册、一次性冻结及失败回滚；同步与发布由同一状态机管理。 |
| `src/lib_json_stream_parser.cj` | 10 | 流解析入口；复用 parser core。 |
| `src/lib_json_stream_support.cj` | 207 | 内存输出及字节输入流；与 JSON 语法分开。 |
| `src/lib_json_stream_tape.cj` | 1349 | 后端 tape 读写、游标和回放；保留双方对同一表示的约束。 |
| `src/lib_json_stream_writer.cj` | 168 | 写入选项与 String、流出口；状态机仍在 direct writer。 |
| `src/lib_json_temporal_number_fast.cj` | 847 | 日期时间、时区与数字快路径；保留标量路径的字节和语义回退边界。 |
| `src/lib_json_value.cj` | 3011 | 公开节点、值视图、读取选项与错误；大量篇幅是契约和可执行示例，不为缩短文件删除。 |

## 算法与后端包（24 个文件）

| 基线路径 | 行 | 职责与维护边界 |
| --- | ---: | --- |
| `packages/yjson_algorithms/src/json_path_filter.cj` | 416 | 过滤器语法、求值及共享预算；与路径游标分开。 |
| `packages/yjson_algorithms/src/json_schema_compilation.cj` | 178 | 构建期引用图和正则编译；不在实例校验时做 I/O。 |
| `packages/yjson_algorithms/src/json_schema_core_formats.cj` | 258 | 内建格式判定；不引入国际化 Native 依赖。 |
| `packages/yjson_algorithms/src/json_value_semantics.cj` | 48 | Schema 和 Patch 共用的视图等价及数字比较。 |
| `packages/yjson_algorithms/src/lib_json_patch.cj` | 670 | 解析、校验和应用 Patch、Merge Patch；修改与复制共用操作、区分预算。 |
| `packages/yjson_algorithms/src/lib_json_path.cj` | 994 | 路径编译、selector 与惰性游标；游标拥有遍历状态和工作预算。 |
| `packages/yjson_algorithms/src/lib_json_pointer.cj` | 422 | Pointer、URI fragment 与 token 遍历；共享转义和数组下标规则。 |
| `packages/yjson_algorithms/src/lib_json_schema.cj` | 2677 | Schema 契约、构建与实例校验；`validateJsonSchemaDocument`（2342）及关键词形状校验可脱离实例校验整理。 |
| `packages/yjson_algorithms/src/linear_regex.cj` | 895 | 受限正则的语法、编译与匹配；保留编译结果及预算契约。 |
| `packages/yjson_algorithms/src/work_limits.cj` | 340 | 算法工作量选项及超限错误；不与具体遍历绑定。 |
| `packages/yjson_backends/src/backends.cj` | 245 | 后端能力元数据和可关闭文档接口；不选择具体后端。 |
| `packages/yjson_native/src/document_backend.cj` | 601 | Custom Native 命名入口及文档资源所有权。 |
| `packages/yjson_native/src/native_compact.cj` | 1013 | Custom Compact FFI、状态映射及值视图；ABI 和错误映射一起检视。 |
| `packages/yjson_native/src/stream_backend.cj` | 156 | Custom 流会话、缓冲和视图写出；不把流策略加到 Pure API。 |
| `packages/yjson_native_accel/src/native_accel.cj` | 42 | 显式加速初始化；不拥有进程冻结状态。 |
| `packages/yjson_native_primitives/build.cj` | 40 | 构建并链接第一方静态库；保留包内构建入口。 |
| `packages/yjson_native_primitives/src/native_primitives.cj` | 169 | 扫描、格式化 FFI 与第一方 provider 适配。 |
| `packages/yjson_schema_formats/build.cj` | 37 | 构建 IDNA 接口；与 Pure 算法包隔离。 |
| `packages/yjson_schema_formats/native/schema_formats.c` | 133 | libidn2 桥接及分配释放；在 C 边界内管理资源。 |
| `packages/yjson_schema_formats/src/formats.cj` | 358 | 国际化邮件、URI、hostname 校验和 provider；独立于内建格式。 |
| `packages/yjson_yyjson/build.cj` | 28 | 构建扫描器和内置 yyjson；不修改上游源码。 |
| `packages/yjson_yyjson/src/document_backend.cj` | 615 | yyjson 命名入口及文档资源所有权。 |
| `packages/yjson_yyjson/src/stream_backend.cj` | 156 | yyjson 流会话、缓冲和视图写出；保留独立后端入口。 |
| `packages/yjson_yyjson/src/yyjson_compact.cj` | 1048 | yyjson FFI、错误位置和视图适配；不混用 Custom 句柄。 |

## 第一方 C（8 个文件）

| 基线路径 | 行 | 职责与维护边界 |
| --- | ---: | --- |
| `native/yjson_compact.c` | 2209 | Compact tape 编码、对象解析和访问；对象键解析与 tape 布局可独立整理，须保留错误偏移和释放路径。 |
| `native/yjson_compact.h` | 142 | Compact 状态、限制和文档访问 C ABI；无实现。 |
| `native/yjson_float_format.c` | 51 | 无状态浮点格式化；与写入会话无关。 |
| `native/yjson_scanner.c` | 1340 | 扫描、跳读、字符串及数值解析，含 SIMD 选择；保留标量回退。 |
| `native/yjson_scanner.h` | 121 | 扫描及格式化 C ABI；不迁移 ABI 声明。 |
| `native/yjson_writer_format.c` | 162 | 无状态字符串转义与整数格式化；不负责写入器路径、深度和预算。 |
| `native/yjson_yyjson.c` | 2192 | yyjson 文档与紧凑路径适配；`YJ_Yyjson_Parse` 的回退和所有权移交要分支核对。 |
| `native/yjson_yyjson.h` | 119 | yyjson 文档访问与释放 C ABI；无实现。 |

## 独立宏仓（9 个文件）

| 基线路径（相对宏仓） | 行 | 职责与维护边界 |
| --- | ---: | --- |
| `src/codec_analysis.cj` | 385 | 读取字段、初始化与注解，校验元数据；发射只消费已分析的字段。 |
| `src/codec_decode_plan.cj` | 342 | 构造语义、direct 与 cursor 读取计划；不复制字段策略。 |
| `src/codec_model.cj` | 203 | object、字段、构造器和多态声明模型；不发射代码。 |
| `src/codec_provider_emitter.cj` | 165 | 发射对象及继承 provider；维持 V1 分派契约。 |
| `src/codec_type_shape.cj` | 66 | 字段类型形状和能力；供计划生成共用。 |
| `src/codec_write_emitter.cj` | 321 | 根据写入计划发射语义和 compact 路径；不重新解析声明。 |
| `src/codec_write_plan.cj` | 159 | 选定标量和容器写入操作；与模板发射分开。 |
| `src/json_codec.cj` | 1617 | 宏入口、对象、多态及 enum 发射；`renderEnumCodec`（1204）可独立迁移。 |
| `src/json_literal.cj` | 483 | `@Json` literal 解析与发射；不属于 typed-codec 性能输入。 |

仓库测试另计：`*_test.cj`、`packages/*integration*`、运行时冻结契约、标准套件、示例和
`native/test_*.c`。`native/fuzz_yjson_semantics.c` 与 `native/fuzz_corpus/` 属于 fuzz 验证。
`packages/*benchmarks*`、`packages/person_hotpath_probe/` 与 `benchmarks/` 属于性能测量。
`scripts/` 的 CI、发布、构建辅助和测量工具，以及 `native/vendor/yyjson/` 上游源码不计入产品表。

## 本轮：Pure 集合编解码器

完整核对的函数体是 `ArrayJsonCodec`、`ArrayListJsonCodec` 的 `readFastDirect` 与
`readFastWithCursor`，以及 `HashMapJsonCodec.readFastWithCursor`。四个序列入口分别维护
重复的元素下标循环；通用 Map 在首字段和后续字段分别解码、插入。序列实现的下标槽归循环管理，
容器的深度预算归入口管理。Map 必须先解码值，再判定重复键。

| 任务 | 检视范围 | 行为证据与回滚边界 |
| --- | --- | --- |
| P1 | 将 Option、序列、Map 共十个类分别搬到对应的包内文件，保留公开工厂、V1 入口及源文件归属。 | 外部 `option(stringMap(array(int64)))` 往返；任一新文件命中生成代码风险门禁。P2/P3 都依赖 P1。 |
| P2 | 四个入口保留各自快路径、容量和返回类型；共享 direct 和 cursor 两套元素循环。 | 外部 `array` 与 `arrayList` 顺序、空输入、转义重名及 `/1/x`。可独立于 P3 撤回。 |
| P3 | 通用 Map cursor 合并首字段和后续字段的值分派、插入和路径维护。 | 外部转义重名、`LastWins` 和坏值优先报错。可独立于 P2 撤回。 |

公共 API、C ABI、宏指针和序列化表示均不变，不需要迁移。

### 改动前后

文件与函数行数对比 GitHub `main` 的 `4f7ed8e432da50e59e3104f8b3eba38cb6ef1cf2`
和代码候选 `cc87faadcbec1941919adfad61b94fc3d489ddbc`。文件使用
`git show <commit>:<path> | wc -l` 计数；函数从签名计到闭合花括号。

| 文件 | 改动前 | 改动后 |
| --- | ---: | ---: |
| `src/lib_json_direct_codec.cj` | 5826 | 4269 |
| `src/lib_json_option_codecs.cj` | — | 195 |
| `src/lib_json_sequence_codecs.cj` | — | 819 |
| `src/lib_json_map_codecs.cj` | — | 525 |
| `src/lib_json_direct_writer.cj` | 4404 | 4415 |

| 函数 | 改动前行号（行数） | 改动后行号（行数） |
| --- | ---: | ---: |
| `resolvedGeneratedCodecV1` | 2317–2322（6） | 2317–2322（6） |
| `ArrayJsonCodec.readFastDirect` | 2804–2844（41） | 344–369（26） |
| `ArrayJsonCodec.readFastWithCursor` | 2846–2894（49） | 371–396（26） |
| `ArrayListJsonCodec.readFastDirect` | 3106–3146（41） | 608–633（26） |
| `ArrayListJsonCodec.readFastWithCursor` | 3148–3196（49） | 635–660（26） |
| `readSequenceElementsDirect` | — | 5–24（20） |
| `readSequenceElementsWithCursor` | — | 26–56（31） |
| `HashMapJsonCodec.readFastWithCursor` | 3847–3898（52） | 282–302（21） |
| `HashMapJsonCodec.readCursorEntries` | — | 304–331（28） |
| `DirectBufferWriterTarget.writeCompactInt64Map` | 505–535（31） | 505–512（8） |
| `DirectBufferWriterTarget.writeCompactInt64MapBody` | — | 515–546（32） |
| `DirectBufferWriterTarget.writeObjectEntryNameInt64MapNoEscape` | 1255–1267（13） | 1266–1278（13） |

整数 Map 写入时将字段名、标点和对象初始容量合并预留：首字段不含逗号，只预留三个标点字节，
后续字段预留四个。未转义键先用剩余容量判断是否容纳，避免在热循环里计算所需总长度；
超出容量时仍使用 `main` 的溢出检查。转义键及右花括号按需扩容。
在 STS `1.2.0` 上用临时容量探针核对首字段边界：26 字节字段名、12 个单字节键写出
104 字节 JSON，与独立拼装的结果相同，缓冲区保持 128 字节。若把不存在的逗号也计入，
同一预留表达式会请求 129 字节并跨过扩容阈值。

### 正确性验证

Linux x86_64、STS `1.2.0` 上，`bash scripts/ci_job.sh core` 通过 632 项。
`bash scripts/ci_job.sh macro-consumer` 通过 89 项，并运行了独立的宏消费方。
性能门禁、七库复测及其证据见[性能报告](../performance/results/pure-codec-main-review-seven-library.md)。

## 其他独立任务

| 顺序 | 独立调整 | 必须保留的行为与验证 |
| --- | --- | --- |
| 1 | `lib_json_fast_reader.cj`：提取两种紧凑整数 Map 的键扫描。 | 形状不匹配由调用方回到 `{`；覆盖转义键、空数组、溢出及尾部输入。 |
| 2 | `lib_json_direct_writer.cj`：从缓冲预留和主状态机中分离流目标。 | 流和缓冲输出字节一致；覆盖刷新、部分写入及失败后的状态。不强行合并热循环。 |
| 3 | `lib_json_schema.cj`：把 schema 自身的形状校验与实例校验分开。 | 保留错误位置、顺序和预算；运行 `algorithms-consumer`、`standards-conformance`。 |
| 4 | `native/yjson_compact.c` 先分离 tape 编码与对象解析；`native/yjson_yyjson.c` 另做回退和所有权整理。 | 分别验证 C ABI、错误偏移、释放，覆盖 Clang、GCC、sanitizer 及对应后端。 |
| 5 | 宏仓 `src/json_codec.cj`：先提取 `renderEnumCodec`，保留对象和多态发射。 | 验证展开、外部读写和编译失败用例；宏仓合并后，主仓才更新绑定。 |
| 6 | `scripts/check_seven_library_evidence.py` 分离读取和校验；`scripts/json_pure_perf_compare.py` 另做编排和报告拆分。 | 保留正反例、退出码及现有测量标准。 |

除宏仓提交必须先于主仓更新绑定外，这些调整可以分别实施、验证和撤回。
