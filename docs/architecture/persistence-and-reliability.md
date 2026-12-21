# Persistence, Reliability and Extension Points

[Architecture overview](../../ARCHITECTURE.md) · [Contract index](README.md)

<a id="11-storage-reliability-and-extension-points"></a>

Domain Kernel manages persistent model state, evidence provenance and publication history without requiring applications to adopt a particular infrastructure architecture.

The SDK provides default storage implementations and typed extension points for applications that need alternative persistence, source acquisition or processing capabilities.

## 1. State and Persistence

SQLite is the default state store, allowing applications to use Domain Kernel without provisioning a separate database.

Applications can also use PostgreSQL through the optional `postgres` extra and explicit database configuration.

Persistent state includes:

- Projects, models, definitions and source identities.
- Discovery runs, review cases and decisions.
- Candidates, publications and version history.
- Audit records, idempotency outcomes and recovery checkpoints.

The database schema is internal to the SDK. Applications should interact with persisted models through the public API and published bundles rather than querying internal tables.

The [PostgreSQL parity suite](../../tests/integration/shared/infrastructure/test_postgresql.py) requires a disposable database connection for live verification.

### Persistence implementation

Repositories expose asynchronous methods implemented using SQLAlchemy's typed ORM and expression APIs.

ORM records, sessions, queries and database-error translation remain within the infrastructure layer. Repositories return detached domain values or typed application results, never ORM records or lazy-loading relationships.

Domain code uses the Python standard library and remains independent of persistence frameworks.

Database-specific SQL is permitted only where a narrow infrastructure requirement justifies it and the behaviour is covered by tests.

| Database | Implementation |
|---|---|
| SQLite | SQLAlchemy asyncio and `aiosqlite`, installed by default. |
| PostgreSQL | Psycopg's asynchronous SQLAlchemy dialect, available through the `postgres` extra. |

Dependencies follow the repository's seven-day dependency cooldown.

Asynchronous access does not remove SQLite's locking limitations. Its asynchronous driver uses a thread per connection, so simultaneous database operations must remain bounded.

Both implementations must preserve database constraints and compare-and-swap guarantees.

