# Contracts, Failures and Transport

Apply to data and behavioral boundaries, errors, validation, mapping and API code. An API/controller/error hierarchy is introduced only when warranted by the task/project; a simple utility need not create application layers.

## GE-021 — Behavioral versus Data Contracts

### Requirements

Behavioral interfaces MUST remain distinct from data contracts (values, records, and variants) and rich domain objects. Use idiomatic language mechanisms. Do not introduce an interface solely because an object type exists or duplicate schema-derived types.

## GE-023 — Stable Explicit Contracts

### Requirements

Field, method parameter, and return contracts MUST use descriptive types and language-appropriate annotations, particularly at architectural boundaries. Prefer local inference where reliable; do not trade safety or stable public contracts for terseness. TypeScript specifics in TS-023.

## GE-024 — Type-Safety Exceptions

### Requirements

Implementations MUST NOT use assertions, unchecked casts or suppression merely to silence errors. Validate untrusted data and narrow types; use compiler verification when possible. Narrow documented exceptions require independently established correctness, unavoidable tool or library limitations and local scope. Test type guards and validators. Annotations alone do not establish runtime validity.

## GE-035 — Single Exception-based Failure Model

### Requirements

Implementations MUST use native exceptions and typed errors for operation failures. Prohibit authored Result/Either/Ok/Err failure abstractions in business and application code. Adapt outcome-based standard-library, validation and third-party APIs at their boundaries; ordinary predicates and optional absence are not failures.

Catch exceptions only to handle, translate or recover from a failure, or at an execution boundary. Preserve causes. Do not throw non-error values, suppress failures or use exceptions for normal control flow. Document expected exceptions and test failure behavior.

## GE-036 — Semantic Exception Hierarchy

**Applicability:** A shared error model is required.

### Requirements

Use a shallow hierarchy rooted in the native error type, with domain, application and infrastructure categories as appropriate. Define semantic errors for distinct failure conditions. Each concrete application-defined error has a stable code and typed context. Shared bases are independent of frameworks, protocols and databases. Avoid incidental error classes and deep generic hierarchies.

Preserve native programming errors where appropriate (GE-039). Category names are project-specific.

## GE-037 — Standard Error Contract

### Requirements

Application-defined semantic errors MUST provide:

- Consistent type and name.
- Stable machine-readable code.
- Diagnostic message.
- Typed, deeply immutable, serializable metadata.
- Native cause and stack, where supported.

Construct or validate metadata without mutable aliases, secrets or unnecessary personal data. Use redacted diagnostic projections and allowlisted external responses; never serialize raw errors or causes. Error classes MUST NOT encode HTTP status or logging severity. Native stack and cause are diagnostic information, not immutable data contracts.

For an HTTP API that requires a new structured error response contract, prefer Problem Details (RFC 9457). Preserve the internal semantic exception hierarchy and stable error codes; map errors to the HTTP representation at the transport boundary. An allowlisted extension MAY carry the stable application error code. Preserve supported response contracts until migration is authorized. Problem Details implementations MUST follow RFC 9457, including the treatment of unrecognized extensions by clients and the prohibition on exposing sensitive diagnostic information.

### Examples

Illustrative HTTP 409 Problem Details response (`Content-Type: application/problem+json`). The type URI and application code are examples; the internal exception remains transport-independent.

```json
{
  "type": "https://example.com/problems/insufficient-funds",
  "title": "Insufficient funds",
  "status": 409,
  "code": "banking.account.insufficient_funds"
}
```

### References

