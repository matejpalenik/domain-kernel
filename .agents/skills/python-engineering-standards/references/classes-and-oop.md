# Classes, Object-oriented Design and Signatures

Apply GE-002/007/009/010/011/031 and the general architecture gate. This file defines Python implementations, not a requirement to introduce additional classes, layers or ports. Follow established project/runtime constraints.

## PY-01 — Strict OOP

### Requirements

Business and application logic MUST reside in cohesive classes. Apply the same default to named technical responsibilities. Use instance methods for state and dependencies, static methods for stateless operations and class methods for class-aware construction. Avoid standalone implementation helpers, including private module functions.

Exceptions: required language or framework functions, callbacks and closures for decorators or execution, standalone tests and pytest fixtures (PY-29). Use these directly, without wrapper classes. Separate unrelated responsibilities; do not create large catch-all utility classes or an interface for every class.

## PY-02 — Visibility and Properties

### Requirements

Internal fields and methods MUST use a single leading underscore. Reserve public names for supported behavior. Use double-underscore name mangling only for justified collision avoidance. Neither convention enforces runtime privacy or security.

Expose read-only, inexpensive, side-effect-free `@property` accessors. Use explicit methods for state changes and I/O; no public state setters. Return immutable views or snapshots, not mutable internals (GE-003/004/005).

## PY-05 — Keyword Arguments and Parameter Semantics

### Requirements

The implementation SHOULD allow one or two unambiguous positional arguments and ordinary positional constructor injection. Use keyword-only parameters (`*`) for three or more non-DI arguments, ambiguous repeated types, options, flags and aggregate creation or restoration. Prefer named arguments when they clarify call sites.

Use `kw_only=True` for snapshots and events, and for value objects when arity or ambiguity requires it. Commands and queries express application intent rather than arbitrary parameter grouping. Do not create dataclasses solely to simulate named arguments. Use semantic operations or variants instead of positional behavioral booleans (GE-087).

## PY-06 — Named Factories and Reconstitution

### Requirements

Entities and aggregates MUST use named `@classmethod` creation factories and `reconstitute` for restoration. Treat direct construction as internal by convention; enforce through review or architecture checks where practical. Do not introduce tokens to simulate private constructors.

`__init__` and `__post_init__` enforce invariants even on direct invocation. Services and adapters use public constructors. Distinguish new business actions from historical restoration; reconstitution does not emit creation events. Use `Self` only when subclass construction satisfies its contract.

## PY-07 — Behavioral Contracts

### Requirements

Behavioral boundaries MUST expose narrow `typing.Protocol` contracts. Owned implementations explicitly inherit the protocol; external implementations may satisfy it structurally. Use `ABC` for abstract inheritance or shared implementation rather than as the default interface mechanism.

Compose repository capabilities where they recur; do not create a generic CRUD base. Place outbound I/O ports in the owning application boundary (GE-017). Name protocols by role and implementations by technology or strategy. Avoid `I` prefixes and `Impl` suffixes.

Explicitly inherited methods require `@override` (PY-32). Use `@runtime_checkable` only for justified runtime protocol checks; it does not validate signatures or data.

```python
from datetime import UTC, datetime
from typing import Final, Protocol, override


class Clock(Protocol):
    def now(self) -> datetime: ...


class SystemClock(Clock):
    @override
    def now(self) -> datetime:
        return datetime.now(UTC)


class RepositoryActivationService:
    def __init__(self, clock: Clock) -> None:
        self._clock: Final = clock

    def activate(self, repository: Repository) -> None:
        repository.activate(activated_at=self._clock.now())
```

Import the project-defined domain type. The example requires no repository abstraction.

Use the applicable Python typing specification for structural subtyping and protocol assignability. Preserve explicit inheritance for owned implementations as required by this rule.

### References

