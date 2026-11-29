# Refactoring Roadmap

> This historical plan is based on the source snapshot in [clean-code-audit.md](clean-code-audit.md). It does not track which tasks have since landed. Check current `main` before starting a task.
>
> Constraint: every task below must preserve observable behavior. This audit session changes documentation only; no roadmap task is implemented here.

## Goals and invariants

The roadmap reduces change surface without changing the package contract. Every implementation task keeps these invariants unless a separate compatibility decision explicitly approves a contract change:

1. Public Cangjie declarations, C ABI symbols/signatures, generated support protocol versions, package dependency direction, and backend entry-point names remain unchanged.
2. `JsonValueView` remains the algorithm-facing representation-independent interface.
3. Semantic, direct, fast, cursor, compact, byte, string, and stream paths preserve output, parsed values, error codes, paths, locations, limits, and ordering.
4. Native borrowed/owned source rules, retained views, close/read synchronization, allocator cleanup, status mapping, and owned-buffer release remain unchanged.
5. Macro-generated consumers continue to compile and exhibit the same behavior; generated files are not committed as a substitute for consumer tests.
6. Performance-sensitive paths retain evidence under the repository’s [performance methodology](../performance/methodology.md). Deep-nested decode and native/direct hot paths must not regress.

The implementation sequence should follow the repository [testing guide](../maintainers/testing.md). Public declaration changes, if ever proposed, require compatibility review and inventory updates; the tasks below intentionally avoid such changes.

## Dependency graph

`R0` is the characterization gate. The graph shows required sequencing, not one giant branch:

```text
R0 Baseline contracts and measurements
├── R1 Macro metadata plan
│   └── R2 Macro strategy/provider renderers
├── R3 Generated traversal state
│   ├── R4 Direct codec file boundaries
│   ├── R9 Fast reader collaborators
│   └── R16 Collection codec invariants
├── R5 Direct writer target files
│   └── R6 Direct writer state/path seam
├── R7 Parser cursor/orchestrator files
│   ├── R8 Direct reader state/cursor seam
│   ├── R9 Fast reader collaborators
│   └── R10 Compact document storage/parser/view seam
├── R11 Stream tape writer/reader/replay files
│   └── R12 Backend stream session seam
├── R13 Backend document lifecycle separation
├── R14 Schema model/reference boundary
│   └── R15 Schema keyword/annotation/format boundary
├── R16a JSONPath model/traversal/filter boundary
├── R17 Native compact storage/parser units
│   └── R18 Native compact access/serialization/ABI units
├── R19 Native yyjson private units
├── R20 Native scanner scalar/SIMD/ABI units
└── R21 Internal metric/metadata value objects

R4, R6, R8, R9, R10, R12, R13, R15, R16a, R18, R19, R20, and R21
can be reviewed independently once their listed prerequisites are complete.
R22 is final locality cleanup and depends only on the relevant preceding split.
```

## Execution gates

### R0 — Capture contract, error, and performance baselines

- **Priority:** Gate; no production refactor.
- **Dependencies:** none.
- **Scope:** record current package tests, public/API inventory, native symbol/ABI checks, generated-consumer compile matrix, byte/stream output corpus, error code/path/location corpus, resource close/read scenarios, and performance baselines for deep nested decode, direct writer, compact lookup, native parse, and scanner paths.
- **Reviewable unit:** a committed or CI-retained evidence bundle and a list of commands/corpus inputs; no source changes required.
- **Behavior lock:** record, do not normalize, current behavior. Differences discovered here become explicit decisions rather than being silently “fixed” during refactoring.
- **Validation:** root and affected-package `cjpm test --no-color`; native/provider comparison tests; API inventory; documented perf evidence on the SSH server. Use `perf-evidence-drift strict` for performance evidence.
- **Risk:** low implementation risk; high omission risk. No downstream task should start without the relevant baseline.

## Macro renderer track

`packages/yjson_macros` is a separate source repository/submodule. Its tasks need an independent consumer package matrix and must not introduce a runtime dependency.

