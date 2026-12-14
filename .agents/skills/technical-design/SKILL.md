---
name: technical-design
description: >-
  Develop and review software technical designs from requirements and existing code. Use for system or program design, architectural decisions, interface and state modeling, high-impact changes, migrations, or implementation structure. Do not use for routine changes whose design is established or for code implementation alone.
---

# Technical Design

## Scope

Produce a design that is grounded in requirements and the existing system and is
sufficient for implementation and verification. Use this skill for greenfield
and existing projects. Scale the output to the uncertainty and consequences of
rework. Design does not authorize implementation, migration, or deployment.

## Engineering Standards

The design uses the requirements quality and verification principles adopted by
general-engineering-standards. Apply GE-101/102/104 for scope and architecture,
GE-009/015/017 for boundaries where applicable, GE-025/034 for state and
invariants, GE-103/113 for compatibility and migrations, GE-105/117 for evidence,
and GE-115/118/119 for decisions, standards, and writing. Apply applicable TS
or PY rules to program design and examples. Do not introduce DDD, new layers,
or infrastructure solely because the standards describe them.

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

1. **Frame.** Identify the intended outcome, authorized scope, affected users,
   requirements, constraints, and consequential unknowns (TD-001/002).
2. **Research.** Inspect the current code, contracts, configuration, tests,
   decisions, and relevant specifications. Separate observed facts from proposed
   changes and assumptions (TD-003).
3. **Choose a design.** Evaluate consequential alternatives. Establish required
   system boundaries, ownership, data flows, and quality attributes (TD-004/005).
4. **Define program structure.** Specify the relevant types, interfaces, state
   transitions, invariants, failure handling, and integration contracts (TD-006/007).
   Address compatibility, deployment, and security where relevant (TD-008).
5. **Structure delivery.** Define independently verifiable implementation
   increments and acceptance checks (TD-009/010). Do not prescribe file-by-file
   edits when a clear contract is sufficient.
6. **Review and hand off.** Check the design against the requirements, sources,
   project standards, and affected consumers. Identify unresolved decisions,
   risks, and the evidence required before release (TD-011).

## Reference Routing

Load only references relevant to the task. Use project-owned formats when they
provide equivalent information. Templates illustrate content, not mandatory files.

| Task | Reference |
|---|---|
| Scope, requirements, uncertainty, source research | [Requirements and research](references/requirements-and-research.md) |
| Architectural decisions, components, ownership, quality attributes | [System design](references/system-design.md) |
| Program interfaces, domain invariants, failure and integration design | [Program design](references/program-design.md) |
| Compatibility, sequencing, acceptance checks, review | [Delivery and review](references/delivery-and-review.md) |

## Completion

Deliver a concise design or the project's existing design artifact. Use the
[technical design template](assets/technical-design-template.md) when a durable
design is justified, and the [implementation structure template](assets/implementation-structure-template.md)
only when sequencing requires a separate artifact. Include a verification
approach, decisions, source evidence, and unresolved questions. A design review
can establish design consistency, not implementation correctness. Do not report
implementation checks as completed unless executed.
