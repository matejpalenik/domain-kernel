# Architecture and Design

Applies when designing or changing business/application architecture, boundaries, dependencies or reusable responsibilities. Do not create architecture layers in simple scripts, tooling, libraries or existing projects solely to conform. See GE-104 for minimum sufficient architecture and the main applicability gate.

## GE-001 — Cohesive Application Services

**Applicability:** An application layer exists.

### Requirements

Application services SHOULD group related use cases by business capability. Introduce dedicated use-case classes when dependencies, authorization, complexity, lifecycle or maintainability require separation. Do not group unrelated operations. Determine service boundaries from their responsibilities, not arbitrary method counts or file length limits. Apply GE-042 when CQRS is applicable.

## GE-002 — Explicit Dependency Injection

### Requirements

Components MUST declare their dependencies and receive them explicitly, normally through constructors. Dependencies MUST NOT be resolved through global mutable state or service locators. Retain immutable references where possible. Constructor syntax and visibility are language-specific (TS-002). Explicit dependency injection does not require a container.

## GE-007 — Object-Oriented Responsibilities

### Requirements

Business and application responsibilities SHOULD reside in classes or objects. Keep stateless responsibilities cohesive and deterministic; use instances for behavior that depends on collaborators.

Use native language constructs and framework-required entry points or callbacks directly. A wrapper class is unnecessary for a primitive operation or framework callback. TS-007 specifies stricter TypeScript function rules; follow the applicable language-specific skill.

## GE-009 — Abstraction Boundaries

### Requirements

Explicit behavioral contracts MUST be defined for repositories, external gateways, providers, integration publishers and independently consumed or substitutable services, including cross-feature contracts.

Define only the operations required at the boundary, using the language's interface or protocol mechanism. The boundary, not the number of implementations, determines whether a contract is required. An entity, aggregate, value object, static mapper or validator does not require an interface solely because of its category.

## GE-010 — Semantic Abstraction Naming

### Requirements

Abstraction names MUST identify their business or technical role. Name implementations according to their strategy, technology, or behavior. Avoid generic suffixes (`Impl`, `Concrete`) and language-mechanics prefixes unless project conventions require them. Use `Default` only to distinguish a designated default implementation.

## GE-011 — Composition over Inheritance

### Requirements

Components SHOULD reuse behavior through composition and explicit dependencies. Inheritance MUST represent a substitutable type relationship (Liskov substitution principle).

Prefer narrow contracts to inheritance used solely to obtain shared implementation behavior. Avoid deep hierarchies and generic service, controller or repository bases created solely for reuse. Native exception specialization and polymorphic type relationships are permitted.

## GE-012 — File Responsibilities

### Requirements

Independently evolving architectural components and published contracts SHOULD reside in separate files. Co-locate tightly coupled declarations, internal types, class-specific constants and service-local contracts. Group related errors when they share ownership.

Use files named for their responsibilities rather than generic collections (`utils`, `helpers`, `types`, `common`, `misc`). A technical utility with a defined responsibility is permitted. Apply the language-specific file suffix requirements.

## GE-013 — Semantic File Naming

### Requirements

Filenames SHOULD describe their architectural roles, subject to language and project conventions. Preserve framework-required names. The TypeScript overlay specifies kebab-case names and role suffixes; other languages use their own conventions.

## GE-014 — Feature-First Directory Organization

**Applicability:** Feature-first architecture is warranted.

### Requirements

Source code SHOULD be organized by feature or bounded capability first, with applicable `api`, `application`, `domain`, and `infrastructure` layers and prescribed component subdirectories. Create directories only for required components. Omit unused layers.

Outbound I/O contracts belong to application, not domain (GE-017). Adapt directory names and layout to language conventions, monorepo boundaries, and existing project standards. Reconsider feature boundaries if a feature grows into unrelated capabilities.

### Examples

Language-independent directory structure:

```text
src/features/<feature>/
  api/controllers/, dto/, mappers/
  application/services/, commands/, queries/, ports/, contracts/, handlers/, mappers/
  domain/aggregates/, entities/, value-objects/, events/, errors/, policies/, services/
  infrastructure/repositories/, gateways/, mappers/, configuration/, subscriptions/
```

