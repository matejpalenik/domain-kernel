---
name: typescript-engineering-standards
description: "Apply TypeScript and TSX engineering standards during implementation, refactoring, review and verification. Covers object-oriented design, type safety, runtime contracts, immutability, modules, asynchronous execution and tooling. Use with general-engineering-standards."
---

# TypeScript Engineering Standards

## Scope

Apply to TypeScript and TSX source code, including Node.js and TypeScript tooling. Load `general-engineering-standards` for precedence, pattern applicability, engineering guarantees and completion. If it is unavailable, report the limitation and apply project guidance and the available rules.

Preserve project tooling, module systems, naming and formatting outside authorized migration scope. Apply the general skill's pattern applicability rules before introducing architecture or dependencies. Use framework-required entry points, callbacks, React components and hooks, filenames and exports. Follow project frontend architecture guidance.

## Language and Platform Specifications

Apply the general skill's requirements specification and GE-118/GE-119. TS rules use the same structure, applicability, exceptions, and evidence requirements as GE rules. Apply external specifications at the relevant boundary; they do not replace the selected Zod, Immer, native class, dependency injection, or strict typing policies.

- Use the [ECMAScript specification (ECMA-262)](https://tc39.es/ecma262/) for JavaScript language and runtime semantics, and [TypeScript documentation](https://www.typescriptlang.org/docs/) for the supported compiler's typing and configuration behavior. The living specification includes evolving features; use only features supported by the project's compiler and deployment runtime.
- For web platform APIs, use the applicable [WHATWG URL](https://url.spec.whatwg.org/), [Fetch](https://fetch.spec.whatwg.org/), and [Streams](https://streams.spec.whatwg.org/) semantics. Do not assume a generic URL parser validates every URI-reference or security restriction.
- Use official, version-compatible Node.js, framework, and library documentation for the implemented API. Do not upgrade tooling solely to adopt a newer specification feature.
- Preserve external protocol, serialization, identity, and security guarantees specified by GE-118 and the corresponding general rules.

## Implementation Standards

- Use modern TypeScript with strict typing and native ECMAScript constructs. Explicitly type class fields, parameters and return contracts. Infer clear local and contextual callback types.
- Implement business and application logic in classes. Use static classes for stateless named responsibilities and constructor injection for dependencies. Standalone implementation functions, including module-private helpers, are prohibited except where required by language or framework constructs (TS-007).
- Use native `#` private members. Declare readonly dependencies and assign them in constructors; do not use private constructor parameter properties. Use explicit visibility modifiers where supported. Private constructors are permitted for domain factories. Keep public getters free of side effects.
- Use interfaces for behavioral contracts, aliases for data structures and unions, and classes for rich domain objects. Use `unknown`, generics, narrowing and validated branded primitives. Restrict `any`, unsafe assertions and non-null assertions to documented exceptions. Use frozen constant objects and literal unions instead of TypeScript enums. Handle closed unions exhaustively.
- Define serializable data contracts with Zod. Validate strictly and specify transformations. Enforce deep runtime immutability; use Immer for supported plain-data updates where needed. Rich value objects enforce immutability through construction and encapsulation. Do not apply Zod or Immer indiscriminately to live aggregates or dependency references.
- Use named exports, runtime-resolvable absolute aliases, public feature boundaries, explicit type-only imports, kebab-case role suffixes and semantic names. Follow the project conventions and reference rules for member ordering and constants.
- Use native exceptions, guard clauses, semantic collection methods and async/await. Promise chaining is reserved for third-party requirements. Select concurrency according to the operation. Use `AbortSignal` when the operation supports cancellation.
- For greenfield projects, use ESM, enhanced strictness, Prettier and the applicable test tooling. Preserve existing checks; resolve failures without weakening checks.

## References

Load the references applicable to the task. TS identifiers are the TypeScript rules; GE identifiers refer to the general skill. Examples illustrate the relevant rules and may depend on project-defined contracts and adapters.

| Task | Reference |
|---|---|
| Classes, factories, visibility, constructors, inheritance and signatures | [Classes and OOP](references/classes-and-oop.md) |
| Type system, branded IDs, immutable contracts, Zod, validation | [Types and validation](references/types-and-validation.md) |
| File naming, imports/exports, project structure, constants | [Modules and naming](references/modules-and-naming.md) |
| DDD state, snapshots, repository capabilities, Unit of Work and scoped DI | [Domain and persistence](references/domain-and-persistence.md) |
| Exceptions, events, HTTP, security, configuration and observability | [Boundaries and operations](references/boundaries-and-operations.md) |
| Conditions, iteration, promises, cancellation and cleanup | [Control flow and async](references/control-flow-and-async.md) |
| Test conventions, compiler options, ESLint, formatting and verification | [Testing and tooling](references/testing-and-tooling.md) |

## Workflow

Follow the general skill's workflow. Inspect `tsconfig`, package and module resolution, scripts, public boundaries and existing code before selecting rules. During review, check type escape hatches, private-field exposure, mutation aliases, import boundaries, exhaustive handling, incomplete methods and asynchronous lifetimes. Run project validation and applicable integration tests (GE-105). Report evidence and limitations (GE-117); type checking alone does not establish runtime guarantees.
