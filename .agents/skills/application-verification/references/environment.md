# Environment and Readiness

## AV-004 — Environment Identity and Readiness

### Requirements

- Identify the exact environment, target endpoint or process, application revision
  or build identity, and configuration relevant to verification.
- Use project-owned startup commands and dependencies. Establish migrations, seed
  data, and required services as appropriate to the verification target.
- Before driving a running instance, verify that it is the intended instance and
  is ready for the selected journey. A listening port or generic health endpoint
  alone is insufficient if authentication, migrations, workers, or dependencies
  remain unavailable.
- Use a read-only readiness or doctor check where practical. Verify identity and
  readiness again after unexpected behavior, restarts, or target changes.
- Record differences between the verification environment and the intended
  environment. A local substitute does not establish production-only guarantees.
- Do not start a competing instance or terminate an existing process without
  determining ownership and obtaining necessary authorization.

## AV-005 — Isolation and Safe Test Data

### Requirements

- Isolate mutable state per run or journey as required by the behavior. Use
  dedicated test tenants, accounts, databases, data directories, browser contexts,
  queues, namespaces, or ports according to the system's supported mechanisms.
- Use the least privileges and authorized test credentials necessary to exercise
  the selected behavior. Preserve authentication and authorization checks.
- Do not bypass security through a test-only endpoint or internal setter when
  verifying the public path. Supported fixture setup and approved test hooks MAY
  establish preconditions; disclose their use and verify the actual action through
  the supported interface.
- Store secrets, tokens, cookies, browser authentication state, and sensitive
  logs outside tracked files and public artifacts. Redact evidence before sharing.
- For shared environments, serialize or partition tests according to actual
  isolation guarantees. Do not reset another actor's data or session.
- Prevent unapproved messages, payments, deployments, destructive actions, or
  provider operations. Use authorized sandbox accounts or existing boundary
  doubles where needed and identify any omitted real integration.

### Verification

Check the target and test identity, ownership of mutable resources, necessary
prerequisites, and cleanup mechanism before running a state-changing journey.
