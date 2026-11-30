`yjson_macros` 是独立编译的 macro package，为运行时生成 JSON codec 并提供 JSON 字面量；它不在运行期加载，应用需要同时声明宏包和 `yjson` 依赖并一起导入。

- `@JsonCodec`：为 class、struct 和 enum（含泛型与关联值）生成 `JsonCodec<T>` 及对应的提供方声明。
- `@Json`：在编译期检查 JSON 字面量并生成可修改的 `JsonNode`，`$()` 插入运行时值和动态字符串键。
- `@JsonUsing`：为字段选择自定义 codec；`@JsonSubtype`：为多态基类登记判别值与具体子类型。

公开宏只有这四个；`@JsonName`、`@JsonAlias`、`@JsonIgnore` 和 `@JsonIncludeNull` 是字段标注，由 `@JsonCodec` 在展开时读取。

生成代码面向带版本的生成支持协议，运行时仍会校验协议版本；宏在声明所在包展开，不扫描目录，也不向仓库写文件。

升级时同步宏包与运行时两个依赖，重新展开宏并重新编译消费方；只更新宏包而不重编消费方不受支持；四个宏都没有需要释放的运行时资源。