- [Python typing specification](https://typing.python.org/en/latest/spec/index.html) — protocol semantics.
- [PEP 544](https://peps.python.org/pep-0544/) — protocol design and historical specification.

## PY-11 — Attribute Declarations and Type Inference

### Requirements

Ordinary instance fields MUST be declared in `__init__`. Use `Final` for dependencies, immutable identity and non-reassigned references. Infer unambiguous constructor-initialized fields; annotate ambiguous empty collections. Do not duplicate ordinary instance declarations at class level.

Annotate all public and internal parameters and returns, including property returns. Annotate dataclass and Pydantic fields. Infer `self`, `cls`, clear locals and contextual callbacks. Use `ClassVar` for class-owned attributes and `Final` for constants as supported. Avoid accidental dataclass fields. `Final` protects reassignment statically, not referenced-object mutability.

```python
from typing import Final


class RepositoryService:
    def __init__(self, repository: RepositoryReader) -> None:
        self._repository: Final = repository
        self._pending_ids: list[RepositoryId] = []
```

## PY-23 — Class Member Ordering

### Requirements

Class members SHOULD follow public-contract-first ordering, with logical ordering within each category:

1. Class docstring.
2. Class constants and class variables.
3. Declarative fields (dataclasses/Pydantic).
4. Constructor and initialization hooks.
5. Named factories and reconstitution.
6. Other public class/static methods.
7. Public properties.
8. Public instance methods.
9. Special methods implementing public protocols.
10. Internal instance, class and static methods.

Accommodate framework and class-definition-time requirements (descriptors/decorators, field ordering and dependencies). Avoid alphabetically ordering unrelated behavior just for a mechanical check.

## PY-25 — Conditional Shared Domain Abstractions

### Requirements

Domain models MAY define small `Entity[TId]` or `AggregateRoot[TId]` bases for shared identity, lifecycle or event-recording responsibilities. Prefer composition and shallow hierarchies. Preserve type- and scope-aware identity equality and default unhashability for mutable entities (PY-24).

Avoid generic `ValueObject`, `ApplicationService`, repository implementation bases and empty marker hierarchies. A shared immutable `DomainEvent` contract is permitted where events exist. Controller bases are project-specific. PY-33 permits Pydantic role bases as a specific exception.

Aggregate bases MUST preserve explicit event recording, rollback, obligation tracking and pre-commit verification (GE-053/054). A mutable pending-event list alone is not a guard. Aggregates without event requirements do not need recording infrastructure.

## PY-32 — Overrides and Selective Finality

### Requirements

Overrides of inherited methods MUST use `@override`, including methods inherited from explicit protocols and abstract classes. Structural implementation without inheritance does not use it. Enforce overrides with the configured checker; Pyright uses `reportImplicitOverride = "error"`.

Use `@final` selectively to protect invariants or restrict subclassing. Prefer native `typing` decorators, using `typing_extensions` when required for compatibility. Both are static guarantees. Preserve valid decorator ordering for descriptors and framework hooks.

## PY-39 — Selective Decorators

### Requirements

Decorators SHOULD be used when they communicate semantics, improve readability or developer experience, or implement reusable behavior. Standard typing, dataclass, Pydantic, framework registration, pytest and justified observability or caching decorators are permitted. Prefer explicit composition when clearer.

Keep transaction ownership, authorization actor and check, idempotency, retry policy, resource lifetime and state mutation explicit (GE-049/051/052/080/114). Avoid hidden consequential behavior and confusing order-dependent stacks. Custom decorators are optional; preserve signature and sync/async behavior (PY-50). Tracing and caching MUST NOT alter correctness or disclose secrets.

## PY-42 — Semantic Special Methods

### Requirements

Objects MAY implement native arithmetic, ordering, membership, iteration, and other object protocols when their established meanings match the value or collection. Implement the supported protocol consistently; return `NotImplemented` for unsupported operands and raise semantic exceptions for invalid operations where appropriate.

Keep specialized business actions, mutation and I/O visible through named methods such as `account.withdraw(amount)`, `subscription.cancel()` or `order.confirm()`. Preserve equality and hashing (PY-24) and truthiness (PY-46). Derive or implement the complete supported comparison protocol; `__lt__` alone is insufficient.

## PY-45 — Safe Object Representations

### Requirements

Object representations SHOULD use generated dataclass or Pydantic `repr` where safe, and native representations for services and adapters. Customize only for diagnostic value or disclosure protection. Show safe necessary identifiers for entities, not full state. Use `field(repr=False)`, `Field(repr=False)` and secret wrappers where appropriate.

`__repr__` and `__str__` MUST NOT perform I/O, mutate state, compute expensive results or disclose secrets. Custom `__str__` expresses object semantics, not user-facing presentation. Neither representation is a wire format or structured diagnostic projection. `repr=False` does not exclude fields from serialization; verify all disclosure paths (GE-112).

```python
from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True, kw_only=True)
class ApiCredential:
    credential_id: str
    secret: str = field(repr=False)
```

## PY-49 — Restrict Reflection and Dynamic Programming

### Requirements

Composition and registration SHOULD be explicit and typed. Restrict `getattr`, `setattr`, runtime inspection and dynamic imports to identified requirements, such as framework integration, tooling or plugin loading.

- Avoid naming-convention dispatch, reflection-based mapping, service locators and hidden dependency graphs. Metaclasses and runtime class generation are exceptional.
- Production monkey patching and `eval`/`exec` are prohibited by default. Test monkey patching requires a narrowly scoped justification. Do not execute untrusted code or evade validation through dynamic mechanisms.
- Framework-managed reflection is permitted at defined boundaries. Prioritize debugging, discoverability and static verification over boilerplate reduction.
- Preserve explicit subscription ownership (GE-061/062). Do not introduce a central switch for unrelated features.

## PY-50 — Explicit Signatures and Typed Variadics

### Requirements

Ordinary methods, constructors, and factories MUST have explicit typed signatures.

- Use homogeneous typed `*args` only when variable arity is part of the contract.
- Preserve callable signatures with `ParamSpec` and `functools.wraps` in decorators. Framework-required forwarding uses the strongest practical types. `Unpack[TypedDict]` requires the justification specified in PY-48.
- Arbitrary `**kwargs: Any` and blind forwarding are prohibited by default.
- Preserve synchronous or asynchronous semantics and original failures. Keep consequential business execution visible. Use generic syntax supported by the runtime (PY-12).

```python
from collections.abc import Callable
from functools import wraps
from time import perf_counter


class ExecutionTimer:
    @staticmethod
    def measure[**P, R](
        operation: Callable[P, R],
        observe: Callable[[float], None],
    ) -> Callable[P, R]:
        @wraps(operation)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            started_at = perf_counter()
            try:
                return operation(*args, **kwargs)
            finally:
                observe(perf_counter() - started_at)

        return wrapper
```

Illustrative synchronous decorator: `observe` MUST NOT mask operation failures; asynchronous callables require a distinct await-aware implementation. Add such a decorator only when it improves the project.

For justified typed variadic forwarding, apply the supported typing specification for `ParamSpec` and `Unpack[TypedDict]`; preserve explicit signatures as the default.

### References

- [Python typing specification](https://typing.python.org/en/latest/spec/index.html).
- [PEP 612](https://peps.python.org/pep-0612/), [PEP 692](https://peps.python.org/pep-0692/) — relevant typing features.

## Review

Verify that public methods describe business intent, constructors and factories preserve invariants, dependencies are visible, contracts are substitutable, callbacks meet the stated exceptions, and there is no hidden reflection, ambient state or opaque argument forwarding. Follow the general review and completion workflow.
