---
name: general-engineering-standards
description: >
  Defines language-independent engineering standards for software
  implementation, refactoring, review, and verification. Covers
  software architecture, domain modeling, contracts, persistence,
  reliability, security, testing, and verification. Apply alongside
  the relevant language-specific engineering standards.
---

# General Engineering Standards

## Scope

Apply these standards when implementing, refactoring, reviewing, or
verifying software.

Load the applicable language-specific skill. This skill defines general
engineering requirements and architectural principles. Language-specific
skills define their implementation using native language constructs
and document applicable exceptions.

## Companion Skills

The applicable language-specific standards remain part of the baseline
defined in Scope. Use the following optional companion skills when they
are installed and applicable to the assigned task.

| Skill | Applicability |
| --- | --- |
| `technical-design` | Engineering work requiring a technical design. |
| `formal-verification` | Critical properties requiring mathematical verification. |
| `property-based-verification` | Properties and invariants requiring generated-input verification. |
| `application-verification` | Verification of observable application behavior. |
| `debugging` | Systematic investigation of software defects. |
| `engineering-artifact-management` | Classification, storage, retrieval, traceability, retention, and disposal of engineering artifacts. |

Apply each companion skill according to its own applicability requirements.
The absence of an optional companion skill does not prevent execution
unless the project or authorized task requires it. Required engineering
outcomes and verification obligations remain applicable regardless of
companion skill availability. Report material limitations under GE-117.

Each companion skill owns the requirements within its declared
responsibility. Companion skills do not alter the precedence defined
below or supersede applicable general and language-specific requirements.
Load only the companion skills and references relevant to the task.

## Precedence

Apply requirements in the following order (GE-101, GE-102, GE-104):

1. Higher-priority agent instructions and authorized task requirements.
2. Project standards, configuration, architecture decision records (ADRs),
   and supported contracts.
3. Established conventions in the affected code.
4. General and language-specific engineering standards.

Report conflicts between requirements. Preserve established conventions
unless the task authorizes a migration.

Existing unsafe implementations do not establish acceptable conventions.
Correct unsafe implementations within the authorized scope and report
those outside it.

## Requirements Specification

