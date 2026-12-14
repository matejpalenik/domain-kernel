
# Agent Workflow, Scope, and Completion

## Scope

Apply this reference during software implementation, refactoring,
review, and verification.

These requirements govern task execution, scope management,
engineering decisions, verification, and reporting independently
of software architecture or technology.

## GE-101 — Precedence and Execution Mode

### Requirements

#### Precedence

Requirements MUST be applied in the following order:

1. Higher-priority agent instructions and authorized task requirements.
2. Project-specific engineering standards and architectural decisions.
3. Established conventions in the affected code.
4. General and language-specific engineering standards.

Conflicts between applicable requirements MUST be reported.

#### Requirements and Ambiguity

- Required behavior and acceptance criteria MUST be derived from
  the task, project requirements, and existing contracts. Identify
  applicable external specification requirements under GE-118.
- Available evidence MUST be inspected to resolve uncertainty.
- Implementation decisions MAY be made within the authorized scope.
- Assumptions that materially affect the outcome MUST be documented.
- Clarification MUST be requested when uncertainty materially affects
  correctness, security, compatibility, data integrity, or the intended
  outcome and cannot be resolved through available evidence or
  authorized implementation decisions.
- Independent work SHOULD continue where feasible without resolving
  the outstanding requirement.

#### Implementation and Refactoring

- Project guidance, configuration, architecture decision records
  (ADRs), source code, tests, and affected consumers MUST be inspected
  before changing an established pattern.
- Routine changes MUST preserve established project conventions.
- Authorized refactoring MUST apply the relevant engineering standards
  as its target.
- Unsafe implementations within the authorized scope MUST be corrected.
  Unsafe implementations outside that scope MUST be reported separately.
- Migrations MUST remain within the authorized scope.

#### Code Review

- Review findings MUST be supported by evidence.
- Review-only tasks MUST NOT modify the implementation without
  authorization.
- Review reports MUST identify the reviewed scope, findings,
  verification results, and limitations.

### Code Review Reporting

Each finding MUST contain the following information:

| Field | Content |
|---|---|
| Severity | Significance of the issue. |
| Classification | Required correction or optional improvement. |
| Location | Affected source file and code location. |
| Rule | Applicable GE, TS, or PY identifier and external specification provision, where applicable. |
| Finding | Description of the observed issue. |
| Evidence | Observable evidence supporting the finding. |
| Impact | Consequences of the issue and the conditions under which they occur. |
| Remediation | Recommended corrective action. |

Severity MUST reflect the consequences of the issue.
Classification MUST reflect whether correction is required
by the applicable requirements.

Use the project's severity classification when one exists.
Otherwise, apply the following classification:

| Severity | Definition |
|---|---|
| CRITICAL | An issue that can cause catastrophic security compromise, irreversible data loss, or system failure. |
| HIGH | An issue that can cause significant incorrect behavior, security exposure, contract violations, or operational failure. |
| MEDIUM | An issue that materially affects correctness, reliability, or maintainability under identifiable conditions. |
| LOW | A localized issue with limited impact. |

Severity and classification are independent. A low-severity
violation of a mandatory requirement can still require correction.

Findings MUST be presented in descending order of severity.
Within each severity level, prioritize correctness, security,
and contract violations over stylistic issues.

The absence of an architectural pattern MUST NOT be reported
as a violation unless the implementation lacks a required
guarantee.

When no findings are identified, the report MUST state that
no findings were identified within the reviewed scope.

Use the project's code review format when one exists.
Otherwise, use the
[code review template](../assets/code-review-template.md).

Neither a successful build nor the absence of review findings
establishes compliance with the engineering standards.

## GE-102 — Scope Management

### Requirements

#### Implementation Scope

- The implementation MUST include supporting refactoring required
  to satisfy the requested behavior, correctness, security, and
  testing requirements.
- Unrelated code, existing user changes, and unrelated repository
  state MUST be preserved.
- Supporting refactoring that materially expands the expected scope
  MUST be explained.
- Unrelated technical debt MUST be reported separately.
- Correctness MUST take precedence over minimizing the size of
  the diff.

Changes outside the authorized scope MUST NOT be introduced,
including unrelated architectural changes, formatting changes,
improvements without an identified requirement, and repository-wide
migrations.

Architectural patterns MUST satisfy the applicability criteria
in SKILL.md and GE-104.

#### Planning

Before modifying code, identify the required changes, affected
boundaries, implementation dependencies, and verification criteria.

Planning effort MUST be proportional to the complexity and
risk of the task.

Well-defined, routine changes SHOULD proceed without a formal plan.

