# Domain Modeling, Identity and Immutability

Apply to business/domain modeling where a domain model exists. A DTO, pure algorithm, framework component or utility does not become an aggregate simply to use these rules.

## GE-003 — Intentional Visibility

### Requirements

Components MUST distinguish supported public contracts from private or internal state. Use language-appropriate visibility declarations; TypeScript requires explicit applicable modifiers and native privacy (TS-003/005). Avoid exposing implementation internals for convenience.

## GE-004 — Reading State versus Executing Behavior

### Requirements

State access MUST use semantic accessors. Properties MUST be synchronous, inexpensive and free of side effects. Use methods for expensive computations or business operations.

Use domain operations rather than public setters to enforce invariants. Return immutable values or safe snapshots instead of mutable collections or child entities that allow callers to violate aggregate invariants.

## GE-005 — Encapsulation

### Requirements

Components MUST encapsulate domain and implementation state using native mechanisms, including runtime access protection where supported. Compile-time privacy and naming conventions are not runtime security boundaries. Follow the language-specific skill; encapsulation does not replace authorization or validation.

## GE-006 — Semantic Construction and Restoration

### Requirements

Domain entities, aggregates, and rich value objects SHOULD use named factories that express business intent, with non-public construction where supported. Ordinary dependency-bearing services and adapters use explicit public constructors. Separate creation from reconstitution when their lifecycle semantics differ. Enforce construction invariants, including during restoration.

Never repeat creation side effects or regenerate historical events when restoring. Technical construction syntax is language-specific.

## GE-025 — Represent Valid Variants Explicitly

### Requirements

Models MUST represent closed variants and their required data using discriminated or tagged unions, or the native equivalent. Use optional fields only for independent optional information; model partial updates explicitly. Mutually dependent fields MUST NOT permit invalid combinations.

Domain behavior still enforces legal transitions. Static types do not validate runtime input or guarantee exact object shapes.

## GE-026 — Semantic Absence

### Requirements

Contracts MUST distinguish legitimate absence from failure and from explicit removal where meaningful. Use one canonical absence representation internally; preserve distinct missing/clear/value semantics for patches and external contracts where needed. Empty collections are empty, not absent. Language overlay defines the representation (`undefined` in TypeScript; use the appropriate representation in other languages). See GE-044 for required versus optional lookups.

## GE-027 — Deep Immutability

### Requirements

Data contracts MUST enforce deep immutability in the type system where supported and at runtime for commands, queries, DTOs, events, configuration, snapshots, serialized records, error metadata and value objects.

- Construct independent immutable snapshots or share already immutable values. Protect nested collections and elements; a readonly reference or shallow freeze is insufficient. Prevent mutable aliases from escaping. Do not freeze caller-owned mutable data unexpectedly.
- Entities and aggregates may mutate encapsulated state through domain behavior. Local algorithm state may mutate deliberately.
- Immediately consumed, unretained parameter objects, execution-control handles, dependency and transaction contexts, and live aggregate references are not durable data contracts. Enforce ownership and lifetime rather than freezing collaborators.

Use the language-specific mechanisms (TS-027/028). Test nested immutability, including values reached through exposed references.

## GE-028 — Immutability Implementation Ownership

### Requirements

Implementations SHOULD centralize reliable handling of plain immutable data where reusable, and enforce rich value object immutability in construction and behavior. Use appropriate, tested language-specific tooling rather than assuming generic freezing can make arbitrary objects immutable. Do not introduce a persistent data structure library for all contracts; justify specialized collections based on workload.

Maintain production guarantees; avoid repeated unnecessary copies at every internal hop.

## GE-029 — Domain Value Objects

### Requirements

Domain models MUST use value objects for domain concepts when they establish an invariant, prevent confusion between distinct domain concepts, supply domain behavior or represent a cohesive reusable concept. Examples include money, bounded quantities, time ranges, content digests, source ranges and identifiers.

Descriptions, local counters and independent flags may remain primitives when no value-object guarantee is required. Simple identifiers may use a lightweight validated type rather than a class (GE-030).

## GE-030 — Semantic Domain Identifiers

### Requirements

Domain models MUST distinguish domain identifiers by meaning, validate them at creation and entry boundaries, preserve value equality and use safe index key semantics. Prefer lightweight validated types for simple identities and rich immutable objects for identities with behavior.

A brand or alias does not establish runtime provenance. Validate raw values before treating them as trusted identifiers. Keep event, command and correlation identities distinct (GE-059).

## GE-031 — Intent-Revealing Parameters

### Requirements

