# Driving the Application and Capturing Evidence

## AV-006 — Public-Interface Execution

### Requirements

- Execute the selected actions through the supported consumer interface of the
  actual implementation. Reuse suitable automated tests rather than duplicating
  their behavior in a new helper.
- Verify the observable outcome, including relevant error semantics and
  persisted, queued, or external effects. Do not treat successful process exit,
  compilation, logs, or an HTTP status alone as sufficient for a richer guarantee.
- Wait for a defined completion condition using bounded waits or supported
  framework synchronization. Avoid arbitrary sleeps and unbounded polling.
- Use stable selectors, identifiers, routes, or command contracts. Avoid internal
  implementation details and fragile coordinates unless the behavior requires them.
- Preserve the real interface and relevant dependencies. Mocks are permitted at
  controlled external boundaries; disclose their scope. A mock cannot establish
  the actual provider's behavior, isolation, or deployment compatibility.
- Do not retry a failing assertion until it passes and discard earlier failures.
  Distinguish transient conditions from actual regressions.

### Interface selection

| Surface | Preferred mechanism |
|---|---|
| Web | Existing Playwright, Cypress, or browser automation; exercise user-visible controls and assert resulting state. |
| HTTP API | Existing integration runner or supported HTTP client; validate contract and side effects. |
| CLI / TUI | Actual command in an isolated workspace; capture stdout, stderr, exit status, and resulting files or state. Use a PTY for interactive behavior when required. |
| Library | Execute the supported public API from a real consumer or existing test harness. |
| Distributed workflow | Submit through the supported boundary; correlate the run, wait for required terminal or intermediate state, and inspect resulting effects. |
| Event-driven system | Publish via the supported boundary in a test namespace; verify consumer results, relevant delivery semantics, and state. |

Use Playwright where already available or justified for browser verification.
Prefer role, accessible name, and supported test IDs to CSS implementation
selectors. Use isolated browser contexts and web-first assertions; verify server
state via supported queries or authorized read-only inspection where relevant.
Do not install browser tooling for an API-only or CLI-only repository.

### References

- [Playwright best practices](https://playwright.dev/docs/best-practices).
- [Playwright API testing](https://playwright.dev/docs/api-testing).
- [Playwright authentication](https://playwright.dev/docs/auth).

## AV-007 — Direct Evidence and Findings

### Requirements

- Capture the executed action, target identity, expected result, observed result,
  and evidence location for each material journey. Use actual response bodies,
  test output, screenshots, traces, state queries, or other relevant observations.
- Capture failure artifacts before teardown. For visual comparisons, use an
  authorized baseline and equivalent viewport, data, and environment; identify
  tolerated differences. Screenshots alone do not prove unseen effects.
- For asynchronous behavior, correlate observed effects with the actual run.
  Distinguish stale state from newly produced state.
- Reproduce an observed defect through the same interface where practical.
  Distinguish product failure, harness failure, and environmental blockage.
- Redact secrets and personal or customer data. Evidence MUST NOT include
  authentication state or sensitive content beyond the authorized scope.
- A verification report MUST distinguish observations from inferences. Do not
  claim coverage for a journey that was not exercised.

### Verification

Check that the evidence describes the actual action and result, not a proxy or
self-report. Confirm the evidence can be read after cleanup (AV-010).