Formal plans, specifications, or design documents MUST NOT be
created unless required by the task, project standards, or
coordination, design, or verification requirements that cannot
be satisfied through routine planning.

#### Authorization

- Destructive, irreversible, or externally consequential operations
  outside the approved scope MUST receive authorization before
  execution.
- Security controls, approval requirements, branch protections,
  and deployment safeguards MUST NOT be bypassed.
- Credentials and external resources MUST be used only for their
  authorized purposes.

### Related Rules

- GE-104 — Minimum Sufficient Architecture
- GE-108 — Replacement and Cleanup

## GE-107 — Dependency Selection

**Applicability:** Selecting or changing dependencies and tooling.

### Requirements

Dependency selection is PROJECT-SPECIFIC.

Decisions MUST consider the applicable:

- Functional and non-functional requirements.
- Approved project dependencies.
- Maintenance and long-term support.
- Security.
- Licensing.
- Runtime compatibility.
- Established project conventions.

Select among suitable native language mechanisms, third-party
libraries, and custom implementations according to these criteria.
No universal order of preference applies. Prefer maintained, standards-conforming implementations when they satisfy the requirements (GE-118).

Language-specific dependency and tooling requirements MUST be
applied according to their applicability, precedence, and
normative strength.

Alternative libraries and additional abstraction layers MUST NOT
be introduced without an identified requirement.

Existing tooling MUST be preserved unless the task requires
a change.

Material dependency additions MUST be documented and justified.

## GE-108 — Replacement and Cleanup

**Applicability:** An authorized change replaces or removes
existing functionality.

### Requirements

Obsolete artifacts MUST be removed within the authorized scope,
subject to existing compatibility obligations.

The following artifacts MUST be removed when obsolete:

- Implementations and contracts.
- Dependencies without remaining consumers.
- Configuration and expired feature flags.
- Dependency injection and composition registrations.
- Tests and scripts.
- Documentation.

Relevant behavioral test coverage and the history of applied
migrations MUST be preserved.

Compatibility adapters and rollout mechanisms MUST NOT be
retained without an identified compatibility or rollout
requirement.

Obsolete implementations MUST NOT be retained solely as historical
references when their history is available through version control.

### Verification

- Inspect references to removed artifacts.
- Verify that removed dependencies have no remaining consumers.
- Inspect configuration and composition registrations.
- Verify affected behavior and compatibility requirements.

### Related Rules

- GE-102 — Scope Management
- GE-116 — Implementation Completeness
- GE-117 — Definition of Done

## GE-115 — Architecture Decision Records

**Applicability:** A decision materially affects one or more
of the following:

- Architectural boundaries.
- Major dependencies or technologies.
- Architectural patterns.
- System-wide contracts.
- Significant security mechanisms.

### Requirements

Consequential architectural decisions SHOULD be documented in an
architecture decision record (ADR).

An ADR MUST document:

- Context.
- Decision.
- Alternatives considered.
- Rationale.
- Consequences.

When a consequential decision selects or changes an adopted specification, record the relevant revision, scope, and material deviations in the ADR.

Use the project's ADR format when one exists. Otherwise,
use the [ADR template](../assets/adr-template.md).

Recorded decisions and approvals MUST be supported by evidence.

A proposed decision MUST NOT be classified as accepted without
authorization.

When an existing architectural decision is superseded, a new
ADR MUST document the replacement decision. The historical
record MUST be preserved, with its status and supersession
references updated.

Routine features, bug fixes, and private implementation changes
do not require an ADR unless they satisfy the applicability
criteria of this rule.

## GE-116 — Implementation Completeness

### Requirements

The implementation MUST satisfy every required capability within
the authorized scope.

Completed production execution paths MUST NOT contain:

- Placeholder return values.
- Fabricated data.
- Silent fallbacks that omit required operations.
- Generic exceptions indicating unimplemented functionality.
- Unused scaffolding for unspecified future capabilities.

A capability MUST NOT be declared as implemented unless the
implementation supports it.

A TODO MAY identify an actionable improvement to functionality
that is already complete.

A TODO MUST NOT replace a required implementation.

When an environmental constraint, external dependency, or missing
requirement prevents completion, the incomplete outcome and
corresponding blocker MUST be reported.

### Exceptions

The following implementations are permitted within their
applicable scope:

- No-op operations that satisfy the defined contract.
- Test doubles used for verification.
- Prototypes explicitly authorized by the task.

These exceptions do not establish production guarantees for
unimplemented capabilities.

### Verification

Inspect required execution paths against the acceptance criteria
and applicable contracts.

Identify unsupported capabilities, incomplete behavior, and
implementation placeholders.

### Related Rules

- GE-108 — Replacement and Cleanup
- GE-117 — Definition of Done

