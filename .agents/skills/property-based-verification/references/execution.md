# Execution Strategy

## PBV-004 — Repository-Aware Setup

### Requirements

- Inspect the package or workspace manifest, lockfile, supported runtime, runner,
  test commands, configuration, fixtures, and CI before changing dependencies.
- Reuse an established property-testing library when it satisfies the task.
  Prefer fast-check for TypeScript and Hypothesis for Python when a new library
  is justified and compatible with the supported runtime.
- Add the dependency in the owning test package or development/test group using
  the existing package manager. Preserve the project's version and lockfile policy.
- Integrate with the existing runner and validation commands. Do not create a
  competing test framework, new package manager, or production dependency.
- Confirm the new tests are discovered and executed. A successful install,
  transpilation, or test run with no matching tests is not verification.
- If installation or a required environment is unavailable, report the blocker.
  Do not fabricate results or substitute a handwritten random loop as equivalent.

## PBV-005 — Isolated Execution

### Requirements

- Create fresh mutable objects and test resources per generated case or history.
- Control clocks, identifiers, randomness, and other relevant environmental inputs
  through the project's supported interfaces.
- Ensure asynchronous operations are awaited and owned resources are released on
  success and failure. Do not catch assertion failures as successful cases.
- Use actual infrastructure when the property depends on its isolation, locking,
  constraints, or delivery semantics. In-memory fakes establish only their own
  behavior or the tested component's behavior against their contract.
- Never run unbounded generated mutations against production, shared user data,
  or unapproved external systems. Isolate integration state and cap resource use.

## PBV-006 — Stateful and Concurrent Verification

**Applicability:** Correctness depends on operation order, history, or interleavings.

### Requirements

- Generate actions and parameters that exercise meaningful state transitions.
- Use a simple independent oracle or explicitly stated invariant. Do not reproduce
  production logic as a second implementation merely to compare outputs.
- Model action preconditions accurately. Include separately generated or explicit
  rejected transitions when they are part of the contract.
- Assert required invariants after relevant transitions, not only after the final
  operation. Create a fresh real system and oracle for each history.
- Check that useful actions actually execute. Report bounded histories and any
  omitted transitions or concurrency mechanisms.
- Use deterministic scheduling tools where they can exercise the relevant code.
  Do not infer database isolation, multi-process interleavings, or delivery guarantees
  from a synchronous model or an in-memory scheduler.

For TypeScript, prefer a simple array of actions for simple histories and
fast-check's command runner for histories with meaningful preconditions and
shrinking. For Python, use generated sequences or Hypothesis rule-based state
machines. See the language references.

## PBV-007 — Proportional Exploration

### Requirements

- Select input sizes, run counts, history lengths, and resource budgets according
  to the property, runtime cost, and consequences of failure.
- Start with the project's established defaults or a small targeted run; increase
  exploration only where the expected evidence justifies the cost.
- Keep routine CI tests practical. Longer stress runs MAY use a separate existing
  test profile or explicitly selected command.
- Preserve shrinking and replay. Do not fix every run to one seed as a substitute
  for continued exploration. Record the seed or replay information for failures.
- Do not silence health checks, extend timeouts, or reduce meaningful coverage
  merely to obtain a pass. Diagnose slow, flaky, or highly filtered tests first.
- A timeout, exhausted discard budget, interrupted run, or unavailable prerequisite
  MUST NOT be reported as a successful property check.

No universal minimum number of tests or generated examples applies. Measure the
actual cost and retain only properties that establish useful evidence.
