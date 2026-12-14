# Delivery and Review

## TD-008 — Evolution and Compatibility

**Applicability:** A design changes existing behavior, interfaces, stored data,
configuration, or deployment.

### Requirements

- Identify affected consumers, existing supported contracts, and deployed versions.
- Preserve compatibility and data unless an authorized requirement changes them.
- Specify migration, rollout, recovery, or rollback requirements when applicable.
  For irreversible changes, define recovery or explicitly record the limitation.
- Identify obsolete components and the conditions for their removal. Avoid
  temporary adapters unless required for compatibility or rollout.
- State any necessary sequencing across independently deployed components.
- Identify operational changes, observability needs, and release prerequisites.
- Do not approve a destructive migration, deployment, or incompatible change on
  the user's behalf.

## TD-009 — Implementation Structure

### Requirements

- Identify the implementation units and dependencies required to deliver the design.
- Prefer independently verifiable, end-to-end increments over horizontal batches
  that defer observable behavior, where the design permits.
- Establish shared foundations and resolve high-risk unknowns before dependent
  work when necessary. Coordinated migrations MAY require a different sequence.
- Each material increment SHOULD identify its outcome, affected components,
  dependencies, acceptance checks, and compatibility requirements.
- Do not create a detailed implementation plan when the design and acceptance
  criteria are sufficient. Avoid duplicating code in planning artifacts.

## TD-010 — Verification Design

### Requirements

- Each material mandatory requirement MUST have a verification method and an
  observable pass criterion. Reuse an existing requirement-to-test mapping
  when available; a short inline mapping is sufficient for ordinary work.
- Select test, analysis, inspection, or review of design according to the guarantee.
  Use multiple methods when one cannot establish the required evidence.
- Identify positive, negative, boundary, and failure conditions that materially
  affect correctness. For real system guarantees, identify the required environment
  and dependencies rather than substituting an unrelated mock.
- Verification criteria MUST derive from the intended requirements rather than
  from the proposed implementation's convenient behavior.
- Distinguish planned verification from executed verification and record limits.

### References

- [NASA Systems Engineering Handbook, Appendix D](https://www.nasa.gov/reference/system-engineering-handbook-appendix/) — verification traceability, adapted.
- [ECSS-E-ST-10-02C Rev.1](https://ecss.nl/standard/ecss-e-st-10-02c-rev-1-verification-1-february-2018/) — verification approach and evidence, adapted; no prescribed aerospace process.

## TD-011 — Design Review and Handoff

### Requirements

- Review the design against original requirements, project constraints, applicable
  standards, and the evidence from the existing system.
- Check consistency among requirements, decisions, interfaces, state transitions,
  dependency boundaries, delivery increments, and verification criteria.
- Identify material unresolved decisions, assumptions, and risks. State which
  dependents cannot proceed safely until resolution.
- Report what is decided, proposed, or blocked. Do not claim a design is approved
  without evidence of approval or a design is implemented because it was reviewed.
- Use one coherent artifact unless project requirements or the complexity of the
  design justify separation. Reference existing ADRs and specifications rather
  than reproducing them.

### Verification

Trace each material requirement to its design decision and intended acceptance
check. Inspect the artifact for contradictions, ungrounded claims, incomplete
interfaces, and unsupported guarantees.
