`yjson_yyjson` 通过 `YyjsonBackends.yyjson` 提供 yyjson 后端，内置 0.12.0 源码并以静态方式链接，公开的 C 符号被设为隐藏。

- `YyjsonBackends.yyjson`：返回共享的 `YyjsonBackendFacade`，取得入口本身不持有文档资源。
- 门面方法：`metadata()`、`parseDocument`、`toJson`、`toJsonBytes`、`fromJson`、`writeJson`；类型化方法既支持宏生成的 provider，也支持显式 `codec:`。
- 该入口不会改变普通 `YJson` 的进程级加速状态。

`parseDocument` 返回必须关闭的 `BackendJsonDocument`，文档不可修改，`root()` 给出统一的 `JsonValueView`；用 `try (document = ...)` 关闭后，先前取得的视图失效并报告 `resource_closed`。需要保留可修改数据时先调用 `materialize()`。

流解码读取到 EOF，流编码先缓存整份文档；输入输出流的所有权仍归调用方。

`metadata()` 报告 yyjson 入口的声明信息；实际文档在实现允许时可能回退，此时以该文档自己的 `metadata()` 为准。内置符号隐藏使应用可以独立链接另一个 yyjson 版本；常见误用是忘记关闭文档，或误以为该入口会改变 `YJson` 的加速配置。
