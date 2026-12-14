# TypeScript Domain and Persistence Patterns

**Load only for applicable domain/persistence work.** Read the general skill's `domain-model.md`, `architecture.md` and `persistence.md` for applicability and normative guarantees. Do not introduce DDD, CQRS, repository capability interfaces, Unit of Work, Identity Map, version columns or transactions solely because this file describes their TypeScript implementation.

Examples are focused fragments using illustrative project types; production implementations MUST complete all applicable invariants, validation, translation, lifecycle guards, and tests. They are not a prescribed database library, product model or set of business rules.

## TS-001 — Cohesive Command/query Services

### Requirements

Related operations SHOULD reside in a cohesive class. Separate operations when responsibility or maintainability requires it. For CQRS, use separate `BankAccountCommandService` and `BankAccountQueryService` classes and dependencies (GE-042). Define interfaces at independent consumption boundaries, not for every class. A read service can return an immutable read DTO without aggregate reconstruction. Trivial libraries and scripts do not require these layers.

## TS-016 — Shared Immutable Concepts

### Requirements

For Shared Kernel concepts, expose the agreed native immutable value objects or validated branded identifiers from their shared module. Do not export mutable aggregates across features. Serialize explicit Zod DTOs across processes. Shared private class types and brand definitions MUST have one authoritative definition.

## TS-017 — Port Location and Dependency Direction

### Requirements

Interfaces for aggregate and read-model repositories, clocks, generators, gateways, Unit of Work, and other outbound I/O MUST reside in feature-owned `application/ports/` or an agreed shared application port. Domain owns pure business objects and policy interfaces. Infrastructure implements ports; composition roots construct adapters. Architectural dependency restrictions apply to both runtime and type-only imports.

Application repository signatures MUST NOT expose ORM-generated records.

## TS-018 — Explicit Wiring

### Requirements

Use feature modules and an application composition root. A static module factory may construct a cohesive feature dependency graph; avoid factories that only rename a constructor. Use a DI container for justified complexity, resolving dependencies only at composition boundaries. Business methods MUST NOT use a service locator. Apply TS-049 to transactional scopes.

## TS-034 — Domain Invariants in Behavior

### Requirements

Constructors, factories, restoration, and domain operations MUST enforce the applicable domain invariants. Validate before state assignment using guard clauses, typed errors and immutable value operations. Add event recording only for required domain facts (GE-053).

```typescript
public withdraw(amount: Money): void {
  if (!amount.isPositive()) {
    throw new InvalidWithdrawalAmountError(amount);
  }

  const remainingBalance = this.#balance.subtract(amount);

  if (remainingBalance.isNegative()) {
    throw new InsufficientFundsError({ accountId: this.#id, amount });
  }

  this.#balance = remainingBalance;
}
```

This fragment assumes `Money.subtract` rejects currency mismatch and this particular account model disallows overdrafts; implement requirements. The domain owns the rule, not this specific policy universally. No event machinery is necessary if withdrawal has no event requirement.

## TS-042 — CQRS Contracts

**Applicability:** CQRS is established or required by the architecture.

### Requirements

When CQRS applies, define cohesive command and query services in `application/services/` and separate read/write ports. Commands return identifiers or immutable outcome DTOs; queries return immutable read-model records without changing business state. Dedicated use-case classes follow GE-001. Logical CQRS does not require separate databases or event infrastructure.

## TS-043 — Composable Capability Interfaces

**Applicability:** Repository boundaries exist.

### Requirements

For repository boundaries, define narrow generic behavioral interfaces where semantics recur. Compose only required capabilities, according to ownership. Examples:

```typescript
export interface ReadableRepository<TAggregate, TId> {
  getById(id: TId): Promise<TAggregate>;
}

export interface FindableRepository<TAggregate, TId> {
  findById(id: TId): Promise<TAggregate | undefined>;
}

export interface CreatableRepository<TAggregate> {
  create(aggregate: TAggregate): Promise<void>;
}

export interface UpdatableRepository<TAggregate> {
  update(aggregate: TAggregate): Promise<void>;
}

export interface AppendableRepository<TRecord> {
  append(record: TRecord): Promise<void>;
}

export interface DeletableRepository<TId> {
  delete(id: TId): Promise<void>;
}
```

Feature contracts extend only actual capabilities and add domain-specific operations:

```typescript
export interface BankAccountRepository
  extends
    ReadableRepository<BankAccount, BankAccountId>,
    CreatableRepository<BankAccount>,
    UpdatableRepository<BankAccount> {
  existsByCustomerId(customerId: CustomerId): Promise<boolean>;
}
```

Do not use generic CRUD implementation base classes. Use `CreatableRepository` and `UpdatableRepository` for explicit writes (GE-045). Define separate append, delete and upsert capabilities as required. A read-model port does not expose aggregate writes. Domain-specific interface names are required where independently owned, even when they compose small capabilities.

## TS-044 — Lookup Contracts

### Requirements

