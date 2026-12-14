# TypeScript Classes and Object-oriented Implementation

Apply with GE-001–018, GE-029–034 and GE-104 from the general skill, where the corresponding design applies. Code fragments assume named project types; they are not complete applications.

## TS-002 — Explicit Constructor Injection

### Requirements

Private dependencies MUST be declared as explicitly typed `readonly #` fields. Assign them through ordinary typed constructor parameters. TypeScript private parameter properties are prohibited for new code under this standard. Use positional constructor injection for ordinary dependencies (TS-031). Do not resolve dependencies through an ambient service locator.

```typescript
export class RepositoryQueryService {
  readonly #repository: RepositoryReadRepository;

  public constructor(repository: RepositoryReadRepository) {
    this.#repository = repository;
  }

  public async getSummary(id: RepositoryId): Promise<RepositorySummary> {
    return await this.#repository.getSummary(id);
  }
}
```

Noncompliant new code: `constructor(private readonly repository: RepositoryReadRepository) {}`. Existing project conventions still govern ordinary edits (GE-101).

## TS-003 — Explicit Access Modifiers

### Requirements

Applicable class members and constructors MUST declare `public`, `protected`, or `private` explicitly. Native `#` members already declare private visibility; do not combine them with visibility modifiers. Use `override` when overriding (compiler rules where supported). `protected` only for justified specialization. Interface members do not use class accessibility modifiers.

## TS-004 — Getter Accessors

### Requirements

Public state access MUST use semantic getters (`public get name(): Type`) rather than methods such as `getName()` for ordinary property reads. Getters are synchronous, inexpensive and side-effect-free; return immutable values or safe snapshots. Do not expose public domain setters. Business queries or computations that are expensive remain methods.

## TS-005 — Native ECMAScript Privacy

### Requirements

Private members in domain, application, and infrastructure classes MUST use native ECMAScript `#field` and `#method`.

- Do not use underscore-prefixed backing fields or TypeScript `private` members by default. Do not mix privacy mechanisms without an applicable exception.
- `readonly #id: Identifier` prevents reassignment at compile time. Native private members restrict access at runtime. Neither `readonly` nor `Object.freeze(instance)` freezes private slots. Value objects MUST NOT expose operations that mutate their private state.
- Use a TypeScript `private constructor` when required by a domain factory; ECMAScript has no `#constructor`. Enforce construction invariants at runtime.
- Private `#` fields cannot be parameter properties. Standard property reflection, JSON serialization and cloning do not include them. Map them explicitly.

Proxy or reflection-based frameworks may require a documented project-specific adapter or privacy exception.

Native private fields and methods follow the ECMAScript private-element semantics supported by the target runtime and compiler. TypeScript `private` and runtime ECMAScript `#` privacy are distinct mechanisms; preserve the selected rule and its exceptions.

### References

