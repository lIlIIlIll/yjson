# Clean Code / Maintainability Audit

> Snapshot: `db1b9f414aa0e924f0455cad4f3a7e78bfe42ba4` (`docs: record 0.1.0 publication (#4)`).
>
> Historical audit of the source tree at that commit. Findings and inventory counts do not describe current `main`. No production source was modified.

## Problem and decision

The repository has a clear package-level architecture, but several implementation Modules concentrate protocol, state, hot-path optimization, resource ownership, and public façade responsibilities in the same file or type. That concentration raises the cost of changing behavior-preserving internals: a small semantic change can require touching generated output, raw/semantic paths, byte/stream paths, and native ownership code together.

Decision: record concrete refactoring candidates and seams only. This document does **not** authorize implementation. The companion [refactoring roadmap](refactoring-roadmap.md) decomposes candidates into reviewable, behavior-preserving tasks with explicit dependencies.

Priority is maintenance risk, not production urgency:

- **P0** — immediate correctness, security, or release blocker. No P0 finding was established by this audit.
- **P1** — high-leverage structural risk; address before broad feature growth in that Module.
- **P2** — material maintainability cost; address after a characterization/performance baseline.
- **P3** — locality or readability improvement; defer unless the surrounding Module is already being changed.

## Scope and method

### Production inventory

The audit read every first-party production source file in the following trees. Test files, examples, benchmarks, probes, vendor/third-party code, and generated build output were excluded. The macro source is present as a separate repository/submodule and is reported as a separate Module boundary; it is not treated as runtime code.

| Tree | Files | Lines | Role |
| --- | ---: | ---: | --- |
| `src/` | 21 | 17,989 | Core JSON model, cursors, parser, readers, writers, generated runtime support |
| `native/` | 7 | 6,227 | Native compact, yyjson, scanner, and ABI headers |
| `packages/yjson_algorithms` | 6 | 4,922 | JSON Pointer, Path, Patch, Schema, regex, work limits |
| `packages/yjson_backends` | 1 | 38 | Backend protocol declarations |
| `packages/yjson_macros` | 2 | 2,998 | Independent compile-time codec/literal generator |
| `packages/yjson_native` | 3 | 1,268 | Native backend Cangjie adapter |
| `packages/yjson_native_accel` | 1 | 13 | Native acceleration activation adapter |
| `packages/yjson_native_primitives` | 1 | 160 | Native scanner/provider wrapper |
| `packages/yjson_schema_formats` | 2 | 450 | Schema format provider and native IDNA implementation |
| `packages/yjson_yyjson` | 3 | 1,322 | yyjson backend Cangjie adapter |
| **Total** | **47** | **35,387** | **39 `.cj`, 5 `.c`, 3 `.h` files** |

Method:

1. Read the complete contents of all 47 production files and mapped package imports, public protocols, implementations, and resource ownership paths.
2. Measured file, type, function, nesting, control-flow, and parameter-count hotspots with a static source scan. These are prioritization signals, not language-level complexity proofs.
3. Ran the repository `dupcheck` tool over C/C++/Cangjie source, then filtered the report to production instances. `dupcheck` finds text-level consecutive effective-line windows; it is not semantic clone proof.
4. Rechecked each candidate against the current HEAD snapshot and screened out deliberate protocol, ABI, performance, and backend-adapter duplication where an extraction seam was not yet proven.

Dupcheck evidence:

- Full scan: 133 files, 63,555 effective lines, 6,840 duplicated effective lines, 10.76% duplicated-line rate, 1,581 clone windows, 3,449 clone instances.
- Production-filtered: 508 windows with at least two production instances; 109 windows span distinct production files.
- Largest distinct-file pair: 35 windows between `packages/yjson_native/src/native_compact.cj` and `packages/yjson_yyjson/src/yyjson_compact.cj`.
- Other notable pairs: 29 between `src/lib_json_fast_reader.cj` and `src/lib_json_parser_core.cj`; 21 between `src/lib_json_direct_reader.cj` and `src/lib_json_fast_reader.cj`; 9 between the two backend `stream_backend.cj` files.

The duplicate numbers are evidence for inspection, not an instruction to create a generic abstraction. Backend adapters and optimized readers can legitimately share protocol-shaped code.

## Current architecture baseline

The repository documentation describes a lockstep package family around a `yjson` core, with `yjson_algorithms` depending on `yjson`, backend packages depending on the core/backend protocols, and native acceleration layered through `yjson_native_primitives`. The macro source is a standalone repository that generates consumer-side code; its release packaging is lockstep, but its source ownership is not the runtime package.

The important seams for this audit are:

- **Semantic engine:** `JsonValueView` is the common algorithm-facing interface. Algorithms should remain representation-independent.
- **Cursor/grammar:** bytes and streams share JSON grammar semantics but use different cursor implementations.
- **Generated protocol:** generated codecs call versioned reader/writer support interfaces; emitted protocol and overloads are compatibility surfaces.
- **Document backends:** managed `JsonDocument`/`JsonNode` and resource-backed Native/Yyjson documents deliberately expose named backend facades.
- **Native ownership:** parse, close, retained views, locks, status mapping, and allocator cleanup form one resource contract and must not be split by text alone.

## File-by-file inventory

“Cohesive” means no independent candidate was strong enough to justify a roadmap task at current evidence. It does not mean the file is permanently optimal.

### Core `src/`