- [RFC 9457](https://www.rfc-editor.org/rfc/rfc9457), §§3–5 — preferred for new structured HTTP error contracts; normative when adopted.

## GE-038 — Error Code Namespacing

### Requirements

Error codes SHOULD use dot-separated lowercase snake_case semantic segments, e.g. `banking.account.insufficient_funds`, `persistence.concurrency_conflict`. Define codes in their owning error type, maintain global uniqueness within the application, and treat published codes as stable independently of class names. Do not encode HTTP status or architectural layer into business codes. Prefix grouping may support diagnostics, not replace typed business error handling.

Verify uniqueness where practical.

## GE-039 — Exception Translation

### Requirements

Adapters MUST translate recognized third-party operational failures into the technology-independent errors required by their owning port. Preserve the cause. Prefer stable provider codes or types to message matching.

Do not repeatedly wrap exceptions, log on translation alone or infer a domain failure from an unclassified provider error. Propagate unexpected programming errors unchanged; handle unknown thrown values safely at the execution boundary. Map transport responses at the API boundary. Classify transaction failures accurately, including uncertain commit outcomes.

## GE-040 — Report Failures Once

### Requirements

Failures MUST be reported once at the designated handling boundary: HTTP, job, message, CLI, tool, or the component responsible for recovery. Do not catch, log and rethrow failures or report the same terminal error repeatedly. Preserve contextual diagnostic information and correlation.

Retry attempt metrics/events and intentional operational logs are allowed; avoid counting each intermediate failure as a terminal incident. Entities and value objects MUST NOT depend on loggers.

## GE-041 — Severity by Operational Impact

### Requirements

Severity classification SHOULD be centralized and based on operational impact rather than architectural error type.

| Severity | Meaning |
|---|---|
| TRACE | Fine-grained execution. |
| DEBUG | Diagnostics or recovered transient failure. |
| INFO | Normal operation or expected business outcome. |
| WARN | Degradation or an unexpected recoverable condition. |
| ERROR | Unexpected operation failure. |
| FATAL | The process cannot safely continue. |

The handling boundary determines impact; domain errors do not declare severity. Match existing telemetry level names and behavior.

## GE-075 — Single Source of Truth for Runtime Contracts

### Requirements

Projects MUST define one authoritative schema for each serializable contract and validation boundary. Derive static types where supported.

Validate applicable API input and output, integration messages, persistence records, provider responses, configuration, commands, queries and identifiers. Trusted internal types, validated rich domain factory inputs, interfaces, transaction contexts and algorithm types require no redundant schema. Runtime schemas complement domain invariants. Follow the language-specific schema rules.

Where a portable JSON Schema contract or HTTP API description is required, prefer JSON Schema and OpenAPI respectively, using the supported dialect or specification revision. Preserve a single authoritative contract source: derive external descriptions from the owned schema where practical, or implement an externally governed contract without duplicating its authority. Verify runtime constraints not representable in the published schema. Do not introduce API documentation or a schema generation pipeline solely to comply with this rule.

### References

- [JSON Schema](https://json-schema.org/specification) — preferred for portable JSON schemas; adopted dialect governs validation.
- [OpenAPI Specification](https://spec.openapis.org/) — preferred for required HTTP API descriptions; use the supported revision.

## GE-076 — Strict Validation and Intentional Conversions

### Requirements

Strict untrusted boundaries MUST reject incorrectly typed values and unknown fields, subject to approved external interoperability contracts. Specify permitted conversions and defaults. Validate both representations where necessary and distinguish input and output types.

Prohibit broad implicit coercion, silent fallback and lossy normalization. Preserve secrets, code and tokens without trimming. Parse query, path and environment strings explicitly rather than by truthiness. Apply GE-064 to published event schemas.

JSON interchange MUST conform to RFC 8259. Reject non-finite numeric literals in JSON and avoid encodings or duplicate member names that undermine interoperable parsing. Preserve required numeric precision; define the permitted representation for large integers or exact decimals. Use UTF-8 for interoperable JSON exchange.

Use the selected URI or URI-reference contract under RFC 3986 where applicable; web-platform URL processing may instead follow the WHATWG URL Standard. Interoperable Internet timestamps SHOULD use an explicitly defined RFC 3339 profile. State supported offsets, precision, and leap-second handling when they affect interoperability. Preserve local dates, schedules, durations, and established wire formats according to their own contracts.

When an adopted protocol requires tolerance of unknown optional extensions, validate the supported fields and follow that protocol at its external boundary. Strict owned data contracts and strict application profiles remain authoritative within their scope. In particular, an RFC 9457 client MUST ignore unrecognized problem-detail extensions.

### References

- [RFC 8259](https://www.rfc-editor.org/rfc/rfc8259), §§4, 6, 8.1 — normative for JSON interchange.
- [RFC 3986](https://www.rfc-editor.org/rfc/rfc3986), §§3–5 — normative for applicable URI and URI-reference contracts.
- [RFC 3339](https://www.rfc-editor.org/rfc/rfc3339), §5.6 — preferred for Internet timestamp profiles; conform when adopted.
- [RFC 9457](https://www.rfc-editor.org/rfc/rfc9457), §3.2 — normative for Problem Details clients.

## GE-077 — Layer-owned Explicit Mapping

### Requirements

Implementations MUST assign explicit named mapping responsibilities when representations cross boundaries. Use the approved language idiom.

- API: requests to commands or queries; read models to responses.
- Application: domain events to integration contracts.
- Infrastructure: persistence or provider records to and from domain state and application contracts.

Keep deterministic mappings stateless; inject only required dependencies. Prohibit reflection-based mapping, unchecked spreading of rich domain objects and domain methods coupled to transport or persistence DTOs. Intrinsic value conversions are permitted. Snapshots belong to the domain (GE-078). Validate and freeze serializable outputs. Introduce a mapping framework only for a defined requirement.

## GE-079 — Dedicated HTTP Controllers

**Applicability:** HTTP endpoints in a feature-first application.

### Requirements

Use cohesive controllers with constructor injection; framework entry points delegate. The HTTP boundary owns verified authentication context, error reporting and translation, and request lifecycle. Controllers validate requests, map contracts and construct responses. Controllers MUST NOT access repositories directly, own transactions or implement business logic. Prefer framework-neutral transport types where practical.

Respect existing transport architecture and framework entry points.

HTTP request methods, response status codes, headers, conditional requests, and representations MUST respect RFC 9110 where applicable. When implementing HTTP caching, apply RFC 9111. Use RFC 9457 as specified by GE-037 for structured error responses; a protocol-conforming transport does not require adopting controllers or a new architecture.

### References

- [RFC 9110](https://www.rfc-editor.org/rfc/rfc9110), §§8–15 — normative for applicable HTTP semantics.
- [RFC 9111](https://www.rfc-editor.org/rfc/rfc9111), §§3–5 — normative for applicable HTTP caching.

## GE-080 — Explicit Security Context

**Applicability:** Operations require a verified actor.

### Requirements

Derive immutable actor context at a trusted execution boundary. Pass it explicitly to application services, separately from user commands or queries. User-supplied payload fields cannot establish authentication. Authorize resource operations in the application and applicable domain policies. For multi-tenant systems, enforce tenant isolation through authorization and storage.

Background and agent operations require authorized service identity or delegation. Keep raw tokens out of domain entities. Do not use ambient actor context for business decisions. A typed actor alone does not establish authentication.

When an OAuth 2.0 boundary is implemented, apply RFC 6749 with its applicable updates, including the security guidance in RFC 9700. Apply PKCE according to the adopted flow and RFC 9700/RFC 7636. When consuming JWTs, enforce the applicable token validation requirements of RFC 7519 and RFC 8725, including algorithm restrictions, cryptographic verification, and the required issuer, audience, and time claims. For an adopted OpenID Connect flow, apply the relevant OpenID Connect Core requirements, including ID Token validation. Do not treat an OAuth access token or ID Token as interchangeable. Distinguish authenticated token claims from authorization decisions. Use maintained protocol libraries and the provider's supported profile rather than custom protocol implementations.

### References

- [RFC 6749](https://www.rfc-editor.org/rfc/rfc6749) with updates, [RFC 9700](https://www.rfc-editor.org/rfc/rfc9700), §2 — normative for applicable OAuth flows/security requirements.
- [RFC 7636](https://www.rfc-editor.org/rfc/rfc7636) — normative when PKCE is used.
- [RFC 7519](https://www.rfc-editor.org/rfc/rfc7519), §§4, 7.2, and [RFC 8725](https://www.rfc-editor.org/rfc/rfc8725), §3 — normative for applicable JWT processing/security requirements.

- [OpenID Connect Core 1.0, incorporating errata set 2](https://openid.net/specs/openid-connect-core-1_0.html), §3 — normative for adopted flows.

## GE-081 — Project-Specific Authorization

### Requirements

This decision is PROJECT-SPECIFIC. Choose RBAC, ABAC, permission models, policy engines and scope/role mechanics according to application requirements. Do not add any universal authorization model or provider by default. Existing explicit trust boundaries and tenant-isolation guarantees still apply when relevant.

## GE-103 — Contract-aware Compatibility

### Requirements

The agent MUST check for existing consumers, supported published contracts, persisted state and deployment obligations before changes. Cleanly replace private/internal contracts and migrate affected consumers within scope; avoid compatibility shims without an identified requirement. Supported external SDK/API/event contracts and data require deliberate versioning/migration/deprecation. Place necessary compatibility translation at boundaries rather than polluting domain logic.

For public software releases that adopt Semantic Versioning, follow SemVer 2.0.0. Prefer it for compatible ecosystems when a public API version communicates compatibility; preserve established release conventions and language-specific packaging rules. This does not change event schema versioning (GE-064).

Pre-release projects without consumers may prefer clean replacement after checking; do not assume there are no consumers. Historical integration schemas remain immutable (GE-064); database migration history remains immutable (GE-113).

### References

- [Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html) — preferred for public API releases in compatible ecosystems; normative when adopted.

## Verification

Test schema rejection, deliberate conversions, complete immutable construction, mapping round trips, expected exceptions, cause preservation and safe external error responses. For transport changes, verify relevant callers and authorization/tenant-negative cases. Verify error codes remain stable; do not expose diagnostics by default.
