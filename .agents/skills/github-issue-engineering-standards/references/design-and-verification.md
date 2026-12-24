# Program design and verification

## ISS-006 — Resolve consequential design choices

**Applicability:** A design choice affects a supported interface, an invariant,
a shared boundary, operational risk or the cost of reversing the change.

### Requirements

- The issue MUST identify or link the governing design. Resolve choices
  that affect correctness before dependent implementation. Mark proposals
  as such until the decision is supported.
- Specify the relevant call path, ownership, inputs, outputs, errors, state
  transitions and enforcement points. Explain how the chosen mechanism
  enforces the guarantee where a signature alone leaves room for error.
- Distinguish binding design constraints from implementation choices the
  agent MAY make. Cite established designs directly. Use signatures, diagrams
  or decision tables only where they remove material ambiguity.

### Verification

Trace one action from the caller to the component enforcing each guarantee
and back to the caller. If two reasonable designs could yield incompatible
behavior, identify the governing decision or record the unresolved choice.
Leave equivalent private implementations open.

## ISS-007 — Define failure behavior and protected effects

**Applicability:** Failure, invalid input, permissions, external calls, shared
state, persistence or timing can affect the outcome.

### Requirements

- For each material failure, the issue MUST define the initial state, triggering
  condition, observable response and resulting state. Specify required and
  prohibited writes, disclosures or external effects.
- Where relevant, the issue MUST distinguish failure before an effect, a
  confirmed effect and an uncertain outcome. State who may retry or recover,
  what survives restart and how duplicates or competing operations resolve.
- Identify the applicable invariants and the boundary that protects each.
  Include access rules, resource limits and cleanup where they affect the result.

### Verification

Change one relevant condition at a time, such as caller, version or point
of interruption. Predict the result and count the permitted effects in each
case. Check the persisted or external result as well as the returned error.
Flag any sequence that requires the implementer to choose a recovery policy.

## ISS-008 — Map requirements to decisive checks

### Requirements

- Each mandatory obligation or prohibition MUST map to at least one acceptance
  criterion with an observable pass condition. Every mandatory criterion
  MUST trace back to the obligation it checks.
- Each criterion MUST specify the starting conditions, action, expected
  observations and method of checking them. Cover normal, negative, boundary,
  interaction and recovery cases that can change the verdict.
- The verification plan MUST identify the environment, inputs, reproducible
  command or procedure, affected regression checks and evidence to retain.
  State required independent review or acceptance where applicable.
- Shared setup MAY be stated once. One check MAY cover several obligations
  when each outcome can be judged separately.

### Verification

Trace mandatory obligations to checks and back. Flag missing coverage,
unexplained checks or rows that pass merely because a command ran. For a
new feature, a reproducible procedure can specify a check still to be written.
Mark planned checks separately from executed results.

## ISS-009 — Establish expected results independently

### Requirements

- Authors MUST derive expected results from the governing requirement, a
  hand-checked fixture, an independent observation or another justified reference.
  A check MUST NOT use the implementation under test as its sole authority.
- Select test, analysis, inspection or design review to match the claim.
  Use real infrastructure for infrastructure guarantees. Identify the limits
  of doubles, simulations and environment coverage.
- Reviewers MUST perform the [ambiguity challenge](issue-readiness-rubric.md#ambiguity-challenge)
  before scoring. Record the competing behavior and observation that rules
  it out, or identify the mandatory check that remains unresolved.
- For each material risk, authors SHOULD include the closest case that
  changes the expected outcome or exposes a plausible incorrect solution.

### Verification

Describe a plausible implementation that gets the main example right but
violates a mandatory rule. Identify the exact observation that would fail.
If the proposed checks would all pass, strengthen the checks or resolve the
missing requirement. For prohibited effects, identify an observer able to
detect the effect if it occurred.

### Examples

A depot application that rejects every file passes a test for rejecting a
broken warehouse catalog. First open the [valid catalog](worked-example.md)
and look up “product” at revision 3. Then remove the retirement record and
check the reason for refusal so an unrelated parsing error cannot satisfy
the test.

For offline recovery, disabling the default provider might leave a stage
with its own provider. Trace every dispatch route. Try a cache miss with
a recording double on just that stage. Identify the required result and
observe the number of attempted sends. Use no live provider.
