# Code and Constraint Verification

## FV-008 — Constraint-Based Verification

**Applicability:** A property encoded as logical constraints for a SAT or
SMT solver.

### Requirements

- Encode the property, its domain, and assumptions in the solver's formal
  semantics. Check whether a violating assignment exists by asserting the
  assumptions and negation of the property, or use an equivalent sound
  formulation.
- Check that the assumptions are satisfiable. Check the feasibility of
  relevant antecedents before interpreting an unsatisfiable violation
  query as evidence.
- Preserve the relevant implementation semantics. Uninterpreted functions,
  axioms, mathematical arithmetic, and partial encodings MUST NOT be
  treated as verified implementations of code.
- Interpret a satisfying violation query as a candidate counterexample,
  an unsatisfiable query as absence of a satisfying violation within its
  encoding, and an unknown or interrupted query as inconclusive.
- Record the query, logic, tool version, result, relevant solver options,
  and assumptions. Check whether a requested proof certificate was
  generated and independently checked before claiming certificate-based
  assurance.

### Examples

This standalone SMT-LIB illustration concerns mathematical integers only.
It checks whether a permitted debit can produce a negative balance. It
makes no claim about implementation arithmetic or concurrency.

```smtlib
(set-logic QF_LIA)
(declare-const balance Int)
(declare-const amount Int)
(assert (>= balance 0))
(assert (> amount 0))
(assert (<= amount balance))
(check-sat)
(push 1)
(assert (< (- balance amount) 0))
(check-sat)
(pop 1)
```

The first query is expected to return `sat`; the second is expected to
return `unsat`. Remove the upper bound on the debit amount in an isolated
variant and repeat the queries. The second query is then expected to return
`sat`. These are expected results, not recorded solver executions.

### References

- [Z3 Guide, Logic](https://microsoft.github.io/z3guide/docs/logic/intro/) — solver usage and logical modeling; informative.
- [SMT-LIB](https://smt-lib.org/) — interchange language and supported theories; apply the version supported by the selected solver.

## FV-009 — Implementation-Level Verification

**Applicability:** A verifier analyzes actual implementation code or a
semantics-preserving translation of it.

### Requirements

- Use a verifier that supports the target language, runtime semantics,
  and required property. Record supported constructs and relevant
  limitations.
- Establish operation contracts, relevant invariants, and permitted
  effects. Check preconditions at callers or identify them as explicit
  external obligations. A method proof that assumes a valid input does
  not prove that its callers supply valid inputs.
- Disclose loop unwinding limits, recursion bounds, excluded paths,
  unchecked external calls, trusted stubs, unsupported constructs, and
  assumptions when they restrict the assurance.
- Distinguish bounded verification from unbounded proofs. A bounded
  verification result MUST NOT be reported as unbounded unless the
  required completeness or induction obligations have been established.
- Inspect the verifier's complete result for failed, skipped, assumed,
  timed-out, or otherwise undischarged obligations. A partial set of
  discharged obligations MUST NOT establish the complete property.

### Exceptions

If no suitable code-level verifier exists for the implementation, verify
its design or formal model when appropriate. Complement it with checks of
actual implementation behavior. Generated-input and stateful property
based tests SHOULD be considered where they exercise relevant paths.
Record their seed, reproduction parameters, and executed scope when used.
Do not claim that such tests establish a mathematical proof.

### Related Rules

- FV-005 — Verification Traceability
- FV-006 — Semantic Fidelity
- FV-011 — Verification Validity and Sensitivity
