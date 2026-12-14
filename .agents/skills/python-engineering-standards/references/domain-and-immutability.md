# Domain Objects and Immutable Data

Read the general domain-model reference for invariant ownership, aggregate boundaries, state representation, deterministic construction, snapshots and identity. These rules select Python representations. They do not require DDD in a project that does not need it.

## PY-03 — Native Domain Representations

**Applicability:** DDD applies.

### Requirements

Mutable entities and aggregates, services, and adapters MUST use ordinary classes. Use native `@dataclass(frozen=True, slots=True)` for immutable values, snapshots, and facts where appropriate. Apply `kw_only=True` to snapshots and events, and to other values as required by PY-05.

Enforce construction and behavior invariants. Keep domain types independent of Pydantic, ORM, transport and provider models. Frozen dataclasses require recursively immutable fields (PY-13). Do not use public aggregate setters. Follow named factory, snapshot and restoration rules, including no creation events on reconstitution (GE-006/078).

## PY-04 — Slots for Immutable Domain Dataclasses

### Requirements

Frozen domain dataclasses MUST use `slots=True`. Add manual `__slots__` to ordinary classes only for a defined memory or layout requirement with verified inheritance and framework compatibility. Slots do not enforce immutability or privacy. Use native post-init validation and defensive construction; do not bypass frozen fields through `object.__setattr__` after initialization.

## PY-09 — Lightweight Validated Identifiers

### Requirements

Simple identifiers SHOULD use `typing.NewType` with `uuid.UUID` or another semantic primitive. Use frozen value objects for richer semantics. `NewType` provides static distinction only. Validate at creation, parsing and persistence boundaries before assigning the semantic type.

Generate new internal IDs using UUIDv7 under GE-058, with native `uuid.uuid7` where available or an approved implementation. Preserve external and content/hash identities. UUIDs are neither security tokens nor strict sequence numbers. Inject generation and randomness at the application boundary; keep the domain deterministic. Do not cast unvalidated input to trusted identifiers.

```python
from typing import NewType
from uuid import UUID

RepositoryId = NewType("RepositoryId", UUID)


class RepositoryIdParser:
    @staticmethod
    def parse(value: str) -> RepositoryId:
        return RepositoryId(UUID(value))
```

The parser accepts valid UUID text; add specific UUID version or canonical spelling constraints only where the applicable identifier contract requires them. Translate parse failures at the owning boundary rather than exposing provider exceptions indiscriminately.

For UUID-based identifiers, enforce the version and variant only where required by the identifier contract. Use an approved generator conforming to RFC 9562; the presence of `uuid.uuid7` depends on the supported Python runtime. A `NewType` declaration or generic UUID parse does not establish that an input is UUIDv7.

### References

