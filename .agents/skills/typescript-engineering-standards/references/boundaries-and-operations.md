# TypeScript Failures, Event Contracts, Transport and Operations

Use with the corresponding general references: `contracts-and-failures.md`, `events.md`, `security-and-operations.md`. All architectural patterns below are conditional. Examples assume project types/interfaces; use the existing toolchain and complete the applicable contracts before deploying.

## TS-035 — Native Exceptions

### Requirements

Operation failures MUST use native `throw new SemanticError(...)` and `try/catch/finally` with `catch (error: unknown)` where applicable. Preserve causes and apply GE-035. Result/Either/Ok/Err business failure abstractions are prohibited; optional lookup absence and Zod `safeParse` for validation are permitted. Public operation failures use exceptions. Do not throw strings or arbitrary objects. Use `return await` when a local catch or cleanup MUST observe settlement (TS-073).

## TS-036 — Semantic Error Classes

### Requirements

When a shared error hierarchy is required, use shallow native `Error` subclasses with typed domain, application and infrastructure bases. Use `protected constructor` for abstract bases and `public constructor` for concrete semantic errors. Keep transport status and logging severity out of domain errors.

## TS-037 — Strongly Typed Error Metadata

### Requirements

Semantic error classes MUST provide consistent `code` and `metadata` getters and native `name`, `message`, `cause`, and `stack` properties. Metadata MUST be serializable, schema-derived or otherwise safely validated, and deeply immutable at runtime. Enforce immutability in base construction through a schema or approved mechanism; generic bounds are insufficient. Error instances are not frozen data contracts.

Illustrative base and concrete error (schemas MUST recursively freeze every metadata node):

```typescript
import { z } from "zod";

export type ErrorParameters<TMetadata extends object> = {
  readonly code: string;
  readonly message: string;
  readonly metadata: unknown;
  readonly schema: z.ZodType<TMetadata>;
  readonly cause?: unknown;
};

export abstract class ApplicationErrorBase<TMetadata extends object>
  extends Error {
  readonly #code: string;
  readonly #metadata: TMetadata;

  protected constructor(parameters: ErrorParameters<TMetadata>) {
    super(parameters.message, { cause: parameters.cause });
    this.name = new.target.name;
    this.#code = parameters.code;
    this.#metadata = parameters.schema.parse(parameters.metadata);
  }

  public get code(): string {
    return this.#code;
  }

  public get metadata(): TMetadata {
    return this.#metadata;
  }
}
```

```typescript
export abstract class DomainError<TMetadata extends object>
  extends ApplicationErrorBase<TMetadata> {
  protected constructor(parameters: ErrorParameters<TMetadata>) {
    super(parameters);
  }
}

const InsufficientFundsMetadataSchema = z.strictObject({
  accountId: BankAccountIdSchema,
  requestedMinorUnits: z.number().int().positive(),
}).readonly();

type InsufficientFundsMetadata = z.infer<
  typeof InsufficientFundsMetadataSchema
>;

export class InsufficientFundsError
  extends DomainError<InsufficientFundsMetadata> {
  public static readonly code: string = "banking.account.insufficient_funds";

  public constructor(metadata: InsufficientFundsMetadata) {
    super({
      code: InsufficientFundsError.code,
      message: "The account has insufficient funds.",
      metadata,
      schema: InsufficientFundsMetadataSchema,
    });
  }
}
```

Base schema contract MUST reject mutable/opaque or secret metadata. Error construction should not accidentally mask an intended failure through invalid metadata; keep construction typed and test it. This example uses native Error options supported by modern runtimes; respect target tooling. Map to allowlisted diagnostics/responses rather than JSON-stringifying error instances or exposing raw `cause`.

## TS-038 — Stable Codes

### Requirements

Error codes SHOULD use dot-separated lowercase snake_case semantic strings (e.g. `banking.account.insufficient_funds`). Define in owning error classes, verify uniqueness in scope, preserve published codes. No HTTP numeric codes or class-name-derived dynamic codes. See GE-038.

## TS-039 — Adapter Translation

### Requirements

