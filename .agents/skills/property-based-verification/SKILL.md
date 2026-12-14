---
name: property-based-verification
description: >-
  Add, review, or maintain targeted property-based tests that execute real software with generated inputs and operation sequences. Use for invariants, round trips, parsers, state transitions, complex input domains, and reproducible generative failures. Prefer fast-check for TypeScript and Hypothesis for Python when appropriate. Do not use for routine example tests or trivial changes without a high-value property.
---

# Property-Based Verification

## Scope

Establish empirical evidence of correctness across generated inputs and
execution sequences. Property-based tests complement existing unit, integration,
contract, and end-to-end tests. They do not prove a universal property. Use a
small set of high-value properties and the project's existing test runner.

## Engineering Standards

Apply GE-034, GE-057, GE-075/076 for invariants, nondeterminism, and contracts;
GE-089–096, GE-098, GE-105, and GE-117 for testing and evidence; TS-089/090/091/092/093/095/098 and PY-29/30/31 for the relevant language/toolchain. Preserve
Zod, Pydantic, domain construction, strict typing, and the project's test
conventions. Prefer real domain objects; use real infrastructure for claims
about database or distributed guarantees.

Apply higher-priority instructions, authorized requirements, project standards,
contracts, and established conventions. Report conflicts before incompatible
changes. Preserve unrelated work. This skill does not require another skill.
When installed, load the applicable general-engineering-standards and language
skills and apply their requirements at their stated normative strength.

## Requirements Specification

Interpret uppercase MUST, MUST NOT, SHOULD, SHOULD NOT, and MAY according to
[RFC 2119](https://www.rfc-editor.org/rfc/rfc2119) and
[RFC 8174](https://www.rfc-editor.org/rfc/rfc8174) (BCP 14). Justify material
departures from recommendations in the existing task report. Applicability and
normative strength are independent. Rules use stable identifiers, complete
statements, and a Requirements section. Include applicability, exceptions,
rationale, verification, examples, related rules, and references only when useful.
Follow the requirements-writing principles of the [NASA Systems Engineering
Handbook, Appendix C](https://www.nasa.gov/reference/system-engineering-handbook-appendix/)
and [ECSS-E-ST-10-06C](https://ecss.nl/standard/ecss-e-st-10-06c-technical-requirements-specification/),
and ASD-STE100 technical writing principles. These are tailored conventions,
not a claim of full aerospace lifecycle or standards compliance.

## Workflow

1. **Select the target.** Identify a consequential invariant or input/sequence
   space not adequately covered by example tests. Inspect existing tests and
   decide whether generated testing adds useful evidence (PBV-001).
2. **Specify the property.** Derive expected behavior from requirements or
   contracts independently of the implementation. Choose relevant valid and
   invalid input classes and a meaningful oracle (PBV-002/003).
3. **Prepare the runner.** Reuse the current runner, package manager, and test
   conventions. Add a test-only dependency only if needed (PBV-004). Load the
   relevant language reference for setup and examples.
4. **Implement and run.** Exercise actual public behavior with fresh state per
   generated case. Use stateful tests only for meaningful sequences; keep
   exploration and runtime bounded according to risk (PBV-005/006/007).
5. **Investigate and retain failures.** Reproduce the smallest counterexample,
   distinguish defects from invalid generators or oracles, and preserve a stable
   regression. Demonstrate sensitivity for consequential properties where
   practical (PBV-008/009).
6. **Review and report.** Run affected example tests and applicable project
   checks. Report the properties, execution evidence, scope, and limitations
   (PBV-010).

## Reference Routing

Load only references relevant to the task. Use project-owned formats when they
provide equivalent information. Templates illustrate content, not mandatory files.

| Task | Reference |
|---|---|
| Property selection, independent oracles, input design | [Property and generator design](references/properties-and-generators.md) |
| Setup, budgets, stateful testing, isolation | [Execution strategy](references/execution.md) |
| TypeScript and fast-check | [fast-check](references/fast-check.md) |
| Python and Hypothesis | [Hypothesis](references/hypothesis.md) |
| Counterexamples, sensitivity, regression, reporting | [Verification evidence](references/evidence.md) |

## Completion

Deliver the smallest justified set of executable property tests and required
configuration changes. Run them using the existing runner, retain ordinary
example tests, and report actual commands and results. Use the optional
[property verification report template](assets/property-verification-report-template.md)
when a durable record is warranted. A passing generated test establishes only
observed behavior for the explored inputs and conditions.
