---
name: domain-kernel-testing
description: "Use for Domain Kernel behavior changes, TDD and verification reviews. Select SDK, persistence, packaging, Jupyter and browser checks and interpret the evidence for each adapter."
---

# Domain Kernel testing

Extend the [shared testing rules](../general-engineering-standards/references/testing.md)
and [applicable language standards](../../../AGENTS.md#agent-skills) with the
SDK's acceptance paths. Start with the [owning contract](../../../docs/architecture/README.md)
and the public operation or protocol whose behavior changes.

## Develop behavior with TDD

For new behavior or a bug fix, expose only the signatures needed to run a
focused test. Confirm it fails on the intended result or effect. Fix collection
and fixture errors first. Implement the smallest correction, run that test and
the owning suite, then refactor while they pass. Use the
[SDK examples](references/testing-examples.md) for rejection, protocol doubles
and persistence failures.

## Select evidence for the claim

Use the [verification map](references/verification-map.md) for entry points,
commands and limits. Apply a specialist method when the claim calls for it.

- For [application verification](../application-verification/SKILL.md), exercise
  the supported public API and observe durable or exported effects. When the
  canonical tour covers the change, pair a focused public integration test
  with fresh execution of the affected Jupyter journey. Keep the notebook
  pair and its [coverage ledger](../../../examples/notebooks/coverage.json)
  consistent. Outside the tour, use the relevant public integration path.
- For [property-based verification](../property-based-verification/SKILL.md),
  target invariants such as canonical serialization or bundle round trips.
  Extend the owning suite when generated cases add coverage. The skill's
  examples are teaching assets. Use the SDK's own contracts and test inputs.
- For [formal verification](../formal-verification/SKILL.md) of critical
  interleavings, pair the bounded model with a concrete SDK regression.
  Follow the [discovery lease example](references/formal-verification.md).

Report which adapter, input mode and revision each result covers. Separate
scripted inference from live results and SQLite from PostgreSQL. Identify
cached, skipped, failed or unavailable checks and the claims left open.