| File | Lines | Current role | Audit result |
| --- | ---: | --- | --- |
| `src/lib_json_value.cj` | 1,084 | `JsonKind`, locations/errors/options, `JsonValueView`, `JsonNode` tree | File-level locality candidate; see CC-17. `JsonNode` itself is a usable domain façade. |
| `src/lib_json_stream_writer.cj` | 102 | Stream writer protocol/helper surface | Cohesive; no independent finding. |
| `src/lib_json_stream_tape.cj` | 831 | Backend tape writer, reader, and replay value | Writer/reader/replay locality candidate; see CC-17. |
| `src/lib_json_stream_support.cj` | 48 | Small stream support declarations | Cohesive; no finding. |
| `src/lib_json_runtime.cj` | 169 | Acceleration provider activation, freeze, rollback, synchronization | Cohesive state machine; no independent finding. |
| `src/lib_json_native_scanner.cj` | 684 | Native scanner provider interface and FFI bridge | Bridge responsibilities are intentionally co-located; no separate finding. |
| `src/lib_json_generated_support_v1.cj` | 851 | Versioned generated reader/writer protocols, cursors, adapters, helpers | Read/write/support locality candidate; see CC-17. |
| `src/lib_json_fast_reader.cj` | 2,589 | Raw cursor, structural reader, scalar parsing, skipping, limits, native fast paths | Large stateful type; CC-02. |
| `src/lib_json_document.cj` | 69 | Managed document façade | Cohesive; no finding. |
| `src/lib_json_direct_writer.cj` | 3,040 | Output targets plus raw and semantic direct writer state machine | File and type concentration; CC-03 and CC-10. |
| `src/lib_json_direct_codec.cj` | 3,408 | Reader/writer protocols, generated state, collection codecs, façade, codec registry | Multiple abstraction levels and responsibilities; CC-03, CC-11, CC-16, and CC-17. |
| `src/lib_json_compact_document.cj` | 1,332 | Compact storage, parser, views, positions, statistics, materialization | Storage/parser/view concentration; CC-08 and CC-15. |
| `src/lib_json_bind.cj` | 150 | Binding helpers over AST/collections | Small, named responsibility; no finding. |
| `src/lib_json_direct_reader.cj` | 841 | Direct reader state, cursor operations, raw values, duplicate tracking | State/cursor concentration; CC-07. |
| `src/lib_json_temporal_number_fast.cj` | 787 | Fast temporal and numeric parsing/formatting helpers | Performance-oriented but named and bounded; no independent finding. |
| `src/lib_json_builtin_codecs.cj` | 212 | Built-in scalar/time codec implementations | Cohesive; no finding. |
| `src/lib_json_node_semantics.cj` | 227 | Managed-node equality and semantic helpers | Recursive control flow is domain-inherent; no standalone extraction finding. |
| `src/lib_json_parser_core.cj` | 1,257 | Byte, UTF-8, and stream cursors plus parser orchestration | Multiple cursor layers and parser orchestration; CC-06. |
| `src/lib_json_resource_limits.cj` | 283 | Resource-limit scanning and checks | Cohesive policy Module; no finding. |
| `src/lib_json_parser.cj` | 15 | Public parser entry declarations | Thin entry point; no finding. |
| `src/lib_json_stream_parser.cj` | 10 | Public stream parser entry declarations | Thin entry point; no finding. |

### Native C and ABI headers

| File | Lines | Current role | Audit result |
| --- | ---: | --- | --- |
| `native/yjson_compact.c` | 2,158 | Allocator/storage, UTF-8, duplicate tracking, compact parser, limits, access, serialization, tape, ABI glue | Layered native monolith; CC-05. |
| `native/yjson_compact.h` | 142 | Compact backend ABI declarations | Parameter-heavy shape is an intentional FFI protocol; considered under CC-15, not wrapped publicly. |
| `native/yjson_yyjson.c` | 2,137 | yyjson allocation/validation, direct/transcode/flat paths, access, serialization, tape, ABI glue | Layered native backend monolith; CC-13. |
| `native/yjson_yyjson.h` | 119 | yyjson backend ABI declarations | Intentional ABI surface; no independent file split. |
| `native/yjson_scanner.c` | 1,499 | Scalar formatting/escaping, scalar/SIMD scanner helpers, exported scan/decode/tape APIs | Performance-sensitive layer mix; CC-14, conditional on baseline. |
| `native/yjson_scanner.h` | 121 | Scanner ABI declarations | Intentional FFI protocol; no independent finding. |
| `native/yjson_float_format.c` | 51 | Small native float formatting bridge | Cohesive; no finding. |

### Algorithm packages

| File | Lines | Current role | Audit result |
| --- | ---: | --- | --- |
| `packages/yjson_algorithms/src/work_limits.cj` | 98 | Bounded work-limit values | Cohesive options object; no independent finding. |
| `packages/yjson_algorithms/src/lib_json_schema.cj` | 2,171 | Public schema model/config, validator, references/resources, formats, schema-shape validation | Mixed domain roles and large validator; CC-04. |
| `packages/yjson_algorithms/src/lib_json_pointer.cj` | 232 | JSON Pointer parse/escape/lookup | Cohesive; no finding. |
| `packages/yjson_algorithms/src/lib_json_path.cj` | 1,105 | Public path API, lazy traversal, filter parser/evaluator, budgets | API/traversal/filter mix; CC-09. |
| `packages/yjson_algorithms/src/lib_json_patch.cj` | 421 | JSON Patch operations over `JsonValueView`/managed nodes | Named domain responsibility; no finding. |
| `packages/yjson_algorithms/src/linear_regex.cj` | 895 | Bounded regex syntax parser, compiler, and runtime | A self-contained mini-language; no P1/P2 finding. Defer optional split to P3. |

### Macro and backend packages