### R1 — Introduce a metadata-to-codegen plan

- **Priority:** P1.
- **Dependencies:** R0 macro consumer baseline.
- **Scope:** split field/constructor/inheritance normalization from token emission in `packages/yjson_macros/src/json_codec.cj`. Introduce private `CodecPlan`, `CodecFieldPlan`, and a narrow render context; preserve current metadata decisions.
- **Reviewable unit:** plan construction only, with the old renderer consuming the plan before any emitted-code rearrangement.
- **Not in scope:** changing generated method names, overloads, provider registration, field naming, defaults, or strategy selection.
- **Validation:** class/struct/enum/inheritance/polymorphic macro consumers compile; plan cases cover default, nullable, inherited, collection, and constructor fields; generated consumer behavior remains unchanged.
- **Risk:** medium/high. Metadata normalization is currently embedded in rendering and may encode ordering assumptions.

### R2 — Split macro strategy and provider renderers

- **Priority:** P1.
- **Dependencies:** R1.
- **Scope:** move object semantic/direct/compact/fast/cursor/mutable sections, enum rendering, polymorphic rendering, and provider/`YJson` overload emission into named private renderer functions/files. Keep `.replace(...)` hot-path specialization explicit and isolated.
- **Suggested files:** `codec_render_object.cj`, `codec_render_enum.cj`, `codec_render_polymorphic.cj`, `codec_render_providers.cj`.
- **Reviewable unit:** one renderer category per change; no simultaneous output-contract redesign.
- **Validation:** compile and execute all macro consumer strategy paths; compare exact generated consumer behavior, depth/path/error behavior, collections, inheritance, and polymorphic discriminators.
- **Risk:** high. Token order and provider wiring are generated compatibility surfaces.

## Core protocol, state, and I/O tracks

### R3 — Extract shared generated traversal state

- **Priority:** P2.
- **Dependencies:** R0 generated-code baseline.
- **Scope:** factor common path arrays, auto/manual path claiming, pointer escaping, push/pop/update, and common depth accounting from `GeneratedWriteStateV1` and `GeneratedReadStateV1` into a private `GeneratedTraversalStateV1`.
- **Reviewable unit:** state mechanics only; public read/write state classes remain and delegate to it.
- **Not in scope:** changing public class names, `remainingDepth`, max-depth error wording/codes, or generated protocol methods.
- **Validation:** nested field/index error paths; auto-path claim/reset/reuse; read/write max-depth parity; `remainingDepth`; generated consumer compile tests.
- **Risk:** medium/high. Path state is small but semantically cross-cutting.

### R4 — Split `lib_json_direct_codec.cj` by protocol and implementation role

- **Priority:** P1.
- **Dependencies:** R0; R3 may be applied first but is not semantically required.
- **Scope:** separate reader/writer interfaces, generated support state, lambda adapters, collection codecs, `YJson` façade, and codec registry into named files without changing declarations.
- **Suggested files:** `json_protocols.cj`, `generated_codec_state.cj`, `lambda_codecs.cj`, `collection_codecs.cj`, `json_facade.cj`, `json_codecs.cj`.
- **Reviewable unit:** file movement and declaration preservation; one conceptual role per commit.
- **Not in scope:** redesigning collection codec algorithms or changing public protocol signatures.
- **Validation:** package compile/tests; public API inventory; generated consumers; direct/fast/cursor/compact paths; no output/error differences.
- **Risk:** medium. Same-package visibility and declaration order can be subtle.

### R5 — Isolate direct writer target implementations

- **Priority:** P1.
- **Dependencies:** R0 output/performance baseline.
- **Scope:** move `DirectBufferWriterTarget` and `DirectStreamWriterTarget` out of `lib_json_direct_writer.cj`; retain the existing target seam and target-specific implementations.
- **Suggested files:** `direct_buffer_writer_target.cj`, `direct_stream_writer_target.cj`, `direct_writer_target.cj`.
- **Reviewable unit:** file boundary only; no shared-target abstraction yet.
- **Validation:** exact buffer/stream byte corpus; small-buffer flush behavior; escaping/numeric boundaries; output limits; stream failure behavior; writer reuse; performance comparison.
- **Risk:** low/medium if purely organizational, high if target behavior is touched accidentally.

