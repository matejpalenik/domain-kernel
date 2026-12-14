---
name: application-verification
description: >-
  Verify actual software behavior through supported user or consumer interfaces, including web, API, CLI, library, and distributed workflow paths. Use to establish, execute, review, or maintain repeatable project verification, reproduce defects, or prove user-visible behavior and resulting effects. Do not use merely to run routine unit tests, lint, or type checking.
---

# Application Verification

## Scope

Verify required behavior against the actual application or supported library
interface. Support greenfield and existing projects. Use the existing test and
operational infrastructure first. Establish a reusable verification guide or
small control interface only when repeated verification warrants it.

## Engineering Standards

Apply GE-090/091/094/095/105/117 for behavioral coverage, verification integrity,
and completion; GE-101/102/107/114 for authorization, dependencies, and cleanup;
GE-080/081/109/112 for security and safe diagnostics; and applicable language
standards for authored helpers. Preserve supported public contracts and
approved infrastructure. Use the project's existing E2E and integration tests
when they establish the required behavior.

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

1. **Discover.** Inspect how the project builds, launches, authenticates,
   accepts input, exposes outcomes, and cleans up. Identify existing test and
   automation capabilities, supported environments, and scope (AV-001/002).
2. **Select journeys.** Identify required user or consumer actions, independent
   pass criteria, expected side effects, and relevant failure paths (AV-003).
3. **Prepare.** Use an authorized isolated environment, verify instance identity
   and readiness, and establish test data and credentials (AV-004/005).
4. **Exercise and observe.** Drive the supported interface and verify the actual
   outcome, including required persisted or external effects. Capture evidence
   and distinguish unexecuted or inconclusive checks (AV-006/007).
5. **Make repeatable where justified.** Reuse existing scripts and tests. Create
   or update a lean project verification guide, selected journey recipes, or a
   minimal control CLI only if necessary (AV-008/009). Prove the instructions
   by executing them before describing them as working.
6. **Clean up and report.** Release only resources owned by the run, preserve
   sanitized evidence, and report findings and limits. Check maintained recipes
   against relevant changes (AV-010/011/012).

## Reference Routing

Load only references relevant to the task. Use project-owned formats when they
provide equivalent information. Templates illustrate content, not mandatory files.

| Task | Reference |
|---|---|
| Existing repository, scope, acceptance journeys | [Discovery and journey design](references/discovery-and-journeys.md) |
| Launch, identity, test isolation, credentials | [Environment and readiness](references/environment.md) |
| Web, API, CLI, library, workflows and evidence | [Driving the application](references/driving-and-evidence.md) |
| Reusable guide, project skill, control CLI | [Reusable verification](references/reusable-verification.md) |
| Cleanup, reporting and upkeep | [Reporting and maintenance](references/reporting-and-maintenance.md) |

## Completion

Report observed results against the selected journeys, the actual target and
revision, executed commands, evidence, unverified conditions, and cleanup
outcome. Use the [run report template](assets/verification-run-template.md)
if useful. For maintained verification, use the [project guide template](assets/project-verification-guide-template.md)
and [journey template](assets/journey-template.md) when equivalent project
artifacts do not exist. Do not infer untested feature coverage from a passing
journey. For blocked or shared environments, report the unmet prerequisite
rather than changing the verification target silently.