| File | Lines | Current role | Audit result |
| --- | ---: | --- | --- |
| `packages/yjson_backends/src/backends.cj` | 38 | Backend protocol declarations | Thin interface Module; no finding. |
| `packages/yjson_macros/src/json_codec.cj` | 2,535 | Macro metadata, codec code generation, strategy variants, providers, consumer overloads | `renderCodec` monolith; CC-01. The package is a separate repository boundary. |
| `packages/yjson_macros/src/json_literal.cj` | 463 | JSON literal parser and token renderer | Cohesive macro mini-language; no finding. |
| `packages/yjson_native/src/native_compact.cj` | 960 | Native FFI declarations, config/stats, resource document, views, materialization, status mapping | Backend adapter concentration and mirrored implementation; CC-12. |
| `packages/yjson_native/src/document_backend.cj` | 152 | Named native backend document façade | Public adapter; duplication is intentional until a safe internal seam exists; CC-12. |
| `packages/yjson_native/src/stream_backend.cj` | 156 | Native stream decode/encode session and backend operations | Mirrors yyjson stream session; CC-12. |
| `packages/yjson_native_accel/src/native_accel.cj` | 13 | Native acceleration package entry | Thin adapter; no finding. |
| `packages/yjson_native_primitives/src/native_primitives.cj` | 160 | Native scanner FFI wrappers | ABI-shaped wrapper; no finding. |
| `packages/yjson_schema_formats/src/formats.cj` | 317 | Schema format provider plus URI/IDNA validators | Cohesive provider boundary; no finding. |
| `packages/yjson_schema_formats/native/schema_formats.c` | 133 | Native IDNA validation ABI implementation | One focused ABI implementation; no finding. |
| `packages/yjson_yyjson/src/yyjson_compact.cj` | 1,000 | yyjson FFI declarations, mode/config, resource document, views, materialization, status mapping | Backend adapter concentration and mirrored implementation; CC-12. |
| `packages/yjson_yyjson/src/document_backend.cj` | 166 | Named yyjson backend document façade | Public adapter; CC-12 only for controlled duplication review. |
| `packages/yjson_yyjson/src/stream_backend.cj` | 156 | yyjson stream decode/encode session and backend operations | Mirrors native stream session; CC-12. |

## Findings

### CC-01 — Macro codec renderer is a single generation transaction — P1

- **File / function / type:** `packages/yjson_macros/src/json_codec.cj:1487-2178`, private function `renderCodec`; related `renderEnumCodec:2187-2347`, `renderPolymorphicCodec:2348-2476`, and `CodecField` metadata model.
- **Current responsibilities:** collect/normalize fields and constructor parameters; account for inheritance; emit semantic writer code; emit direct and compact writer code; emit fast/direct/cursor/mutable reader code; specialize hot paths with token replacement; emit provider globals, extensions, and `YJson` overloads.
- **Why hard to maintain:** one 692-line function owns the output contract for several strategies. A field naming, nullability, path, or depth change can alter multiple emitted methods and provider wiring. The `.replace(...)` specialization step adds a second transformation layer inside the same renderer, making local reasoning and review difficult. The failure surface is generated consumer compilation, not just macro-package compilation.
- **Suggested boundary:** introduce a metadata-to-plan step, then render each protocol/strategy from the plan. Keep the emitted token order and public generated protocol unchanged.
- **Suggested files/types:** `codec_plan.cj` with private `CodecPlan`/`CodecFieldPlan`; `render_object_codec.cj`; `render_enum_codec.cj`; `render_polymorphic_codec.cj`; `render_providers.cj`; narrow render context/value types rather than a generic string-template framework.
- **Risk:** high. Generated source shape, overload availability, constructor assignment, polymorphic discriminator behavior, and performance-specialized direct paths are compatibility surfaces. The macro repository is independent, so its own consumer matrix is required.
- **Tests / evidence required:** compile representative class/struct/enum/polymorphic consumers; compare semantic/direct/compact/fast/cursor/mutable paths; exercise missing/default/null fields, inheritance, collections, duplicate keys, depth and limits; retain generated-consumer tests rather than asserting renderer source text. Record generated-output or consumer-behavior characterization before changing it.
- **Priority:** P1 because this is the largest function and a single change point for the code-generation contract.

### CC-02 — `JsonFastReader` is a stateful parser god object — P1

- **File / type:** `src/lib_json_fast_reader.cj:35-2589`, `JsonFastReader` — 2,556 lines, 178 methods, 21 fields.
- **Current responsibilities:** source ownership and cursor index; whitespace/token handling; raw object and array traversal; scalar parsing; UTF-8 and escaped-string decoding; number/BigInt/Decimal/date parsing; collection fast paths; duplicate-name policy; skip and bounded traversal; resource limits; native acceleration; generated reader support and replay/capture state.
- **Why hard to maintain:** the same mutable index, source bounds, policy fields, and error-path state are shared by unrelated operations. Structural traversal, lexical decoding, optimized native paths, and generated protocol methods cannot be changed independently. The type is both implementation and interface adapter, so a parser invariant is spread across 178 methods.
- **Suggested boundary:** retain `JsonFastReader` as the generated-reader façade initially. Move behavior behind private collaborators with one-way ownership: cursor/bounds, structural reader, scalar/string reader, number reader, and skip/policy traversal. Do not force a class split if Cangjie visibility or dispatch would add allocations to hot paths.
- **Suggested files/types:** `fast_reader_cursor.cj` (`FastInputCursor`); `fast_reader_structure.cj` (`FastStructureReader`); `fast_reader_string.cj`; `fast_reader_number.cj`; `fast_reader_skip.cj`; keep a thin protocol adapter in `lib_json_fast_reader.cj` or an explicitly named façade file.
- **Risk:** high. Index advancement, UTF-8 validation, duplicate policy, max-depth/input/string/buffer limits, error locations, and native fast-path selection are coupled. Extra indirection may regress the established deep-nested decode path.
- **Tests / evidence required:** root `cjpm test --no-color`; generated consumer tests; byte/string/stream-adjacent reader scenarios; malformed UTF-8 and escapes; number boundaries; duplicate keys; nested depth; every resource-limit error; then the documented deep-nested performance evidence on the SSH server.
- **Priority:** P1 because it is the largest runtime type and holds the most cross-cutting mutable state.

### CC-03 — Direct writer file and type combine targets with protocol state — P1

