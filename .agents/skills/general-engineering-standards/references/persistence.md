# Persistence, Transactions and Concurrency

**Applicability:** only when the project/task involves these persistence or consistency guarantees. Reuse an existing mechanism that satisfies the requirement; do not introduce a database, repository framework, Unit of Work, Identity Map, version column or idempotency store solely because this reference exists. An immutable append-only store and a mutable aggregate repository need different capabilities.

Read-only queries and isolated nontransactional operations need not establish an aggregate transaction scope.

## GE-043 — Composable Repository Capabilities

**Applicability:** a repository boundary requires reusable lookup or write semantics.

### Requirements

Define narrow capability contracts for required or optional lookup, creation, update, append, deletion and existence where these recur. Feature-owned repositories compose only the capabilities their consumers require and add domain-specific operations.

Prohibit monolithic CRUD interfaces, generic repository implementation bases and ORM or provider types in application ports. Reuse infrastructure through composition. Separate aggregate and read-model ports when using CQRS. Apply the explicit write semantics in GE-045.

## GE-044 — Required versus Optional Lookup

### Requirements

Repositories MUST use consistent lookup semantics wherever the repository pattern is used. Names adapt to language casing.

| Operation | Behavior |
|---|---|
| `getBy...` | Return the required resource or throw resource-specific typed not-found error. |
| `findBy...` | Return the resource or canonical absence for an ordinary miss. |
| `list` | Empty collection/page on no matches; bounded/paginated where the workload warrants. |
| `exists` | False on no match. |
| `count` | Zero on no match. |

All propagate technical failures; never turn a failed database request into absence. Do not query existence then retrieve when one lookup suffices. Expose only required capabilities, not both lookup methods without a consumer requirement. Apply semantics to analogous gateways/query services where appropriate.

## GE-045 — Explicit Write Intent

**Applicability:** Defining repository write operations.

### Requirements

Repository contracts MUST distinguish these semantics:

| Operation | Contract |
|---|---|
| `create` | Insert a new resource, fail if the identity exists. |
| `update` | Modify existing resource, fail if absent; enforce concurrency policy. |
| `append` | Add an immutable append-only record. |
| `upsert` | Deliberate insert-or-update, only when required. |
| `delete` | Remove existing resource, fail if absent. |
| `deleteIfExists` | Remove if present; absence succeeds. |

Prohibit ambiguous `save` and accidental upsert semantics. Use a distinct domain soft-delete operation where the domain requires it; do not assume hard deletion. Protect checks atomically in storage, not via read-then-write checks alone. Expose no write/delete operations for immutable resources unless the domain allows them.

## GE-046 — Concurrency Policy

### Requirements

Persistence implementations SHOULD use optimistic concurrency for mutable persisted aggregates with concurrent writers. Compare the expected token atomically in storage and advance it with successful mutation. Do not overwrite concurrent changes silently. Use pessimistic locking only for identified contention or transactional requirements; never hold locks across remote or long-running operations.

An update to a missing resource MUST fail. Distinguish absence from concurrency conflict where the contract requires and evidence permits it. A zero-row conditional update does not establish the cause. Document whether a previously loaded aggregate's disappearance counts as a conflict. Retries reload state, re-evaluate invariants and account for side effects and idempotency (GE-051).

Row versions alone cannot protect cross-row invariants.

## GE-047 — Explicit Unit of Work with Tracked Concurrency

**Applicability:** a Unit of Work implements transactional aggregate persistence.

### Requirements

- Use one explicit application-layer execution boundary. Infrastructure constructs transaction-scoped repositories and tracks loaded or created aggregate instances and original persistence versions.
- Keep technical version counters out of domain and application operation parameters. Update repositories explicitly using an atomic comparison with the tracked version.
- Reject untracked or expired-scope aggregates. Advance the tracked token only after a successful write.
- Prohibit automatic dirty tracking and implicit flush. Discard the scope on rollback or commit. Keep domain revision identities separate from persistence versions.

Canonical shape:

```text
UnitOfWork.execute(operation, options?)
  begin transaction
  construct scoped repositories + identity/version trackers + collaborators
  execute operation(scope)
  verify applicable pre-commit invariants (no hidden writes)
  commit or roll back
  invalidate/dispose scope
  return only safe result after commit
```

A transaction callback may run multiple times only when the caller explicitly opts into replay (GE-051). Do not let mutable aggregates or transaction-scoped collaborators escape. Only immutable results, identifiers or other safe values may cross the lifetime boundary.

A Unit of Work is not required for every simple database access; existing transaction mechanisms may be sufficient for the task.

## GE-048 — Identity Map

**Applicability:** Aggregate repositories within a Unit of Work.

### Requirements

The Identity Map MUST maintain one canonical mutable instance per resource identity and type within the Unit of Work, including tenant or context where required. All lookup paths, including concurrent loads, return the same instance. Coordinate in-flight loads and failed-load cleanup.