### R6 — Isolate direct writer state and path transitions

- **Priority:** P1.
- **Dependencies:** R5.
- **Scope:** extract a private writer container/path state representation from `JsonDirectWriter`; keep the type as the generated writer façade and preserve raw/semantic transitions.
- **Reviewable unit:** one state group at a time: container stack, semantic path, then raw compact depth/cache.
- **Not in scope:** replacing buffer/stream targets with a universal writer or changing formatting.
- **Validation:** nested raw/semantic interleaving; object expecting-value transitions; path errors; depth/output limits; buffer/stream parity; generated writer consumers; hot-path performance.
- **Risk:** high. State flags encode the output protocol.

### R7 — Separate parser cursors, lexical helpers, and orchestration

- **Priority:** P2.
- **Dependencies:** R0 parser corpus.
- **Scope:** move `InputCursor`, `Utf8Cursor`, `StreamInputCursor`, shared lexical helpers, and `JsonParserCore` into role-specific files while preserving the common cursor contract.
- **Suggested files:** `parser_cursor.cj`, `parser_utf8_cursor.cj`, `parser_stream_cursor.cj`, `parser_lexical.cj`, `parser_core.cj`.
- **Reviewable unit:** cursor file moves first, lexical helper moves second, orchestration last.
- **Validation:** same corpus through byte/string/stream paths; EOF/whitespace/UTF-8/escape/number boundaries; input/string/value limits; error locations.
- **Risk:** medium/high. Cursor advancement and lexical errors must remain identical.

### R8 — Separate direct-reader cursor and state responsibilities

- **Priority:** P2.
- **Dependencies:** R7 and R0 direct-reader baseline.
- **Scope:** keep `JsonDirectReader` as a thin generated protocol façade over direct cursor/structure operations and path/duplicate/limit state.
- **Suggested files/types:** `direct_reader_cursor.cj`, `direct_reader_structure.cj`, `direct_reader_state.cj`, private `DirectReaderState`.
- **Reviewable unit:** state extraction without changing token methods, followed by structural operation locality.
- **Validation:** direct-reader generated consumers; invalid token/EOF cases; duplicate policy; nested path reporting; limits; parity with overlapping fast-reader contracts.
- **Risk:** medium/high. Direct-reader cursor ordering is observable indirectly through generated codecs.

### R9 — Introduce allocation-neutral fast-reader collaborators

- **Priority:** P1.
- **Dependencies:** R3 and R7; R0 deep-nested/performance baseline.
- **Scope:** separate `JsonFastReader` responsibilities for cursor/bounds, strings/UTF-8, numbers, structural traversal, and skip/policy traversal. Keep a stable façade and avoid a mandatory allocation/dispatch on hot paths.
- **Suggested files/types:** `fast_reader_cursor.cj`, `fast_reader_string.cj`, `fast_reader_number.cj`, `fast_reader_structure.cj`, `fast_reader_skip.cj`; private collaborators only where Cangjie visibility supports them cleanly.
- **Reviewable unit:** one collaborator with unchanged façade methods; no broad rewrite.
- **Validation:** all existing root tests; malformed UTF-8/escapes/numbers; duplicate keys; limits; nested objects/arrays; generated reader consumers; deep-nested perf evidence.
- **Risk:** very high. Index, policy, and error state are shared across 178 methods.

### R10 — Separate compact storage, parser, view, and materialization