- [RFC 9562](https://www.rfc-editor.org/rfc/rfc9562), §§4, 5.7, 6.2, 8 — normative for adopted UUIDs.
- [Python `uuid` documentation](https://docs.python.org/3/library/uuid.html) — supported-runtime implementation guidance.

## PY-13 — Native Deep Immutability

### Requirements

Deep immutability requirements in GE-027 and GE-028 MUST be enforced with native immutable collections, Pydantic, and frozen dataclasses. A third-party immutability library, such as Pyrsistent, immutables or frozendict, requires explicit project authorization and justification.

Use `tuple[T, ...]` for ordered values, `frozenset[T]` for unordered values, and a native immutable mapping where supported, otherwise a defensively copied `MappingProxyType`. `Sequence`, `Mapping` and `Iterable` describe read-only interfaces but do not protect backing data. Ensure every element, key and nested value is immutable. Copy mutable inputs rather than modifying or freezing caller-owned data.

`Final`, `frozen=True`, tuples, proxies and annotations alone do not enforce recursive immutability.

```python
from collections.abc import Mapping
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import Self


@dataclass(frozen=True, slots=True, kw_only=True)
class RepositoryLabels:
    values: Mapping[str, str]

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "values",
            MappingProxyType(dict(self.values)),
        )

    def with_label(self, key: str, value: str) -> Self:
        return replace(self, values={**self.values, key: value})
```

Here keys and values are strings, and the proxy wraps a private copy. If values are mutable objects, normalize them recursively first. A proxy wrapping a normal dict is not hashable; do not claim generated dataclass hashes work for such fields (PY-24).

For Pydantic, ensure immutable collection representations also have compatible strict validation and serialization; a native mapping proxy is not automatically supported as a wire representation. See the tested mapping example in [contracts and validation](contracts-and-validation.md). Prefer ordered immutable records when the wire/domain contract naturally models a sequence, not merely to avoid implementing a keyed mapping.

Use validated reconstruction for Pydantic updates and `dataclasses.replace` where appropriate; do not bypass frozen objects or trust unvalidated updates. Encapsulated mutable aggregate and algorithm state is allowed; durable exposed snapshots/contracts are immutable.

## PY-24 — Domain Equality and Hashing

### Requirements

Entity and aggregate equality MUST depend on immutable domain identity, including entity type and tenant or composite scope as required. Exclude mutable state from `__eq__`. Compare instances with `is` and state through immutable snapshots.

Mutable entities and aggregates are unhashable by default; defining `__eq__` without `__hash__` normally disables hashing. Use identifier-keyed collections and explicit replacement. Entity hashing requires a defined need and stable identity only. Equal hashable objects MUST have equal hashes; collisions do not imply equality.

Values, snapshots and DTOs use structural equality and may be hashable only when equality-relevant fields support hashing. Services and adapters retain native identity semantics. The transaction-scoped Identity Map remains a separate requirement under GE-048.

```python
from typing import Final, Self, override
from uuid import UUID


class Repository:
    def __init__(self, *, repository_id: UUID, active: bool) -> None:
        self._id: Final = repository_id
        self._active = active

    @classmethod
    def create(cls, repository_id: UUID) -> Self:
        return cls(repository_id=repository_id, active=False)

    @property
    def id(self) -> UUID:
        return self._id

    @property
    def is_active(self) -> bool:
        return self._active

    def activate(self) -> None:
        self._active = True

    @override
    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Repository):
            return NotImplemented
        return type(self) is type(other) and self._id == other._id
```

This simplified example assumes global UUID identity and no other creation invariants. It illustrates equality, not a full persisted aggregate; a persisted aggregate MUST implement domain-owned snapshot/reconstitution according to GE-078. No `__hash__` is supplied. Do not add mutable state into the hash or assume a set of equal entities retains the newest state.

## PY-36 — Temporal Representation

### Requirements

Absolute instants SHOULD use timezone-aware `datetime` values, normalized to UTC at appropriate boundaries; prohibit naive datetimes for instants. Use `date`, `time`, `timedelta`, `zoneinfo.ZoneInfo` for calendar, local-time, duration, and time-zone semantics. Preserve local scheduling intent rather than forcing everything to UTC; explicitly resolve ambiguous/nonexistent local times if the domain requires it. Use explicit ISO 8601 timestamp wire formats with offsets.

Inject a clock for business time and pass obtained values into domain operations (GE-057). Use monotonic clocks for elapsed durations/deadlines where appropriate. Do not wrap every temporal value; introduce a domain value object only for real invariants/meaning. Use `datetime.now(UTC)` for a system UTC clock where supported, never ambient clock access inside pure domain logic.

Prefer an explicit RFC 3339 profile for interoperable absolute timestamp strings. Preserve the chosen native temporal representations and project-specific ISO 8601 contracts. Document and test restrictions such as offsets, fractional precision, and leap-second handling when interoperability requires them. Do not imply that a Python `datetime` parser accepts the complete RFC 3339 grammar.

### References

- [RFC 3339](https://www.rfc-editor.org/rfc/rfc3339), §5.6 — preferred for Internet timestamp profiles.

## PY-37 — Semantic Numeric Representation

### Requirements

Numeric representations SHOULD use `int` for discrete counts, `Decimal` or integer minor units for monetary amounts, `Decimal` for exact decimal financial/business arithmetic, `float` for suitable approximate scientific/statistical/vector values, and `Fraction` for justified exact rational arithmetic. Never construct precision-sensitive monetary decimals directly from binary floats.

Define precision, rounding, numeric ranges and units when correctness requires them; do not assume all currencies have two decimal places. Preserve precision across serialization/database boundaries. Reject non-finite numeric values when the domain contract requires finite values. Use value objects for currency/unit/arithmetic invariants where useful. Do not impose monetary arithmetic on machine-learning workloads.

Decimal arithmetic still obeys its context; make required rounding/precision explicit rather than assuming it is universally exact.

## PY-43 — Boundary-driven Runtime Type Enforcement

### Requirements

Untrusted API inputs, persisted records, provider results, configuration, and dynamically supplied plugin values MUST be validated at their owning boundaries. Trust static typing and already validated immutable values for ordinary internal execution; do not add blanket `isinstance` checks to every domain method. Enforce all domain invariants regardless of typing.

Selective runtime type checks are warranted for public SDK inputs, security-critical assumptions or other concrete correctness requirements. Invalid internal calls are programming failures, not an excuse for silent coercion or fallback. Do not use Pydantic as a substitute for domain invariants, or production `assert` for runtime guarantees (PY-44).

## Review

Check ownership of immutable values, defensive copies, all restoration paths, entity equality and hash behavior, domain/persistence separation, numeric and temporal semantics and correct behavior after failed operations. Test nested immutability, rejected transitions, identity scopes and snapshot round trips when applicable. Retain all general persistence and domain-event guarantees where those patterns are present.
