# Implementation Correspondence

## FV-005 — Verification Traceability

**Applicability:** Verification of an existing implementation or a claim that
a formal artifact represents production behavior.

### Requirements

- Each implementation claim MUST identify the covered source revision,
  components, operations, and relevant contracts.
- Map property-relevant state, actions, and observations to source symbols,
  persistence operations, or external contracts. Include all relevant
  writers and entry points within the claimed boundary.
- Record unmapped behavior and assumptions about components outside the
  boundary.
- Establish correspondence through source inspection, executable checks,
  verified translation, refinement arguments, or a combination appropriate
  to the claim. A handwritten mapping alone does not establish a formal
  refinement proof.
- Distinguish a design-level result from an implementation-level result.
  If the design has not been implemented, identify the implementation
  obligations that remain.

### Verification

Inspect the source at the recorded revision. Confirm that each mapped action
is possible, that relevant implementation actions are represented, and that
the property observes the required effect. Where practical, exercise
representative model paths against the implementation. For a universal
implementation claim, establish the applicable refinement, translation, or
implementation-level proof obligations; sampled execution is not sufficient.

## FV-006 — Semantic Fidelity

**Applicability:** Verification artifacts that abstract software execution.

### Requirements

The verification artifact MUST preserve behavior relevant to the property.
In particular:

- Model concurrent steps at their actual atomicity boundaries. Do not
  combine a read, decision, and write into an atomic action unless the
  implementation or an established external contract guarantees it.
- Represent relevant state transitions, error paths, cancellation,
  retries, crashes, recovery, duplicate operations, ordering, and external
  effects when they can affect the property.
- Preserve relevant numerical semantics, including bounded integer
  arithmetic, floating-point behavior, overflow, or rounding. Do not
  substitute mathematical integers for machine numbers without establishing
  that the abstraction is valid.
- Identify database isolation, conditional writes, locks, fencing,
  transaction boundaries, message-delivery guarantees, and other external
  semantics relied upon by the model. Verify the guarantees against the
  actual configuration or supported contract.
- Justify abstractions and state reductions relative to the property.
  For safety claims, omitting relevant reachable behavior can invalidate
  the result. For liveness claims, also preserve the relevant progress
  and fairness semantics.

### Examples

Two workers read an unclaimed job and later write a claim. A model that
combines the read and write into one atomic transition excludes the race
between the workers. Model the two steps separately unless the implementation
uses a verified atomic acquisition operation. See the
[acquisition example](../assets/examples/acquisition/README.md).

### Related Rules

- FV-004 — Assumptions and Bounds
- FV-007 — Model Checking
- FV-015 — Verification Maintenance