- **Priority:** P2.
- **Dependencies:** R7, R9, and R0 compact-document baseline.
- **Scope:** split `CompactJsonDocument` storage/lifecycle, `CompactJsonParser`, `CompactJsonValue`, object positions, and materialization. Keep representation and view lifetime unchanged.
- **Suggested files:** `compact_storage.cj`, `compact_parser.cj`, `compact_value_view.cj`, `compact_materializer.cj`, `compact_stats.cj`.
- **Reviewable unit:** storage/view boundary first; parser and materializer second; statistics only in its own review.
- **Validation:** owned/borrowed source; access/materialize parity; empty/large/nested containers; numeric arrays; retained views; limits; stats; compact lookup/materialization performance.
- **Risk:** high. Source ownership and index stability cross the proposed boundaries.

### R11 — Split stream tape writer, reader, and replay

- **Priority:** P2.
- **Dependencies:** R0 stream/tape baseline; R3 if generated traversal state is reused.
- **Scope:** move `BackendTapeWriterV1`, `BackendTapeReaderV1`, and replay value logic into separate files while retaining tape bytes and protocol methods.
- **Reviewable unit:** writer, reader, and replay are separate file-only changes.
- **Validation:** tape round trips; malformed/truncated tape; max depth/work limits; materialization; stream backend consumers; exact error semantics.
- **Risk:** medium. Tape protocol boundaries are low-level and consumed by multiple backends.

### R12 — Consolidate only the backend-independent stream session skeleton

- **Priority:** P2.
- **Dependencies:** R11 and R0 backend stream baseline.
- **Scope:** compare the Native/Yyjson `stream_backend.cj` sessions and extract the common read-whole-document / tape-reader and tape-writer lifecycle only if callbacks can own all backend FFI operations.
- **Suggested boundary:** a narrow `BackendStreamSession` in `yjson_backends`, or a private per-package helper if package dependencies would otherwise widen.
- **Not in scope:** a universal backend document type, backend flags, status mapping, number strategy, or FFI handle ownership.
- **Validation:** both backend stream decode/encode paths, flush/failure behavior, close/release ordering, tape parity, dependency-direction check.
- **Risk:** high if the abstraction hides different ownership or error semantics; safe default is file separation without shared code.

### R13 — Separate backend resource, view, and materialization code

- **Priority:** P2.
- **Dependencies:** R0 native and yyjson document baseline; R12 is independent unless a shared stream helper is chosen.
- **Scope:** in each backend package, isolate FFI declarations/configuration, resource lifecycle, `JsonValueView`, materialization, and error mapping. Retain named `NativeJsonDocument`/`YyjsonJsonDocument` facades and backend-specific options.
- **Suggested files:** `*_ffi.cj`, `*_resource.cj`, `*_value_view.cj`, `*_materialize.cj`, `*_errors.cj`.
- **Reviewable unit:** one backend at a time, then a parity review; do not mix native and yyjson semantic changes.
- **Validation:** parse/access/materialize/close races; retained views; status/error code mapping; number and duplicate strategies; native primitive comparison tests.
- **Risk:** high. The two adapters look similar but intentionally differ in modes and representations.

## Algorithm tracks

### R14 — Separate schema model/configuration from reference resolution

- **Priority:** P1.
- **Dependencies:** R0 schema behavior baseline.
- **Scope:** move public schema model/configuration and URI/resource/reference stack mechanics out of the validator implementation. Keep a small `JsonSchemaValidator` façade and private `SchemaReferenceResolver`.
- **Suggested files/types:** `schema_model.cj`, `schema_reference_resolver.cj`, private `SchemaReferenceResolver`.
- **Reviewable unit:** model/type locality first, resolver behavior second; no keyword behavior change.
- **Validation:** local/external/resource refs, `$ref`, `$dynamicRef`, URI escaping, recursive resources, invalid reference errors, depth/work limits.
- **Risk:** high. Reference scope and cleanup are part of validation semantics.

### R15 — Separate schema keyword evaluation, annotations, formats, and schema-shape checks

