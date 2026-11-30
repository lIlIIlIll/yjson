`yjson_backends` 定义显式后端共用的接口类型，本身不实现任何引擎；普通应用使用由 GC 管理的 `YJson` API 时不需要依赖它。

- `BackendJsonDocument <: Resource`：需要关闭的文档资源，提供 `metadata()`、`root()`、`materialize()`、`isClosed()` 和 `close()`。
- `JsonBackendMetadata`：引擎名称、版本、是否 Native，以及解码与编码的缓冲方式。
- `JsonStreamBufferingMode`：`Incremental` 或 `WholeDocument`，描述实现行为，不改变流的所有权。

应用通过具体实现包提供的命名入口选择后端，例如 `NativeBackends.customNative` 或 `YyjsonBackends.yyjson`，不能注入任意实现。

`root()` 返回的 `JsonValueView` 在文档打开期间不可变并支持并发读取；与 `close()` 并发的操作要么完整成功，要么抛 `resource_closed`，关闭后先前取得的视图同样失效。

文档必须在使用后关闭，重复关闭没有额外影响；无参 `materialize()` 默认只复制 100,000 个节点、256 层，得到的树独立于原后端资源。