- **File / types:** `src/lib_json_direct_writer.cj:140-1690` (`DirectBufferWriterTarget`, `DirectStreamWriterTarget`) and `:1692-3040` (`JsonDirectWriter`); related protocol/state declarations in `src/lib_json_direct_codec.cj`.
- **Current responsibilities:** buffer growth and stream flushing; string escaping; integer/float formatting; compact raw arrays/maps; semantic container state; raw/semantic path state; generated writer support; output limits; target selection; string cache and reuse.
- **Why hard to maintain:** low-level output mechanics and high-level JSON state transitions live in the same large file. `JsonDirectWriter` dispatches across buffer and stream implementations while also implementing raw compact and semantic writer contracts. A change to state transitions can accidentally affect escaping, flushing, or output-limit behavior.
- **Suggested boundary:** make the existing output-target concept the seam. Keep `JsonDirectWriter` as a state-machine façade; isolate buffer target, stream target, and writer state/path in separate Modules. Preserve the versioned generated writer protocol.
- **Suggested files/types:** `direct_writer_target.cj`; `direct_buffer_writer_target.cj`; `direct_stream_writer_target.cj`; `direct_writer_state.cj` with private `WriterContainerState`/`WriterPathState` only after state ownership is characterized.
- **Risk:** high. Exact bytes, number formatting, HTML escaping, multiline layout, flush timing, max-output behavior, raw-vs-semantic nesting, and reuse/reset semantics are observable.
- **Tests / evidence required:** exact byte output for all scalar/container forms; buffer and stream parity; flush boundaries and small buffers; escaping modes; numeric boundaries; output limits; raw compact methods; writer reuse; generated codec consumer tests; performance baseline before and after target changes.
- **Priority:** P1 because the file combines two output implementations with the central state machine and is a high-impact behavioral surface.

### CC-04 — Schema Module mixes public model, validation, resolution, and formats — P1

- **File / type:** `packages/yjson_algorithms/src/lib_json_schema.cj:8-2171`; `JsonSchemaValidator:261-1278`; `validateObjectSchema:331-512` is 182 lines with seven parameters.
- **Current responsibilities:** public violations/configuration/schema model; recursive validation dispatch; object/array/numeric/string keywords; `$ref`/`$dynamicRef` and resource stack; evaluated-property/item annotations; URI/reference resolution; core format validators; schema-document shape validation.
- **Why hard to maintain:** a keyword change crosses validation context, reference stack cleanup, annotation collection, error construction, and format behavior. The validator façade is cohesive as a domain, but the file has several independent reasons to change. The seven-parameter recursive path also carries mutable stacks and error accumulation across layers.
- **Suggested boundary:** keep a small `JsonSchemaValidator` façade. Separate public schema/configuration types, reference/resource resolution, keyword evaluation, annotation collection, and format validation. Use a private validation context object rather than widening a generic parameter list.
- **Suggested files/types:** `schema_model.cj`; `schema_reference_resolver.cj` (`SchemaReferenceResolver`); `schema_keywords.cj`; `schema_annotations.cj`; `schema_formats_core.cj`; `schema_document_validation.cj`; private `ValidationContext` remains the shared state carrier.
- **Risk:** high. `$ref` scope, dynamic anchors, combinator short-circuiting, annotation semantics, format registration, violation paths, and work/depth limits must remain identical.
- **Tests / evidence required:** algorithm package tests covering boolean/object schemas, refs and dynamic refs, combinators, required/properties, evaluated annotations, arrays, formats, invalid schemas, URI escaping, depth/work limits, and exact violation path/code semantics.
- **Priority:** P1 because it is a 2,171-line public-domain Module with independent model, resolution, and evaluation policies.

### CC-05 — `native/yjson_compact.c` is a layered native monolith — P1

- **File / functions / types:** `native/yjson_compact.c:1-2158`; `YjDocument`, allocator/storage code, `yj_parse_*`, `YJ_Compact_Parse*`, accessors, serialization, and tape encoding.
- **Current responsibilities:** C-owned document layout and allocation; UTF-8/string/hash/duplicate tracking; compact parsing; resource-limit validation; public ABI entry points; navigation/accessors; serialization; stream-tape encoding; output buffers and statistics.
- **Why hard to maintain:** ownership and representation invariants span every layer. The public ABI glue directly neighbors allocator, parser, serializer, and tape code. A native change must be reviewed for atomics, cleanup, retained slices, status codes, Cangjie FFI expectations, and hot-path cost at once.
- **Suggested boundary:** split private translation units around proven internal interfaces while preserving every exported symbol and header declaration. Keep the document representation in a private internal header, not in a new public abstraction.
- **Suggested files/types:** `native/compact_storage.c`; `native/compact_parser.c`; `native/compact_limits.c`; `native/compact_access.c`; `native/compact_serialize.c`; `native/compact_tape.c`; `native/compact_abi.c`; `native/compact_internal.h`.
- **Risk:** very high. C ABI, allocator failure cleanup, borrowed/owned source, duplicate-table lifetime, atomic lookup cache, status/error offsets, and serialization/tape contracts can break without a type-checking boundary.
- **Tests / evidence required:** native C build; existing `packages/yjson_native_primitives` comparison tests; native and Cangjie backend consumer tests; parse/access/materialize/close races; allocation/error paths; ABI symbol checks; sanitizer runs where supported; performance evidence for parse, lookup, serialization, and deep nesting.
- **Priority:** P1 because the unit combines the highest-risk ownership and ABI layers, even though there is no evidence of an immediate correctness defect.

### CC-06 — Parser core combines cursor implementations, lexical helpers, and orchestration — P2

