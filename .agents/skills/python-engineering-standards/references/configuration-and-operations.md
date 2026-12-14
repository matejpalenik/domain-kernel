# Configuration and Operational Boundaries

Read GE-109–112 for validated explicit configuration, structured logs, trace context and safe diagnostic metadata. Runtime configuration sources, secret storage, deployment systems and authorization models remain project-specific. Do not add an infrastructure dependency for a component that does not need it.

## PY-38 — Pydantic Settings and Explicit Configuration Loading

### Requirements

Conventional configuration loading SHOULD use `pydantic-settings`. Use dedicated infrastructure loaders when retrieval, lifecycle or transformation requirements warrant them. Load component-scoped, validated, deeply immutable settings at the composition or lifecycle boundary and inject them through constructors. Missing or invalid required settings fail initialization.

Document source precedence, parsing and defaults, particularly strict validation of textual environment values. Convert explicitly while preserving numeric, boolean and secret semantics. Use immutable nested contracts and collections; `frozen=True` is shallow. Prohibit ambient `os.environ` reads in business logic, mutable module globals, service locators and global settings singletons.

`BaseSettings` may load and validate conventional boundary settings; keep it outside the domain.

```python
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class DatabaseConfiguration(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="DATABASE_",
        strict=True,
        extra="forbid",
        frozen=True,
        validate_default=True,
        hide_input_in_errors=True,
    )

    host: str
    username: str
    password: SecretStr = Field(repr=False)
    database: str
```

The settings class is a composition-boundary example; environment sources and secret loading MUST be selected by project policy. For numeric/boolean/complex values, explicitly test the installed settings library's actual source parsing under strict validation; use a controlled source/parser when native behavior does not match the contract.

Instantiation of `BaseSettings` without required constructor arguments is valid when settings sources supply them, but static tooling may not model those sources; handle the checker integration narrowly at the composition boundary, never disable type checks broadly. If needed, use an explicit typed loader returning a validated contract.

**Secrets:** use `SecretStr` / `SecretBytes` where appropriate to reduce accidental representation disclosure. They do not provide encrypted storage, secret retrieval authorization or universal redaction; never dump raw settings to logs or responses. `hide_input_in_errors` affects diagnostic rendering, not all structured error representations. Do not log Pydantic raw errors with sensitive inputs.

Secret storage/rotation, encryption and platform selection remain project-specific. Use allowlisted diagnostic projections and defensive redaction per GE-112. Object representations follow PY-45.

## Python implementation of operational guarantees

- Use the project's logging/telemetry tools. Standard `logging` or an approved structured logging integration can be used; no mandatory vendor or extra library. Log meaningful stable event names and allowlisted structured fields; no raw payload dumps or catch-log-rethrow. Error codes, causes and boundary reporting follow PY-18 and GE-035–041.
- Explicitly pass trusted actor, tenant, business/transaction context where needed. `contextvars.ContextVar` may carry diagnostic/trace context when appropriate, not ambient authorization, transaction joining or business dependency resolution (GE-080/049/111). Reset scoped telemetry context reliably. Do not mandate contextvars, OpenTelemetry or tracing for projects without a requirement.
- Configuration source selection and retrieval are infrastructure/composition concerns. Do not make a provider SDK, web framework or global settings singleton the source of domain invariants. Preserve explicit dependencies and resource lifetime.

## Verification

Test required/malformed configuration, expected source precedence, strict parsing, immutable nested settings, safe repr/error/log/serialization behavior and absence of secrets in diagnostics. Use synthetic secrets for tests. Do not include real credentials in examples or test fixtures.