`getById(): Promise<T>` throws a typed resource-specific not-found error; `findById(): Promise<T | undefined>` returns normal absence. Map database `null` at the adapter and propagate technical failures from both operations. Scoped lookups use the same Identity Map (TS-048). Apply GE-044 to `list`, `count` and `exists`. Avoid redundant existence queries before retrieval.

## TS-045 — Explicit Write Methods

### Requirements

Repository write operations MUST apply GE-045 semantics to `create`, `update`, `append`, justified `upsert`, `delete` and `deleteIfExists`. Prohibit ambiguous `save`. Use atomic storage constraints or conditional writes and translate errors. Update MUST NOT recreate missing resources; create MUST NOT overwrite existing ones. Use scope and version tracking only for the adopted persistence model.

## TS-046 — Atomic Optimistic Concurrency

**Applicability:** Mutable persisted aggregates use optimistic concurrency.

### Requirements

For mutable aggregates under optimistic concurrency, track technical versions in infrastructure. Conditional writes atomically compare identity, tenant where applicable, and expected version, then advance the token. Compare-then-unconditional-update is prohibited. Zero affected rows may indicate stale or missing state; apply the documented conflict or absence contract. Pessimistic locks require justification and MUST NOT span external calls.

Use provider-supported isolation and transactions; test real storage.

## TS-047 — Unit of Work Interface and Tracked Versions

**Applicability:** A Unit of Work is required or established by the project.

### Requirements

When required or already used, expose one explicit application-layer contract:

```typescript
export interface UnitOfWork<TContext> {
  /**
   * Resolves only after commit; rolls back on operation failure.
   * Executes once unless options explicitly enable safe replay.
   * Scoped collaborators and mutable aggregates must not escape.
   */
  execute<TResult>(
    operation: (context: TContext) => Promise<TResult>,
    options?: TransactionOptions,
  ): Promise<TResult>;
}
```

A repository records loaded/created canonical instance → version, e.g. `WeakMap<BankAccount, PersistenceVersion>` inside a transaction-scoped tracker. Reject untracked instances, expired scope and invalidated/deleted instances; advance tracked version after a successful explicit update. The domain has no technical version field, and callers do not pass it. Never add implicit dirty tracking or automatic aggregate persistence.

A `WeakMap` is a private mutable infrastructure detail, not an exposed immutable DTO. Discard scope after commit/rollback. No UoW for every simple query or immutable operation.

## TS-048 — Identity Map

**Applicability:** Aggregate repositories participate in a Unit of Work.

### Requirements

The Identity Map MUST maintain a scope-local `Map<BankAccountId, BankAccount>` with tenant or scope included where needed, in-flight load coordination and version tracking. Branded primitive identifiers provide value-based keys. All lookup paths, including alternate keys, resolve to one instance. A map check before `await` alone cannot protect concurrent loads. Handle failed loads, creation, deletion and invalidation.

Do not expose the map or cache aggregates across transactions. Read-model repositories remain independent. Compose shared trackers rather than inherit them.

## TS-049 — Single Transaction Owner and Scoped Constructor Injection

**Applicability:** An explicit Unit of Work is used.

### Requirements

Within a Unit of Work, inject scoped repositories into reusable operation constructors. The scope factory wires the same transaction, Identity Map and version tracker. Prohibit nested Units of Work and `AsyncLocalStorage` transaction joining. Example operation without event or idempotency requirements:

```typescript
export class BankAccountOperations {
  readonly #accounts: BankAccountRepository;

  public constructor(accounts: BankAccountRepository) {
    this.#accounts = accounts;
  }

  public async withdraw(command: WithdrawFundsCommand): Promise<void> {
    const account = await this.#accounts.getById(command.accountId);
    account.withdraw(command.amount);
    await this.#accounts.update(account);
  }
}
```

```typescript
export type BankingTransactionContext = {
  readonly accountOperations: BankAccountOperations;
};

export class BankAccountCommandService {
  readonly #unitOfWork: UnitOfWork<BankingTransactionContext>;

  public constructor(unitOfWork: UnitOfWork<BankingTransactionContext>) {
    this.#unitOfWork = unitOfWork;
  }

  public async withdraw(command: WithdrawFundsCommand): Promise<void> {
    await this.#unitOfWork.execute(async (context) => {
      await context.accountOperations.withdraw(command);
    });
  }
}
```

The context is a readonly collection of live scoped dependency references, not a deep-freezable serialized DTO. The transaction implementation MUST prevent use after scope expiry and ensure resources settle before disposal. The simple code is not an authorization or idempotency implementation; add those only when the actual operation requires them.

External side effects are forbidden inside the transaction. If a standalone operation and composite operation share behavior, both top-level entrypoints use scoped operations, not nested command services that open transactions.

## TS-050 — Serializable Default

**Applicability:** A Unit of Work manages transactions.

### Requirements

Configure Serializable isolation for Unit of Work transactions unless weaker isolation is explicitly justified. Keep ORM isolation types out of application contracts; map an application-level consistency policy if overrides are required. Test provider guarantees. Optimistic locking protects individual writes, not all cross-row invariants.

## TS-051 — Explicit TransactionOptions Retry Policy

**Applicability:** An explicit Unit of Work is used.

### Requirements

