# Requirements and Research

## Scope

Establish the problem and current system before selecting a solution. Research
records describe the existing system; design records describe the proposed one.

## TD-001 — Design Scope and Proportionality

### Requirements

- Identify the intended outcome, consumers, authorized changes, and acceptance criteria.
- Design effort SHOULD reflect uncertainty, cost of rework, and failure consequences.
- Resolve expensive or irreversible decisions before designing dependent components.
- A routine change with an established design does not require a separate design document.
- Design-only work MUST NOT modify product code without authorization. An authorized
  prototype MAY answer a specific feasibility question; identify it as a prototype.
- Preserve unrelated work and existing compatibility obligations.

### Related Rules

TD-004, TD-009, TD-011.

## TD-002 — Requirements and Verification Criteria

### Requirements

- Requirements MUST express the intended observable outcome or constraint.
- Use BCP 14 normative terms for newly authored requirements unless the project
  specifies another convention. Preserve the wording and strength of externally
  mandated requirements; do not silently promote recommendations.
- Distinguish functional behavior, quality attributes, interfaces, constraints,
  acceptance criteria, and design decisions.
- Required guarantees MUST identify the responsible system or component and
  the conditions under which they apply.
- Use stable requirement identifiers when multiple requirements need traceability.
  Reuse project identifiers rather than creating a parallel catalogue.
- Requirements SHOULD be individually understandable, necessary, consistent,
  feasible, and verifiable. State measurable limits or tolerances when established.
- Identify a verification method for each material mandatory requirement.
- Source requirements from authorized instructions, product contracts, project
  decisions, and applicable specifications. Do not infer new product requirements
  from an example or implementation accident.
- Distinguish approved requirements from proposed requirements and assumptions.
  Do not invent numerical targets, approval, user intent, or regulatory obligations.
- Resolve material uncertainty using available evidence. Request clarification
  when an unresolved choice changes the intended outcome or required guarantees.
  Continue independent work where feasible.

### Examples

Weak: "Make processing reliable and fast."

Verifiable: "A retried request with the same idempotency key and equivalent
payload MUST NOT create an additional committed reservation within the agreed
key scope and retention period." Establish the key scope, retention and
response semantics from requirements; do not assume them.

### References

- [NASA Systems Engineering Handbook, Appendix C and D](https://www.nasa.gov/reference/system-engineering-handbook-appendix/) — requirement quality and verification traceability, adapted.
- [ECSS-E-ST-10-06C](https://ecss.nl/standard/ecss-e-st-10-06c-technical-requirements-specification/) — technical requirements specification, adapted.

## TD-003 — Evidence-Based System Research

### Requirements

- Identify the current revision, relevant uncommitted changes, and affected components.
- Inspect actual entry points, callers, contracts, data ownership, dependency
  direction, configuration, migrations, tests, and decisions relevant to the change.
- Trace execution paths through actual component boundaries, including external
  consumers and failure paths when relevant. Inspect the supported version of a
  dependency before relying on its behavior.
- Material findings MUST cite a resolvable source location, observed command
  result, contract, or decision. Distinguish observation from inference.
- Record unknowns and evidence gaps. A missing source reference is not evidence
  that a capability does not exist.
- Do not use research to silently redefine the requested behavior.
- For greenfield work, identify the available environment, integration contracts,
  platform restrictions, and known constraints instead of inventing existing code.

### Verification

Check material claims against the cited source and revision. Identify any
relevant paths or consumers that could not be inspected.

### References

- [HumanLayer workflow phases](https://docs.humanlayer.com/explanation/workflow-phases) — separation of investigation, decisions, and implementation, informative.
