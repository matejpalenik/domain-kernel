# Types, Variants, Control Flow and Iteration

Apply GE-021/023/024/025/026/067–074/083/087. The language-specific rules below preserve explicit contracts without inventing TypeScript-like syntax or runtime abstractions.

## PY-10 — Native Enumerations and Literal Types

### Requirements

Closed string-valued domain concepts SHOULD use `StrEnum`. Other finite concepts SHOULD use `Enum`. Use `Literal` for discriminants and static literal constraints when no enum behavior is needed. Publish explicit, stable, deliberately versioned values; do not use `auto()` for wire values. Validate literals and aliases at runtime with strict Pydantic contracts where applicable.

```python
from enum import StrEnum
from typing import Literal


class RepositoryStatus(StrEnum):
    ACTIVE = "active"
    ARCHIVED = "archived"


type RepositoryEventKind = Literal[
    "repository.registered",
    "repository.archived",
]
```

## PY-12 — Modern Native Typing Syntax

### Requirements

Type annotations SHOULD use PEP 695 type parameters and aliases (`class Repository[T]:`, `def execute[T](...):`, `type Alias[T] = ...`), PEP 604 unions, built-in generic containers, `collections.abc` abstract types and `Self` where runtime and checker support them. Use legacy `TypeVar`, `Generic`, `Union`, `Optional` or compatibility imports only when required. Do not upgrade Python solely for syntax.

Let PEP 695 infer variance; verify assignability and behavioral substitution instead of assuming covariance. Generic parameters and aliases do not validate or brand runtime values.

```python
from collections.abc import Awaitable, Callable
from typing import Protocol


class ReadableRepository[TAggregate, TId](Protocol):
    async def get_by_id(self, aggregate_id: TId) -> TAggregate: ...


class UpdatableRepository[TAggregate](Protocol):
    async def update(self, aggregate: TAggregate) -> None: ...


class ExecutionScope[TContext](Protocol):
    async def execute[TResult](
        self,
        operation: Callable[[TContext], Awaitable[TResult]],
    ) -> TResult: ...


type LookupResult[T] = T | None
```

These generic capabilities are illustrative; create them only for an existing need. Prefer `object` over `Any` for untrusted/unknown inputs and narrow or validate. Do not use casts, ignores or dynamic behavior to evade type checks. See PY-27 for enforcement and GE-024/098 for justified exceptions.

Apply the current typing specification for the supported Python and checker versions. Accepted PEPs describe feature introduction; the maintained typing specification governs current type semantics. Preserve the rule's runtime compatibility gate.

### References

