`yjson` 是核心运行时包，提供类型化编解码、可变 JSON 树、只读文档和流式读写；配套的八个包分别提供宏、算法、后端与原生加速，运行时依赖都指向本包。

- 类型化入口：`YJson.toJson`、`YJson.fromJson<T>`、`YJson.toJsonBytes`、`YJson.writeJson`，转换由 `JsonCodec<T>` 驱动，内置实现见 `JsonCodecs`。
- 树入口：`JsonNode.parse` 与 `nullValue`、`boolean`、`int64`、`string`、`array`、`object` 等工厂返回可修改节点。
- 只读入口：`YJson.parseDocument` 返回由 GC 管理的 `JsonDocument`，`root()` 给出保留底层存储的 `JsonValueView`，不复制整份文档。

典型流程是解析或构造节点后按需查询；需要修改只读文档时先 `materialize()` 复制成独立 `JsonNode`，默认上限为 100,000 个节点和 256 层。

`JsonNode` 允许共享子节点形成 DAG，把节点插入自身子树会让序列化、`deepCopy()` 和 `equivalentTo()` 抛出 `cyclic_json_node`，并发修改同一棵树也不受保护。`JsonReadOptions` 控制未知字段、重复键（默认拒绝）、输入与字符串字节、缓冲和深度预算；`JsonWriteOptions` 控制缩进、HTML 安全、输出字节和深度。

传入的流归调用方所有，库不关闭；写出触发 `output_too_large`、codec 错误或 I/O 异常时，流中可能已写入部分字节，不能当作完整文档继续使用。