- **File / types:** `src/lib_json_parser_core.cj:6-1242`; `InputCursor:6-261`, `Utf8Cursor:262-752`, `StreamInputCursor:753-915`, `JsonParserCore:916-1242`.
- **Current responsibilities:** byte cursor, optimized UTF-8 cursor, stream buffering cursor, lexical string/number/UTF-8 helpers, and parser-level value/object/array orchestration.
- **Why hard to maintain:** cursor invariants and grammar decisions are interleaved in one file. A lexical fix must be checked against three input sources and the parser entry points. The file is not a classic god type, but it hides a real module seam.
- **Suggested boundary:** preserve the common cursor contract and move concrete cursors and grammar orchestration into separate files. Extract only helpers that are independent of cursor representation.
- **Suggested files/types:** `parser_cursor.cj` (`InputCursor`); `parser_utf8_cursor.cj`; `parser_stream_cursor.cj`; `parser_lexical.cj`; `parser_core.cj` (`JsonParserCore`).
- **Risk:** medium/high. Byte advancement, stream refill, UTF-8 validation, error locations, and max-input/string/value limits must remain aligned.
- **Tests / evidence required:** parse the same scalar/object/array corpus through bytes, strings, and streams; malformed UTF-8/escape/number cases; whitespace and EOF boundaries; resource limits; compare error code/location semantics.
- **Priority:** P2; the seam is clear, but cursor changes are close to grammar and should follow a characterization baseline.

### CC-07 — `JsonDirectReader` combines input state with direct semantic operations — P2

- **File / type:** `src/lib_json_direct_reader.cj:31-800`, `JsonDirectReader` — 770 lines, 66 methods, 9 fields.
- **Current responsibilities:** direct input cursor state; raw object/array traversal; primitive reads; path and duplicate-name tracking; resource limits; replay/capture; generated direct-reader protocol.
- **Why hard to maintain:** cursor movement, structural state, and generated path/error state share one mutable object. The direct reader also overlaps fast-reader contracts, so a local change can create behavioral drift between reader paths.
- **Suggested boundary:** retain a thin direct-reader protocol façade over a private cursor/structural state object and a generated-path/error context. Keep direct operations allocation-free where currently required.
- **Suggested files/types:** `direct_reader_cursor.cj`; `direct_reader_structure.cj`; `direct_reader_state.cj` with private `DirectReaderState`; `direct_reader_protocol.cj` if the generated adapter needs its own locality.
- **Risk:** medium/high. Raw token ordering, duplicate tracking, path reporting, and cursor bounds are observable through generated codecs.
- **Tests / evidence required:** direct-reader generated consumer matrix; invalid token and EOF cases; nested object/array paths; duplicate policy; limits; parity against `JsonFastReader` where contracts overlap.
- **Priority:** P2; smaller than `JsonFastReader`, but the same state/cursor coupling exists.

### CC-08 — Compact document file combines storage, parser, view, positions, and materialization — P2

- **File / types:** `src/lib_json_compact_document.cj:1-1332`; `CompactJsonDocument:212-692`; `CompactJsonParser:780-1196`; `CompactJsonValue` and `CompactObjectPositions`.
- **Current responsibilities:** compact storage arrays/dictionaries and statistics; owned/borrowed source lifecycle; parse optimization; value-view access; object-position lookup; materialization to `JsonNode`; native compact numeric-array fast paths.
- **Why hard to maintain:** representation, parser optimization, public view semantics, and conversion semantics share counters and source ownership. The 32-parameter `CompactJsonStorageStats.init` further couples storage layout to snapshot construction.
- **Suggested boundary:** separate storage/view mechanics from parser orchestration and materialization. Treat statistics as a named snapshot value with grouped internal metric records, without changing the externally observed fields.
- **Suggested files/types:** `compact_storage.cj`; `compact_parser.cj`; `compact_value_view.cj`; `compact_materializer.cj`; `compact_stats.cj` with private `CompactStorageCounters`/`CompactObjectStats`/`CompactStringStats` as appropriate.
- **Risk:** high. Borrowed/owned source, index stability, object positions, number text, limits, and view lifetime are tightly coupled.
- **Tests / evidence required:** parse/access/materialize parity; empty/large/nested arrays and objects; numeric arrays; source ownership; stats values; limits; retained view behavior; performance of compact lookup/materialization.
- **Priority:** P2; the decomposition is valuable, but representation and lifetime must be characterized first.

### CC-09 — JSONPath file combines public query API, traversal cursors, and filter language — P2

- **File / types:** `packages/yjson_algorithms/src/lib_json_path.cj:31-1105`; `JsonPath:31-125`; lazy cursors around `174-421`; `JsonPathParser:498-647`; filter syntax/evaluation around `649-1105`.
- **Current responsibilities:** path API and selectors; lazy recursive/property/index traversal; filter budget; filter token/parser validation; filter expression evaluation; result cursor/model.
- **Why hard to maintain:** query construction, traversal order, filter grammar, and work-limit policy have separate change reasons but share one file. Filter changes can accidentally affect traversal budgeting or lazy cursor lifecycle.
- **Suggested boundary:** keep `JsonPath` as the public façade. Separate selector/query model, lazy traversal, filter parser/syntax, filter evaluator, and budget policy.
- **Suggested files/types:** `json_path_model.cj`; `json_path_traversal.cj`; `json_path_filter_parser.cj`; `json_path_filter_eval.cj`; `json_path_limits.cj`.
- **Risk:** medium. Result ordering, recursive descent, escaped names, filter truthiness, and budget exhaustion are observable.
- **Tests / evidence required:** root/property/index/wildcard/recursive queries; escaped names; filters and type coercion; lazy iteration; work limits; invalid syntax; order and duplicate results.
- **Priority:** P2; a clean seam exists and is independent of the core parser.

### CC-10 — Direct buffer and stream targets duplicate low-level operations — P2

