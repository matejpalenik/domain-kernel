---
name: formal-verification
description: >-
  Specify, verify, review, and maintain formal correctness properties of
  software and system designs. Use for explicit requests to prove invariants,
  model-check state machines, verify concurrent or distributed protocols,
  analyze counterexamples, audit proofs, or update formal verification after
  implementation changes. Use when critical correctness guarantees require
  assurance beyond conventional testing. Do not use for routine testing,
  linting, or ordinary code review without a formal verification objective.
---

# Formal Verification

## Scope

Establish evidence for a specified correctness property of a design,
implementation, or formal model. This skill is language-independent and
requires no other skill. It does not prescribe software architecture,
programming languages, or a development lifecycle.

Apply the authorized task scope and project requirements. Preserve existing
verification tools and conventions unless a change is authorized. Do not
modify product code, revise intended guarantees, or introduce project-wide
verification infrastructure without authorization.

## Requirements Specification

Interpret uppercase MUST, MUST NOT, SHOULD, SHOULD NOT, and MAY according
to [RFC 2119](https://www.rfc-editor.org/rfc/rfc2119) and
[RFC 8174](https://www.rfc-editor.org/rfc/rfc8174) (BCP 14). Justify material
departures from recommendations in the verification report.

Rules use stable FV-NNN identifiers, descriptive titles, and concise,
verifiable requirements. Applicability, Exceptions, Rationale, Verification,
Examples, Related Rules, and References are included only when useful.
Follow the requirements-writing principles of the NASA Systems Engineering
Handbook, Appendix C, and ECSS-E-ST-10-06C, and the technical writing
principles of ASD-STE100. These are tailored authoring conventions, not a
claim of formal compliance with an external standard.

## Workflow

1. **Establish scope.** Identify the intended property, affected system,
   requirements, existing verification artifacts, and target revision.
   Determine whether the task concerns a design, actual implementation,
   existing proof, or verification maintenance. Use FV-001 and FV-002.
2. **Specify the property.** Identify relevant state, inputs, transitions,
   observables, assumptions, and failure conditions. State the property
   independently of the verification result. Use FV-003 and FV-004.
3. **Select the method.** Use existing suitable tools. Select the least
   complex method that can establish the required guarantee. Load the
   applicable method reference; do not install unrelated tools. If a required
   tool is absent, obtain any necessary authorization before installation or
   external execution.
4. **Construct or inspect the verification artifact.** Establish the link
   between the property, specification, model or proof, and covered code.
   Preserve actual atomicity, failure, and execution semantics when
   making implementation claims. Use FV-005 and FV-006.
5. **Execute and validate.** Run the appropriate checker or verifier.
   Check feasibility, non-vacuity, and sensitivity to representative
   violations. Preserve evidence and investigate counterexamples. Use
   FV-011 through FV-013.
6. **Report and maintain.** Classify each result, identify its precise
   scope and limitations, and record a reproducible command and revision.
   For maintained checks, assess drift and update coverage. Use FV-014
   and FV-015.

For an existing check, inspect its original property and run the unchanged
check where practical before modifying the artifact. For a maintenance-only
or review-only task, report product defects rather than changing the product.

## Reference Routing

Load the specification and evidence references for substantive verification.
Load correspondence guidance for implementation claims, the applicable method
reference for the selected technique, and FV-014 for reporting. Load FV-015
when maintaining or relying on existing verification artifacts.

| Task | Reference |
|---|---|
| Scope, method selection, properties, and assumptions | [Properties and Specifications](references/properties-and-specifications.md) |
| Model fidelity, source traceability, implementation semantics | [Implementation Correspondence](references/implementation-correspondence.md) |
| State machines, concurrency, retries, distributed systems | [Model Checking](references/model-checking.md) |
| SMT, bounded verification, implementation-level contracts | [Code and Constraint Verification](references/code-and-constraint-verification.md) |
| Deductive proofs, theorem provers, trusted assumptions | [Theorem Proving](references/theorem-proving.md) |
| Non-vacuity, sensitivity, counterexamples, results | [Verification Evidence](references/verification-evidence.md) |
| Reproducibility, maintained checks, stale artifacts, reporting | [Verification Maintenance](references/verification-maintenance.md) |

## Completion

Report each property using the result classifications in FV-014. Use the
project's existing report format or the [verification report template](assets/verification-report-template.md).
A concise response is sufficient for an isolated verification task. Persist
artifacts only when requested, required by the project, or authorized for
repeatable verification.

A successful tool run, a bounded search, a model proof, and a proof about
production code establish different guarantees. Report only the guarantee
supported by the actual verification evidence. When a tool is unavailable,
a result is incomplete, or implementation correspondence is uncertain,
report the limitation and the remaining work. Do not substitute a claimed
formal proof with passing tests or source inspection.