## GE-117 — Definition of Done

**Applicability:** Tasks requiring implementation, refactoring,
or verification of specified outcomes.

### Requirements

Completion MUST be supported by evidence proportional to the
authorized scope, project requirements, complexity, and risk.

Every applicable mandatory completion criterion MUST be
satisfied and verified before the task is classified as complete.

### Completion Criteria

| Category | Criteria |
|---|---|
| Functional correctness | All required outcomes and acceptance criteria are satisfied. No required behavior remains unimplemented. |
| Standards conformance | Applicable mandatory external requirements are satisfied. Material deviations and unverified provisions are identified. |
| Engineering standards | Applicable architectural and implementation requirements are satisfied. Invariants, contracts, and failure semantics are preserved. Introduced patterns satisfy identified requirements. |
| Operational guarantees | Applicable resource lifetimes, security, compatibility, migration, concurrency, and operational requirements are addressed. |
| Verification | Required tests and automated checks pass. Affected consumers are verified. Applicable compiler, linting, and build checks pass. Broader verification follows GE-105. |
| Change integrity | The final diff contains no unrelated changes, unnecessary dependencies, obsolete artifacts, or undisclosed modifications. |
| Documentation | Relevant documentation and ADRs are current. |
| Reporting | Outcomes, verification evidence, material decisions, assumptions, and limitations are reported accurately. |

### Verification

#### Evidence

Each recorded verification activity or criterion MUST have one
of the following statuses:

| Status | Definition |
|---|---|
| PASSED | Evidence demonstrates that the verification activity succeeded or the criterion is satisfied. |
| FAILED | The verification activity produced a failing result or evidence demonstrates that the criterion is not satisfied. |
| NOT_RUN | Verification has not been performed. |
| BLOCKED | An obstacle prevents verification. |
| NOT_APPLICABLE | The verification activity or criterion does not apply to the authorized scope. |

Verification results MUST be supported by observable evidence.

A NOT_APPLICABLE classification MUST be justified when its
basis is not evident from the task scope.

Failed verification MUST be distinguished from verification
that could not be performed.

Optional verification activities MAY be omitted when the
remaining evidence satisfies all applicable mandatory criteria.
Omitted activities and their reasons MUST be reported.

#### Final Review

Before reporting completion, review the implementation against
the original task requirements, applicable contracts, and
acceptance criteria.

The review MUST examine the final diff and affected execution
paths for:

- Implementation defects.
- Regressions.
- Unintended changes.
- Unresolved requirements.

Identified defects within the authorized scope MUST be corrected.
Verification affected by subsequent corrections MUST be repeated.

Defects that cannot be corrected MUST be reported as limitations
or blockers.

#### Completion Evidence Record

For complex or high-risk tasks, use the project's completion
evidence format.

If no project format exists, use the
[Definition of Done template](../assets/definition-of-done-template.md).

Routine changes do not require a separate completion record.

### Completion Status

Report exactly one completion status:

| Status | Definition |
|---|---|
| COMPLETE | All required outcomes are implemented or otherwise delivered, and all required applicable verification has succeeded. |
| PARTIAL | Required implementation, delivery, or verification remains incomplete, and the conditions for BLOCKED do not apply. |
| BLOCKED | An unresolved obstacle prevents further authorized progress, and no requested outcome has been implemented or otherwise delivered. |

The completion status MUST reflect the available implementation
and verification evidence.

A task MUST NOT be classified as COMPLETE when required
functionality remains unimplemented or required applicable
verification has a status of FAILED, NOT_RUN, or BLOCKED.

When an obstacle prevents further work after a requested
outcome has been implemented or delivered, classify the task
as PARTIAL and report the blocker.

### Completion Reporting

The completion report MUST communicate the following information
where applicable:

- Completion status.
- Implemented outcomes and affected components.
- Executed verification commands and their results.
- Material engineering decisions, assumptions, and deviations.
- Compatibility and migration implications.
- Omitted verification activities and their reasons.
- Incomplete requirements, limitations, and blockers.

Unrelated findings MUST be reported separately.

Use the project's completion-report format when it conveys
equivalent information. Otherwise, use the
[completion report template](../assets/completion-report-template.md).

The report SHOULD be proportional to the scope, complexity,
and risk of the task.

Reference existing verification evidence rather than duplicating
it across reports. Omit inapplicable sections.

Persistent documentation is required only when established by
the task, project standards, or applicable engineering requirements.

### Related Rules

- GE-102 — Scope Management
- GE-105
- GE-108 — Replacement and Cleanup
- GE-115 — Architecture Decision Records
- GE-116 — Implementation Completeness