See [SQLAlchemy's asynchronous programming guidance](https://docs.sqlalchemy.org/en/21/orm/extensions/asyncio.html) for session isolation and preventing implicit I/O.

### Operation-scoped resources

Each persistence operation acquires its own resource context.

`UnitOfWorkFactory` is a synchronous factory that returns an asynchronous context manager. Entering the context acquires an operation-local session and its bound adapters without starting the business transaction.

The composition boundary retrieves collaborators from the typed repository bundle and injects them individually into the application service.

```mermaid
flowchart TB
    Operation["SDK operation"] --> Scope["Operation resource context"]

    Scope --> Session["Operation-local session"]
    Session --> Repositories["Bound repositories"]
    Session --> Audit["Audit and idempotency adapters"]
    Session --> Transaction["Transaction manager"]

    Repositories --> Service["Application service"]
    Audit --> Service
    Transaction --> Service

    Service --> Domain["Pure domain policies"]
```

Collaborators participating in an operation share the same session. Concurrent operations never share sessions or session-bound service instances.

Application services manage business transactions through the injected `TransactionManager.begin()` asynchronous context manager.

Successful exit commits once. Exceptions before commit trigger rollback and propagate to the caller.

Repositories do not commit independently. The outer resource context closes resources rather than deciding transaction outcomes.

An already active transaction must be rejected rather than silently joined or replaced with a savepoint.

All returned results must be materialized before releasing the session. Blocking storage and parser operations use bounded offloading outside database transactions.

See [components and ownership](components-and-ownership.md#internal-architecture) for dependency injection and layering requirements.

## 2. Database Initialization and Resource Ownership

### Database initialization

A workspace is the durable state selected by a client. One database can contain many projects and their models, sources, reviews, discovery runs and publications. Clients open projects and models by name. There is no public `Workspace` handle. Host stores and original files have separate lifecycles.

Constructing `Client()` performs no database I/O. Initialization creates the catalog and its version metadata without creating business records, audit events or retained derivatives.

| Database configuration | Initialization behaviour |
|---|---|
| Omitted in Python or TOML | The first ordinary database operation can create `.domain-kernel/state.sqlite3` below the captured base directory. Inspection never creates it. |
| Explicit `SQLite()` or TOML database selection | Call `await client.initialize_database()` for an eligible new location, even when the path equals the default. |
| Explicit PostgreSQL configuration | The experimental adapter retains operator-managed creation and schema setup. The two local SQLite maintenance operations raise `UnsupportedCapabilityError`. |

An operator can prepare a location once and let other clients reuse the same settings. Supplying a database in a configuration copy also selects explicit setup. Once a client has opened, initialized or successfully inspected a workspace, ordinary access through that client refuses to recreate it after removal. Check the original location before explicitly initializing a replacement.

```python
from domain_kernel import Client, ClientConfiguration, SQLite

settings = ClientConfiguration(database=SQLite(path="catalog/projects.sqlite3"))
operator = Client(config=settings)
report = await operator.inspect_database()
if report.status == "uninitialized":
    await operator.initialize_database()
elif report.status != "ready":
    raise RuntimeError(report.recovery_guidance)

projects = await Client(config=settings).list_projects()
```

Initialization checks an existing database before requesting write access. For a new or empty location, SQLite serializes competing initializers with `BEGIN IMMEDIATE`. The winner rechecks eligibility and commits the catalog, file marker and versions together. A second initializer verifies the completed generation. No path silently migrates, repairs, resets or selects a fallback database.

### Inspect a SQLite workspace

[`Client.inspect_database()`](../../src/domain_kernel/client.py) returns a detached [`DatabaseInspection`](../../src/domain_kernel/diagnostics.py) for one read-only snapshot. It stops at the first blocker. A successful inspection checks the exact catalog and manifest, SQLite integrity and foreign keys, and every registered payload. It does not contact inference providers or verify external files.

| Status | What the caller can do |
|---|---|
| `ready` | Read the recognized generation, schema and family versions. Open the selected projects normally. |
| `uninitialized` | Check the selected location. Initialize it only if a new database is intended. |
| `incompatible` | Preserve the original. Check the indicated versions, family and safe record identifier. Follow the recovery guidance below. |
| `unavailable` | Check access, lock contention and journal state. Retry a busy connection after the competing operation finishes. |

Ordinary operations and initialization raise `DatabaseCompatibilityError` on refusal. Its `inspection` contains the findings. The code `database_busy` is retryable. A stored identifier outside the SDK identifier format is represented by a digest. Diagnostics omit arbitrary persisted text, SQL, file paths and credentials.

WS-1 uses local SQLite rollback journals. [SQLite can create WAL companions during read-only access](https://www.sqlite.org/wal.html#read_only_databases). The SDK refuses WAL or ambiguous recovery state with `database_snapshot_required` when it cannot guarantee a safe view. Keep the database and all journal files together. Quiesce writers and use a consistent, separately prepared SQLite snapshot in rollback journal mode. Do not delete sidecars, open a live file as immutable, or copy just the main file. A missing companion can hide committed work.

A missing or zero-byte main file with a rollback journal may contain recoverable work. [SQLite entry](../../src/domain_kernel/shared/infrastructure/persistence/sqlite_entry.py) allows a bounded wait for an active first initializer to finish. If the combination persists, preserve the files and use the snapshot procedure above. A zero-byte file without companions remains eligible for initialization.

The check includes the configured path and the target of a symbolic link. Multiple hard links to a database or links to companions require a separate snapshot because the SDK cannot identify every possible journal. Every nonempty file must have a complete header and exactly the declared pages. The [size check](../../src/domain_kernel/shared/infrastructure/persistence/sqlite_compatibility.py) compares the file length with the locked page inventory. Otherwise a later write could overwrite additional bytes even when SQLite reports valid contents. An empty catalog must also pass the integrity and marker checks before setup.

The database can change after preparation. At transaction entry a read-only connection checks the journal mode and holds a read lock until the operation obtains its own lock. A deferred read must touch the database to acquire that lock. A writer uses `BEGIN IMMEDIATE`. If another writer needs to finish, the SDK releases the temporary reader before waiting. A recognized SQLite busy error at commit is retryable after rollback. For an unknown outcome follow [transaction recovery](#uncertain-transaction-outcomes).

### WS-1 recognition and writes

The [SQLite manifest](../../src/domain_kernel/shared/infrastructure/persistence/workspace_format.py) binds WS-1 to schema 16, the [mapped tables and indexes](../../src/domain_kernel/shared/infrastructure/persistence/schema_metadata.py) and the SQLite-only `dk_record_format` table. The `DKWS` application ID identifies the file type. Only `dk_schema` owns the relational revision. An application ID by itself grants no permission to initialize or write.

A trigger and an index can share a name in SQLite. Reject duplicate application object names before comparing catalog definitions so enumeration order cannot hide an extra object.

Each registered family owns its nested options and decisions. For example, a discovery run containing an obsolete `coverage_strategy` cannot be interpreted by dropping the option. [Stored record checks](../../src/domain_kernel/shared/infrastructure/persistence/stored_records.py) use the existing closed codecs. The canonical SDK codec restores the expected type and compares the re-encoded bytes. Source manifests and reference packs use their own readers.

[Row checks](../../src/domain_kernel/shared/infrastructure/persistence/record_key.py) compare the decoded scope, identifiers, versions and related keys with the columns used for retrieval. A decision identifies the inspected case version and its receipt identifies the successor. A candidate pins the associated review. A retained statement or normalized capture must reproduce its revision digest. An exported artifact must match its audit event scope, store, digest and provider version. Row-only values such as an ingestion idempotency key cannot be reconstructed from the payload.

Original WS-1 projection receipts predate assessment hashes and RDF manifests.
The [historical reader](../../src/domain_kernel/shared/domain/codecs/historical_projection.py)
checks their original bytes, graph role tag and obligations without rewriting the workspace.
The audit history returns `None` for the unavailable assessment hash and manifest.
New managed exports require an assessment and every new RDF graph requires its manifest.

[Related records](../../src/domain_kernel/shared/infrastructure/persistence/workspace_links.py) must agree within the same snapshot. Definition and case lookups check the latest immutable version. Case filters must match the case's discovery run and reconciliation. A model's [baseline and dependencies](../../src/domain_kernel/modeling/infrastructure/registered_pins.py) must match the selected releases, including their content hashes.

An ingestion receipt requires the exact registered revision, including its original acquisition details. The profile and receipt must agree on processing even when the source bytes match. With no citations the profile alone must reproduce the normalized evidence digest. This distinguishes unreadable content from an empty document. Overlapping selections can share a capture and its copy intent. At least one completed ingestion in the same project must identify each receipt.

The [outcome checks](../../src/domain_kernel/shared/infrastructure/persistence/outcome_links.py) reconstruct the original request where the workspace contains the inputs. A manual proposal uses the creation actor and the initial case. A review decision uses the actor, inspected case and decision. For an initial statement or normalized source, the inputs are the ingestion actor, assigned names, format and revision digest.

A [review decision](../../src/domain_kernel/review/infrastructure/decision_links.py) requires exactly one successful `DECIDE_REVIEW` event. The actor, reason, time, decision digest and ordered definition effects must agree. Each top-level decision has one completed request and two audited case versions. Its operation binds the entire receipt, including the workspace revision. For older receipts the SDK reconstructs the revision from [committed events](../../src/domain_kernel/review/infrastructure/decision_audit.py) in model order. A successful approval advances that count even if the SDK cannot read the earlier case. When the preceding decision itself cannot be verified, the SDK refuses dependent historical receipts. A separate case with a directly bound receipt can still be read.

For example, if an approval event is marked as a proposal, the SDK refuses the affected case and its history. [Independent cases](../../tests/integration/review/test_decision_ownership.py) with their own valid receipts remain readable in the same model. SQLite inspection and guarded writes still check every decision.

In a coordinated review, the parent receipt names the member decisions in reservation order. Each member has its own event under that parent and shares the parent's actor, time and workspace revision. Rejecting a plan can return an existing case to the pending queue. The [release check](../../tests/integration/review/test_decision_ownership.py) compares the audited reservation with its immediate ungrouped successor, even if a reviewer subsequently approved that case. No member decision belongs to the release itself. Reads of the released case, including an empty history, still require its rejecting parent.

The [extraction mapper](../../src/domain_kernel/discovery/infrastructure/persistence/mappers/extraction_draft_mapper.py) reconstructs the reserved intent from the draft or batch header. The draft ID, run, interpretation context, ordered source revisions, prompt and processing fingerprint must match. The SDK checks the reservation [at completion and on reads, including replay](../../tests/integration/discovery/test_proposal_extraction.py). Each proposal must identify the same processing as the draft. A batched draft needs all declared batches in order. New standalone and consolidated results bind the complete logical draft to the operation, including proposals stored separately.

Earlier standalone operations stored only an aggregate processing fingerprint. Two [source reads](../../tests/integration/sources/test_exact_capture_access.py) can span a change in processing. To recover the original inputs, the SDK checks each revision against its retained citations independently. It tries the latest and earliest matching inventories first. For mixed histories the [historical reader](../../src/domain_kernel/discovery/infrastructure/persistence/legacy_extraction.py) limits additional comparisons to 128 MiB of canonical input per draft. This bounds comparison work under the writer lock. It does not bound the total memory or time required to inspect a workspace.

If those comparisons cannot finish within the limit, inspection returns `unavailable` with `database_verification_limit`. Initialization, replay and writes stop. A valid older workspace can encounter this limit. Preserve the original and verify the request and captures on a private copy with the producing SDK. A completed comparison that identifies a mismatch returns `database_record`.

The [discovery checks](../../src/domain_kernel/discovery/infrastructure/persistence/run_links.py) match a run to its creation request using the actor, ordered source revisions, instructions, override and schema options. The existing v23 retry forms remain valid for compatible records. A continuation must match its parent and prompt. A later resume cannot replace the original request.

Each [source checkpoint](../../tests/integration/discovery/test_checkpoint_integrity.py) that names a draft must identify the completed extraction for that source revision and originating run. A continuation can reuse a parent's unchanged source and draft pair. Even with one source, the per-source request distinguishes its draft from the consolidated result. The selected v23 draft and alignment share a key derived from the run, ordered source drafts and any prior consolidation under repair. Single reads, lists and retries check these links as well as inspection and guarded writes.

A partial result keeps the latest aligned subset. For example, if A and B have been aligned and C has been extracted, a failed three-source alignment leaves the A+B result available. Returning only A would lose completed work. The SDK checks the actual intermediate operations, without enumerating possible source subsets. During interruption one alignment can be waiting for its checkpoint. An extraction that used that alignment's draft as its prior result establishes that the checkpoint already advanced.

An earlier WS-1 writer could record a retryable `database_busy` failure when SQLite committed the alignment but a reader blocked the next checkpoint. This exception applies only to older results that lack a draft digest in the operation. Inspection preserves the stored failure. A resume can then select the verified pair.

For each such pair in the repair chain, the [recovery check](../../src/domain_kernel/discovery/infrastructure/persistence/run_links.py) verifies the original extraction and alignment requests, ordered sources and both payload digests in the alignment event. These checks also apply if a callback interrupts the retry and after the SDK selects the repaired draft.

[Publication checks](../../src/domain_kernel/shared/infrastructure/persistence/publication_links.py) bind the preparation to its recorded actor, validator, outcome and audit digest. A retry of a blocked preparation remains blocked even after another preparation succeeds. A published version retains the approved preparation, actor and reason.

The [source service](../../src/domain_kernel/sources/application/service.py) checks caller-supplied values that offline inspection cannot reconstruct. A file retry must agree with the source, requested digest, processing options and retention destination. Compare processing with the recorded parser, so a replay needs no new parsing. A revision can reuse bytes originally acquired through a different path. Check the original location on creation and before resuming an interrupted copy. Verify the starting actor before resuming external work and recheck the reservation when committing. Refuse mismatched recovery even if the destination already contains the artifact.

The [operation mapper](../../src/domain_kernel/shared/infrastructure/persistence/mappers/operation_mapper.py) distinguishes new completions by the private `@1` suffix on `dk_operation.result_kind`. The version column holds a SHA-256 digest, a slash and the original resource version, empty when absent. The digest covers the project, model, operation, retry key, request hash and exact result. The request hash alone cannot tell two preparations by one actor apart. A file capture also [binds its receipt and profile](../../src/domain_kernel/sources/application/capture_identity.py). A new copy's opaque starting event ID binds the reserved subject and all alias keys before any external write.

SQLite and PostgreSQL read both completion representations. The table definitions and serialized record families are unchanged. Keep all writers and readers on the updated SDK when using new completions. Older readers cannot interpret the new private result tags. The SDK preserves original untagged results and earlier copy events without backfilling them. For those rows, the stored facts may be insufficient to distinguish exchanges between otherwise identical requests. If ownership is uncertain, preserve the original and reconcile it with independent records on a copy. These checks detect inconsistent storage and do not authenticate a rewritten database.

Ordinary reads verify the schema and family declarations, then decode the records they use. SQLite enforces query-only access for these transactions. A project list can therefore succeed while an unrelated discovery run needs recovery. Use explicit inspection to check every family.

Before any business write, the [transaction owner](../../src/domain_kernel/shared/infrastructure/persistence/sqlalchemy_transaction.py) reserves the SQLite writer and checks the actual transaction snapshot. It checks the current catalog, family declarations, SQLite quick check, foreign keys and serialized records even for a write to an unrelated project. A prior inspection cannot authorize a write. Each client remembers up to 4,096 successful decodes by family, version, SHA-256 content digest and a digest of all checked row coordinates and companion records. Every write still streams the current payloads. Moving unchanged bytes to a different subject forces validation again. Explicit inspection always decodes all records.

### Recover an unsupported alpha workspace

1. Stop writers and preserve the original database, associated journal files, host-managed originals and any exported artifacts. Keep the producing SDK version and configuration with the recovery record.
2. Make a separate private, consistent copy using the storage owner's procedures. Do all recovery work on the copy. Never edit version markers, drop unknown fields or reinitialize the original.
3. Use the SDK that wrote the records, or a verified compatible historical reader. For the historical v23 selector combination, see the [reader at 794dd04b](https://github.com/matejpalenik/domain-kernel/commit/794dd04b3a5a84cf22a63cea87a53168c6c925dc). Schema 14 alone cannot identify the correct reader. If no compatible reader is available, retain the original and seek operator assistance.
4. Open the copied projects and models with that reader. Export available published versions and verify them with the same SDK. Retain the exported bytes as historical artifacts. An export does not reconstruct the editable workspace. Wire 2.0 carries no obligation to read wire 1.0.

The new SDK can identify an incompatible record in the exact schema-14 catalog for diagnosis. Even a decodable alpha file remains unsupported. There is no automatic conversion to WS-1.

### Maintain the compatibility manifest

The SDK package release, relational revision, workspace generation, record-family revision, codec envelope, portable bundle wire format and published model version evolve independently. WS-1 is a pre-release candidate until independent qualification of the v1.0 build.

- Register every independently stored payload with its table, column, safe identity source, applicable row coordinates, allowed roots and reader. Test well-formed bytes moved between rows on a warmed client and a fresh client. Include tagged text and optional variants. Review the [inventory test and retained bytes](../../tests/unit/shared/infrastructure/test_workspace_format.py) when changing a binding.
- For a nested field, change the owning family when its reader would lose meaning or reject previously supported bytes. Exercise the real encoder, decoder and public get, list and write paths. An optional default alone cannot prove compatibility. Preserve historical fixtures unchanged.
- Update the required catalog and reserve the next schema revision for relational changes. Keep PostgreSQL setup separate. Add positive and negative [two-client checks](../../tests/integration/sdk/test_database_compatibility.py) and [initialization checks](../../tests/integration/shared/infrastructure/test_sqlite_schema.py).
- Coordinate new provenance, review disposition and discovery receipt records in #79, #80 and #84. Requalify all families before freezing WS-1. Backup, restoration and subsequent-build reopening belong to #78.

### Reviewed attribution in WS-1

The definition, review case and lifecycle plan records embed their typed
support values. The codec omits absent optional fields to preserve earlier
records. A child selector now binds the relevant owner, role, field,
decision input, endpoint or guard. Earlier digests cannot establish those
bindings. SQLite schema 16 persists a minimum authorization policy,
versioned grant fingerprints and a content hash for version paging.
`definition`, `extraction_intent`, `extraction_result`, `review_receipt`
and `validation_report` use revision 2. `discovery_run` uses revision 3.
`review_case`, `decision`, `candidate`, `candidate_review`, `publication`
and `bundle` use revision 4.
These families can carry terminal outcome history, case judgments,
decision digests or nested review actions. The codec keeps the stored
`Accept` and `Reject` names for `AcceptChanges` and `RejectChanges`.
Even a pre-release file without a selected child
can carry the older family declarations. Both adapters refuse those older
workspaces before writes. Preserve the original and use the producing SDK
on a copy for historical inspection. Re-establish supported assertions in
a fresh workspace. Never relabel an old selector as reviewed.

The [record reader](../../src/domain_kernel/shared/infrastructure/persistence/stored_records.py)
checks the project, model, ID and revision against the definition row.
The same coordinates participate in write verification and its cache.
A payload copied between rows fails even when both byte sequences were
previously verified. See the [two-client checks](../../tests/integration/sdk/test_database_compatibility.py).

### Evidence commitments in WS-1

SQLite requires version 2 of `source_ingestion` and `copy_intent` in
schema 16. PostgreSQL uses its own [schema version 18](../../src/domain_kernel/shared/infrastructure/persistence/schema_version.py).
Both adapters reject earlier workspace formats. Preserve the old workspace
and ingest the sources into a fresh one. There is no in-place conversion.

The [capture checks](../../tests/integration/sources/test_exact_capture_access.py)
require a digest for parsed file evidence. [Original-copy recovery](../../tests/integration/sources/test_source_ingestion.py)
preserves the commitment even after the input disappears. New publications use wire 2.0 only.

### Release ordering

SQLite serializes publication with `BEGIN IMMEDIATE`. PostgreSQL takes a
row lock on the scoped model even before its first release. A separate
read-committed query after lock acquisition observes the latest local
version in publication order. The transaction verifies the inspected base
and current grant, then records the version, audit and keyed outcome
together. The local policy and grant locks order concurrent administrative
changes. Artifact delivery runs separately after publication.

### Resource ownership

Resources are released by the component that owns them.

| Resource | Owner |
|---|---|
| SDK-created database connections and sessions | Domain Kernel |
| SDK-created readers and operation task resources | Domain Kernel |
| Caller-provided gateways and transports | Host application |
| Database selection and credentials | Host application |

Default SQLAlchemy engines use `NullPool` and remain operation-scoped. The SDK awaits session closure and engine disposal on every exit.

PostgreSQL read-only operations use `REPEATABLE READ`. A [concurrent commit](../../tests/integration/shared/infrastructure/test_postgresql.py) between the audit and decision queries becomes visible on the next operation. Write transactions retain their existing isolation level. PostgreSQL does not acquire the SQLite file checks or workspace maintenance operations.

The internal PostgreSQL adapter can borrow an engine in lifecycle tests. It closes each operation session and leaves the borrowed pool open. Client applications configure the database through settings.

SDK-owned resources are released on success, failure and cancellation. The SDK does not retain client-owned pools, executors or background work requiring an undisclosed shutdown operation.

No public client open or close lifecycle is required.

Public API and domain imports remain free of database-driver and ORM imports, even when baseline persistence dependencies are installed.

Resource cleanup does not establish that an interrupted transaction was rolled back. Uncertain outcomes follow the recovery contract described below.

## 3. Evidence, Files and Artifact Storage

Domain Kernel separates acquiring a source, retaining its evidence and storing generated artifacts.

An application may read documents from SharePoint while writing published models to an S3 bucket. These operations have different permissions, credentials and retention requirements.

Source readers acquire approved inputs from filesystems, S3 or SharePoint. Artifact stores write outputs to configured filesystem or S3 destinations.

Reference-pack catalogs use registered readers. Input and output credentials remain independently configurable.

### Retention policies

Retaining a domain model does not require retaining every document used to create it.

| Data | Retention policy |
|---|---|
| Original documents | Not retained automatically. Explicit verified copying is supported. |
| Extracted content | Independently configurable and disabled by default. |
| Evidence excerpts | Independently configurable and disabled by default. |
| Attributed statements | Persisted as explicit versioned captures. |
| Adopted ontology resources | Original bytes and semantic pins retained in the portable model or reference pack. |
| Definitions, citations, decisions and publications | Persisted to preserve model integrity and history. |

Disabling document retention does not prevent the SDK from persisting derived business definitions or evidence metadata.

When the original document or extracted content has not been retained, evidence inspection must recover the exact recorded revision through an approved reader or parsed-source resolver.

Missing or changed content produces an explicit failure. A newer document cannot substitute for the evidence behind an earlier interpretation.

See [sources and evidence](sources-and-evidence.md) for source identities, capture verification and evidence retrieval.

### Retain an original document

Applications can explicitly copy an ingested file revision to a configured artifact store.

```python
from domain_kernel import CopyTo

original_copy = await project.copy_source_original(
    revision=components.revision,
    destination=CopyTo(store="artifacts"),
)

print(original_copy.verified_hash.value)
print(original_copy.artifact.store)
print(original_copy.artifact.key)
```

Alternatively, request original retention during ingestion using `retain_original=CopyTo(store=...)`.

Both operations use the same destination configuration.

The SDK verifies that the copied bytes match the exact original source revision. Provider-native copy operations must establish equivalent integrity guarantees.

Copying an original does not create another source revision or automatically retain extracted content and evidence excerpts.

Only file-based sources have original documents to copy. Attributed statements and host-parsed captures follow their own retention contracts.

### Artifact immutability

An artifact destination cannot be overwritten with different content.

Reusing an existing destination must satisfy the applicable content and metadata identity requirements.

Publication and artifact delivery are separate operations. If exporting a published bundle fails, the model remains published.

See [bundles and interoperability](bundles-and-interoperability.md) for export and artifact metadata contracts.

## 4. Resource Limits and Data Security

Document processing must remain bounded, particularly when the SDK is embedded in an application that also serves other requests.

The default limits are defined in [client configuration](../../src/domain_kernel/configuration.py).

| Resource | Default limit |
|---|---:|
| Raw source size | 64 MiB |
| Concurrent source processing | 2 sources |
| Expanded content | 256 MiB |
| Document pages | 1,000 |
| Selected files per batch | 1,000 |
| Listing entries per batch, including filtered entries | 10,000 |
| Descendant folder depth | 32 levels |
| Batch enumeration time | 60 seconds |

Inputs exceeding configured limits fail explicitly rather than spilling into temporary files.

These limits protect individual processing operations. They do not establish the total memory consumption or throughput of an application.

Reading a remote document still transfers its bytes into the host process. Disabling retention does not prevent the document from being present in memory during processing.

The host remains responsible for deployment location, process isolation, memory and swap configuration, crash dumps and inference-provider data handling.

## 5. Transactions and Concurrent Operations

Several users or workers may operate on the same model simultaneously.

Domain Kernel combines database transactions, optimistic concurrency, idempotency and persisted recovery checkpoints to preserve the consistency of these operations.

| Mechanism | Guarantee |
|---|---|
| Scoped idempotency | The same operation, key, scope and canonical request replay the recorded outcome. Changed requests conflict. |
| Persisted checkpoints | Discovery progress and failures survive worker restarts. |
| Leases and fencing | An expired worker cannot advance an owned checkpoint after another worker takes ownership. |
| Expected revisions | Stale workspace or review-case changes cannot overwrite newer work. |
| Immutable publications | An existing model version cannot be replaced with different content. |

### Transaction boundaries

Related business changes must commit together.

Accepting a review decision may update definitions, resolve mappings, append audit records and advance the workspace revision. These effects belong to the same transaction, together with the applicable idempotency outcome.

Repositories must not commit individual effects independently.

External operations remain outside database transactions. Downloading a document, parsing its contents or waiting for an inference response should not hold database locks open.

Publication preparation follows the same principle:

```mermaid
sequenceDiagram
    participant App as Application service
    participant DB as State store
    participant Validation as Validation providers

    App->>DB: Capture relevant state and revisions
    DB-->>App: Inspected snapshot

    App->>Validation: Compile and evaluate candidate
    Validation-->>App: Validation results

    App->>DB: Begin transaction and recheck revisions

    alt Inspected state remains current
        App->>DB: Persist publication, audit and replay outcome
        App->>DB: Commit
    else State has changed
        App->>DB: Rollback
        DB-->>App: Stale-state failure
    end
```

Both ready and blocked publication preparations are persisted.

A blocked preparation commits its complete snapshot, audit outcome and idempotency record before `prepare_publication()` raises `PublicationBlockedError`.

This allows the application to inspect the recorded blockers without losing the preparation through exception-driven rollback.

Publication revalidates the stored snapshot and atomically records its release authorization, immutable bundle, audit event and idempotency outcome.

### Uncertain transaction outcomes

Cancellation or a lost commit acknowledgement does not prove that a transaction was rolled back.

For example, a database may commit a review decision immediately before the application loses its connection. The caller cannot safely assume that submitting the same decision again constitutes new work.

The SDK retains resource ownership through transaction cleanup. The caller recovers the uncertain outcome through the original durable operation identity.

See [review and publication](review-and-publication.md) for preparation, release authorization and stale-state requirements.

## 6. Idempotency and Recovery

Idempotency distinguishes a retry of an existing operation from a request to perform new work.

This distinction matters in applications where workers can restart, requests can time out and users can submit an action more than once.

### Invocation identity

Where supported, `idempotency_key` is optional.

When omitted, the SDK generates a fresh opaque internal key at the command boundary and retains it throughout internal retries and persisted checkpoints.

The generated key does not modify the caller's input or derive from document hashes, names or request content.

Two separate unkeyed calls represent separate invocation intents. Running discovery twice against the same evidence may therefore create two discovery runs.

Existing resource uniqueness, immutable artifact identities, version checks and review guards still apply.

### Strategy invocations and recorded evidence

A discovery run pins intent and policy. Each execution of the selected
strategy has a fresh invocation ID, reader, cursor registry and witness
namespace. A logical request belongs to that execution. Each SDK-managed
dispatch or possible dispatch gets its own attempt identity. Retry,
review and repair within the invocation keep its evidence namespace.

The current `advance_discovery` lease fences ownership independently of
these identities. Its holder can renew the lease without changing the
namespace. The [reader](../../src/domain_kernel/discovery/application/services/read_evidence_service.py)
checks the owner, token, scope, request hash and expiry before loading and
after retrieval. All read transactions close before delivery. Parsing and
host resolution run outside them. Final local deadline checks and quota
updates run on the owning event loop without suspension. A later write
still needs its own fenced transaction.

Strategy return, cancellation, deadline expiry and lease loss end live
access. Closing rejects new work before draining outstanding loads.
For a non-final seal, this includes the lease checks on both sides of
retrieval. Only final validation can start after live access closes.
If a caller cancels an individual read or seal, the SDK cancels and drains
its work even if a resolver clears its own cancellation. The read still
counts as admitted. It delivers no bytes or witnesses, and a cancelled
seal returns no receipt.
The SDK never persists cursors or reader state. A strategy running in the
same Python process must be trusted to respect the interface.

An SDK request owner can freeze the offered witnesses before dispatch.
At strategy return the SDK closes access before validating the final
references. It checks whole entries, exact half-open Unicode ranges or
one-based typed cells. Version 2 of the sealed record uses the capture's
typed cell encoding for comparison and hashing. Equivalent timestamps
normalize to the same UTC instant. Recovery rejects earlier records.
Record roles require an ordered anchor, source and target from one
witness and compatible structural scope. A prose role may cross inference
windows within a single line. It cannot cross lines. A worker scans each cited
passage once for all structural roles and preserves the original claim order.

The [seal](../../src/domain_kernel/discovery/application/services/seal_evidence_service.py)
binds at most 4,096 references in 4 MiB to the result digest, invocation,
manifest, request and attempt when applicable, intent, strategy, context
and pins. It keeps only cited witness mappings, coordinates, roles and
digests. A trusted parent must retain the binding separately from the
payload under the applicable retention policy. The controlled
[recovery checks](../../tests/integration/discovery/evidence_reader/test_sealed_recovery.py)
reopen that pair without reading evidence or calling a strategy. They
require current authority and matching pins. Missing or changed records
stop recovery. The seal grants no admission or publication rights.

The receipt codec is available to future journal and proposal owners.
The current reader adds no journal table and does not change automatic
discovery recovery.

### Retry an existing operation

For retries across requests or workers, the host must generate and persist a request identity before the first attempt.

```python
run = await model.discover(
    sources=source_revisions,
    idempotency_key=request_id,
)
```

If the operation must be retried, supply the same request ID, canonical inputs and actor.

Generating a different key for every retry prevents the SDK from associating the retry with the earlier operation.

Once the discovery run ID is known, use `get_discovery_run()` to retrieve it or `resume_discovery()` to continue eligible failed, partially failed or cancelled work.

Resumption continues the recorded run and its checkpoints rather than creating a replacement run.

Remote provider calls are not guaranteed to execute exactly once.

### Start new work

| Situation | Required behaviour |
|---|---|
| Retry the same operation after a lost response | Reuse the original key and request. |
| Change the operation's inputs or intended effects | Omit the key or supply a new one. |
| Resubmit an existing change plan | Preserve the stable plan ID used as its default operation key. |
| Retry a generated manifest-child operation | Reuse its recorded child key. |
| Capture a new folder selection | Create a new manifest rather than implicitly resuming an earlier selection. |
| Prepare a publication after resolving blockers | Omit the previous key or supply a new one. |
| Publish after the inspected preparation becomes stale | Prepare and inspect a new publication before authorizing release. |

Replaying a preparation key returns its original ready snapshot or raises `PublicationBlockedError` carrying the original blocked snapshot, even if the workspace has subsequently changed.

See [host integration](host-integration.md) for applying these contracts across requests, workers and notebook sessions.

<a id="durable-action-audit"></a>

## 7. Audit Durable Actions

Applications need to distinguish who proposed a model change, who reviewed it and who authorized its release.

Domain Kernel preserves these distinctions through attributed audit records.

### Actor attribution

Every durable SDK business action requires a non-blank, keyword-only `actor` supplied and verified by the host.

This includes:

- Project and model creation.
- Source creation, revision ingestion, folder-manifest capture and profiling.
- Original-document copying, discovery and reconciliation.
- Proposal submission and review.
- Saved compilation and validation.
- Publication preparation, publication and exports.

Pure builders, previews, reads, serialization and in-memory projections do not create business audit entries.

Reads also do not perform derivative-retention writes. Ingestion, profiling and discovery own those writes under their supplied actor.

Recording an actor identifies the attribution supplied by the application. It does not independently authenticate that person or establish their authority.

### Audit records

Each immutable audit record captures the relevant operation context.

| Field | Purpose |
|---|---|
| Event ID | Identify the audit event. |
| Project and model scope | Identify the affected resources. |
| Typed action and outcome | Describe what happened and its result. |
| Actor and SDK timestamp | Preserve attribution and timing. |
| Reason | Retain the explanation supplied with the decision or plan, where applicable. |
| Before and after references | Identify exact affected revisions or content hashes. |
| Parent event | Connect nested and grouped operations. |

Resource references must identify retained revisions, exact creation metadata or content hashes rather than resolving to mutable latest state.

Routine creation operations do not require invented explanation text.

### Audit coordinated changes

A change plan may contain several related effects involving different definitions, attributes, keys and mappings.

Submission records the exact plan and its submitter. Subsequent review records the reviewer and the accepted or rejected outcome.

Grouping existing cases preserves their original submission attribution.

Parent and member decisions, together with the corresponding definition revisions, provide the detailed change history. Audit records link to those effects rather than applying them again.

A plan can therefore be inspected as a whole or through the history of an individual affected definition.

Operations outside plans, such as model creation, remain independently audited.

### Audit consistency and retries

Business state, corresponding audit records and idempotency outcomes commit within the same transaction.

Corrections append new history rather than modifying previous records.

Matching retries do not create duplicate business events.

Actor attribution participates in request identity. Changing the actor under the same idempotency key produces a conflict. Submitted plan IDs also bind their original submitter.

Blocked preparations record their blocked outcome before raising an error.

Work that fails before committing any state creates no successful business event. Persisted discovery failures and checkpoints retain their actual outcomes and attribution.

Nested operations inherit the initiating actor and parent event.

When a worker executes an operation, the host explicitly supplies its verified user or service identity. Resumption records the actor performing the resumption while preserving the original run attribution.

Statement speakers, recorders and confirmers remain distinct attribution roles. If the statement recorder is omitted, it defaults to the actor performing ingestion.

### Audit external artifact writes

An external artifact store cannot participate in the same transaction as the SDK's database.

Copy and export operations therefore record an attributed write intent before performing external I/O.

```mermaid
sequenceDiagram
    participant SDK as Domain Kernel
    participant DB as State store
    participant Store as Artifact store

    SDK->>DB: Persist attributed write intent
    DB-->>SDK: Recorded operation

    SDK->>Store: Write expected artifact

    alt Confirmed outcome
        Store-->>SDK: Write result
        SDK->>DB: Record completion or failure
    else Uncertain outcome
        SDK->>Store: Verify destination and expected content
        SDK->>DB: Complete the original operation
    end
```

Completion and failure records preserve the exact destination and applicable content hash.

Recovery verifies uncertain writes before completing the original operation, avoiding duplicate successful audit events.

No database transaction remains open across the external write. A failed export does not roll back an earlier publication.

### Inspect audit history

`project.get_audit_history()` returns events within the project.

`model.get_audit_history()` returns events scoped to the selected model.

Both operations return bounded pages and perform no writes.

The portable published bundle preserves semantic provenance, review decisions and release authorization. The broader operational audit remains in the producer's state store.

## 8. Extension Points

Domain Kernel uses typed interfaces to isolate infrastructure and optional processing capabilities from the domain model.

Applications can supply implementations appropriate to their environment without introducing provider-specific dependencies into core domain records.

| Contract | Responsibility |
|---|---|
| `ModelGateway` | Provide caller-selected inference capabilities and transport. |
| `SourceReader` | Acquire content from approved source locations. |
| `ParsedSourceResolver` | Recover exact host-parsed source captures. |
| `ArtifactStore` | Persist exported artifacts and retained originals. |
| Parser, matcher, validator and exporter ports | Implement supported processing and validation capabilities. |
| `NotebookRenderer` | Render loaded SDK snapshots for inspection. |

### Register application integrations

`ClientIntegrations` supplies readers, parsed sources, format parsers, original and artifact stores, validators and experimental matching through `Client(integrations=...)`. The SDK owns `UnitOfWorkFactory`, transactions, repositories and adapter composition.

A `ParsedSourceProvider(name=..., resolver=...)` associates a stable provider name with a caller-owned resolver.

`ParsedSourceOrigin.provider` refers to that configured name.

The client and its existing project and model handles reuse the registered integrations.

These interfaces represent declared integration contracts rather than an unrestricted plugin registry.

### Adapter requirements

Returning correctly typed data is not sufficient for a conforming adapter.

For example, a custom source reader must preserve exact source identity and revision guarantees. A persistence adapter must preserve transaction, uniqueness and concurrency guarantees. A projection adapter must preserve supported meanings and report unsupported semantics.

Custom implementations must satisfy the applicable contracts for:

- Identity and scope.
- Exact revisions and content integrity.
- Resource limits.
- Persistence and transaction behaviour.
- Capability availability.
- Error handling and recovery.

Optional capabilities must be available when explicitly selected. Missing required validators or unsupported capabilities must fail rather than silently weakening validation.

See [workspace and configuration](workspace-and-configuration.md) for integration configuration and [components and ownership](components-and-ownership.md) for dependency direction.

## 9. Security Boundaries

Domain Kernel processes potentially untrusted documents, extracted text, semantic resources and generated interpretations.

Its library-level protections address the integrity of this processing and the resulting domain models.

| Protection | Purpose |
|---|---|
| Configured reader roots and prefixes | Restrict source acquisition to approved locations. |
| Explicit ontology resource resolution | Prevent implicit retrieval of external semantic resources. |
| Redacted diagnostics | Avoid exposing secrets through error messages. |
| Escaped notebook HTML | Prevent untrusted content from being interpreted as executable markup. |
| Resource limits | Bound individual processing operations. |
| Explicit capability failures | Prevent unsupported required validation from being silently disabled. |

These controls complement the security mechanisms implemented by the host.

The application remains responsible for authentication, authorization, credential handling, data-access policies, deployment isolation and inference-provider data handling.

Domain Kernel protects the integrity of its model lifecycle and processing contracts. It does not replace the security architecture of the application that embeds it.

See [SECURITY.md](../../SECURITY.md) for vulnerability reporting and supply-chain security, and [guarantees and verification](guarantees-and-verification.md) for the limits of the SDK's guarantees.