## GE-015 — Public Feature Boundaries

**Applicability:** Multiple features exist.

### Requirements

Features MUST publish a minimal, explicit named contract and restrict cross-feature access to that contract.

- Prohibit cross-feature deep imports and circular dependencies. Keep implementation details and internal aggregates out of ordinary cross-feature contracts.
- Wire implementations at the composition boundary. The root or feature-owned composition module may import concrete adapters for wiring, not business behavior.
- Export explicitly. Use automated architecture checks where practical and enforce established boundary checks in CI. Package dependency graphs MUST express equivalent ownership.

## GE-016 — Controlled Shared Kernel

### Requirements

Bounded contexts MAY share immutable concepts when their semantics, invariants and evolution agree across contexts. Keep the Shared Kernel small, independent of features and explicitly governed. Shared usage alone does not establish common ownership.

Exclude mutable aggregates, entities, feature-specific policies and concrete repository implementations. Prefer feature-local identifiers; share an identifier when it is part of an agreed cross-feature contract. Use serializable DTOs across distributed boundaries, even when in-process collaborators share value objects.

## GE-017 — Inward Dependencies and Outbound Port Ownership

**Applicability:** Applications using onion architecture or DDD.

### Requirements

Dependencies MUST point inward. Assign responsibility as follows:

- Domain: business model, pure policies and invariants. No outbound I/O contracts or technology dependencies.
- Application: outbound ports for aggregate and read-model repositories, transactions, external gateways, event publication and environmental capabilities.
- Infrastructure: port implementations and technical representation mapping.
- API or transport: application invocation.
- Composition: wire dependencies outside the business layers.

Domain MUST NOT import application or infrastructure. Keep pure domain policy abstractions in the domain. Do not inject repositories into aggregates or entities. Introduce ports only for relevant boundaries.

## GE-018 — Composition Roots and Lifetimes

### Requirements

Applications SHOULD use hierarchical composition. Feature modules construct internal components; the application composition root connects features and shared infrastructure. Use a container when dependency graphs or lifetimes require it, or when the project already uses one. Resolve dependencies only at composition boundaries.

Business components MUST NOT access a service locator. Assign explicit owners to resource scopes. Construct transaction-bound collaborators within their transaction scope (GE-049).

## GE-042 — CQRS Service Separation

**Applicability:** CQRS is established or required by the architecture.

### Requirements

- Separate cohesive command and query services. Group related operations by capability.
- Commands coordinate state changes and applicable aggregate invariants. Return outcomes or identifiers, not live mutable aggregates.
- Queries retrieve immutable read models without changing business state or raising business events. Separate read-model ports from aggregate write ports. Queries do not need to reconstruct aggregates to read data.

Logical CQRS does not require separate databases, materialized views, event sourcing, brokers or eventual consistency. Ordinary database operations do not require CQRS.

## GE-104 — Minimum Sufficient Architecture

### Requirements

The agent MUST select the simplest design that satisfies the requirements and guarantees. The agent MUST NOT add unused provider options, speculative configuration, strategy registries, extension points or patterns without an identified requirement.

Avoid factories that only forward construction. Semantic domain factories and framework-required wiring are permitted. Preserve invariants, boundaries, security, transaction correctness and error handling. Introduce extensibility for identified requirements and benchmark optimizations where appropriate. A pattern's inclusion in the standards does not establish its applicability.

## GE-106 — Semantic Reuse

### Requirements

Implementations MUST centralize shared authoritative knowledge and recurring technical capabilities. Implementations MAY retain identical code for independent concepts. Preserve bounded context ownership. The Rule of Three is a heuristic, not a threshold.

Keep independently evolving business rules separate. Reuse infrastructure through composition rather than generic implementation bases. Remove abstractions that misrepresent the concepts they combine.

## Review and Enforcement

Use module dependency analysis, explicit exports and architecture tests where practical; inspect whether interfaces have consumers and whether dependencies point inward. A violation is not fixed by relocating a file while leaving its dependencies unchanged. Report unsupported pattern adoption, speculative modules and unnecessary cross-feature coupling.