At infrastructure boundaries, translate recognized operational failures into typed technology-independent errors with original `cause`. Re-throw unexpected programming failures unchanged. Use `unknown` catch types; keep provider code or type checks inside adapters or mappers. Avoid message matching, repeated wrappers and catch-log-rethrow. Do not classify a mapper invariant violation as a storage outage.

Separate persistence calls from mapping where this clarifies failure ownership.

```typescript
try {
  await this.#client.execute(request);
} catch (error: unknown) {
  if (ProviderFailureClassifier.isRateLimited(error)) {
    throw new ProviderRateLimitError({ cause: error });
  }

  throw error;
}
```

Classifier and errors represent actual provider-specific contracts, not assumed SDK codes. Any non-Error thrown by a dependency is safely classified at the appropriate boundary. Do not introduce new error types or retry semantics without need.

## TS-053 — Aggregate-owned Pending Domain Events

**Applicability:** Domain events are required.

### Requirements

When domain events are required, store immutable pending facts in native private fields. Construct facts from explicit occurrence inputs during successful transitions. Return frozen copies of arrays of immutable events. Keep infrastructure dependencies out of the domain. Restoration starts with no pending events. Retain issued-obligation evidence for pre-commit verification. Aggregates without events need no pending-event list.

## TS-054 — Explicit Recording, No Automatic Flush

**Applicability:** Transactional domain event recording applies.

### Requirements

When transactional event recording applies, explicitly call a scoped application `DomainEventRecorder` after required aggregate writes. Map selected integration events and append required outbox records explicitly. Clear pending events only after recording succeeds in the active transaction.

Before commit, verify issued obligations against recording receipts and necessary state writes. Clearing the pending list MUST NOT remove obligation evidence. The guard performs no writes or publication. Repositories MUST NOT collect events implicitly; no automatic flush. Discard scope on rollback. Use project-owned ports (GE-054).

```typescript
await context.accounts.update(account);
await context.domainEventRecorder.record(account.domainEvents);
// Recorder's explicit implementation fulfills required durable recording
// and selected integration-message obligations in the active transaction.
account.clearDomainEvents();
```

The snippet assumes the approved recorder/guard contract tracks the obligation independently of `clearDomainEvents`. The recorder MUST NOT silently publish all events; verify recording and selected outbox writes atomically. If the operation explicitly appends outbox entries itself, do not append them again in the recorder. No guard is required in a project without transactional domain events.

## TS-055 — Separate Representations

### Requirements

Internal events MUST use native immutable domain values. Integration event types MUST use strict, versioned, readonly Zod schemas. Static mappers allowlist public fields and receive generated metadata explicitly. Do not spread or serialize internal snapshots, amounts, IDs or other private fields indiscriminately. Publish only selected domain facts.

## TS-056 — CloudEvents Typed Schema Profile

**Applicability:** Integration messaging uses the selected CloudEvents profile.

### Requirements

For integration messaging, define a CloudEvents-compatible application profile with strict envelope and event-specific payload schemas (GE-056). Validate `source` as URI-reference, `dataschema` as URI, `time` as RFC3339 and extensions under the published profile. Integration attributes MUST conform to CloudEvents attribute types, not arbitrary nested objects.

The example uses a fixed producer/source and schema URI and requires some optional standard attributes. Use project schema URIs and applicable extensions such as tenant or subject.

```typescript
export const RepositoryConnectedV1EventSchema = z.strictObject({
  specversion: z.literal("1.0"),
  id: IntegrationEventIdSchema,
  source: z.literal("urn:service:repositories"),
  type: z.literal("repositories.connected.v1"),
  time: z.iso.datetime(),
  datacontenttype: z.literal("application/json"),
  dataschema: z.literal(
    "https://schemas.example.invalid/repositories/connected/v1.json",
  ),
  correlationid: CorrelationIdSchema,
  causationid: z.string().min(1),
  data: z.strictObject({
    repositoryId: RepositoryIdSchema,
    repositoryUrl: z.url(),
  }).readonly(),
}).readonly();

export type RepositoryConnectedV1Event = z.infer<
  typeof RepositoryConnectedV1EventSchema
>;
```

