`yjson_algorithms` 提供 JSON Pointer、JSONPath、JSON Patch、JSON Merge Patch 和 JSON Schema draft 2020-12，全部只依赖统一的只读接口 `JsonValueView`。

- `JsonPointer.parse` / `parseUriFragment` 定位单个位置：`find` 返回 `Option`，`evaluate` 缺失时抛 `json_pointer_not_found`。
- `JsonPath.parse` 生成按需遍历的 `JsonPathCursor`（限单线程），也可用 `first`、`collect`、`collectValues` 直接取结果。
- `JsonPatch.parse` 与 `JsonMergePatch` 修改文档：`apply` 先复制并返回新 `JsonNode`，只有 `applyInPlace` 才改动传入的树。
- `JsonSchema.parse` 编译 draft 2020-12 模式，`validate` 返回 `JsonSchemaResult`，`isValid` 只给布尔结果。

Schema 在构造时复制根文档、经 `UriResolver` 解析外部引用并编译受限正则，成功返回后不再持有 resolver，校验期间不访问网络或可变注册表。

各算法默认使用有限预算（`JsonPathLimits`、`JsonPatchLimits`、`JsonSchemaLimits`），耗尽时抛 `work_limit_exceeded`；`.unlimited` 只适合可信离线任务。

常见误用是并发消费同一个游标、期望 `apply` 原地修改目标，或在不可信输入上直接启用无限预算。