- **Priority:** P1.
- **Dependencies:** R14.
- **Scope:** move object/array/numeric/string keyword evaluation, evaluated-property/item collection, core formats, and schema-document validation into named implementations behind the existing validator façade.
- **Suggested files:** `schema_keywords.cj`, `schema_annotations.cj`, `schema_formats_core.cj`, `schema_document_validation.cj`.
- **Reviewable unit:** one keyword family per change; annotation collection is reviewed separately from pass/fail keywords.
- **Validation:** combinators, required/properties, numeric/string/array/object keywords, evaluated annotations, formats, invalid schemas, violation paths/codes.
- **Risk:** high. Short-circuiting, annotations, and error accumulation interact.

### R16a — Split JSONPath query model, traversal, and filter language

- **Priority:** P2.
- **Dependencies:** R0 JSONPath baseline.
- **Scope:** keep `JsonPath` public API; isolate selector/model definitions, lazy traversal cursors, filter parsing/syntax, filter evaluation, and budget policy.
- **Suggested files:** `json_path_model.cj`, `json_path_traversal.cj`, `json_path_filter_parser.cj`, `json_path_filter_eval.cj`, `json_path_limits.cj`.
- **Reviewable unit:** model and traversal first; filter parser/evaluator second.
- **Validation:** property/index/wildcard/recursive queries; escaped names; filters; lazy iteration; order; invalid syntax; budget exhaustion.
- **Risk:** medium. Traversal order and filter truthiness are observable.

### R16 — Establish narrow collection-codec invariants before extracting helpers

- **Priority:** P2.
- **Dependencies:** R3, R4, and R0 collection/generated baseline.
- **Scope:** document and test common empty/null/capacity/path/depth/error invariants across `ArrayJsonCodec`, `ArrayListJsonCodec`, and `HashMapJsonCodec`; extract only proven strategy-independent helpers.
- **Suggested boundary:** private `CollectionReadPlan`/`CollectionWritePlan` or small loop helpers; retain explicit optimized methods where cursor operations differ.
- **Reviewable unit:** one collection type and one operation family at a time.
- **Not in scope:** a universal generic codec that erases direct/fast/compact specialization.
- **Validation:** empty/single/many collections; nested paths; null/default elements; duplicate keys; all strategy paths; allocation and performance comparison.
- **Risk:** medium/high. The repeated loops encode type and strategy-specific semantics.

## Native C tracks

### R17 — Split native compact storage/allocator from parse/limits

- **Priority:** P1.
- **Dependencies:** R0 native ABI, ownership, and performance baseline.
- **Scope:** move private `YjDocument` storage/allocator and compact parse/resource-limit logic into translation units with a private internal header. Preserve public symbols and `native/yjson_compact.h`.
- **Suggested files:** `native/compact_storage.c`, `native/compact_parser.c`, `native/compact_limits.c`, `native/compact_internal.h`.
- **Reviewable unit:** storage/allocator first, parser/limits second; each unit must compile and link before proceeding.
- **Validation:** C build, allocation failures, borrowed/owned source, duplicate tables, max-depth/input/string/value limits, error offsets, native Cangjie consumer tests, sanitizer/perf evidence.
- **Risk:** very high. This is an ownership and ABI-adjacent change.

### R18 — Split native compact access, serialization/tape, and ABI glue

- **Priority:** P2.
- **Dependencies:** R17.
- **Scope:** move navigation/access, serialization, tape encoding, output buffers/stats, and exported wrappers into private units that call the stable storage/parser internals.
- **Suggested files:** `native/compact_access.c`, `native/compact_serialize.c`, `native/compact_tape.c`, `native/compact_abi.c`.
- **Reviewable unit:** access; serialization; tape; ABI glue as separate reviews.
- **Validation:** all accessors and bounds errors; `toBytes`/string output; tape round trips; owned-buffer release; ABI symbol/signature checks; native/provider comparison and performance evidence.
- **Risk:** high. Serialization and tape depend on representation and lifetime invariants.

### R19 — Split yyjson native internals by representation and public operation