- [Python typing specification](https://typing.python.org/en/latest/spec/index.html).
- [PEP 695](https://peps.python.org/pep-0695/), [PEP 604](https://peps.python.org/pep-0604/), [PEP 585](https://peps.python.org/pep-0585/), [PEP 673](https://peps.python.org/pep-0673/) — relevant syntax and typing features.

## PY-20 — Semantic Branching and Exhaustiveness

### Requirements

Predicates, prerequisites, and simple decisions SHOULD use guard clauses and `if`. Use `match/case` for closed variants, state or event dispatch and structural extraction when clearer.

Handle every closed variant using `typing.assert_never` or equivalent checker-supported exhaustiveness. A wildcard MUST NOT hide a missing case. Validate open external inputs and define fallback or rejection according to the contract. Preserve feature-owned event handlers and explicit subscription registration.

```python
from dataclasses import dataclass
from typing import assert_never


@dataclass(frozen=True, slots=True, kw_only=True)
class Pending:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class Completed:
    reference: str


type PaymentState = Pending | Completed


class PaymentStateFormatter:
    @staticmethod
    def format(state: PaymentState) -> str:
        match state:
            case Pending():
                return "Pending"
            case Completed(reference=reference):
                return f"Completed: {reference}"
            case _:
                assert_never(state)
```

The `assert_never` call is not a Python `assert` statement. It MUST remain a runtime failure if an impossible state arrives; it is not an excuse to omit boundary validation.

## PY-21 — Declarative Collection Transformations

### Requirements

Pure mapping, filtering, and construction SHOULD use comprehensions, generator expressions, and native operations such as `any`, `all`, `sum`, `min`, `max` and `sorted` for clear pure mapping, filtering and construction. Use explicit `for` loops for side effects, complex branching or reductions. Permit `map` and `filter` when clearer; avoid `functools.reduce` by default.

Avoid deeply nested comprehensions, side effects within comprehensions and unnecessary intermediate collections. Select performance and concurrency strategies according to the workload. Follow PY-41 for materialization and iteration.

```python
active_ids = tuple(repository.id for repository in repositories if repository.is_active)
repositories_by_id = {repository.id: repository for repository in repositories}
has_pending_jobs = any(job.is_pending for job in jobs)
```

Example assumes bounded input and a valid key uniqueness policy. If duplicate identifiers violate the contract, validate them rather than silently accepting dictionary replacement. Never use comprehensions merely to execute side effects.

## PY-40 — Semantic Absence and Omission

### Requirements

Ordinary optional values and repository `find` misses MUST use `T | None`. Required `get` raises a semantic not-found error. Return empty collections for no matches and `None` for operations without results.

Distinguish absence, removal and omission. For partial wire updates, use Pydantic field tracking at the boundary, then map to application or domain intent. Use distinct commands or discriminated unions for distinct business meanings, not every routine field update.

A typed internal sentinel may represent a required third state but MUST NOT escape into public schemas or bypass validation. Missing required fields fail validation. Test presence explicitly (PY-46).

```python
class UpdateRepositoryRequest(DataTransferObject):
    description: str | None = None


class RepositoryRequestMapper:
    @staticmethod
    def map_description(request: UpdateRepositoryRequest) -> DescriptionChange:
        if "description" not in request.model_fields_set:
            return LeaveDescriptionUnchanged()
        if request.description is None:
            return RemoveDescription()
        return ReplaceDescription(value=request.description)
```

The illustrative return union contains immutable semantic variants defined by the project. `model_fields_set` is boundary metadata, not domain state; do not mutate it to represent business changes or use `exclude_none=True` to discard explicit removal. When round-tripping a partial request, preserve unset versus null intentionally (`exclude_unset=True` if appropriate).

## PY-44 — No Production Assert Statements

### Requirements

Production code MUST NOT use Python `assert` statements, including for diagnostics or narrowing; optimized execution (`python -O`) can remove them. Use explicit exception-based checks and sound static narrowing. Preserve domain, authorization, security, input and technical invariants under optimization.

`typing.assert_never` is an ordinary function and is permitted for closed-union exhaustiveness. Test assertions are permitted (PY-29). Enforce production prohibition through Ruff S101 with narrow test-only exceptions, or the project equivalent.

```python
class WithdrawalPolicy:
    @staticmethod
    def ensure_valid(amount: Money, balance: Money) -> None:
        if not amount.is_positive:
            raise InvalidAmountError()
        if balance < amount:
            raise InsufficientFundsError()
```

## PY-46 — Semantic Truthiness

### Requirements

Optional presence MUST be checked with `is None` or `is not None`. Use explicit numeric or semantic comparisons when falsy values have different meanings. Native truthiness is appropriate for boolean predicates and unambiguous non-nullable string or collection emptiness. Do not use `or` for defaults when zero, false or empty values are valid.

Avoid entity or aggregate `__bool__` unless the domain defines an unambiguous meaning. Iterator and generator truthiness does not establish emptiness; follow the iteration contract.

```python
if repository is None:
    raise RepositoryNotFoundError()

if not files:
    return ()

timeout = DEFAULT_TIMEOUT if configuration.timeout is None else configuration.timeout
```

Illustrative method-body fragment: `files` MUST be a non-optional sized collection, not an arbitrary iterator. Preserve explicit None versus zero timeout semantics.

## Review

Look for missing variants, ambiguous conditional checks, unsafe casts, runtime-only dynamic behavior, unnecessary eager allocations, side effects concealed in expressions and any production assertion statement. Follow project/runtime compatibility and general code quality rules.
