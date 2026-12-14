# Exceptions, Execution Scopes and Persistence

Use this reference for actual I/O, failure translation, resource ownership or execution lifecycle changes. When repositories, Unit of Work, idempotency, domain events, Inbox/Outbox or distributed consistency are in scope, read the corresponding general references before implementation. This file supplies Python mechanics, not an independent transaction or messaging architecture.

## PY-18 — Native Exception Chaining

### Requirements

Operation failures MUST use native semantic exception classes with stable namespaced codes, messages, safe and deeply immutable typed metadata, and native stack and cause. Apply the single reporting boundary defined by GE-035 through GE-041. Translate recognized operational provider errors using `raise NewError(...) from error`; no custom constructor cause parameter to replace Python's native `__cause__`/`__context__`.

Propagate unchanged caught errors with bare `raise` (not `raise error`); do not add redundant catch/rethrow blocks. Catch specific expected operational errors. Catch `Exception` at the appropriate execution boundary only where handling/reporting/recovery is meaningful; no bare `except:` or indiscriminate `BaseException` catches.

Narrow lifecycle cases that MUST clean up on cancellation/shutdown may catch and re-raise appropriately, but never swallow these signals. Use `raise ... from None` only with explicit justification; preserve diagnostics and never leak causes to callers/logs indiscriminately. Treat unexpected programming failures as failures, not ordinary domain outcomes.

```python
class PostgresRepository:
    async def create(self, record: RepositoryRecord) -> None:
        try:
            await self._database.insert(record)
        except DatabaseConnectionError as error:
            raise PersistenceUnavailableError() from error
```

The provider exception and translated error are illustrative; actual adapter code MUST classify real provider errors, including conflicts/uncertain commit, correctly. Do not log at this translation boundary just to rethrow.

## PY-19 — Native Context Managers, Explicit Replay

### Requirements

Synchronous and asynchronous resource scopes SHOULD use `with` and `async with`, respectively, including database connections/transactions where appropriate, locks, files and streams. Explicit `try/finally` where it provides clearer required cleanup. Callback-based execution is appropriate when operation replay or other execution semantics require it.

Prefer context manager ports using `AbstractContextManager[T]` / `AbstractAsyncContextManager[T]`; a synchronous factory returning an async context manager is not itself an async function. Implement native protocol methods or framework- or language-required context manager callbacks.

Ensure acquisition failures clean up partially acquired resources, exit failures preserve the original failure appropriately, and cancellation does not silently suppress cleanup or escape scope guarantees. Exit is invoked on normal/exceptional exit after successful entry; it does not prove cleanup succeeds. Do not implicitly suppress failures from `__exit__`/`__aexit__`.

```python
from contextlib import AbstractAsyncContextManager
from typing import Final, Protocol


class WorkspaceProvider(Protocol):
    def acquire(
        self,
        repository_id: RepositoryId,
    ) -> AbstractAsyncContextManager[Workspace]: ...


class RepositoryInspectionService:
    def __init__(self, provider: WorkspaceProvider) -> None:
        self._provider: Final = provider

    async def inspect(self, repository_id: RepositoryId) -> RepositoryInspection:
        async with self._provider.acquire(repository_id) as workspace:
            return await workspace.inspect()
```

The result MUST be independent of the released workspace. Do not return an open resource or a lazy cursor that depends on a closed scope.

## Conditional Unit of Work implementation (GE-043–052)

When the project actually adopts transactional aggregate persistence, use the general guarantees: one top-level application transaction owner, explicit scoped repositories/collaborators and tracked original versions, atomic optimistic checks, scope Identity Map, explicit create/update/delete semantics, no automatic dirty tracking or implicit flush, no ambient joining/nested Unit of Work, no external side effects inside the database transaction.

Serializable isolation is the default when implementing the adopted UoW; deviations are justified by actual correctness requirements. Use a typed application context with scoped constructor-injected collaborators, not an ORM transaction client or a service locator. Reject use after scope expiry. No aggregate or live scoped dependency escapes the scope.

Read-only projections do not participate in aggregate Identity Maps.

Python's idiomatic context scope is a language-specific realization of the general execution shape (GE-047/049). Infrastructure opens the transaction, constructs scope-bound dependencies, verifies mandatory pre-commit obligations, commits on success/rolls back on failure, and invalidates/disposes the scope. On successful exit only, immutable results or identifiers may leave the scope.

When event recording is part of the task, app operations record explicitly; the pre-commit guard rejects unrecorded issued obligations rather than automatically flushing events. Domain/integration events remain separate; durable publication/idempotency use the general same-transaction guarantees when needed.