Register created instances; remove or mark deleted identities and prevent stale lookups from resurrecting them. Do not use global aggregate caches. Discard the map on rollback or commit. Read-model repositories do not participate. Reuse tracker mechanics through composition. An Identity Map provides in-memory identity consistency, not database isolation or freshness; it is unnecessary outside transactional aggregate persistence.

## GE-049 — Explicit Transaction Ownership and Propagation

**Applicability:** Using a Unit of Work.

### Requirements

Applications MUST assign one explicit top-level transaction owner. No nested Units of Work, ambient propagation, automatic transaction joining or hidden writes. Wire collaborators via scoped constructor injection with the same transaction-bound connection/repositories/Identity Map. A collaborator executes business work, never starts its own transaction.

A standalone command entrypoint may wrap that collaborator in its own Unit of Work. A scope factory at the composition boundary may construct dependencies. Keep application callbacks visibly transactional.

- Do not pass an ORM transaction client into domain/application logic; expose explicit typed application ports.
- Reject use after scope expiry; propagate transactional failures. Do not catch a transactional failure and proceed as though atomicity remains guaranteed.
- No external side effects inside database transactions: no direct broker publication, email, AI/model calls, remote workflow starts, or external network calls. Do long-running/external preparation outside, validate relevant prerequisites again as needed. If reliable publication is required, use a durable outbox (GE-066), not an implicit transaction hook.
- When the adopted architecture uses scoped operations, build them with scoped constructor injection rather than ambient dependency resolution or method-parameter service locators.

## GE-050 — Transaction Isolation

### Requirements

The agent SHOULD use Serializable isolation for Unit of Work transactions. Weaker isolation requires explicit justification and demonstrated invariant protection. Ensure all participants in cross-row invariants use compatible guarantees; apply storage constraints and retain applicable optimistic concurrency checks.

Infrastructure maps supported isolation guarantees. Claim Serializable only when the runtime provides it. Address contention and serializable aborts through an explicit retry or recovery policy, not automatic downgrade.

## GE-051 — Opt-in Transaction Retries

### Requirements

Applications MUST execute a Unit of Work once by default. Allow replay only through explicit `TransactionOptions` that select a centrally maintained, validated retry policy. Keep one execution API.

- Retry only eligible serialization failures or deadlocks with confirmed rollback, subject to replay safety. Optimistic version conflicts are not automatically eligible by default. Domain, authorization and programming failures, and uncertain commit outcomes, MUST never be retried automatically.
- Create a fresh transaction, scoped collaborators, Identity Map and version tracker for each attempt. Reload state and re-evaluate invariants.
- Bound attempts and total retry budget. Apply backoff with jitter and observe deadlines and cancellation.
- Keep external side effects outside the callback, including when retries are disabled.

Document replay semantics on the port. Test the default single attempt and fresh scopes on retry.

## GE-052 — Transactional Command Idempotency

**Applicability:** externally retriable non-idempotent commands with duplicate-effect risk require durable application-level idempotency. HTTP middleware alone is insufficient. Exempt naturally idempotent operations only when their complete behavior, including secondary effects, is idempotent.

### Requirements

- Scope a unique key by tenant, operation and authenticated principal as appropriate. Authorize before returning a replay result.
- Use a canonical request fingerprint. Reject reuse with a different payload. Acquire the key atomically using a database uniqueness guarantee.
- Commit the claim, business changes and successful result together. An equivalent replay returns the original successful result. Technical or business failure MUST NOT leave a successful claim.
- Define the result schema, retention and concurrent-claim behavior. Process-local deduplication is insufficient.

Retention and external effects limit the guarantee. External effects require their own idempotency or reconciliation. Naturally idempotent operations without duplicate-effect risk do not require a generic idempotency store.

## GE-113 — Risk-based Schema and Data Migration

### Requirements

The agent MUST preserve data and deployment or consumer obligations during database changes. Use version-controlled migrations and keep applied migration history immutable. Prohibit uncontrolled production schema synchronization and destructive migrations without explicit authorization.

Choose direct migration when risk permits, or expand–migrate–contract for independent or rolling deployments. Make backfills recoverable or idempotent where practical. Validate with representative data and specify rollback or forward recovery. Remove temporary compatibility code when obligations end, but retain applied migrations. Do not assume prerelease data is disposable. Migration tooling and rollout strategy are project-specific.

## Verification matrix

When the corresponding feature exists, integration-test real storage for create conflict, missing update/delete, optional versus required lookup, stale-version writes, concurrent loads, aggregate identity consistency, atomic rollback, scope invalidation, serializable anomalies relevant to business invariants, opt-in versus default retries, idempotency crash/replay and migration integrity. A fake cannot prove database isolation or atomicity.

Use targeted tests and shared contract suites; do not add a persistence test harness to a project without persistence.
