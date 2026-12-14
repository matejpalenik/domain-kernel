# TypeScript Implementation and Asynchronous Control Flow

Apply with GE-067–074, GE-083/087/114. Avoid rewriting existing code purely for style outside authorized scope.

## TS-067 — Guard Clauses

### Requirements

Prefer early `throw`, `return` or `continue` for preconditions and legitimate absence. Omit redundant `else` after unconditional return or throw; do not force single-exit methods. Retain necessary alternative business branches.

```typescript
if (account === undefined) {
  return undefined;
}

if (account.status !== BankAccountStatus.Active) {
  return undefined;
}

return account;
```

Avoid truthiness checks that conflate zero, empty strings, false and absence. Use type narrowing.

## TS-068 — Collection Operations by Intent

### Requirements

Collection operations SHOULD use native `map`, `filter`, `find`, `some`, `every`, and `flatMap` for declarative transformations and selection, and `reduce` for simple aggregation. Use `for...of` for side effects, complex accumulation, traversal and justified single-pass work; use indexed `for` for index-dependent algorithms. Prohibit array `forEach`; prefer `Object.keys` or `Object.entries` to `for...in` for own properties.

Keep transformation callbacks free of primary side effects. Keep mutable collections local and return deeply immutable data where required.

```typescript
const completedIds = Object.freeze(
  payments.filter((payment) => payment.status === PaymentStatus.Completed)
    .map((payment) => payment.id),
);
```

```typescript
const recordsById = new Map<RecordId, SemanticRecord>();

for (const record of records) {
  recordsById.set(record.id, record);
}
```

The first result contains immutable branded strings; the second map is local algorithm state, not an exposed DTO. Prefer a simple loop over a `reduce` that mutates a map as incidental iteration. Preserve performance/correctness case by case.

## TS-069 — Project-Specific Concurrency

### Requirements

This decision is PROJECT-SPECIFIC. Choose sequential `await`, `Promise.all`, `Promise.allSettled`, bounded concurrency, async iteration or workers based on workload, dependencies, ordering, resource limits and failure semantics. Do not enforce one default or library. `Promise.all` does not cancel already started work on failure; consider resource use and cancellation when relevant.

Do not introduce a concurrency limiter solely to satisfy the skill. Transaction and lifetime rules remain mandatory when applicable.

## TS-071 — Selective Predicates

### Requirements

Business conditions SHOULD use semantic pure predicates such as `canAuthorize`, `hasRequiredApproval` and `isActive`. Keep obvious comparisons inline; use named local booleans for complex one-off conditions. Extract reusable or complex conditions into `#` private methods, without side effects or trivial forwarding.

```typescript
#isEligibleForAuthorization(): boolean {
  return (
    this.#status === PaymentStatus.Pending &&
    this.#amount.isPositive() &&
    this.#hasRequiredApproval()
  );
}
```

Do not create `#isPending()` merely to rename a self-explanatory status equality, unless it is a meaningful independently evolving business rule. Follow GE-034 for authoritative invariants.

## TS-072 — Cohesive Methods

### Requirements

Cohesive operations SHOULD remain at clear abstraction levels. Extract private methods for substantive complexity or reusable behavior, not to rename a single call such as `await repository.update()`. Do not impose method length limits or use module-private functions to bypass OOP. Compose collaborators when they own separate responsibilities.

## TS-073 — Async/await Only

### Requirements

Asynchronous implementation MUST use `async`/`await` and native `try/catch/finally`. It MUST NOT chain Promise `.then()`, `.catch()` or `.finally()` except for third-party requirements. Promise combinators and direct returns are permitted when semantically correct. Use `return await` if local catch or cleanup MUST observe settlement. Returning an unsettled promise may release resources early or bypass catch.

Avoid redundant async wrappers where direct returns are clear and no local handling is needed.

```typescript
public async execute(request: ProviderRequest): Promise<ProviderResponse> {
  try {
    return await this.#provider.execute(request);
  } catch (error: unknown) {
    throw ProviderErrorMapper.translate(error);
  }
}
```

