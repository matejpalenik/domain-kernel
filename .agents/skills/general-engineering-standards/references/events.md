# Domain Events and Distributed Messaging

**Applicability:** do not create event infrastructure for every mutation. Domain events are warranted by meaningful business facts or existing event-driven requirements. Integration events exist only when other contexts/systems need published facts. A Transactional Outbox is required only when reliable publication MUST be atomic with database writes (or use an approved equivalent).

Transactional Inbox applies only to actual retriable message consumption. Local notifications, simple synchronous operations and single-process utilities do not automatically need a broker, outbox, inbox, event sourcing, CDC or stream checkpoints.

## GE-053 — Domain Event Ownership

**Applicability:** Emitting domain events.

### Requirements

Implementations MUST have the aggregate record immutable past-tense business facts during applicable state transitions. Validate before mutation. Callers MUST NOT reconstruct or omit required facts. Failed transitions and restoration MUST NOT emit creation or successful-operation events. Keep domain events separate from snapshots and prohibit direct infrastructure publication by the domain.

Internal events do not require an event bus; not every mutation produces an event.

## GE-054 — Explicit Recording and Pre-commit Guard

**Applicability:** Transactional domain event recording applies.

### Requirements

Applications MUST record events explicitly in the application operation through a transaction-scoped recorder. Repositories MUST NOT collect or publish events implicitly; the Unit of Work MUST NOT flush them automatically.

Persist required obligations with the corresponding aggregate writes. Map selected integration messages and persist required outbox records in the same transaction. Acknowledge pending events only after successful recording inside the transaction. Discard the scope on rollback.

**Mandatory guard:** before commit, reject unrecorded event obligations without issuing hidden writes. Do not merely inspect a list that callers can arbitrarily clear. Design a scope-bound record of issued event IDs and recorded obligations (or equivalent verifiable receipt); clearing pending delivery state MUST NOT erase the guard's evidence.

Track applicable aggregates/operations even when a caller omits recording; fail when an event's required state write or recording obligation has not been satisfied. Retain tracking for the scope even across identity deletion. Ensure the recorder verifies required records/outbox writes within the same transaction. Define guard behavior for no-publication events, multiple updates, and rollback.

This guard does not imply automatic dirty tracking, an event store, or persisting every internal notification forever.

## GE-055 — Distinct Domain and Integration Contracts

**Applicability:** Publishing integration events.

### Requirements

Applications MUST separate domain-owned immutable facts from application-owned versioned serializable integration schemas. Map selected facts explicitly, allowlist payloads, validate and freeze them. External consumers MUST NOT depend on the internal representation. One domain fact may generate several distinct public messages. Use an outbox where publication MUST be atomic and durable.

## GE-056 — CloudEvents Integration Envelope

### Requirements

Applications SHOULD use CNCF CloudEvents 1.0 for integration events, not internal domain events. Define a controlled application profile and validate its envelope, typed payload and extension attributes.

Required core attributes: `specversion`, `id`, `source`, `type`. The profile may require `time`, `datacontenttype`, version-specific `dataschema`, and declare `subject`, `correlationid`, `causationid` and `tenantid` where applicable. Use correct URI-reference, URI and RFC3339 semantics. Define extension meanings and CloudEvents-compatible names and types. Reject undeclared fields under the strict published profile. Version event `type` and `dataschema`, not `specversion`.

Validate full conformance, not field names alone.

CloudEvents implementations MUST conform to the adopted specification, including required attributes, allowed types, attribute names, and the selected event format or binding. Use the compatible 1.0 revision; the published 1.0.2 specification retains wire `specversion` value `1.0`.

A strict application profile defines the accepted contract of a particular event consumer or producer. Generic CloudEvents receivers that support arbitrary events MUST follow the specification's rules for optional and extension attributes; do not apply the application profile as a claim of generic CloudEvents conformance. Preserve profile-specific schema versioning and rejection of undeclared application fields under GE-064 and GE-076.

### References