Positional arguments SHOULD be used for one or two unambiguous parameters, mathematical operations, and explicit constructor injection. Use named parameters/parameter records for three or more arguments (except ordinary constructor injection), ambiguous repeated types, boolean toggles, optional configuration, aggregate creation/restoration, commands and queries.

Use language-native named arguments when available and idiomatic; do not impose object wrappers on languages with keyword arguments. Temporary parameter records need not be frozen if immediately consumed and never retained/exposed. Durable contracts and retained state remain immutable.

## GE-032 — State Representation

### Requirements

Domain objects SHOULD represent state with individual encapsulated fields, especially immutable identity. Use cohesive immutable state objects for complex lifecycle variants and coordinated updates. Keep identity separate from lifecycle state; avoid generic property bags that only reduce constructor boilerplate.

Construct and validate the replacement state before assignment. Rejected operations MUST NOT partially mutate an aggregate.

## GE-033 — Aggregate Boundaries and Identity References

### Requirements

Independent aggregates MUST refer to other aggregates by their domain identifiers, not live mutable instances. Direct references to owned child entities and immutable value objects are allowed within a consistency boundary, without leaking mutable internals. Application coordinates cross-aggregate I/O; pure domain services/policies own cross-aggregate business decisions.

Do not treat a reference-by-ID as a transaction or consistency guarantee.

## GE-034 — Domain-owned Business Invariants

### Requirements

Domain models MUST enforce business invariants in the domain object or policy that owns them. Validate construction, restoration and operation preconditions before mutation. Failed operations MUST leave neither partial successful state nor successful events.

The API validates format. The application verifies prerequisites such as authorization, existence, idempotency and external facts; the infrastructure validates technical boundaries and storage integrity. Define each business rule once. Storage constraints and concurrency protection complement domain validation. The domain MUST NOT depend on callers repeating its checks.

## GE-057 — Explicit Nondeterminism

### Requirements

Domain behavior MUST be deterministic for supplied inputs and initial state. Inject environmental capabilities into application services through ports, including clocks, ID generators, randomness, external gateways and configuration. Pass obtained values explicitly to domain operations.

Domain code MUST NOT access ambient time, randomness, environment, filesystem or network, or receive generators to conceal time or ID inputs. Computations from supplied timestamps are permitted. Distinguish occurrence time from recording and publication time. Retries MUST NOT duplicate committed facts.

## GE-058 — Generated Identifiers

### Requirements

UUIDv7 SHOULD be used for newly generated internal entity, aggregate, domain-event, integration-event, and job identifiers where a generated identifier is needed.

UUID generation and representation MUST conform to the applicable provisions of RFC 9562. Use an approved generator through an injected application port and validate generated identifiers against their contracts.

Preserve externally assigned identities, existing published identifier contracts, Git commit identities, and content-addressed cryptographic hashes. Do not migrate existing identifiers without authorization or introduce identifiers for anonymous data that requires none.

UUIDv7 contains a millisecond-based time field. It does not establish strict ordering across distributed generators, an authoritative occurrence timestamp, or an authorization credential. Use explicit timestamps or ordering mechanisms when required. Use cryptographically secure randomness for secrets. Do not use any UUID as a security capability. When a security operation specifically requires a UUID, apply the UUID-version guidance in RFC 9562 §8, which recommends UUIDv4 for that purpose. This does not change the default for ordinary internal domain identities.

### Verification

Verify the permitted version, variant, textual representation, and identity semantics at applicable boundaries. Test generator behavior where monotonicity, uniqueness under load, or clock rollback is a required guarantee; a format check alone does not establish these properties.

### References

- [RFC 9562](https://www.rfc-editor.org/rfc/rfc9562), §§4, 5.7, 6.2, 6.9, 8 — normative for adopted UUIDs.

## GE-078 — Reconstructable Domain Snapshots

### Requirements

Aggregate roots and persisted standalone entities in the adopted persistence model MUST define canonical `snapshot` and `reconstitute` operations, using language-specific naming conventions. Child entities expose snapshots when reconstruction requires them.

Snapshots contain complete reconstructable business state as deeply immutable values. Exclude live child references, pending events, concurrency counters and database or transport schemas. Restoration validates invariants without creation effects. Expose business getters only where required. Map snapshots at external boundaries (GE-077); matching shapes need minimal mapping.

Snapshots are neither public API contracts nor inherently safe diagnostic payloads. Nonpersisted domain objects do not require persistence.

## Review and Enforcement

Test rejected transitions, construction/restoration, equality, complete snapshot round trips, immutable aliases and event consistency. Check that domain code is free of I/O/ambient state, that business rules are owned once, and that no public setter or exposed child reference bypasses an invariant. Do not interpret snapshots as event sourcing.