The translation only applies to recognized operational errors (TS-039); preserve unexpected errors. A direct `return this.#provider.execute(request)` inside this `try` would not catch a later rejection. Do not enforce a particular concurrency strategy through this syntax rule (TS-069).

Use the supported ECMAScript async-function, promise, and exception semantics. Apply WHATWG Fetch or Streams semantics only when working with those adopted APIs.

### References

- [ECMAScript specification](https://tc39.es/ecma262/) — async functions and Promise semantics.
- [WHATWG Fetch](https://fetch.spec.whatwg.org/) and [Streams](https://streams.spec.whatwg.org/) — applicable web-platform APIs.

## TS-074 — Native Cancellation

**Applicability:** Cooperative cancellation is warranted.

### Requirements

When cooperative cancellation is warranted, expose optional `ExecutionOptions` with `readonly signal?: AbortSignal`. Propagate the signal and combine it with supported provider timeouts. Do not add options to every async method. Use native `AbortController`, `AbortSignal.timeout` and `AbortSignal.any` when supported, otherwise an approved equivalent. Cancellation does not establish remote termination, rollback or failure. Durable jobs require persisted cancellation state.

Signals are live control references, not immutable serializable data.

```typescript
export type ExecutionOptions = {
  readonly signal?: AbortSignal;
};
```

```typescript
const timeout = AbortSignal.timeout(this.#configuration.timeoutMs);
const signal = options?.signal === undefined
  ? timeout
  : AbortSignal.any([options.signal, timeout]);

signal.throwIfAborted();
return await this.#client.execute(request, { signal });
```

Assumes runtime/client supports these APIs. Do not claim cancellation support when provider ignores the signal; reconcile uncertain outcomes as needed. Make cancellation errors conform to actual port semantics without disguising failures.

When using web-platform cancellation APIs, follow the applicable abort signal semantics and verify support in the deployed runtime. Preserve project-approved cancellation contracts.

### References

- [DOM Standard](https://dom.spec.whatwg.org/#aborting-ongoing-activities) — adopted AbortController/AbortSignal semantics.

## TS-083 — Selective Destructuring

### Requirements

Signatures SHOULD retain named parameter objects (`command`, `query`, `parameters`). Destructure selectively within implementations; preserve transaction context and property provenance. Tuple destructuring is encouraged; React props may destructure. Avoid deep destructuring and unused bindings. Use explicit constructor parameters for dependencies.

```typescript
const { accountId, amount } = command;
const account = await context.accounts.getById(accountId);
```

Do not destructure the entire transaction context simply to save characters.

## TS-087 — No Positional Behavioral Booleans

### Requirements

Boolean parameters MUST represent facts or independent named toggles, not alternative operations. Use named options, distinct methods or literal/discriminated union types for behavior modes. No `execute(id, true, false)`.

```typescript
export type PublishRevisionCommand =
  | { readonly revisionId: RevisionId; readonly mode: "standard" }
  | {
      readonly revisionId: RevisionId;
      readonly mode: "forced";
      readonly reason: string;
    };
```

If serializable, derive from the strict immutable Zod schema instead of independently declaring the above type. Actual modes and business rules are illustrative.

## TS-114 — Resource Lifecycle

### Requirements

Resource management MUST use native `try/finally`, `using`, or `await using` where supported, or scoped execution. Assign each acquired resource an owner and release it on success, error and cancellation. Prevent escape, preserve the primary failure and expose cleanup failures. Do not hold database transaction resources across external calls or return unsettled promises from disposing scopes.

Explicit disposal requires runtime, compiler and `Symbol.dispose` or `Symbol.asyncDispose` support; do not force upgrades.

```typescript
await using workspace = await this.#workspaceProvider.acquire(repositoryId);
return await workspace.inspect();
```

Illustrative resource implements `AsyncDisposable`; in runtimes without support use a correct explicit cleanup strategy or scoped provider, including handling both operation and cleanup errors. The choice is case by case (GE-114).
