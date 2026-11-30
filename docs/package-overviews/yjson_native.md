`yjson_native` 提供通过 `NativeBackends.customNative` 使用的 Custom Native 后端，需要自行管理文档资源或整篇缓冲 I/O 时使用。

- `NativeBackends.customNative`：返回共享的 `NativeBackendFacade`，取得入口不创建文档，也不改变普通 `YJson` 的加速配置。
- 门面方法：`metadata()`、`parseDocument`、`toJson`、`toJsonBytes`、`fromJson` 和 `writeJson`；类型化方法既支持宏生成的 provider，也支持显式 `codec:`。

`parseDocument` 返回 `BackendJsonDocument <: Resource`，文档不可修改，`root()` 给出统一的 `JsonValueView`；使用 `try (document = ...)` 在读取后关闭，关闭后再访问视图抛 `resource_closed`。

门面本身不需要关闭，由它创建的文档仍由调用方关闭；`metadata()` 报告引擎名称 `custom-native`，以及解码和编码都采用 `WholeDocument` 缓冲。

流式入口会先把整份文档读入内存，不会关闭调用方传入的流；序列化根视图或整篇转 AST 时只获取一次读锁，保留的子视图则每次操作重新加锁。

若只想加速普通 `YJson` 调用，应使用 `yjson_native_accel`；直接依赖底层原语包不受支持。
