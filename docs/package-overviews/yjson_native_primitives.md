`yjson_native_primitives` 是第一方内部包，为同版本的其他第一方包提供 Linux x86_64 原生扫描器静态库和带版本的 provider 接口。它不是应用 API，应用不应直接导入或依赖本包。

- 原生面：`YJ_JSON_*` 外部函数覆盖结构扫描、UTF-8 与字符串处理、数字解析与格式化，以及写出热点。
- 托管面：`initializeYJsonNativePrimitivesV1()` 验证 provider 标识、协议 `1`、ABI `1`、原生探针与 CPU 能力，成功后冻结该 provider。

配置、错误映射、codec 和写入器状态仍由核心包 `yjson` 处理；本包不提供另一套 JSON API，也没有可单独安装的加速开关。

应用应改用 `yjson_native_accel` 的 `YJsonNativeAccel.initialize()`；重复初始化同一 provider 是幂等操作，普通入口先冻结 Pure 后再调用会失败，失败不会静默回退。

构建本包会编译扫描器静态库，需要 Python 3、C11 编译器（默认 `clang`，可用 `CC` 指定）和 `ar`（可用 `AR` 指定）；非 Linux x86_64 主机在构建前即被拒绝。缺少工具时报错而不是退回 Pure。
