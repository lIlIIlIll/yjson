`yjson_schema_formats` 为 JSON Schema 补充主机名、国际化主机名与电子邮件、URI 与 IRI 引用以及 URI Template 格式校验，IDNA2008 相关检查使用系统 `libidn2`。

`StandardInternationalFormats` 实现 `JsonSchemaFormatProvider`，`installInto(registry)` 一次注册八个格式；已注册的同名格式不会被覆盖，注册表冻结后抛 `IllegalStateException`。

典型流程是用 `JsonSchemaFormatRegistry.withCoreFormats()` 取得注册表，安装提供方，把 `JsonSchemaConfig` 的 `formatMode` 设为 `JsonSchemaFormatMode.Assertion`，再交给 `JsonSchema.parse`。

默认的 `Annotation` 模式只记录格式注解、不执行校验；`Assertion` 也只校验已注册的格式，未知格式名称仍作为注解，不会导致失败。

`JsonSchema` 构造时复制并冻结注册表，之后修改原注册表不影响已构造的模式，本包没有需要释放的运行时资源。

构建与运行都需要 `libidn2`，仅安装运行库不足以编译本包；常见误用是只装了运行库，或安装格式后误以为注解模式会执行断言。
