# Verification Evidence

## FV-011 — Verification Validity and Sensitivity

### Requirements

- Before relying on a verification result, inspect whether the stated
  property matches the intended guarantee and whether the verification
  actually checks that property.
- Establish that the relevant domain, initial states, and premises are
  feasible. For conditional properties, establish reachability or
  satisfiability of relevant antecedents. Identify vacuous, tautological,
  or unreachable checks rather than treating them as useful assurance.
- For a new or materially changed check of a consequential property,
  demonstrate that the verification detects a representative violation,
  where practical. Use an isolated defective variant, a known failing
  baseline, or an independently justified counterexample.
- Preserve the intended property and relevant assumptions when introducing
  a negative control. Confirm the failure concerns the targeted property,
  not a parser error, unrelated assertion, or broken setup.
- Restore the intended artifact or discard the isolated variant. Run
  the unchanged check on the intended candidate when feasible. Record
  both results, their scope, and the commands used.
- A negative control of a model establishes sensitivity of that model
  check, not sensitivity to defects in the production implementation.
  Identify which artifact was changed.

### Exceptions

If a representative negative control is not meaningful or cannot be
performed safely, document the reason and use other evidence appropriate
to the method, such as a feasibility check, an independent proof review,
or a known counterexample. Do not fabricate a failing run or alter the
property solely to force failure.

## FV-012 — Counterexample Analysis

**Applicability:** A verifier reports a violation, satisfying countermodel,
or failed proof obligation.

### Requirements

- Preserve the original output, relevant configuration, and counterexample
  or obligation before changing the verification artifact.
- Describe the violated property and the candidate execution, assignment,
  or failed obligation in system terminology.
- For implementation claims, inspect the candidate steps against actual
  code and external guarantees. Reproduce the violation using the
  implementation when practical and safe. A model counterexample alone
  MUST NOT be reported as a confirmed production defect.
- Classify the result as an implementation defect, design defect,
  specification error, model or encoding error, invalid assumption,
  or unresolved finding, according to available evidence. A failed
  proof attempt does not establish that its theorem is false.
- Correct specification or model errors from authoritative requirements
  and implementation evidence, not from the result desired. Recheck
  affected properties after correction.
- Report confirmed defects and unresolved findings separately. Modify
  product code only within an explicitly authorized implementation scope.

## FV-013 — Evidence Integrity

### Requirements

- Execute the selected verification command in the relevant environment.
  Capture the actual result and identify the artifact that was checked.
- Record the tool version, relevant dependencies, command, properties,
  configuration, assumptions, bounds, and results needed to interpret or
  reproduce the check.
- Use isolated verification state and resources where required. Preserve
  existing user work and evidence. Do not run destructive fault injection
  against production or shared resources.
- Verification requirements, assertions, assumptions, search bounds,
  tool settings, and quality gates MUST NOT be weakened to conceal a
  defect or obtain a passing result.
- Report an intentional change to a checked property, scope, or trust
  boundary and its effect on the strength of the result. Re-establish
  validity and sensitivity for material changes.
- Do not infer success from a command's exit status, a generated file,
  a progress message, or a self-report alone. Inspect the result of the
  required checks and identify skipped or incomplete obligations.

### Related Rules

- FV-004 — Assumptions and Bounds
- FV-014 — Verification Reporting
- FV-015 — Verification Maintenance