- [CloudEvents 1.0.2](https://github.com/cloudevents/spec/blob/v1.0.2/cloudevents/spec.md) — normative when adopted; preferred under this rule.
- [CloudEvents JSON Event Format 1.0.2](https://github.com/cloudevents/spec/blob/v1.0.2/cloudevents/formats/json-format.md) — normative when adopted.

## GE-059 — Event Identity, Cause and Correlation

### Requirements

Implementations MUST distinguish domain event, integration event, command, idempotency, correlation, causation and telemetry trace identities.

Generate integration event identity separately before durable insertion (UUIDv7 default). Preserve originating domain event identity as causal metadata; propagate explicit correlation and the appropriate immediate cause. Define causal reference types or namespaces for commands and events. Distinguish occurrence time from publication time.

Preserve CloudEvents `source` + `id` across publication attempts and redelivery. Each distinct public message, including a different contract version, receives its own identity. Deduplicate by consumer identity, `source` and `id`, not by timestamp or business event type. Trace IDs MUST NOT serve as event IDs or idempotency keys.

## GE-060 — Transactional Inbox

### Requirements

Applications SHOULD use a transactional inbox for retriable integration consumers unless their complete behavior is demonstrably idempotent.

Atomically claim stable consumer identity, CloudEvents `source` and `id` with a durable uniqueness guarantee. Commit the claim and transactional business effects together; roll both back on failure. Handle concurrent claims. Acknowledge only after commit; a previously committed duplicate can be acknowledged without re-execution. Inbox repositories MUST NOT hide execution or retry.

Define retention and replay policy. Deduplication covers committed local effects within the retention window, not exactly-once external effects or distinct messages representing the same fact. Non-message code does not require an inbox.

## GE-061 — Dedicated Subscription Handlers

**Applicability:** Consuming integration events.

### Requirements

Applications SHOULD use one dedicated thin handler per subscription, named for the event/operation, with a consistent typed handler contract and entry method. Place in application handlers. Keep broker registration/delivery concerns in infrastructure; business logic belongs in domain/application collaborators.

A handler can own the single explicit Unit of Work for inbox and work, or delegate to the operation that owns it; never nest Units of Work. Stable consumer identity per subscription. Separate handlers may consume the same event independently.

## GE-062 — Explicit Subscription Registration

**Applicability:** Registering message handlers.

### Requirements

Applications MUST register each feature's subscriptions explicitly at infrastructure/composition boundaries with stable consumer identity, supported event type/version, validation schema, typed handler, and delivery policy. Ensure schema and event type agree. No decorator/reflection discovery or central feature-specific hardcoded business switch. Generic routing inside messaging infrastructure is permitted. Preserve subscription lifecycle and broker-specific guarantees.

Do not couple producers to consumers.

## GE-063 — Infrastructure Owns Delivery Lifecycle

### Requirements

Implementations MUST keep acknowledgement, rejection, retry/redelivery, visibility timeout, and dead-letter handling at infrastructure execution boundaries. Application handlers receive validated events and propagate failures. Ack only after committed success (including a valid duplicate skip).

Classify failure through explicit subscription policy: malformed/unsupported messages quarantine or dead-letter; eligible transient failures may be redelivered; permanent business rejection disposition is operation-specific; exhausted budget is durable terminal failure. Unexpected errors MUST NOT be silently lost or retried unboundedly. Preserve original identity, report failures at designated boundary, support observable controlled replay.

Avoid retry amplification across SDK, database, broker and application layers. Broker semantics vary; do not mark a message acknowledged if durable disposition failed. The policy does not mandate a broker or particular retry count.

## GE-064 — Immutable Published Event Schemas

### Requirements

Producers and consumers MUST keep published integration event schemas immutable. Each structural, semantic or validation change, including an added optional field, requires a new event type version and immutable `dataschema` reference. Producers and consumers validate strictly.

Version transitive schema dependencies. Retain historical definitions for supported replay; enforce immutability in CI through baselines, digests or contract tests. External editorial changes alone do not require a new version. Keep event contract versions separate from CloudEvents specification versions, e.g. `repositories.connected.v1` → `repositories.connected.v2`.

When an interoperable asynchronous API description is required, prefer AsyncAPI in a supported revision. Preserve a single authoritative event schema and GE-064 versioning; do not generate documentation or introduce a new schema authority solely for this rule.

Plan subscriptions, compatibility, cutover and business-level deduplication when two versions represent the same fact. Separate message IDs alone do not prevent duplicate business effects. Do not modify historical schemas to pass validation.

### References

- [AsyncAPI specification](https://www.asyncapi.com/docs/reference/specification/latest) — preferred for required asynchronous API descriptions; use the supported revision.

## GE-065 — Ordering Only when Required

### Requirements

Consumers SHOULD assume unordered delivery. When correctness requires ordered stream transitions, assign explicit stream identity and monotonic sequence atomically with event production. Commit protected consumer checkpoints with corresponding business changes. Partition by stream identity where supported; global ordering is not the default.

Detect gaps and implement durable recovery or reconciliation. Contiguous sequences require the complete relevant stream or an explicit filtered-stream protocol; selective subscriptions otherwise observe legitimate gaps. Choose a CloudEvents-compatible sequence encoding, using a canonical string if necessary for range. UUIDv7 and timestamps do not establish causal order. Ordering complements inbox deduplication.

Unordered consumers may reconcile against authoritative state; independent notifications require no checkpoint infrastructure.

## GE-066 — Transactional Outbox and Relay

**Applicability:** committed database changes MUST reliably produce integration messages.

### Requirements

Persist versioned integration messages in an outbox in the same transaction. The committed record is the durable handoff; network publication inside the transaction is prohibited. Polling is the default relay. Use CDC only when throughput, latency or operational requirements justify it.

For polling, atomically claim records using expiring leases/fencing tokens in short transactions, publish outside DB transaction, then conditionally mark published using the lease token. Use bounded retry policy, backoff, terminal durable failure and controlled replay. Preserve event identity on every attempt.

Handle lease expiration, stale workers and crash after broker confirmation before status update: duplicate publication can occur. Batch claiming/retention are workload-specific. For CDC, durable offsets advance only after confirmed delivery, with recovery and database-specific operational controls. Neither promises exactly-once publication. Consumers MUST account for duplicates (GE-060).

Do not use the outbox as an implicit flush of all domain events.

## Verification and official contract references

Test atomic business/event persistence, pre-commit rejection when event recording is omitted, no events on failed transitions/restoration, mapper data minimization, immutable version baselines, duplicate delivery, claim rollback, ack after commit, retries and dead-letter policy, stale leases and replay identity, gap recovery where ordered. Only test patterns actually in the project.

- CloudEvents specification and primer: https://github.com/cloudevents/spec/tree/v1.0.2/cloudevents (use the project's pinned supported release; check extension and binding rules).
- RFC 9562 UUIDs: https://www.rfc-editor.org/rfc/rfc9562.html
