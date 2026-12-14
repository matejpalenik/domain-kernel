# Properties and Specifications

## FV-001 — Verification Scope

### Requirements

- Identify the required guarantee from the task, authoritative requirements,
  contracts, or established behavior. Resolve material ambiguity before
  asserting a correctness property.
- The verification target MUST identify the design, model, proof, or
  implementation revision and the relevant boundary.
- The verification objective MUST identify the harm or incorrect behavior
  the property excludes, or the required progress it establishes.
- Select properties according to consequences of failure, complexity of
  the behavior, and the assurance provided by existing checks.
- Preserve the intended property when a check fails. Change the property
  only to correct a specification error or reflect an authorized change
  in the underlying requirement. Record the reason and source.

## FV-002 — Verification Method Selection

### Requirements

Select a method that establishes the required guarantee within the task's
constraints. Consider existing tooling, supported languages, execution
semantics, proof cost, and reproducibility.

| Required assurance | Candidate method | Evidence established |
|---|---|---|
| Reachability, safety, and progress under interleavings | Explicit-state or symbolic model checking | Properties of the explored or symbolically checked transition system, under the stated assumptions. |
| An input/output relation or constraint holds | SMT or SAT solving | Satisfiability or unsatisfiability of the encoded formula. |
| A bounded execution of actual code satisfies a property | Bounded program verification | Property within the encoded implementation semantics and stated bounds. |
| A property holds for all inputs or executions described by a specification | Deductive verification or theorem proving | A checked theorem or discharged obligations relative to their formal semantics and assumptions. |
| Counterexamples across generated inputs or operation sequences | Property-based testing or fuzzing | Observed behavior over executed cases, not a general formal proof. |

- Prefer the project's suitable existing verification method. For new
  concurrent or distributed system models, consider TLA+ with TLC.
  For deductive proofs, consider Lean 4 or an established verifier for
  the implementation language. For constraint problems, consider an
  SMT solver such as Z3. These are options, not required dependencies.
- Use conventional testing where formal assurance is unnecessary.
- Combine methods when a single method does not establish the guarantee.
  For example, model checking may establish a protocol invariant while
  integration tests check the implementation's database atomicity.

### Exceptions

When formal verification is impractical or the tool is unavailable,
use an appropriate alternative within the authorized scope. Report what
remains unverified. A test result MUST NOT be classified as a formal proof.

## FV-003 — Property Definition

### Requirements

- Each checked property MUST express an identifiable requirement in plain
  technical language and a precise formal statement appropriate to the
  method. Use existing requirement identifiers where available; otherwise
  assign local property identifiers when multiple properties require
  distinct results.
- State the relevant state, inputs, transitions, outputs, and observation
  boundary. Define what constitutes a violation.
- Distinguish safety properties, liveness properties, state invariants,
  and behavioral equivalence. Use the distinction to select the check.
- Specify preconditions and postconditions for operations when their
  relation is part of the guarantee. Identify the state and effects an
  operation is permitted to change.
- Define the relation being checked for equivalence. Preserve required
  observable results, failures, and effects, not internal representation.

### Examples

| Property | Example |
|---|---|
| Safety invariant | At most one worker holds an authorized claim on a job at any point in the modeled execution. |
| Liveness | Every eligible queued job eventually reaches a terminal state, provided the required scheduling and recovery assumptions hold. |
| Operation contract | A successful debit reduces the balance by the requested amount; an unsuccessful debit leaves the account unchanged. |
| Equivalence | For every supported input, the replacement parser produces the same result or specified failure as the reference parser. |

These examples specify properties, not implementation requirements.

## FV-004 — Assumptions and Bounds

### Requirements

- The verification specification MUST identify assumptions required for
  its result, including applicable input restrictions, environmental
  guarantees, fairness, fault model, resource limits, and trust boundaries.
- Distinguish guarantees enforced by the implementation from assumptions
  about callers, schedulers, storage systems, or external services.
- Record finite bounds, abstraction limits, search restrictions, and
  omitted behavior when they affect the result. Justify bounds against
  the intended property and report the behavior outside them.
- Verify that assumptions admit relevant inputs, initial states, and
  executions. An inconsistent or unreachable premise MUST NOT establish
  assurance of the intended behavior.
- The specification MUST NOT assume the property it is intended to
  establish unless the assumed property is an explicit, independently
  established contract of a separate component.

### Related Rules

- FV-006 — Semantic Fidelity
- FV-011 — Verification Validity and Sensitivity

### References

- [NASA Systems Engineering Handbook, Appendices C and D](https://www.nasa.gov/reference/system-engineering-handbook-appendix/) — requirement quality and traceability; informative.
- [ECSS-E-ST-10-02C Rev.1, Verification](https://ecss.nl/standard/ecss-e-st-10-02c-rev-1-verification-1-february-2018/) — verification principles; informative, not lifecycle adoption.