All GE, TS, and PY rules use the normative terms defined by [RFC 2119](https://www.rfc-editor.org/rfc/rfc2119) and [RFC 8174](https://www.rfc-editor.org/rfc/rfc8174) (BCP 14). Requirement structure and quality follow the principles of the [NASA Systems Engineering Handbook, Appendix C](https://www.nasa.gov/reference/system-engineering-handbook-appendix/) and [ECSS-E-ST-10-06C](https://ecss.nl/standard/ecss-e-st-10-06c-technical-requirements-specification/). These publications inform authoring and verification; their full lifecycle processes are not adopted.

| Term       | Interpretation                                                                                                       |
| ---------- | -------------------------------------------------------------------------------------------------------------------- |
| MUST       | Mandatory requirement.                                                                                               |
| MUST NOT   | Mandatory prohibition.                                                                                               |
| SHOULD     | Recommended practice; consider the consequences and justify departures in the existing engineering record or report. |
| SHOULD NOT | Discouraged practice; consider the consequences and justify departures in the existing engineering record or report. |
| MAY        | Permitted, optional practice.                                                                                        |

The BCP 14 meanings apply when these terms appear in uppercase. Imperative instructions and explicit prohibitions also govern behavior within their stated scope; ordinary advisory language does not become mandatory. PROJECT-SPECIFIC identifies decisions governed by project requirements, not a normative level. Applicability, precedence, normative strength, and explicit exceptions are independent. Language-specific rules refine general requirements; they do not silently override them.

Each rule has a stable identifier and descriptive title (`## GE-NNN — Title`, `## TS-NNN — Title`, or `## PY-NN — Title`) and a Requirements section. Include the following elements only when useful:

| Element       | Purpose                                                                     |
| ------------- | --------------------------------------------------------------------------- |
| Applicability | Conditions under which the rule applies.                                    |
| Requirements  | Individually understandable obligations, recommendations, and permissions.  |
| Exceptions    | Scoped departures from requirements.                                        |
| Rationale     | Decision-relevant engineering purpose.                                      |
| Verification  | Observable evidence or checks specific to the rule.                         |
| Examples      | Focused illustrative code snippets, commands, schemas, or diagrams.         |
| Related Rules | Internal rule identifiers.                                                  |
| References    | External specifications, revision or applicable clause, and adoption scope. |

Use complete sentences, consistent terminology, and one independently verifiable obligation per statement where practical. Code examples may be inline when they clarify a particular requirement; use a separate Examples section for standalone illustrations. Label partial snippets and project-specific assumptions. Examples do not introduce obligations or product requirements. Prefer required outcomes and guarantees to unnecessary implementation mandates. Preserve the chosen engineering policies and normative strength when editing rules.

## Standards Foundations

Follow the technical writing principles of ASD-STE100 under GE-119. Apply the relevant requirements of adopted technical specifications under GE-118. Prefer established, openly accessible standards and supported implementations when they satisfy project requirements. Preserve project-approved architectural and language-specific decisions; resolve conflicts before incompatible changes.

Load [External Standards](references/standards.md) when working on standardized protocols, formats, interfaces, or security mechanisms. Load [Implementation Quality](references/implementation.md) for detailed writing requirements when producing technical artifacts. Load only relevant provisions. Do not infer formal NASA, ECSS, ISO, security, or accessibility compliance from selected practices. Do not add process documents solely to demonstrate adoption of these skills.

## Engineering Principles

- Implement the requested behavior with the smallest change that
  satisfies the requirements without compromising correctness,
  security, data integrity, or maintainability.
- Define explicit dependencies, cohesive responsibilities, semantic
  names, and well-defined contracts.
- Make side effects explicit.
- Apply object-oriented design and rich domain models where business
  or application complexity warrants them.
- Preserve existing contracts, tests, verification checks, and
  resource guarantees unless the task authorizes changes.
- Select architectural patterns and dependencies according to
  functional requirements, quality attributes, and approved
  architectural decisions.
- Report only verified outcomes.

## Architectural Pattern Selection

Before selecting an architectural pattern, identify the problem,
required guarantees, system boundaries, deployment model, and existing
mechanisms.

Select the least complex mechanism that satisfies these requirements.

Follow the approved project architecture when working with existing
patterns. Load the corresponding reference when implementing or
refactoring a pattern.

Introduce an architectural pattern only when required by the task
or explicitly authorized. During code reviews, recommend changes
without modifying the implementation.

### Applicability

| Pattern                                                                        | Applicability                                                                                                                                                          | Insufficient justification                                                              |
| ------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------- |
| Feature-first onion architecture and DDD                                       | Business complexity requires isolated domain capabilities, explicit boundaries, or rich domain invariants. Also applies where established by the project architecture. | The implementation uses an object-oriented programming language.                        |
| CQRS                                                                           | Read and write responsibilities require distinct models or execution paths, or CQRS is part of the established architecture.                                           | The application performs database reads and writes.                                     |
| Repository and mapper                                                          | Persistence or representation boundaries require explicit contracts and controlled translation between models.                                                         | A component processes data or uses a third-party library.                               |
| Unit of Work, Identity Map, and optimistic locking                             | Aggregate persistence requires a shared transactional scope, concurrency control, or coordinated writes.                                                               | An isolated read, insert, immutable record, or standalone utility requires persistence. |
| Serializable isolation and opt-in retries                                      | A Unit of Work requires defined isolation and retry guarantees. Evaluate the required guarantees against runtime capabilities.                                         | An operation executes asynchronously.                                                   |
| Idempotency                                                                    | Externally retriable commands can produce duplicate committed effects.                                                                                                 | A method accepts an identifier.                                                         |
| Domain events                                                                  | A business fact requires an explicit representation, or the established domain model uses event-driven behavior.                                                       | An aggregate changes state.                                                             |
| Transactional Outbox                                                           | Durable integration event publication must be atomic with database changes.                                                                                            | The application uses domain events or a database.                                       |
| Transactional Inbox                                                            | Retriable integration messages can produce duplicate, non-idempotent committed effects.                                                                                | The application uses synchronous operations or local notifications.                     |
| Event ordering and checkpoints                                                 | Consumer correctness depends on causal ordering or stream position.                                                                                                    | Identifiers contain timestamps or messages may arrive out of order.                     |
| Change Data Capture, dependency injection containers, and separate deployments | Defined scale, lifecycle, compatibility, or throughput requirements warrant their introduction.                                                                        | The application is classified as enterprise software.                                   |
| Authentication, controllers, and tracing                                       | The corresponding security, transport, or operational boundary exists.                                                                                                 | The application is expected to expose services.                                         |

A requirement governing the implementation of a pattern does not
constitute a requirement to adopt that pattern.

### Project-Specific Decisions

For greenfield development, establish the following requirements
before selecting infrastructure:

- Application type and execution model.
- Data storage and consistency.
- Messaging and integration.
- Tenancy and isolation.
- Deployment and infrastructure.
- Vendor and platform constraints.

Authorization, dependency selection, concurrency, secret storage,
and deployment remain project-specific decisions.

## Workflow

### 1. Inspect

Review the task requirements, project guidance, source code, tests,
dependencies, contracts, scripts, existing uncommitted changes, and
applicable ADRs.

Identify public contracts, private implementations, and the boundaries
affected by the task.

Preserve unrelated work.

### 2. Identify Requirements

Determine which engineering rules apply and load the corresponding
references.

Identify:

- Required behavior and guarantees.
- Component and resource ownership.
- Relevant failure modes.
- Acceptance criteria and verification methods.

### 3. Implement

Implement the required behavior using cohesive responsibilities,
explicit dependencies, and well-defined contracts.

Apply the applicable language-specific standards.

Preserve existing compatibility and data unless the task authorizes
a migration. Remove obsolete code within the authorized scope.

### 4. Review

Inspect the changes and their effects on:

- Callers and dependencies.
- Public contracts and module boundaries.
- Domain invariants and state transitions.
- Security and authorization.
- Error handling and failure propagation.
- Resource ownership and lifetimes.
- Test coverage and behavior.

For review-only tasks, report findings without modifying the code.
Include the applicable rule identifier, source location, risk, and
recommended remediation.

### 5. Verify

Run the applicable project checks and targeted tests.

Verify affected consumers and guarantees relevant to the risk
introduced by the change.

Run the full verification pipeline when required or practical.
Correct failures introduced by the changes (GE-105).

### 6. Report

Report the implementation outcome and supporting verification
evidence according to GE-117 and the completion requirements below.

## References

Load the references relevant to the task. This document and the
applicable language-specific skill establish the baseline requirements
for ordinary software changes.

| Subject                                                                                     | Reference                                                        |
| ------------------------------------------------------------------------------------------- | ---------------------------------------------------------------- |
| Object-oriented design, module boundaries, services, ports, and architectural patterns      | [Architecture and design](references/architecture.md)            |
| Domain invariants, value objects, identity, immutability, and snapshots                     | [Domain model](references/domain-model.md)                       |
| Repositories, consistency, transactions, idempotency, and migrations                        | [Persistence and transactions](references/persistence.md)        |
| Domain events, CloudEvents, message delivery, Transactional Outbox, and Transactional Inbox | [Events and messaging](references/events.md)                     |
| Error models, validation, contracts, mapping, and transport boundaries                      | [Contracts and failures](references/contracts-and-failures.md)   |
| Naming, implementation readability, resource lifetimes, and documentation                   | [Implementation quality](references/implementation.md)           |
| Security context, configuration, logging, and tracing                                       | [Security and operations](references/security-and-operations.md) |
| Behavioral testing, test doubles, verification, and automated checks                        | [Testing and verification](references/testing.md)                |
| Task scope, compatibility, dependencies, cleanup, ADRs, and completion                      | [Agent workflow](references/agent-workflow.md)                   |
| External standards, protocols, specifications, and conformance                              | [External standards](references/standards.md)                    |

## Completion

Report one of the following completion statuses according to GE-117:

- `COMPLETE`
- `PARTIAL`
- `BLOCKED`

Include the information relevant to the task:

- Implementation outcomes and affected areas.
- Verification checks and their results.
- Material engineering decisions and assumptions.
- Compatibility and migration implications.
- Skipped verification checks and their reasons.
- Remaining limitations and unresolved issues.

The level of detail SHOULD be proportional to the scope, complexity,
and risk of the task.

Illustrative examples and tests using mocks do not establish
production guarantees.

## Templates

Use templates from assets/ when producing the corresponding
engineering artifacts and no equivalent project format exists.

Templates define document structure. The applicable engineering
requirements remain authoritative.

Adapt templates to the scope, complexity, and risk of the task.
Omit inapplicable sections and preserve required information.

Create persistent documentation only when required by the task,
project conventions, or applicable engineering requirements.