- **Files / types:** `src/lib_json_direct_writer.cj:140-1690`, `DirectBufferWriterTarget` (1,101 lines) and `DirectStreamWriterTarget` (450 lines); supported by 109-line+ duplicate evidence in the direct output paths.
- **Current responsibilities:** both targets implement escaping, numeric formatting, container delimiters, output-limit checks, and target-specific storage/flush behavior.
- **Why hard to maintain:** bug fixes to escaping or number formatting can land in one target only. A broad generic target abstraction would risk allocation or dispatch overhead and erase intentional buffer/stream specialization.
- **Suggested boundary:** first isolate the two implementations into separate files. Extract only target-independent, allocation-free formatting routines or a tiny callback contract after proving the operation has identical state/error semantics.
- **Suggested files/types:** `direct_buffer_writer_target.cj`; `direct_stream_writer_target.cj`; optionally `direct_writer_format.cj` for proven pure formatting helpers. Do not introduce a universal “writer utility” as a first step.
- **Risk:** high for a premature abstraction; output flush, capacity growth, partial writes, and error propagation differ by target.
- **Tests / evidence required:** byte-for-byte parity, tiny buffer/flush tests, stream failure behavior, escaping/numeric boundary corpus, output limits, and performance comparison on the SSH server.
- **Priority:** P2; duplication is real, but target specialization is also intentional.

### CC-11 — Generated read/write state duplicates traversal-state mechanics — P2

- **File / types:** `src/lib_json_direct_codec.cj:424-639`; `GeneratedPathStateV1`, `GeneratedWriteStateV1`, `GeneratedReadStateV1`.
- **Current responsibilities:** path arrays and pointer escaping; manual/automatic path claims; depth accounting; enter/leave operations; field/index push/pop/update; lazy path allocation; read-side remaining-depth reporting.
- **Why hard to maintain:** read and write states carry nearly identical path/depth algorithms with separate wrappers. A fix to automatic path claiming, depth errors, or pointer generation can diverge between directions.
- **Suggested boundary:** extract a private `GeneratedTraversalStateV1` containing path and common depth mechanics. Preserve the public read/write state types as thin protocol-specific wrappers; keep read-only `remainingDepth` and config-specific error behavior explicit.
- **Suggested files/types:** `generated_traversal_state_v1.cj`; `generated_path_state_v1.cj`; thin definitions in `generated_read_state_v1.cj` and `generated_write_state_v1.cj`.
- **Risk:** medium/high. JSON Pointer path formatting, auto/manual path claims, max-depth error paths, and public type names are compatibility surfaces.
- **Tests / evidence required:** generated error paths for nested fields/indices; automatic path claim/reset/reuse; max-depth read/write parity; `remainingDepth`; generated consumer compile tests.
- **Priority:** P2; the duplicate algorithm is clear and has a narrow seam.

### CC-12 — Native and yyjson Cangjie adapters duplicate lifecycle and stream sessions — P2

- **Files / types:** `packages/yjson_native/src/native_compact.cj`, `document_backend.cj`, `stream_backend.cj`; mirrored files under `packages/yjson_yyjson`.
- **Current responsibilities:** backend FFI declarations and flags; option-to-native configuration; resource handle locking/close/finalization; status-to-`JsonException` mapping; `JsonValueView` implementation; materialization; stream decode/encode session and tape handling.
- **Why hard to maintain:** backend semantics are intentionally distinct, but shared lifecycle and stream skeletons can drift. Dupcheck found 35 distinct-file windows in the compact adapters and 9 in the stream adapters. The exact stream skeleton reads a whole document, exports a tape, closes the resource, and constructs the shared reader/writer protocol.
- **Suggested boundary:** retain named public `NativeJsonDocument` and `YyjsonJsonDocument` facades and backend-specific flags. Extract only backend-independent session mechanics into `yjson_backends` or a private helper whose callbacks own all FFI operations; do not hide backend-specific error/status or number modes behind a false generic type.
- **Suggested files/types:** `packages/yjson_backends/src/backend_stream_session.cj` with a narrow `BackendStreamSession` if dependency direction permits; otherwise split each package into `*_ffi.cj`, `*_resource.cj`, `*_view.cj`, `*_materialize.cj` and compare contracts without sharing code.
- **Risk:** high. Close/read races, owned-buffer release, mode/number strategy, error code wording, root lookup, and retained-view semantics differ between providers.
- **Tests / evidence required:** both backends’ parse/access/materialize/close/error tests; stream decode/encode parity; concurrent close/read behavior; duplicate and number strategies; native primitive comparison tests; verify that backend package dependencies remain one-way.
- **Priority:** P2; duplication is material, but the seam must be proven rather than generalized from textual overlap.

### CC-13 — `native/yjson_yyjson.c` combines backend adaptation and all yyjson layers — P2

- **File / functions / types:** `native/yjson_yyjson.c:1-2137`; `FyDocument`; `fy_validate_value`; `fy_replay_value`; `YJ_Yyjson_Parse`; navigation/access, serialization, tape, and buffer APIs.
- **Current responsibilities:** tracked allocation and duplicate validation; direct/transcode/flat representation selection; parse/fallback/replay; root index and navigation; scalar/object/array access; serialization; tape export; ABI glue and statistics.
- **Why hard to maintain:** third-party representation choices, fallback semantics, native lifetime, and public status mapping are intertwined. The 157-line parse entry point is also a policy dispatcher over several backend modes.
- **Suggested boundary:** after backend contract tests, split private storage/allocation, validation, parse/mode selection, access/navigation, serialization/tape, and ABI glue. Keep the yyjson-specific internal representation private.
- **Suggested files/types:** `native/yyjson_storage.c`; `native/yyjson_validation.c`; `native/yyjson_parse.c`; `native/yyjson_access.c`; `native/yyjson_serialize.c`; `native/yyjson_tape.c`; `native/yyjson_abi.c`; `native/yyjson_internal.h`.
- **Risk:** high. Direct/transcode mode flags, numeric strategy, root-index retention/lazy lookup, fallback replay, allocator cleanup, and ABI status codes must remain unchanged.
- **Tests / evidence required:** direct/transcode mode matrix; number and lookup strategies; separate/fused validation; root/index errors; close/read races; serialization/tape parity; all native Cangjie consumer tests; performance for lookup and parse.
- **Priority:** P2 because it is a large backend monolith, but its implementation is more specialized and should follow the compact backend contract baseline.

