# Discovery and Journey Design

## AV-001 — Verification Scope

### Requirements

- Identify the requested outcome, affected public behavior, authorized environment,
  and the consequences of failure.
- Select the nearest supported application interface that can establish the
  requested guarantee. Use a running UI for UI interaction, an API for HTTP
  behavior, a CLI for command behavior, and an actual consumer-facing library
  interface for library behavior.
- Select only relevant critical paths and failure scenarios. A small change does
  not require a new application-wide verification suite.
- Reuse existing verification procedures when they establish the required evidence.
- Verification-only work MUST NOT change product behavior without authorization.
  Report product defects separately from verification setup defects.
- Use controlled, authorized test environments. Never use real customer data,
  production mutations, privileged credentials, or external effects without
  authorization and appropriate safeguards.

## AV-002 — Repository Discovery

### Requirements

- Inspect project instructions, manifests, lockfiles, scripts, existing tests,
  fixtures, CI, deployment configuration, and supported run commands.
- Identify user and consumer interfaces, startup requirements, dependency services,
  environment settings, test accounts, migrations, seed data, readiness criteria,
  and shutdown procedures.
- Identify existing ways to drive the application and observe outcomes. Prefer
  supported project scripts, integration/E2E suites, API clients, browser automation,
  and test fixtures to new infrastructure.
- Record the actual target revision, relevant local changes, and environment
  constraints. Do not infer readiness from a README or assume a clean checkout.
- Where startup is blocked, identify the cause and any safe authorized workaround.
  Do not weaken product configuration or create a substitute implementation.

For greenfield work, define the smallest supported interface and startup recipe
needed to verify the new capability. For existing repositories, extend the
current procedures and avoid replacing established tests or tooling.

## AV-003 — Journey and Acceptance Criteria

### Requirements

- Derive each verification journey from an authorized requirement, defect report,
  public contract, or established behavior. Give a maintained journey a stable
  project identifier or reuse its existing test identifier.
- Define the actor, preconditions, user or consumer actions, expected visible
  outcomes, required side effects, and relevant failure conditions.
- Expected outcomes MUST be independent of the application response being checked.
  Do not generate an expected screenshot, response, or snapshot from the current
  candidate and treat it as an approved baseline without evidence.
- Specify prerequisites, test data, target, cleanup, and an observable pass criterion.
- Choose representative high-value journeys based on risk and changed behavior.
  Extend the set when a new capability or regression justifies it.
- If a prerequisite cannot be established, report the journey as blocked or not
  run. Do not omit necessary steps or narrow the expected behavior to obtain a pass.

### Examples

For repository onboarding, a journey may require successful authorization of a
fixture repository, acceptance of the onboarding request, completion of analysis,
and the expected published snapshot being visible to the authorized user. Merely
receiving an HTTP success response does not establish the downstream outcomes.
