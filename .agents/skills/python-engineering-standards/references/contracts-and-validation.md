# Runtime Contracts, Pydantic and Interoperability

Read the general contracts-and-failures reference (GE-021/023/024/075–077/103) and domain-model reference (GE-027/034). Apply these rules to real serializable contracts. Domain objects and trusted implementation types do not need redundant Pydantic wrappers.

## PY-08 — Strict Immutable Pydantic Data Contracts

**Applicability:** Creating owned serializable Python contracts.

### Requirements

Owned serializable commands, queries, DTOs, integration events, persisted or provider representations, and configuration MUST use Pydantic v2 `BaseModel` by default. Set `strict=True`, `extra="forbid"`, `frozen=True` and `validate_default=True`, subject to approved project equivalents. Use ordinary classes for rich entities and frozen dataclasses for domain values, snapshots and facts (PY-03).

Typed internal execution objects do not require Pydantic.

Use native immutable nested values (PY-13) and frozen nested models. Protect all aliases, including arbitrary types and nested collections. Pydantic frozen mode protects reassignment, not transitive mutation; a frozen model containing a dict is not deeply immutable. Validate inputs before construction; do not use `model_construct` on untrusted data or as a substitute for ordinary validation.

Do not enable broad coercion, arbitrary types or weakened inherited validation without a concrete justified need. Strictness is representation-dependent: strict JSON validation can decode legitimate JSON representations (e.g. arrays into tuples, strings into UUID/datetime/Decimal where the contract permits); strict Python object validation may instead require native types. Test the supported input/output paths.

Use explicit conversions only when required by the wire/domain contract.

## PY-33 — Shared Configuration and Role-specific Bases

### Requirements

Pydantic contracts MUST consolidate strictness and immutability guarantees in a shallow base and define explicit bases for the contract roles in use. These role bases provide architectural classification, an exception to the general preference against empty markers. Do not create unused roles or unrelated marker hierarchies.

Keep shared bases free of business logic and unrelated helpers. Preserve inherited guarantees unless explicitly justified. Pydantic is not a domain base class. Share generic contract policy and role abstractions; features retain their own contracts.

```python
from pydantic import BaseModel, ConfigDict


class ImmutableContract(BaseModel):
    model_config = ConfigDict(
        strict=True,
        extra="forbid",
        frozen=True,
        validate_default=True,
    )


class Command(ImmutableContract):
    """Represent an intention to change application state."""


class Query(ImmutableContract):
    """Represent a request to retrieve application state."""


class DataTransferObject(ImmutableContract):
    """Transfer data across an architectural boundary."""


class IntegrationEvent(ImmutableContract):
    """Represent a deliberately published fact across system boundaries."""
```

These are example shared base classes; introduce only applicable roles. A role base does not by itself implement CQRS, idempotency, domain events or a broker. IntegrationEvent is a serializable application-owned integration contract, not the domain event class; apply GE-053–066, including CloudEvents and immutable schema versioning, only where applicable.

## PY-34 — Layered Validation

### Requirements

Simple structural constraints SHOULD use `Annotated[T, Field(...)]` or native Pydantic constraints. Reuse annotated types only for shared validation semantics. Use `@field_validator` for complex field structure and `@model_validator` for cross-field structural constraints. Validators MUST be deterministic and side-effect-free, with no external I/O. Normalize or coerce only as defined by the contract.

Domain objects and policies own business invariants; application owns external prerequisites and authorization; persistence owns technical integrity. Annotated aliases do not create nominal types. Use validated `NewType` or rich value objects for identity (PY-09).

```python
from typing import Annotated, Self
from pydantic import Field, model_validator


type RepositoryName = Annotated[str, Field(min_length=1, max_length=100)]


class RegisterRepositoryCommand(Command):
    name: RepositoryName
    excluded_paths: tuple[str, ...]


class WorkerPoolSettings(DataTransferObject):
    minimum_workers: Annotated[int, Field(ge=0)]
    maximum_workers: Annotated[int, Field(gt=0)]

    @model_validator(mode="after")
    def validate_range(self) -> Self:
        if self.minimum_workers > self.maximum_workers:
            raise ValueError("Minimum cannot exceed maximum.")
        return self
```

The numeric limits and worker range illustrate structural validation; they are not universal domain requirements. Contract validators may raise Pydantic-supported validation errors; domain errors remain semantic exceptions. Avoid `assert` in validators (PY-44).

## PY-35 — Native Serialization and Justified Codecs

### Requirements

Contract boundaries SHOULD use Pydantic's native validation and serialization:

| Operation | Mechanism |
|---|---|
| Validate Python representation | `model_validate()` |
| Validate raw JSON | `model_validate_json()` |
| Produce Python representation | `model_dump(mode="python")` |
| Produce JSON-compatible data | `model_dump(mode="json")` |
| Produce JSON text | `model_dump_json()` |

Use explicit codecs only for meaningful responsibilities: canonical hashing, non-JSON encodings, representation/protocol transformations, versioned external formats, backward-compatible decoding. Do not introduce codecs merely wrapping a single Pydantic method. Use explicit layer-owned mappers for domain-to-contract and provider/persistence conversions (GE-077); domain objects do not know transport models.

Do not use raw `__dict__`, reflection or arbitrary object dumping as a mapper. Serialize allowlisted contract projections, not raw exception causes or configuration secrets.

