# Readiness and completion evidence

## ISS-010 — Check readiness before assignment

### Requirements

- An issue MUST NOT be classified as `ready-for-agent` while a material
  product or design decision remains open.
- Before marking an issue ready, the reviewer MUST verify the specification
  and planned checks against the applicable rules in ISS-001 through ISS-009,
  ISS-011 and ISS-012. Confirm that the checks can run in the intended
  environment. Implementation results are due at completion.
- Each blocker MUST be closed and its required capability available before
  the dependent issue is ready.
- A draft MAY contain unresolved questions. Record the affected IDs, the
  decision or evidence needed, who can supply it if known and what cannot
  proceed. Continue independent authorized work where feasible.
- For dependent issues, describe the required outcome from each blocker.
  When splitting work, retain parent requirements and identify where the
  combined behavior will be verified.
- Recheck material changes to the specification, dependencies or starting
  revision. Revisit affected decisions, coverage and prior evidence.

### Verification

Using the issue and its cited sources, predict the normal and relevant
adverse results, identify the permitted implementation choices and locate
the checks. Confirm prerequisites against the integrated baseline. A closed
dependency with a missing capability still prevents readiness. Report any
unverified condition explicitly.

## ISS-011 — Specify evidence for completion

### Requirements

- The issue MUST say what evidence the implementer will return and where
  required independent acceptance is recorded. Reuse the project report.
- The completion report MUST identify the tested revision or working diff
  and relate each acceptance ID to the procedure, observed result, status
  and supporting evidence. Record material deviations and limits.
- Apply [GE-117](../../general-engineering-standards/references/agent-workflow.md#ge-117--definition-of-done).
  Use `PASSED`, `FAILED`, `NOT_RUN`, `BLOCKED` or
  `NOT_APPLICABLE` for checks. Explain omissions and exclusions.
  A missing, failed or blocked mandatory check MUST prevent `COMPLETE`.

### Verification

At authoring time, identify what a reviewer would inspect to decide each
criterion. At completion, follow each evidence reference and compare the
actual observation with that criterion on the relevant revision. A planned
command, checked box or passing unrelated suite cannot establish a result.

## ISS-012 — Separate readiness from authority

### Requirements

- Distinguish specification readiness, execution authorization, independent
  acceptance and merge or release authority. Preserve existing restrictions.
- Authors MUST NOT infer permission to implement, spend money, publish,
  change external state or merge from registration, priority, readiness,
  dependency closure or passing tests.
- Where specific authorization is required, identify the action and source
  of authority or mark it pending. Apply the project's tracker procedures.
  Reviewing a draft does not grant permission to edit GitHub.

### Verification

Determine which actions are authorized now, which require a separate
decision and who can make it. Check each claimed grant against its source.
A ready issue without execution approval can pass the specification review
while implementation remains unauthorized.
