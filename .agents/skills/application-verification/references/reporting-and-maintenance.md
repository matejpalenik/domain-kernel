# Reporting and Maintenance

## AV-010 — Resource Cleanup

### Requirements

- Release resources created or explicitly owned by the verification run on
  success, failure, timeout, and cancellation where supported.
- Use recorded ownership identifiers for processes, test data, directories,
  sessions, and external resources. Do not terminate processes by name or remove
  shared resources merely because they match a test convention.
- Preserve user changes and resources that existed before the run.
- Capture and retain authorized sanitized evidence separately from disposable
  test state. Confirm retained evidence is available after cleanup.
- Report failed cleanup, retained resources, and the necessary authorized follow-up.
  Do not classify a run as fully successful if mandatory cleanup failed.

## AV-011 — Verification Reporting

### Requirements

- Report the application, revision or build identity, environment, selected
  journeys, actual commands, expected and observed behavior, and evidence.
- Assign each journey a result based on the executed evidence:

| Status | Meaning |
|---|---|
| PASS | All required observations for the selected journey are satisfied. |
| FAIL | The actual behavior violates a required observation. |
| INCONCLUSIVE | Execution occurred, but the available evidence cannot establish the required result. |
| BLOCKED | A prerequisite or unsafe environment prevents the check. |
| NOT_RUN | The check was not executed. |

- Distinguish required and optional checks. Do not report a blocked, inconclusive,
  or unexecuted required observation as passing.
- Identify mocked or substituted dependencies, environmental differences, omitted
  scenarios, unresolved findings, and cleanup outcome.
- Use GE-117 for task completion when the engineering standards apply. A passed
  journey is not evidence that the whole application or implementation task is complete.
- Prefer the project's report format; otherwise use the
  [verification run template](../assets/verification-run-template.md).

## AV-012 — Verification Maintenance

**Applicability:** An existing verification guide, journey, or control interface
is affected by implementation or environment changes.

### Requirements

- Review relevant changes to entry points, requirements, public behavior, setup,
  test data, dependencies, and cleanup since the last relevant verification.
- Locate moved or renamed interfaces and newly affected paths. Avoid relying on
  outdated instructions or cached artifacts.
- Re-run the existing procedure where practical before modifying it. Distinguish
  a product regression from guide drift, harness defects, or missing prerequisites.
- Update verification artifacts to match authorized intended behavior. Do not
  weaken acceptance criteria or rewrite expected outcomes to conceal regressions.
- Exercise changed recipes through the real interface and record the assessed
  revision and result. Mark unverified affected recipes accordingly.
- Verify the smallest relevant set of journeys; broaden coverage when a shared
  change affects other capabilities. No mandatory periodic full-system audit.
- Remove obsolete verification paths only when their coverage is no longer needed
  or a replacement establishes the required evidence.
