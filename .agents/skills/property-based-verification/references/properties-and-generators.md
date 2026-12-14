# Property and Generator Design

## PBV-001 — High-Value Property Selection

### Requirements

- Select a property because its violation matters and the possible inputs or
  operation sequences make example-only coverage insufficient.
- Inspect existing tests before adding generated tests. Extend or reuse an
  existing property when it covers the same guarantee.
- Prefer a small number of independently meaningful properties over tests for
  every method, branch, getter, or implementation detail.
- Keep explicit examples for business examples, known regressions, exact
  boundaries, and conditions best explained by a fixed scenario.
- If ordinary examples or parameterized tests establish sufficient evidence,
  do not introduce a property-testing dependency solely to apply this skill.

| Candidate property | Suitable subject |
|---|---|
| Invariant preservation | Aggregate behavior and value objects |
| Rejection atomicity | Invalid commands leave required state and effects unchanged |
| Round trip | Serialization and parsing, with explicitly defined normalization |
| Metamorphic relation | Equivalent transformations preserve specified relationships |
| Reference equivalence | Optimized algorithm compared to an independent, simpler reference |
| Sequence invariant | Permitted operation histories and state transitions |

## PBV-002 — Independent Properties and Oracles

### Requirements

- State the property, its source, input domain, preconditions, and expected
  observable behavior before implementing the test.
- Execute actual production code through its supported interface. A reference
  model is an oracle, not the implementation under test.
- Expected results MUST derive from requirements, mathematics, a trusted
  reference, or independent observations. Do not compute expected results using
  the same implementation, helper, or duplicated decision logic that may fail.
- Assert relevant observable outcomes, including errors and prohibited side
  effects when part of the contract. Do not assert incidental internal calls.
- A round-trip property MUST NOT be the sole evidence of correct encoding:
  paired defects in encoder and decoder can preserve the round trip. Add
  independently defined examples or interoperability checks where necessary.
- For a metamorphic property, establish the relation independently; do not infer
  that any deterministic function is correct because repeated calls agree.

### Verification

Identify a plausible defect that would violate the property. Confirm the
assertion would distinguish it from correct behavior. See PBV-009.

## PBV-003 — Representative and Shrinkable Inputs

### Requirements

- Derive generators from the specified input domain, including relevant boundary
  values, equivalence classes, invalid inputs, and correlated values.
- Use constructive generation and dependent strategies for valid combinations.
  Prefer direct generators to excessive rejection through filters or assumptions.
- Separate properties for accepted and rejected behavior when they have distinct
  preconditions. Do not skip invalid scenarios that the contract must handle.
- Generate real domain objects through their legitimate construction paths.
  Generate raw invalid values at the boundary that is intended to reject them.
- Preserve generated inputs for shrinking; do not mutate a generator's values
  or share mutable state between cases.
- Keep generation within meaningful supported limits. Include representative
  extreme inputs; do not restrict inputs merely because they expose a defect.
- Inspect discarded inputs, health checks, and executed command coverage when
  preconditions may make the test pass without exercising the intended behavior.

### Examples

For a quota of 100 units, construct a valid initial reservation from 0 to 99
and a rejected request from the remaining capacity plus one through 100. This
ensures each generated case actually exercises rejection, rather than filtering
most independent pairs or accepting a vacuous implication.
