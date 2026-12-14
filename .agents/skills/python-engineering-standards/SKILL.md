---
name: python-engineering-standards
description: "Apply Python engineering standards during implementation, refactoring, review and verification. Covers object-oriented design, typing, Pydantic contracts, immutable domain objects, resource scopes, packages and tooling. Use with general-engineering-standards."
---

# Python Engineering Standards

## Scope

Apply to Python application and domain code, APIs, workers, libraries, tooling and tests. Load `general-engineering-standards` for precedence, pattern applicability, engineering guarantees and completion. The TypeScript skill is not a dependency. If the general skill is unavailable, report the limitation and apply project guidance and available rules.

Preserve the supported Python runtime, framework, dependencies and contracts outside authorized migration scope. Select architecture and dependencies under the general applicability rules. Follow native execution semantics and framework entry points; do not impose an application architecture on scripts or libraries.

## Language and Platform Specifications

Apply the general skill's requirements specification and GE-118/GE-119. PY rules use the same structure, applicability, exceptions, and evidence requirements as GE rules. External specifications do not replace the selected Pydantic, frozen dataclass, strict typing, reflection, or tooling policies.

- Use the [Python Language Reference](https://docs.python.org/3/reference/) and [standard library documentation](https://docs.python.org/3/library/) for the project's supported Python version.
- Use the [Python typing specification](https://typing.python.org/en/latest/spec/index.html) and applicable accepted PEPs for type semantics. Consult the supported checker and runtime; do not upgrade Python solely for syntax.
- Use [PEP 8](https://peps.python.org/pep-0008/) and [PEP 257](https://peps.python.org/pep-0257/) as informative style and docstring guidance. The chosen Ruff configuration, 88-column preference, Google-style docstrings, and project conventions remain authoritative.
- Use [Python Packaging Specifications](https://packaging.python.org/en/latest/specifications/) for adopted interoperable package metadata, dependency declarations, and build interfaces. uv and the existing project tooling remain the selected implementation choices.
- Preserve external protocol, serialization, identity, and security guarantees specified by GE-118 and the corresponding general rules.

## Implementation Standards

- Implement business and implementation logic in cohesive classes. Use static methods for stateless named responsibilities and explicit constructor injection. Use functions for native language and framework constructs, callbacks, tests and pytest fixtures. Prefer composition. Define behavioral boundaries with `Protocol`; owned implementations explicitly inherit the protocol.
- Use single underscores for internal members; this convention does not enforce runtime access restrictions. Keep read-only properties free of side effects. Use named `@classmethod` factories and reconstitution methods for entities and aggregates, with invariant-preserving constructors.
- Use frozen, slotted dataclasses for immutable domain values, snapshots and facts. Use keyword-only construction as required by PY-05. Keep Pydantic out of rich domain objects.
- Annotate parameters and returns. Declare attributes in constructors and use `Final` for dependencies and immutable identity references. Infer unambiguous types; use supported modern typing syntax, explicit `@override` and selective `@final`. Restrict `Any` and unsafe casts to justified exceptions. Handle closed unions exhaustively.
- Use native immutable collections and Pydantic for owned structured contracts. Do not introduce a dedicated immutability library by default. Own immutable nested state, validate construction and updates, and preserve serialization semantics. Use relevant Pydantic role bases (`Command`, `Query`, `DataTransferObject`, `IntegrationEvent`) to identify architectural contracts.
- Use absolute package imports, explicit feature-root exports (`__init__.py`, `__all__`), snake_case modules with role suffixes, public-contract-first member ordering and selective type-only imports. Prohibit cross-feature deep imports and runtime path manipulation.
- Select synchronous or asynchronous execution according to the workload. Keep pure domain behavior synchronous. Use `with` or `async with` by default; implement explicit replayable execution for applicable opt-in retries. Preserve cancellation and cleanup. Use semantic exceptions and native exception chaining. Production `assert` statements are prohibited; `typing.assert_never` is permitted for exhaustiveness.
- Use guard clauses, semantic pattern matching, comprehensions and explicit loops according to the operation. Distinguish absence from valid falsy values. Restrict decorators, special methods, reflection, dynamic programming and variadic forwarding according to the applicable reference rules.
- Greenfield defaults: uv, `pyproject.toml`, `src` layout, Pyright strict, Ruff lint and format, pytest and Google-style docstrings. Add complementary test tools only when required. Preserve existing checks; resolve failures without weakening them.

## References

Load the references applicable to the task. PY-01 through PY-50 identify Python requirements; GE identifiers refer to the general skill. Examples illustrate the relevant rules and may depend on project-defined contracts and adapters.

| Task | Reference |
|---|---|
| Classes, factories, visibility, DI, protocols, decorators, member ordering and signatures | [Classes and OOP](references/classes-and-oop.md) |
| Domain state, immutable collections, identifiers, equality, numeric and temporal values | [Domain and immutability](references/domain-and-immutability.md) |
| File naming, package layout, public exports and imports | [Modules and imports](references/modules-and-imports.md) |
| Modern types, enums, absence, control flow, iteration and assertions | [Types and control flow](references/types-and-control-flow.md) |
| Pydantic, role contracts, validation, serialization, schema ownership and TypedDict | [Contracts and validation](references/contracts-and-validation.md) |
| Exception chaining, resource scopes, transactions, sync/async and streaming | [Execution and persistence](references/execution-and-persistence.md) |
| Configuration loading, secrets, logging and operational boundaries | [Configuration and operations](references/configuration-and-operations.md) |
| Docstrings, Pyright, Ruff, pytest and uv | [Testing and tooling](references/testing-and-tooling.md) |

## Workflow

Follow the general skill's workflow. Inspect the supported Python version, packaging, lockfile, checker, framework, scripts, code and public boundaries. During review, check unsafe typing, lost semantic context, import cycles, mutability leaks, hidden execution, unhandled variants, invalid runtime validation, secret disclosure and resource lifetimes. Run project checks and risk-relevant tests (GE-105). Report evidence and limitations (GE-117); static analysis alone does not establish database, concurrency or integration guarantees.
