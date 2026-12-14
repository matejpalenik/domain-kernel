# Reusable Verification

## AV-008 — Project Verification Guide

**Applicability:** Establishing or maintaining a repeatable application-verification
procedure, or repeated verification requires rediscovering the same setup.

### Requirements

- Reuse existing project documentation, test suites, and scripts as the authoritative
  source when they provide sufficient operational guidance.
- If guidance is missing, create the smallest project-owned verification guide
  that enables a later agent to start, identify, drive, observe, and clean up the
  application without relying on the original conversation.
- Record real commands, working directories, supported environment requirements,
  instance identity, readiness checks, fixture and credential setup, selected
  journey identifiers, evidence locations, and resource ownership.
- Maintain a small index of relevant journeys. Link existing E2E/integration tests
  instead of duplicating their assertions. Add a recipe only when it contributes
  a usable route or acceptance check.
- Do not record secrets or make a guessed command appear verified. Execute at
  least one relevant journey end to end using the resulting instructions, where
  the environment permits, including cleanup and evidence retention.
- Mark unexecuted recipes as unverified. A guide that could not be exercised is
  a draft or partial deliverable, not verified infrastructure.

### Repository layout

Use existing project conventions. If no equivalent location exists, the following
is a small illustrative layout; use a single document for a small project:

```text
verification/
  README.md              # Target, setup, readiness, drive, cleanup, index
  journeys/
    repository-onboarding.md
```

Keep transient results in the project's existing ignored output location. Use
[the project guide template](../assets/project-verification-guide-template.md)
and [journey template](../assets/journey-template.md) when useful. A project-local
Agent Skill MAY point to this guide if the harness supports it and the user
wants automatic activation. Keep it a thin route to one canonical guide; do not
maintain the same procedure in two places. See the optional
[project skill entry template](../assets/project-skill-entry-template.md).

## AV-009 — Minimal Control Interface

**Applicability:** Repeated application verification requires substantial manual
setup or repeated orchestration not covered by existing commands.

### Requirements

- Prefer existing test commands, scripts, CLI entry points, and automation
  infrastructure. Add a wrapper or CLI only if it reduces repeated work and
  establishes a supported, reproducible interface.
- Keep the interface test-owned and limited to the required operations. Do not
  create a new service, plugin system, DSL, generic framework, or production
  endpoint solely for verification.
- Make commands discoverable through `--help` or project documentation. Use stable
  journey identifiers and explicit arguments for target, environment, and run
  identity as applicable. Reject ambiguous or unsafe targets before mutations.
- Implement resource ownership, bounded waits, failure propagation, and cleanup.
  A dry-run option MUST NOT claim to prevent effects unless its behavior is verified.
- Use machine-readable results when automation consumes them. Preserve nonzero
  exit status for unsuccessful execution and distinguish product failures from
  setup failures. Do not rely on stdout alone as proof of the result.
- Use the existing language and tooling, and apply applicable engineering standards
  to implementation. Validate any newly introduced command against actual behavior.

### Optional command contract

The following names are illustrative, not commands supplied by this skill. A
small project may need only an existing test script and a guide.

| Command | Responsibility |
|---|---|
| `verify list` | List supported, maintained journey identifiers. No writes. |
| `verify doctor` | Check target identity, prerequisites, and readiness without mutations. |
| `verify run <journey> --json` | Execute a bounded journey, capture evidence and perform owned cleanup. |
| `verify cleanup --run-id <id>` | Optional recovery command when a run can leave owned resources; never delete unrelated resources. |

Prefer lifecycle management within `run` when practical. If a separate start/stop
workflow exists, document ownership and teardown. Use an existing result format
where suitable; otherwise the optional [result format](../assets/run-result-format.md)
provides a small interoperable example. Test the successful path and a known
failure or blocked prerequisite; confirm exit status, output, and cleanup.

A control CLI is a project artifact to support verification, not a mandatory
replacement for an existing browser or integration test suite.