Use a reusable envelope/schema helper only for recurring envelope semantics; preserve strictness after extension and readonly on all nodes. This profile requires UTC datetime strings; match the project's accepted RFC3339 profile. Validation of the application profile does not establish support for all CloudEvents profiles.

Use GE-056 for profile versus generic-receiver validation. The example defines a controlled UTC timestamp and fixed URI profile; it is not a generic RFC 3339 or CloudEvents validator. Preserve the exact profile, schema-derived type, and immutable event version.

### References

- [CloudEvents 1.0.2](https://github.com/cloudevents/spec/blob/v1.0.2/cloudevents/spec.md) — adopted specification.
- [RFC 3339](https://www.rfc-editor.org/rfc/rfc3339), §5.6; [RFC 3986](https://www.rfc-editor.org/rfc/rfc3986), §§3–5 — adopted attribute syntax.

## TS-059 — Distinct Branded Event Identities

### Requirements

Event and execution identities MUST use distinct Zod-branded `DomainEventId`, `IntegrationEventId`, `CorrelationId`, `CausationId`, `CommandId`, `IdempotencyKey` and `TraceId` types where required. Preserve external, trace and key representations; not all require UUIDv7. Generate integration IDs through an application port before durable outbox insertion. Preserve `source` + `id` on retry and keep causal, correlation, event and business identities distinct.

Mappers receive identity, time and correlation explicitly. Use documented CloudEvents string extension representations.

## TS-060 — Transactional Inbox Contract

**Applicability:** Retriable consumers have non-idempotent committed effects.

### Requirements

For retriable consumers with non-idempotent effects, use a typed inbox claim in the same scope as business updates; return false for a successfully processed duplicate, not for a storage failure. Example:

```typescript
export type InboxMessageIdentity = {
  readonly consumer: ConsumerId;
  readonly source: string;
  readonly eventId: IntegrationEventId;
};

export interface InboxRepository {
  tryClaim(identity: InboxMessageIdentity): Promise<boolean>;
}
```

```typescript
await this.#unitOfWork.execute(async (context) => {
  const claimed = await context.inbox.tryClaim(Object.freeze({
    consumer: ExtractionConsumers.InitialExtraction,
    source: event.source,
    eventId: event.id,
  }));

  if (!claimed) {
    return;
  }

  await context.extractionOperations.schedule(event.data.repositoryId);
});
```

The claim implementation MUST be atomic, unique, scoped, and committed with the operation; no independent nested transaction. If scheduling is a remote workflow call, persist an appropriate durable intent/outbox instead of calling it inside the database transaction. Acknowledge after commit at messaging boundary. Naturally idempotent consumers may omit inbox with evidence (GE-060).

## TS-061 — Dedicated Handlers

**Applicability:** Integration message subscriptions exist.

### Requirements

For integration messaging, define one thin typed class per subscription in `application/handlers/<event>.handler.ts`, implementing `IntegrationEventHandler<TEvent>` with `handle(event: TEvent): Promise<void>`. Inject collaborators or Unit of Work through constructors, not the broker. Keep business behavior in domain and application operations and retain one transaction owner. Unrelated domain methods require no handlers.

## TS-062 — Explicit Subscriptions

**Applicability:** Message subscriptions are registered.

### Requirements

Subscriptions MUST be registered in feature-owned infrastructure. Use a typed schema/handler relationship, stable consumer identity, explicit delivery policy and matching event type. A generic infrastructure router is permitted; reflection or decorator discovery and central business switches are prohibited.

```typescript
export interface IntegrationEventHandler<TEvent> {
  handle(event: TEvent): Promise<void>;
}

export type EventSubscription<TEvent> = {
  readonly consumerId: ConsumerId;
  readonly eventType: string;
  readonly schema: z.ZodType<TEvent>;
  readonly handler: IntegrationEventHandler<TEvent>;
  readonly failurePolicy: MessageFailurePolicy;
};

export interface EventSubscriber {
  subscribe<TEvent>(subscription: EventSubscription<TEvent>): void;
}
```

This registration record holds live collaborators/schema objects, not a deeply frozen serialized DTO. Verify that parsed discriminant equals the configured event type; a generic parameter alone does not enforce that equality. Register in the composition root or feature-owned subscription module. Do not hardcode a broker in application contracts.

## TS-063 — Delivery Boundary

**Applicability:** Integration messages are delivered to handlers.

### Requirements

Infrastructure parses `unknown` delivery data with the subscription schema, awaits the handler and acknowledges only after committed success. Classify failures through the registered policy, report once, and durably retry, quarantine or dead-letter according to broker semantics. Preserve identity and bound the delivery budget. Handlers have no `ack()` or `reject()` methods or local retry loop.

Do not drop malformed messages or treat acknowledgment failure as business rollback.

## TS-064 — Immutable Schema Revisions

**Applicability:** Published integration event schemas exist.

### Requirements

Immutable schema versions MUST be stored separately, for example `repository-connected-v1.event.ts` and `repository-connected-v2.event.ts`. Every structural, semantic or constraint change requires a new event type version and `dataschema`. Strictly validate producers and consumers with Zod.

Retain historical schemas and transitive validators; enforce baselines and historical examples in CI. Do not edit or indirectly alter a published version. Define subscription migration and deduplication (GE-064); do not automatically publish every version.

## TS-065 — Ordering Only Where Needed

**Applicability:** Correctness requires ordered streams.

### Requirements

For ordered streams, validate stream identity and sequence metadata, allocate sequence atomically, maintain transaction-scoped checkpoints and handle gaps explicitly. Do not use JS numbers beyond safe integer range; CloudEvents Integer attributes have a separate bounded range. Use a compliant representation such as canonical decimal strings for wider sequences and compare numerically rather than lexically.

Confirm consumers receive the required sequence domain before assuming contiguous delivery. Unordered independent events need no global checkpoint machinery.

## TS-066 — Outbox Relay Implementation

**Applicability:** Atomic durable integration publication is required.

### Requirements

When atomic durable publication is required, call `OutboxRepository.append(event)` or an applicable batch capability in the active transaction. For polling, use an immutable lease containing record ID, lease token and validated event. Atomically claim with expiry, publish outside the database transaction and conditionally mark published.

Persist failure and retry state, fence stale workers, preserve event identity and handle confirmed or uncertain delivery. Bound retries and support controlled replay. CDC requires explicit justification. No exactly-once claim or automatic event flush. Database and broker libraries are project-specific.

## TS-077 — Layer-owned Mapping

### Requirements

Deterministic mapping MUST use static mapper classes. Mappers with required dependencies use instances. Consume snapshots or explicit read DTOs. Aggregates MUST NOT implement `toPersistence` or `toDto`. Validate external records and outputs and map only intended properties.

```typescript
export class BankAccountPersistenceMapper {
  private constructor() {}

  public static toPersistence(snapshot: BankAccountSnapshot): BankAccountRecord {
    return BankAccountRecordSchema.parse({
      id: snapshot.id,
      balance_minor_units: snapshot.balanceInMinorUnits,
    });
  }

  public static toSnapshot(record: BankAccountRecord): BankAccountSnapshot {
    return Object.freeze({
      id: record.id,
      balanceInMinorUnits: record.balance_minor_units,
    });
  }
}
```

The persistence record schema is assumed to validate and brand the ID and numeric fields; repository validates raw storage input before passing it. Reconstitute from the domain snapshot and enforce invariants. Mapping names describe the actual output (`toSnapshot` returns a snapshot, not an aggregate).

Do not require a separate mapper for every trivial internal assignment that is not a representation boundary.

## TS-079 — HTTP Controllers

**Applicability:** HTTP endpoints exist in the chosen architecture.

### Requirements

For HTTP endpoints in the chosen architecture, use cohesive `api/controllers/` classes with injected application contracts and thin framework entry points. Prefer native Web API `Request` and `Response` where supported. The boundary supplies verified actor and error handling; controllers parse requests, map commands or queries, invoke services, validate mapped responses and select status.

No direct repository use, transaction ownership or business logic. Next.js route handlers are a framework-required OOP exception.

```typescript
export async function POST(request: Request): Promise<Response> {
  return await bankingHttp.boundary.execute(
    request,
    (actor) => bankingHttp.controller.open(request, actor),
  );
}
```

Example wiring only; use project's framework, authentication requirements and public route composition. A CLI, package, or worker does not require HTTP architecture.

Apply GE-037 and GE-079 when defining HTTP error representations, methods, headers, status codes, caching, or API contracts. Use platform `Request`, `Response`, and URL handling according to supported runtime and framework semantics. Keep Zod-derived owned contracts and map external specifications explicitly.

### References

- [WHATWG Fetch Standard](https://fetch.spec.whatwg.org/) — normative for adopted Fetch APIs.
- [WHATWG URL Standard](https://url.spec.whatwg.org/) — normative for adopted web URL APIs.

## TS-080 — Explicit Actor

**Applicability:** Authenticated operations require a verified actor.

### Requirements

For authenticated operations, pass `command, actor` separately. Derive and validate immutable actor context at the trusted boundary. Do not use ambient `CurrentActorProvider` or user-controlled actor ID or permissions in commands. Pass access-scoped tenant explicitly where required and enforce authorization and query isolation. Background and agent actions use explicit service or delegated identity. Authorization models are project-specific (GE-081).

Apply GE-080 to OAuth and JWT boundaries, using the selected provider and maintained, version-compatible verification libraries. A typed actor, decoded token, or successful schema parse is not evidence of token authenticity.

## TS-109 — Validated Configuration Boundary

### Requirements

Only the configuration boundary MAY read `process.env`. Convert explicitly, validate with Zod, freeze recursively and inject feature-specific settings. Validate required configuration during startup; no global singleton or whole-app configuration dependency. Example:

```typescript
export const ExtractionConfigurationSchema = z.strictObject({
  timeoutMs: z.number().int().positive(),
}).readonly();

export type ExtractionConfiguration = z.infer<
  typeof ExtractionConfigurationSchema
>;
```

The loader selects the raw env fields, explicitly converts permitted string format and applies the schema; do not use `Number(process.env.X)` without validation or `z.coerce`. Config source and settings are project-specific. No secret logging.

## TS-110 — Structured Logging

### Requirements

Inject the project `Logger`. Use stable namespaced event constants for significant operational events, safe structured metadata and a human-readable message. Keep loggers out of entities and value objects. Prohibit production `console.log` debugging in application code; intentional CLI output is permitted. Preserve queryable fields rather than interpolate them into strings.

Apply GE-040/041/112 to single reporting, severity and redaction. Do not pass raw requests, domain objects or errors.

```typescript
this.#logger.info("Semantic extraction completed.", {
  event: "extraction.job.completed",
  extractionId: job.id,
  durationMs,
  recordCount,
});
```

Only include IDs/fields classified safe for the project. The logger library, backend and method signature are illustrative.

## TS-111 — Observability Context

### Requirements

Actor, tenant, transaction, idempotency, business correlation, and causation context MUST be passed explicitly. Where distributed tracing is warranted, default to OpenTelemetry and W3C Trace Context. `AsyncLocalStorage` or provider context may propagate trace, span and request diagnostics only, not actor, dependencies or active Unit of Work. Missing tracing context MUST NOT alter behavior. Instrumentation platforms are project-specific.

Apply GE-111 to W3C propagation and OpenTelemetry integration. Async context remains restricted to diagnostics; do not infer business or security context from tracing.

### References

- [W3C Trace Context Level 1](https://www.w3.org/TR/trace-context-1/) and [OpenTelemetry specifications](https://opentelemetry.io/docs/specs/) — adopted propagation and instrumentation contracts.

## TS-112 — Diagnostic Safety

### Requirements

Diagnostic call sites MUST select safe, relevant fields explicitly. Central redaction is secondary protection. Do not spread requests, configuration, tokens, messages, prompts, snapshots or causes. Validate and allowlist exported error details and sanitize cause and stack chains. Use synthetic test secrets. Never hardcode credentials. Follow classification and retention requirements.

## Verification

Test supported error contracts, code uniqueness where relevant, causes and redaction, schema validation and immutable version integrity, event recording guard, Inbox/Outbox atomicity and delivery lifecycle only when those patterns exist. Test that actor/tenant trust boundaries cannot be bypassed and telemetry does not alter business outcomes. No integration infrastructure introduced solely for adherence to these examples.