### CC-14 — Native scanner mixes scalar helpers, SIMD code, and exported ABI — P2

- **File / functions:** `native/yjson_scanner.c:1-1499`; scalar formatting/escaping; AVX2 helpers; exported parse/skip/string/array/numeric/tape functions including `YJ_JSON_DecodeString:989-1093` and numeric/tape scanners.
- **Current responsibilities:** scalar formatting and escape handling; scalar scanner helpers; AVX2 implementations; feature-dependent dispatch; exported scanner ABI and output-buffer management.
- **Why hard to maintain:** correctness code, architecture-specific code, and ABI ownership rules share one compilation unit. A readability extraction can change inlining, feature dispatch, or buffer behavior. Parameter counts are mostly ABI-shaped and should not be “fixed” by changing the public protocol.
- **Suggested boundary:** split scalar logic, SIMD implementation, and ABI wrappers behind private internal declarations. Keep dispatch explicit and preserve scalar fallback.
- **Suggested files/types:** `native/scanner_scalar.c`; `native/scanner_simd_avx2.c`; `native/scanner_abi.c`; `native/scanner_internal.h`.
- **Risk:** very high for performance and portability. The established fast path must not regress; architecture guards and output ownership are part of the contract.
- **Tests / evidence required:** scalar and AVX2 correctness corpus; invalid UTF-8/escape/numeric cases; array/tape output ownership; feature-dispatch checks; `bash scripts/ci_job.sh perf-evidence-drift strict` and benchmark evidence on the SSH server before/after.
- **Priority:** P2, conditional on a performance baseline; do not split solely to lower line count.

### CC-15 — Statistics and metadata constructors expose primitive-heavy positional state — P2/P3

- **Files / declarations:** `src/lib_json_compact_document.cj:155-203` (`CompactJsonStorageStats.init`, 32 parameters); `packages/yjson_macros/src/json_codec.cj:18-43` (`CodecField.init`, 11 parameters); `packages/yjson_algorithms/src/work_limits.cj:30-47` (`JsonPathLimits.init`, 9 named limits); native parse/scan ABI declarations with 8-13 parameters.
- **Current responsibilities:** construct snapshots/plans/configuration from multiple scalar fields; pass pointer, size, status, and limit values across the FFI boundary.
- **Why hard to maintain:** long positional constructors hide field meaning and make additions/reordering error-prone. The stats constructor is especially coupled to storage layout. In contrast, named option arguments and C ABI out-pointers are intentional protocol shapes, not automatically domain smells.
- **Suggested boundary:** group internal metrics by stable domain (`CompactStringStats`, `CompactObjectStats`, `CompactArrayStats`) and use a private builder/factory. Keep public named configuration and ABI declarations unchanged unless a separate compatibility decision is approved.
- **Suggested files/types:** `compact_stats.cj`; `codec_field_plan.cj` with `CodecFieldPlan`; retain `JsonPathLimits` as an options value unless call-site evidence shows repeated misuse. Use internal request structs behind native ABI only, never as a public ABI replacement without migration approval.
- **Risk:** medium/high for snapshot field mapping; high for public API/ABI changes. Wrong grouping can obscure independent counters or alter inventory-visible declarations.
- **Tests / evidence required:** exact stats field-to-counter mapping; macro plan generation for defaults/constructors; each limit’s enforcement; ABI compile/symbol checks. Compatibility inventory must be updated if any public declaration changes.
- **Priority:** P2 for internal storage stats and macro metadata; P3 for named limits and ABI-shaped declarations.

### CC-16 — Collection codecs repeat strategy-specific traversal loops — P2

- **Files / types:** `src/lib_json_direct_codec.cj`, especially `ArrayJsonCodec:1069-1347`, `ArrayListJsonCodec:1348-1642`, and `HashMapJsonCodec:1924-2247`.
- **Current responsibilities:** each collection codec implements semantic, direct, fast, cursor, compact, and sometimes mutable paths, including depth/path state, null/value handling, collection allocation, and iteration.
- **Why hard to maintain:** the same observable collection contract is expressed in several strategy-specific loops. Fixes to empty collections, capacity hints, path updates, or error cleanup can diverge. A single generic codec abstraction could erase the optimized paths and create more indirection than it removes.
- **Suggested boundary:** first document the common collection invariants, then extract narrow loop helpers or a private `CollectionReadPlan`/`CollectionWritePlan` only where the operation is strategy-independent. Leave hot methods explicit when their cursor operations differ.
- **Suggested files/types:** `collection_codec_common.cj`; `array_codec.cj`; `array_list_codec.cj`; `hash_map_codec.cj`; private plan types only after measurements and protocol tests.
- **Risk:** medium/high. Generic extraction can change type inference, allocation behavior, path/depth accounting, or fast-path selection.
- **Tests / evidence required:** empty/single/many collection behavior; null/default elements; nested paths; duplicate object keys; capacity/limits; all collection strategies; generated consumer output; performance for representative arrays/maps.
- **Priority:** P2; repeated behavior is visible, but the correct seam depends on strategy differences.

### CC-17 — Several named files still co-locate adjacent but independently changing roles — P3