```python
from contextlib import AbstractAsyncContextManager
from typing import Final, Protocol


class BankAccountUnitOfWork(Protocol):
    def transaction(self) -> AbstractAsyncContextManager[BankAccountScope]: ...


class BankAccountCommandService:
    def __init__(self, unit_of_work: BankAccountUnitOfWork) -> None:
        self._unit_of_work: Final = unit_of_work

    async def withdraw(self, command: WithdrawFundsCommand) -> None:
        async with self._unit_of_work.transaction() as scope:
            await scope.withdrawal.execute(command)
```

`scope.withdrawal` is a prewired, narrowly typed collaborator with transaction-scoped repository/recorder constructor dependencies; it MUST NOT start another transaction. The fragment isolates transaction mechanics and assumes authorization and any required command context are handled explicitly as specified by GE-080/052; it is not a complete withdrawal implementation. Do not use a generic resolve API on the scope.

**Replay behavior:** a context manager cannot replay the body of a `with` block. Default execution is exactly one attempt. When replay is required, use one underlying transaction mechanism with a centrally maintained, explicitly opted-in replay executor accepting a typed replayable operation, rather than creating duplicate incompatible transaction semantics or hiding retries inside `__aexit__`.

The caller MUST opt into the agreed `TransactionOptions`/retry policy. Retry only recognized serialization/deadlock failures with confirmed rollback, fresh scope/reload/re-evaluation per attempt, bounded backoff/jitter/deadline/cancellation. Never retry uncertain commit, ordinary optimistic conflicts by default, authorization/business/programming failures or external effects. Do not add a replay API if no operation needs replay.

GE-051 remains the authority for safety and tests.

For persistence, use explicit named mappers and validated persistence contracts to reconstruct domain-owned immutable snapshots (GE-078). Do not use an ORM entity as a rich aggregate, pass technical version tokens through domain state, or allow auto-flush to replace explicit write intent.

Test the actual adopted database's isolation, rollback, event guard and concurrency behavior; do not infer them from context-manager syntax.

## PY-22 — Workload-driven Synchronous/asynchronous Interfaces

### Requirements

Pure domain behavior, pure mappers and validators, and synchronous computation MUST remain synchronous. I/O ports and application services follow the project's runtime and workload. Use native `async def` / `await` in asynchronous paths; do not introduce async for style or duplicate synchronous and async APIs without identified requirement.

Never directly execute blocking I/O on an event loop; use a compatible async library or isolate blocking work via an appropriate mechanism. CPU-intensive work requires workload-appropriate isolation, not merely an async declaration. Do not call `asyncio.run()` inside app/domain operations; loop creation belongs at the entrypoint/lifecycle boundary. Preserve native cancellation, task lifetime and cleanup.

Concurrency, threading, multiprocessing, structured task groups, batching and fan-out are case-specific (GE-069); no universal concurrency policy. Respect actual framework/worker runtimes, including their required lifecycle entrypoints. Durable workflows need durable cancellation/reconciliation semantics (GE-074), not just cancellation of a local task.

## PY-41 — Materialization, Streaming and Iteration Contracts

### Requirements

Collection and iteration interfaces MUST communicate their execution and materialization contracts. Prefer materialized immutable tuples for small bounded results and repeatable snapshots. Use `Sequence[T]` for sequence inputs, `Iterable[T]` where a general iterable is sufficient, `Iterator[T]` for lazy single-pass synchronous processing and `AsyncIterator[T]` for lazy asynchronous processing. Use streaming, bounded batching or pagination for large/unbounded results as required.

Method names such as `list_files` and `stream_files` distinguish materialized and lazy contracts; never implement both solely for convention. Avoid unnecessary materialization of unbounded collections and unnecessary generators for trivial bounded ones. Do not assume iterators are repeatable or rely on truthiness for emptiness.

```python
from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager
from typing import Protocol


class SourceFileRepository(Protocol):
    def stream_files(
        self,
        repository_id: RepositoryId,
    ) -> AbstractAsyncContextManager[AsyncIterator[SourceFile]]: ...
```

```python
async with self._repository.stream_files(repository_id) as files:
    async for file in files:
        await self._analyzer.analyze(file)
```

This resource-owning stream port makes cursor lifetime explicit even on early termination. A plain `AsyncIterator[T]` can be sufficient for a stream without scoped resources, or with another clearly documented close protocol. Implement cleanup on break/cancellation/errors; where a generator owns resources, use `close`/`aclose`, `contextlib.closing`/`aclosing` or an explicit context where appropriate rather than relying on garbage collection.

Keep external network/analysis work outside database transactions when applying GE-049; choose a safe batching/streaming design that does not retain transaction-bound mutable entities across work. Do not hold a transactional scope open for expensive external processing.

## Verification

For execution and persistence changes, verify runtime failures, acquisition/cleanup, early stream exit, cancellation, rollback, stale-scope rejection, known versus unknown provider failures, and explicit opt-in replay where applicable. Check all general transactional, event, idempotency and migration guarantees for adopted patterns. Report unavailable infrastructure tests rather than claiming syntax checks establish behavior.
