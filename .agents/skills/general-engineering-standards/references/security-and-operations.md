# Security, Configuration and Observability

Apply to relevant input/output, operational and security boundaries. Do not introduce an authentication provider, tenant model, logging platform, tracing stack or secret manager solely because this skill describes their standards. The project selects those technologies.

## GE-109 — Validated Explicit Configuration

**Applicability:** Introducing runtime configuration.

### Requirements

Applications MUST read environment variables, files or remote sources only at configuration boundaries. Convert values explicitly, validate them and construct deeply immutable, schema-derived settings for each capability. Invalid required configuration MUST fail initialization. Defaults MUST be explicit contract choices.

The composition root injects relevant settings through constructors. Do not use global configuration singletons, pass the entire application configuration to every service or create empty settings objects. Represent dynamic configuration with an explicit provider when required. Source, secret manager and refresh semantics are project-specific.

Keep deployment settings out of source code and secrets out of shared configuration and logs.

## GE-110 — Structured Operational Logging

**Applicability:** Operational logging is required.

### Requirements

Applications SHOULD use structured fields and a concise human-readable message. Use stable dot-namespaced identifiers for operational events, typed metadata and explicit units. Do not derive metrics by parsing messages; temporary debug statements do not require event identifiers.

Inject loggers where needed, outside domain entities and value objects. Production console debugging is prohibited in application code; intentional CLI output is permitted. Logs are distinct from domain and integration events. Follow GE-040/041 for single failure reporting and severity. Logger libraries and platforms are project-specific.

## GE-111 — Explicit Business Context, Transparent Telemetry

### Requirements

Applications MUST pass context that changes business or security decisions explicitly, including actor, access-scoped tenant, transaction, idempotency, business correlation and event causation as required.

Applications MAY propagate trace, span and diagnostic request context through observability infrastructure, including native asynchronous context mechanisms. Telemetry context MUST NOT resolve dependencies, authorize operations or propagate transactions. Missing telemetry may reduce observability, but MUST NOT alter correctness.

When distributed tracing is required in a greenfield project, default to OpenTelemetry and W3C Trace Context. Select libraries, exporters and platforms according to the project.

When the project adopts W3C Trace Context, propagation MUST conform to the supported trace-context format and validation rules. Trace identifiers and trace metadata are diagnostic context; they do not establish actor identity, event identity, or authorization. Follow the relevant OpenTelemetry API, SDK, and propagation specifications when those components are adopted.

### References

- [W3C Trace Context Level 1](https://www.w3.org/TR/trace-context-1/), §§3–4 — normative when adopted.
- [OpenTelemetry specifications](https://opentelemetry.io/docs/specs/) — normative for adopted interfaces and supported versions.

## GE-112 — Safe Diagnostic Selection and Defense in Depth

### Requirements

Implementations MUST select safe, relevant diagnostic metadata explicitly. Centralized redaction provides secondary protection; it is not the primary control.

- By default, exclude raw requests, responses, domain snapshots, prompts and arbitrary errors. Never log credentials, tokens or private keys, or hardcode secrets.
- Sanitize nested causes, stacks, headers and diagnostic exports. Minimize personal data and sensitive retention. Use synthetic secrets in tests.
- Apply these rules to logs, traces, analytics, error reports, artifacts and agent diagnostics.

Enforce existing trust boundaries, access controls and validation. Data classification, storage and encryption are project-specific; do not introduce an unrequested security architecture.

When the implementation configures TLS or DTLS, apply the relevant secure configuration guidance in RFC 9325 and the adopted protocol specification. Do not disable certificate or peer verification to resolve deployment or test failures. Test authentication, input handling, authorization, and diagnostic exposure using relevant OWASP ASVS controls where applicable; use those controls as targeted verification guidance unless the project adopts a formal ASVS scope. No security certification or organization-wide SDLC process is required by this rule.

### References

- [RFC 9325](https://www.rfc-editor.org/rfc/rfc9325) — applicable TLS/DTLS security guidance.
- [RFC 8446](https://www.rfc-editor.org/rfc/rfc8446) — normative when TLS 1.3 is implemented.
- [OWASP ASVS](https://owasp.org/www-project-application-security-verification-standard/) — informative, selected controls; project-adopted controls retain their authority.

## Verification

Test invalid configuration and deliberate conversions, absence of secret values in telemetry and safe error projections, trace enrichment not altering outcomes, request authentication/tenant isolation where relevant. Check that authorization model is project-defined (GE-081), not invented by the coding agent. Do not log full configuration or actor objects for debugging.
