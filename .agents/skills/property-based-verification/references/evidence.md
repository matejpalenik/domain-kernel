# Verification Evidence

## PBV-008 — Counterexample Analysis and Regression

### Requirements

- Retain the smallest observed failing input or history and its replay information.
- Establish whether the failure results from a product defect, incorrect property,
  invalid generator, oracle error, nondeterminism, or environment failure.
- Reproduce against the real implementation where feasible. Record the observed
  behavior and the required behavior in the project's terms.
- Change a property or generator only when evidence establishes that it is
  incorrect or an authorized requirement has changed. Do not exclude a valid
  failing input to achieve a pass.
- Preserve a meaningful discovered regression as a stable example or executable
  check when appropriate. Keep general exploration active after resolving the defect.
- Report defects outside authorized repair scope; do not silently fix unrelated code.

## PBV-009 — Verification Sensitivity

**Applicability:** A new or materially changed property guards a consequential
business, security, integrity, or regression guarantee.

### Requirements

- Demonstrate that the property can detect a representative violation where
  practical, for example by running it against the original defect or an isolated
  defective variant of the actual implementation.
- The negative control MUST fail because the specified property is violated,
  not because the test cannot compile, launch, or reach the operation.
- Restore the intended implementation and rerun the relevant checks. Do not
  leave intentionally defective product code or modify unrelated user changes.
- When a negative control cannot be performed safely or proportionately, record
  the limitation. Do not claim that a hypothetical mutation was executed.

Use targeted mutation testing only when the benefit justifies the tool and cost.
A surviving mutant is evidence to investigate, not automatic proof of a defect.

## PBV-010 — Results and Scope

### Requirements

- Report the property, source requirement, actual test target, executed command,
  result, relevant exploration settings, and observed counterexample when present.
- Distinguish passing execution, observed failure, blocked execution, and a check
  not performed. Record environmental and coverage limitations.
- Report added dependencies and material deviations from existing test conventions.
- Run relevant example tests and project checks; do not replace their required
  coverage with generated tests.
- Do not claim exhaustive input coverage, mathematical proof, or verified
  production concurrency from a passing generated test.

When applicable, report task completion according to GE-117. An isolated passing
property does not establish completion of a broader implementation task.