- [ECMAScript specification](https://tc39.es/ecma262/) — applicable private-element semantics; supported runtime edition.
- [TypeScript Handbook](https://www.typescriptlang.org/docs/handbook/2/classes.html) — supported compiler behavior.

## TS-006 — Named Static Factories

### Requirements

Entities, aggregate roots, and rich value objects SHOULD use private constructors with semantic static factories. Services and adapters use public constructors. Distinguish creation/restoration; no `fromPersistence`/`toDto` on domain objects. Branded primitive identifiers are the exception (TS-030). Invariants remain in construction and state-changing behavior. A stateless utility class may have a private constructor to prevent instantiation.

```typescript
export class Percentage {
  readonly #value: number;

  private constructor(value: number) {
    if (!Number.isFinite(value) || value < 0 || value > 100) {
      throw new InvalidPercentageError(value);
    }

    this.#value = value;
  }

  public static of(value: number): Percentage {
    const percentage = new Percentage(value);
    Object.freeze(percentage);
    return percentage;
  }

  public get value(): number {
    return this.#value;
  }

  public equals(other: Percentage): boolean {
    return this.#value === other.#value;
  }
}
```

Example models an explicitly 0–100 bounded value, not every possible percentage in every domain. The semantic `InvalidPercentageError` is an assumed project error following GE-035/036. Freeze the instance and return the original typed instance (some generic freeze return types erase private members); do not rely on freeze for private-slot immutability.

## TS-007 — Strict Class-based Responsibilities

### Requirements

- Business and application implementation logic MUST reside in classes.
- Dependency-bearing responsibilities MUST use instances. Stateless deterministic mappers, validators, factories, parsers and calculators MAY use static classes with private constructors.
- Ordinary implementation logic MUST NOT reside in standalone functions, including exported and module-private helpers.

### Exceptions

Use native functions required by language or framework constructs, including React components, hooks, Next.js route handlers, test callbacks and array callbacks. Pure functions within a callback are permitted only for the callback's responsibility. Do not add class wrappers to schemas, constants, type declarations, data or required functions.

## TS-008 — Class Member Ordering

### Requirements

Class members MUST follow public-contract-first ordering, with logical ordering within each category:

1. Static constants.
2. Static private state.
3. Instance readonly fields.
4. Instance mutable fields.
5. Constructor.
6. Public static factory methods.
7. Other public static methods.
8. Public getters (and any deliberately permitted property accessors).
9. Public instance methods.
10. Protected implementation members.
11. Private implementation methods (`#`).

Fields with initialization dependencies MUST retain behavior; never automatically reorder side-effectful initializers. Protected fields belong with relevant field group when required for initialization, with protected implementation methods after public methods. Do not sort alphabetically when business order is meaningful. This is a class organization convention, not a reason to perform unrelated formatting migrations.

## TS-009 — Explicit Behavioral Interfaces

### Requirements

Behavioral boundaries MUST use `interface` contracts, such as `BankAccountRepository`, `Clock`, `ModelProvider` and `BankingCommands`. Concrete implementations of published contracts use `implements`.

Do not duplicate every class with an interface. Native private members make class instances nominally constrained in TypeScript; define an interface where independent substitution or testing requires a contract. See TS-021 and GE-009.

## TS-010 — Names of Contracts and Implementations

### Requirements

Do not use `I` prefixes or generic `Impl` or `Concrete` suffixes. The interface owns the role name, implementation names specify behavior/technology: `BankAccountRepository`, `PostgresBankAccountRepository`, `InMemoryBankAccountRepository`. Preserve established external symbol names.

## TS-011 — Composition and Inheritance

### Requirements

Prefer injected collaborators. Extend classes only for meaningful specialization (e.g. `class InsufficientFundsError extends DomainError<...>`). Use `implements` to compose behavioral contracts; no generic `BaseService` or `BaseRepository` for incidental code reuse. Avoid deep class hierarchies. Enable override checks in greenfield compiler defaults (TS-088).

## TS-031 — Named Parameter Objects

### Requirements

Positional parameters SHOULD be used for one or two unambiguous values, ordinary constructor injection, and mathematical operations. Use named readonly objects for three or more non-DI arguments, ambiguous same-type values, behavior flags, optional configuration, aggregate creation/restoration, commands/queries. Do not use positional behavioral boolean flags. Retain the parameter object name in signatures (TS-083).

Temporary parameter objects immediately consumed need not be frozen; retained state and durable contracts MUST be deeply immutable.

```typescript
const range = SourceRange.of({ start: firstLine, end: lastLine });
const amount = Money.of(100, Currency.CZK);
await commands.register(command, actor);
```

`SourceRange.of(endLine, startLine)` is ambiguous; use named roles. Do not create a wrapper object for a single clear identifier solely to satisfy a style rule.

## TS-032 — Encapsulated Domain State

### Requirements

Domain objects SHOULD use individual `#` fields by default, with immutable `readonly #id` separate from mutable state. For complex lifecycle use a cohesive deeply immutable discriminated state object and replace it atomically; do not wrap all fields in a generic object merely to reduce constructor boilerplate. Snapshots and restoration are covered by TS-078.

## Review

Look for private parameter properties, missing access modifiers/return types, public setters, mutable aliases, artificial wrappers, redundant interfaces and inheritance for incidental reuse. Class examples are conditional on a class-based responsibility, not a reason to create a domain entity for every object.