The implementation MUST NOT use unvalidated `model_copy(update=...)` or `model_construct` as a shortcut. Reconstruct a validated model explicitly from already validated native fields and the proposed change; don't assume `model_validate(existing_model)` necessarily revalidates it. Do not round-trip without verification a dumped representation if it masks secrets, alters semantics, omits fields or converts types incompatible with strict Python validation.

Validate and test conversion paths, including JSON encodings that differ from Python-native types.

```python
command = RegisterRepositoryCommand.model_validate_json(payload)

updated_command = RegisterRepositoryCommand(
    name=new_name,
    excluded_paths=command.excluded_paths,
)
```

This boundary fragment assumes `payload` and `new_name` come from the appropriate validated request flow. Construction validates the new field; no trivial codec or mapper wrapper is required.

When serializing JSON, follow GE-076 and RFC 8259. Configure or validate serialization so that unsupported non-finite numbers, precision loss, or incompatible datetime representations cannot silently alter the external contract.

### References

- [RFC 8259](https://www.rfc-editor.org/rfc/rfc8259), §§4, 6, 8.1 — normative for JSON interchange.

## Native immutable mapping with Pydantic (PY-08/13/35)

For keyed wire data, do not assume Pydantic will automatically preserve an immutable mapping. One explicit approach for a string-to-string contract is to validate the input mapping, take a private copy and expose a native read-only mapping; supply the matching serializer. The values in this example are immutable strings.

Keep the domain representation independent if this is a DTO. The JSON validation/serialization schemas remain mappings, not opaque custom types.

```python
from collections.abc import Mapping
from types import MappingProxyType
from pydantic import field_serializer, field_validator


class RepositoryLabelsDto(DataTransferObject):
    labels: Mapping[str, str]

    @field_validator("labels", mode="after")
    @classmethod
    def freeze_labels(cls, value: Mapping[str, str]) -> Mapping[str, str]:
        return MappingProxyType(dict(value))

    @field_serializer("labels")
    def serialize_labels(self, value: Mapping[str, str]) -> dict[str, str]:
        return dict(value)
```

The example freezes a string-valued mapping only. For nested records, use appropriate validated immutable nested models/collections; ensure strict Python input accepts the chosen representation, including any reconstruction path. Mapping serializers may create a fresh mutable transport dict at the boundary; never expose or reuse it as the authoritative immutable model.

For replacement, build from the expected native input representation and validate again. Do not promise hashing for a model containing an unhashable mapping. Test schema generation, strict object/JSON input, immutable aliases and serialization round trips with the project's installed Pydantic version.

## PY-47 — One Authoritative Contract, Ownership-driven

### Requirements

Each contract MUST have one authoritative source: Pydantic for applicable Python-owned serializable commands, queries, DTOs and events; the canonical specification for shared protocols; provider or API definitions for externally governed contracts.

Generate JSON Schema and client types or models where practical. Do not edit generated artifacts; detect drift in CI. Publish only externally consumed contracts. Verify runtime constraints not fully represented by JSON Schema, including cross-field rules, custom serializers and normalization. Select validation or serialization schema mode for the consumer. Preserve immutable published event versions (GE-064).

Select the applicable JSON Schema dialect and schema mode for consumers; apply GE-075 to required OpenAPI descriptions. Keep Pydantic authoritative for Python-owned contracts and the external specification authoritative for externally governed contracts.

### References

- [JSON Schema](https://json-schema.org/specification), [OpenAPI](https://spec.openapis.org/) — adopted contract revision.

## PY-48 — Restricted TypedDict Usage

### Requirements

Owned structured contracts SHOULD use Pydantic. Immutable domain values and snapshots SHOULD use frozen dataclasses. Treat `TypedDict` as an exception; prefer SDK-supplied types.

A custom `TypedDict` requires dictionary-shaped interoperability without a suitable supplied type, or a demonstrated exceptional internal representation need. Convenience, avoiding model construction, bypassing validation and speculative optimization are insufficient. Measured performance may justify consideration, not automatic approval. Avoid redundant parallel `TypedDict` and Pydantic definitions without a documented reason. Do not use generic dictionaries for known contractual structure.

`TypedDict` provides static structure, not validation or immutability. Preserve both guarantees in authoritative contracts. Create mutable SDK payloads as temporary mapped boundary values. Apply PY-50 to justified `Unpack[TypedDict]` forwarding.

```python
from typing import TypedDict


class CreateRepositoryRequest(TypedDict):
    repositoryName: str


class ExternalRepositoryRequestMapper:
    @staticmethod
    def to_request(command: RegisterRepositoryCommand) -> CreateRepositoryRequest:
        return {"repositoryName": command.name}
```

The illustrative SDK requires an ordinary dict with that exact key; if it already publishes a suitable request type, import it instead. Validate untrusted SDK responses before mapping them. This is not a parallel application contract.

Where `TypedDict` is justified, use its semantics in the maintained Python typing specification. This reference does not relax the high bar for its use.

### References

- [Python typing specification](https://typing.python.org/en/latest/spec/index.html) — `TypedDict` and typed variadics.
- [PEP 589](https://peps.python.org/pep-0589/) — `TypedDict` introduction.

## Verification

Check strict Python and JSON validation separately, invalid/unknown fields, default values, nested immutability, omitted/null behavior, round trips, schema/consumer drift and accidental secret disclosure. Test the real installed version and provider contract. A frozen flag, static type annotation or generated schema alone is not proof of runtime correctness.