- **Files / sections:** `src/lib_json_value.cj` (public value/error/model types); `src/lib_json_generated_support_v1.cj` (protocols, concrete cursors, adapters, helpers); `src/lib_json_stream_tape.cj` (writer, reader, replay); and the façade/protocol portions of `src/lib_json_direct_codec.cj`.
- **Current responsibilities:** each file has a coherent theme, but multiple public protocols, implementations, and helper layers share a compilation unit. The issue is locality and review surface rather than a god object or dumping-ground utility Module.
- **Why hard to maintain:** navigating a type change requires scanning unrelated declarations. Import/build-order changes can be obscured by broad same-package visibility. This increases cognitive load but does not by itself prove a runtime defect.
- **Suggested boundary:** split by stable role only while touching the surrounding Module: public errors/options/value views; node implementation; generated reader support; generated writer support; tape writer/reader/replay; codec façade/registry. Keep names and visibility unchanged.
- **Suggested files/types:** `json_errors.cj`, `json_value_view.cj`, `json_node.cj`; `generated_reader_support_v1.cj`, `generated_writer_support_v1.cj`; `stream_tape_writer.cj`, `stream_tape_reader.cj`, `stream_tape_replay.cj`; `json_facade.cj`, `json_codecs.cj`.
- **Risk:** low/medium mechanically, but package declaration order, private visibility, API inventory, and macro-generated imports still need checking.
- **Tests / evidence required:** package compile/tests; public API inventory; generated consumer compile; no behavior assertions beyond existing contracts.
- **Priority:** P3; use as cleanup after CC-01–CC-16 create the relevant seams. Avoid a broad “file split” commit with no adjacent behavior goal.

## Smell coverage matrix

| # | Smell checked | Result |
| ---: | --- | --- |
| 1 | Long files | Confirmed in core readers/writers, macro generator, schema, compact backends, and native C; mapped to CC-01–CC-06, CC-08, CC-13, CC-14. |
| 2 | Long functions | Confirmed: `renderCodec` 692 lines; `validateObjectSchema` 182; `renderEnumCodec` 161; `YJ_Yyjson_Parse` 157; `fy_replay_value` 147; `appendDirectFastObjectRead` 129; scanner/compact parser functions around 90–110 lines. Mapped primarily to CC-01, CC-04, CC-05, CC-13, CC-14. |
| 3 | God classes/objects | Confirmed for `JsonFastReader`, `JsonDirectWriter`, and, at domain scope, `JsonSchemaValidator`; mapped to CC-02–CC-04. `JsonNode` and backend document facades were not classified as god objects. |
| 4 | Mixed responsibilities | Confirmed in direct codec/writer, parser core, schema, compact documents, and native units; CC-03–CC-09, CC-13, CC-14, CC-17. |
| 5 | Deep nesting/control flow | Confirmed as a contributor in macro rendering, recursive schema validation, native replay/parser, string decoding, and node equivalence. No separate “flatten every branch” task: recursion, parser state, and validation combinators are domain behavior. |
| 6 | Duplicated code | Confirmed by dupcheck, but filtered for semantic plausibility. Strong candidates: generated traversal state, direct writer targets, backend stream/document adapters, collection strategy loops. CC-10–CC-12 and CC-16. |
| 7 | Mixed abstraction levels | Confirmed where public protocols, state objects, raw FFI, storage, and façade methods share files; CC-03, CC-05, CC-12–CC-14, CC-17. |
| 8 | Excessive parameters | Confirmed for compact stats (32), macro metadata (11), selected schema/scanner/native functions. ABI out-pointers and named options are intentional exceptions; CC-15. |
| 9 | Primitive obsession | Bounded finding in metric snapshots, flags, statuses, and metadata constructors. Do not wrap stable public ABI or every hot-path scalar; CC-15. |
| 10 | Distributed state management | Confirmed in fast-reader index/policy/skip/generated state, direct writer raw/semantic/container state, generated read/write path state, and backend close/lock/handle state; CC-02, CC-03, CC-11, CC-12. |
| 11 | Coupled error handling | Confirmed at schema recursive cleanup and native FFI resource/status mapping. The duplicated backend mappings are a drift risk, not proof that one common exception type is safe; CC-04, CC-05, CC-12, CC-13. |
| 12 | Mixed architectural layers | Confirmed in direct codec/writer, schema, compact/native C, and backend adapters. CC-03–CC-05, CC-12–CC-14, CC-17. |
| 13 | Dumping-ground utility modules | No classic unnamed utility dumping ground found. `lib_json_value.cj`, `lib_json_direct_codec.cj`, and generated support are broad named Modules with real contracts; locality cleanup is CC-17, not a generic utility extraction. |
| 14 | Anomalous dependency direction | No confirmed anomaly. Imports follow the documented direction: algorithms consume `yjson`, backends consume core/backend protocols, native acceleration consumes native primitives, and macro source is standalone. No finding. |
| 15 | Simplifiable module extraction seams | Confirmed, but only at the boundaries listed in CC-01–CC-17. The safest seams are generated traversal state, parser cursor/orchestration files, schema resolver/keyword/format roles, and private native translation units. |

## Screened-out or intentional complexity

- **Macro source boundary:** `packages/yjson_macros` is a separate repository/submodule. Its lockstep release packaging does not make it a runtime dependency or a same-repository Module. CC-01 therefore requires an independent consumer compile matrix.
- **ABI parameter counts:** native C functions use pointer/size/status/out-parameter protocols. Changing them would be an ABI change, not a clean-code refactor. CC-15 only recommends internal grouping behind the ABI.
- **Backend facades:** Native and Yyjson have named public entry points and deliberately different modes/strategies. Do not replace them with one generic backend type merely because their adapters resemble each other.
- **Hot paths:** fast readers, direct writers, native scanner SIMD code, and compact parsers may duplicate small operations to avoid allocation or dispatch. Any extraction must carry byte-level tests and performance evidence.
- **Cohesive smaller Modules:** JSON Pointer, JSON Patch, linear regex, resource limits, schema formats, built-in codecs, runtime activation, and thin FFI wrappers have clear enough ownership. Splitting them now would increase surface without a demonstrated maintenance payoff.

## Audit conclusion

The first maintenance risk is not a missing abstraction. It is concentration: code-generation output, parser/writer state, schema evaluation, and native ownership each have too many independent reasons to change in one implementation unit. Start with characterization and contract baselines, then take one seam at a time. Preserve `JsonValueView`, versioned generated support protocols, public backend facades, C ABI declarations, error codes/paths, and performance evidence.

No source implementation is changed by this audit. The next actions are described in [refactoring-roadmap.md](refactoring-roadmap.md).
