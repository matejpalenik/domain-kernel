# Implementation Quality and Documentation

Apply to everyday code. Use language-idiomatic syntax; the language-specific skill owns constructs, casing, file naming and tools.

## GE-008 — Predictable Class Member Ordering

### Requirements

Class definitions SHOULD place fields and constants, construction, and the public contract before private implementation details. Order members within each category by responsibility rather than alphabetically. Preserve runtime initialization dependencies. Exact member ordering is language-specific (TS-008).

## GE-022 — Closed Constants and Variants

### Requirements

Implementations SHOULD prefer language-standard, strongly typed representations of named constants/closed variants rather than unnecessary custom runtime machinery. Keep named constants when runtime access is useful; use static-only types where sufficient. Do not impose TypeScript's enum decision on languages with idiomatic native enums. Freeze immutable published constants at runtime where required.

## GE-067 — Guard Clauses and Early Exits

### Requirements

Implementations SHOULD establish preconditions before primary behavior. Throw early for invalid conditions, return early for legitimate absence. Omit redundant `else` branches after unconditional return or throw. Do not force single-exit methods. Allow meaningful alternative branches and necessary nesting. Do not impose arbitrary indentation limits; assess cognitive complexity and maintain behavior.

## GE-068 — Semantic Collection Operations

### Requirements

Collection operations SHOULD use constructs that express their purpose. Use declarative operations for transformations, selection, search, quantification, and simple aggregation. Use explicit loops for side effects, complex accumulation, traversal, and justified performance-sensitive single-pass operations. Avoid transformation callbacks used primarily for side effects; use idiomatic iteration. Maintain immutable published results, allow intentional local mutation. TypeScript-specific method policy in TS-068.

## GE-069 — Concurrency Strategy Is Project/task-specific

### Requirements

This decision is PROJECT-SPECIFIC. Choose sequential execution, concurrency, bounded execution, streaming and CPU parallelism case by case based on correctness, workload, dependencies, cost and resource limits. Do not prescribe a universal default or library. Existing transaction and resource lifetime guarantees still apply. Evaluate failure/cancellation and backpressure according to the workload.

This rule does not mandate bounded-concurrency middleware for every async operation.

## GE-070 — Exhaustive Closed-variant Handling

### Requirements

Implementations MUST handle every closed domain/event variant where the decision depends on it. Use language-supported exhaustive checking and linting where practical; no silent catch-all fallback for newly introduced known variants. Open external inputs may have explicit fallback behavior, but validate before treating them as closed. A new variant MUST force reconsideration of relevant business decisions.

## GE-071 — Selective Predicate Extraction

### Requirements

Simple comparisons and value object calls SHOULD remain inline. Extract complex or reusable business conditions into descriptive predicates. Use named local booleans for complex conditions needed only once. Do not introduce trivial wrapper methods that relocate complexity. Predicates are side-effect-free, named positively and semantically (`is`, `has`, `can`, `requires`, `should`, `supports` or language equivalents).

Avoid double negatives and vague flags.

## GE-072 — Cohesive Methods

### Requirements

Cohesive operations SHOULD remain together. Extract substantive responsibilities, reusable business behavior, complex algorithms or meaningful abstraction levels only when this reduces cognitive complexity. No trivial forwarding, arbitrary line-count limits, decomposition for private-method mocking or speculative reuse. Business invariants stay in their domain owner, not application helpers. Necessary boundary adapters are legitimate forwarding, not needless wrappers.

## GE-073 — Idiomatic Asynchronous Control Flow

### Requirements

Implementations SHOULD use readable native asynchronous constructs and native exception handling. Respect runtime semantics and resource lifetime. TypeScript mandates async/await and restricts Promise chaining (TS-073); language-specific skills define their own idioms. Do not mandate asynchronous APIs for inherently synchronous domain behavior.

## GE-074 — Cooperative Cancellation and Deadlines

**Applicability:** expose and propagate language-native cancellation for meaningful long-running, streaming, external and costly work where supported; combine caller deadlines with infrastructure safeguards. Do not require execution options on every async method. Durable jobs need persisted cancellation semantics, not just an in-memory token.

### Requirements

Cancellation is cooperative, not proof that remote work stopped/failed or committed effects were undone. Reconcile uncertain external outcomes. Execution-control handles are not serializable immutable DTOs. Avoid reinventing token mechanisms absent requirements.

## GE-083 — Preserve Parameter Context

### Requirements

Parameter object and context names SHOULD preserve their meaning at business boundaries. Unpack individual values when this improves clarity. Avoid excessive unpacking that loses provenance, deep nesting or unused bindings. Transaction context accesses should remain explicit. Language-specific destructuring and tuple syntax are defined by overlay.

