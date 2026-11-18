`yjson_native_accel` 用原生实现加速普通 `YJson` 调用中的底层扫描、字符串、数字和写出操作，不提供独立的 DOM 后端。

- `YJsonNativeAccel.initialize()`：在任何普通 `YJson` 调用之前验证 provider 标识、协议、ABI 和 CPU 能力，并冻结加速配置。
- 初始化成功后继续使用原有的 `YJson.toJson`、`YJson.fromJson<T>`、`YJson.parseDocument`，调用方式不变。

初始化是进程级的：同一 provider 重复调用是幂等操作；首次普通调用已经把引擎冻结为 Pure，或不同 provider 竞争、激活失败时，会抛出错误码以 `acceleration_` 开头的 `JsonException`，不会静默回退。

`YJson.parseDocument` 仍返回由 GC 管理的 `JsonDocument`，原生临时资源在返回前释放，调用方不需要 `close()`；需要自行管理文档资源时改用 `yjson_native` 的命名入口。

常见误用是在已经完成普通调用之后才初始化，或试图在运行期卸载、切换引擎。构建本包会触发原生扫描器静态库的编译，需要 C11 编译器与 `ar`。