- **Priority:** P2.
- **Dependencies:** R0 yyjson mode/ownership/performance baseline.
- **Scope:** isolate tracked allocation/duplicate validation, parse/mode selection/fallback replay, access/navigation, serialization/tape, and ABI wrappers in private translation units.
- **Suggested files:** `native/yyjson_storage.c`, `native/yyjson_validation.c`, `native/yyjson_parse.c`, `native/yyjson_access.c`, `native/yyjson_serialize.c`, `native/yyjson_tape.c`, `native/yyjson_abi.c`, `native/yyjson_internal.h`.
- **Reviewable unit:** one representation/operation layer per review; direct and transcode modes remain explicit.
- **Validation:** direct/transcode modes; number and lookup strategies; fused/separate validation; fallback replay; root/index errors; close/read races; serialization/tape parity; performance.
- **Risk:** high. Third-party DOM/flat representation and fallback behavior must not leak across the private seam.

### R20 — Split scanner scalar, SIMD, and ABI layers only after perf proof

- **Priority:** P2, conditional.
- **Dependencies:** R0 scanner correctness and performance baseline.
- **Scope:** isolate scalar formatting/escaping, AVX2 helpers/dispatch, and exported scanner wrappers behind a private header. Preserve scalar fallback and feature guards.
- **Suggested files:** `native/scanner_scalar.c`, `native/scanner_simd_avx2.c`, `native/scanner_abi.c`, `native/scanner_internal.h`.
- **Reviewable unit:** scalar/ABI organization first; SIMD move second; no algorithm rewrite.
- **Validation:** scalar and AVX2 correctness corpus; invalid UTF-8/escape/numeric cases; output ownership; feature dispatch; `bash scripts/ci_job.sh perf-evidence-drift strict`; SSH-server benchmark comparison.
- **Risk:** very high for performance/portability. If the baseline or post-change evidence is inconclusive, stop at file-local organization.

## Value-object and locality track

### R21 — Replace only internal positional metric/metadata construction

- **Priority:** P2/P3.
- **Dependencies:** R0; R1 for macro metadata; R10 for compact statistics.
- **Scope:** group internal compact statistics and macro field metadata into named internal records or builders. Keep public named options and all stable C ABI signatures unchanged.
- **Suggested files/types:** `compact_stats.cj` with grouped counters; `codec_field_plan.cj` with `CodecFieldPlan`.
- **Reviewable unit:** compact stats mapping and macro metadata mapping are separate tasks.
- **Validation:** exact counter-to-field mapping; macro constructor/default behavior; limit enforcement; API inventory remains unchanged.
- **Risk:** medium/high if fields are grouped without preserving independent meanings; high if a public declaration is touched.

### R22 — Perform deferred file-locality cleanup

- **Priority:** P3.
- **Dependencies:** the relevant preceding track only: R2/R4 for codec files, R5/R6 for writer files, R7/R8/R9/R10 for parser/readers, R11 for tape, R14/R15 for schema.
- **Scope:** split remaining adjacent roles such as value/errors/node, generated read/write support, tape replay, and façade/registry files. Keep the task narrow and tied to a preceding behavior-preserving refactor.
- **Reviewable unit:** one file family per change; no repository-wide move-only batch.
- **Validation:** package compile/tests, API inventory, generated consumer compile, local Markdown/API checks if public lists are touched.
- **Risk:** low/medium. The main risk is visibility/build-order churn without measurable payoff.

## Review protocol for every task

Each task should enter review with:

1. A before/after file and symbol map showing that only the stated boundary moved.
2. The relevant characterization tests and their exact command output.
3. A statement that public declarations, C ABI, generated protocol, error codes/paths, and package dependency direction are unchanged.
4. For parser/writer/native work, performance evidence or an explicit reason why the task is file-local and cannot alter generated code or hot-path behavior.
5. A rollback point at the task boundary; do not combine unrelated smell fixes in one commit.

If a proposed extraction needs a new public interface, changes generated output, alters error semantics, changes native ABI, or requires a broad generic abstraction to be understandable, stop the task and open a separate compatibility/design decision. The safe default is to preserve the current public façade and introduce the smallest private seam supported by evidence.