## GE-084 — Intent-oriented Documentation

### Requirements

Technical documentation MUST describe architectural contracts, non-obvious guarantees, domain constraints, expected exceptions, transaction and replay semantics, concurrency and lifetime guarantees, and significant side effects. Explain algorithm and workaround rationale rather than restating implementation. Self-explanatory getters and constructors require no redundant comments. Remove commented-out code. Use native contract documentation and local rationale comments. Keep guarantees and operational caveats consistent with behavior.

Apply GE-119 to technical writing. Preserve native code identifiers, precise domain vocabulary, and the documentation conventions selected by the language-specific skill.

## GE-085 — Context-aware Semantic Naming

### Requirements

Names SHOULD use the domain vocabulary, avoid redundant context, use plural forms for collections, describe indexed structures (for example, records by ID), express boolean conditions positively, and identify units where useful. Permit standard technical abbreviations (ID, URL, API, HTTP, JSON, UUID, min, max).

Avoid arbitrary abbreviations (repo, svc, ctx, cfg, res, err, msg) and vague names where meaningful alternatives exist. Conventional loop indices/math names are fine. Prefer uppercase acronyms where appropriate to the language naming conventions; follow established project conventions and published identifiers. The overlay decides casing syntax.

## GE-086 — Semantic Constants and Ownership

### Requirements

Business constraints, protocol values, and shared semantic constants SHOULD be defined in their owning components. Obvious structural literals can remain inline. Extract identical literals only if they represent the same knowledge. Avoid generic catch-all constant files. Deployment-specific/operational settings are validated injected configuration, not hardcoded values. Do not introduce configuration for hypothetical requirements.

## GE-087 — Boolean Facts and Behavior Modes

### Requirements

Contracts MUST avoid positional behavioral boolean flags. Booleans express binary facts, pure predicates or independent named configuration toggles. Distinct business operations use semantic methods; alternative modes use explicit named variants; variants with different required data use discriminated/tagged unions or equivalent. Refactor interacting flags that permit invalid combinations. Do not replace every ordinary boolean with a class.

## GE-114 — Resource Ownership and Cleanup

### Requirements

Each acquired resource MUST have an explicit owner responsible for releasing it on success, failure, and cancellation where applicable. Choose native disposal, try/finally, context manager or scoped execution case by case. Do not close borrowed resources owned elsewhere or leak scope-bound resources.

Ensure async work settles before releasing its resources; preserve original failure if cleanup also fails, while making cleanup failure observable. Use runtime-supported constructs and avoid unnecessary lifecycle abstractions. Apply to files, streams, sessions, connections, locks and temporary workspaces when present.

## Review

Look for business logic obscured by control flow, ambiguous names, redundant abstractions, hidden effects, unchecked new variants and resource leaks. Verify exception/early-return paths. Treat style heuristics as judgment, not an excuse for unrelated churn. Deterministic checks should be automated where practical (GE-096).

## GE-119 — Technical Writing

**Applicability:** English-language technical documentation, requirements, specifications, code comments, ADRs, review findings, and engineering reports.

### Requirements

Technical writing SHOULD follow the principles of ASD-STE100 Simplified Technical English:

- Use precise, consistent terminology and one term for each concept.
- Use short sentences, direct language, and simple grammatical structures.
- Prefer active voice when it identifies responsibility.
- Express one instruction or requirement per statement where practical.
- State conditions before the corresponding instructions.
- Remove redundant information and subjective qualifiers.
- Preserve established technical terminology and identifiers.

Requirements and specifications MUST be unambiguous, individually understandable, traceable, and verifiable. Engineering rules MUST follow the requirements specification in SKILL.md, including BCP 14 terminology and the shared GE, TS, and PY structure.

Use American English unless project conventions specify otherwise.

### Exceptions

Project-specific language and documentation requirements take precedence. Preserve quotations, external contracts, protocol elements, and established identifiers. Formal ASD-STE100 conformance is required only when established by project requirements. General communication that is not technical writing uses language suitable for its audience.

### References

- [ASD-STE100](https://www.asd-ste100.org/), Issue 9 (2025) — preferred writing principles, not formal controlled-dictionary conformance.
- [RFC 2119](https://www.rfc-editor.org/rfc/rfc2119) and [RFC 8174](https://www.rfc-editor.org/rfc/rfc8174) — normative terminology.
- [NASA Systems Engineering Handbook, Appendix C](https://www.nasa.gov/reference/system-engineering-handbook-appendix/) — informative requirement-writing principles.
- [ECSS-E-ST-10-06C](https://ecss.nl/standard/ecss-e-st-10-06c-technical-requirements-specification/) — informative technical requirement principles.