Keep a single execute API; no retries by default. When safe replay is explicitly opted in, pass a centrally defined validated immutable policy through `TransactionOptions`:

```typescript
export type TransactionRetryPolicy = {
  readonly maxAttempts: number;
  readonly initialDelayMs: number;
  readonly maximumDelayMs: number;
  readonly backoffMultiplier: number;
};

export type TransactionOptions = {
  readonly retry?: TransactionRetryPolicy;
  readonly signal?: AbortSignal;
};
```

```typescript
await this.#unitOfWork.execute(
  async (context) => {
    await context.accountOperations.withdraw(command);
  },
  { retry: TransactionRetryPolicies.TransientConflict },
);
```

Options are a control contract; cancellation signal is not frozen data. Policy values belong to validated project configuration or approved fixed policies. Implementation classifies only confirmed rollback serialization/deadlock failures, creates fresh scope for each attempt, checks deadline/cancellation, bounds backoff and jitter; never retries uncertain commit or ordinary domain/authorization/programming errors. No blanket optimistic-conflict retries.

Do not add a retry library solely for this example. Document callback replay and test fresh scope/default one attempt.

## TS-052 — Idempotency at the Transactional Operation

**Applicability:** Externally retriable non-idempotent commands require transactional idempotency.

### Requirements

For externally retriable non-idempotent commands, use a validated branded idempotency key and explicit transaction-scoped collaborator. Claim/fingerprint/result and effects commit together; authorization precedes replay. Example call within an already active transaction:

```typescript
return await context.idempotency.execute(
  {
    key: command.idempotencyKey,
    tenantId: actor.tenantId,
    actorId: actor.id,
    operation: "banking.account.withdraw",
    fingerprint: WithdrawalFingerprint.of(command),
  },
  async () => {
    return await context.accountOperations.withdrawWithReceipt(command);
  },
);
```

This is illustrative call shape, not an implementation of atomic claiming. The operation MUST explicitly authorize the actor before this call and use a canonical fingerprint, uniqueness constraint, schema-validated immutable receipt and concurrency handling. Use key dimensions appropriate to the application. Do not add generic idempotency infrastructure for non-retriable or naturally idempotent work.

## TS-057 — Inject Environmental Capabilities

### Requirements

Inject application ports such as `Clock` and `IdGenerator<TId>` and pass obtained immutable values, not providers, to domain factories and methods. Domain code MUST NOT read ambient `Date.now()`, `new Date()` for current time, `Math.random()`, `crypto.randomUUID()`, `process.env`, filesystem or network. Conversion of supplied timestamps is permitted. Use explicit `EventOccurrence` for emitted events and deterministic test fakes.

Retry-local IDs are permitted only when failed-attempt effects cannot escape; preserve durable IDs after commit.

## TS-078 — Snapshot and Reconstitution Contract

### Requirements

When persisting aggregates/standalone entities, use domain-owned immutable snapshot and named `reconstitute()`; getters only for business needs. The following complete class fragment models a simple state-only aggregate with immutable scalar/brand fields and no domain event requirement. The types and semantic errors are assumed project declarations.

```typescript
export type OpenBankAccountParameters = {
  readonly id: BankAccountId;
};

export type BankAccountSnapshot = {
  readonly id: BankAccountId;
  readonly balanceInMinorUnits: number;
};

export class BankAccount {
  readonly #id: BankAccountId;
  #balanceInMinorUnits: number;

  private constructor(snapshot: BankAccountSnapshot) {
    if (!Number.isSafeInteger(snapshot.balanceInMinorUnits) ||
        snapshot.balanceInMinorUnits < 0) {
      throw new InvalidBalanceError(snapshot.balanceInMinorUnits);
    }

    this.#id = snapshot.id;
    this.#balanceInMinorUnits = snapshot.balanceInMinorUnits;
  }

  public static open(parameters: OpenBankAccountParameters): BankAccount {
    return new BankAccount({
      id: parameters.id,
      balanceInMinorUnits: 0,
    });
  }

  public static reconstitute(snapshot: BankAccountSnapshot): BankAccount {
    return new BankAccount(snapshot);
  }

  public get id(): BankAccountId {
    return this.#id;
  }

  public snapshot(): BankAccountSnapshot {
    return Object.freeze({
      id: this.#id,
      balanceInMinorUnits: this.#balanceInMinorUnits,
    });
  }
}
```

This simplified illustration uses scalar cents for a single-currency, state-only example; a real multi-currency domain uses a `Money` value object with its invariants. No mutable child references, pending events, concurrency tokens or database-specific fields in snapshots. For nested state, snapshot child entities and share only proven immutable value objects.

A shallow freeze is safe only when all nested values are already immutable. Dedicated mappers use the snapshot (TS-077); they need not manufacture representation differences.

## Verification

Use real-storage tests for persistence guarantees, scoped identity including concurrent loads, atomic version checks, missing/conflicting updates, rollback, expired scopes, isolation and replay. Use tests that correspond to the adopted architecture, not a requirement to add a test database to nonpersistent projects. Snapshot round-trip and invariant rejection tests are essential for applicable domain persistence.
