# Scientific Investigation

## DBG-001 — Failure Characterization

### Requirements

- Identify the affected software item, revision or build, relevant configuration,
  discovery stage, and impact. Apply the project's severity criteria.
- Establish expected behavior from an authoritative requirement or contract and
  distinguish it from the observed failure.
- Reproduce the failure before correction where practical. Retain the command,
  inputs, preconditions, and observed result, or the available failure evidence.
- For intermittent failures, record observed frequency and conditions when known.
  Failure to reproduce MUST NOT be treated as evidence of absence.

### Related Rules

DBG-006.

## DBG-002 — Causal Hypotheses

### Requirements

- Claims about causes MUST identify the causal mechanism and supporting evidence
  from source inspection, observed behavior, or a justified experiment.
- When the cause is uncertain, derive testable hypotheses from observations and
  select predictions that distinguish plausible explanations.
- Seek evidence that could contradict the leading hypothesis. Correlation or
  temporal order alone MUST NOT establish causation.
- Distinguish the triggering condition, causal mechanisms, contributing factors,
  and observed consequences. Do not require a single root cause.
- Classify material hypotheses as CONFIRMED (evidence establishes the mechanism),
  SUPPORTED (affirmative evidence with material uncertainty), UNRESOLVED
  (insufficient evidence), or DISPROVEN (contradictory evidence within the
  tested conditions).

## DBG-003 — Controlled Investigation

### Requirements

- Prefer the least costly safe observation or experiment that distinguishes the
  relevant hypotheses. State the expected observation before an intervention.
- Preserve the failing baseline and control material variables. Compare the
  same conditions unless their difference is the subject of investigation.
- Use existing diagnostics and isolated resources. Account for observer effects,
  nondeterminism, stale instances, and environmental differences.
- Record material observations, interventions, and results. Protect credentials,
  sensitive data, shared environments, and unrelated user changes.
- A diagnostic intervention MUST NOT be represented as a verified correction.

### Examples

| Technique | Application |
|---|---|
| Reduction | Remove irrelevant inputs or steps while preserving the same failure. |
| Differential analysis | Compare passing and failing executions or configurations. |
| Boundary tracing | Correlate state, requests, errors, and effects across actual interfaces. |
| Bisection | Narrow a regression using a reliable discriminator; isolate the worktree and preserve uncommitted changes. |
| Replay | Reuse recorded inputs, seeds, or event histories; account for external state and timing. |
| Instrumentation | Add temporary observations where evidence is missing; assess timing effects. |
| Controlled fault injection | Exercise a relevant failure in an authorized isolated environment. |

## DBG-004 — Assumption Reassessment

### Requirements

- Reassess a hypothesis when evidence contradicts its predictions or a correction
  based on it fails. Test shared assumptions before repeating similar attempts.
- Stop when evidence supports effective correction and appropriate recurrence
  control, or further investigation is disproportionate or blocked. Record
  material uncertainty and the reason for stopping. Stopping does not establish
  resolution.
- Preserve evidence of rejected hypotheses that affects subsequent decisions.

### References

- [Google SRE, Effective Troubleshooting](https://sre.google/sre-book/effective-troubleshooting/) — hypothesis-driven troubleshooting.
- [NASA-HDBK-8739.18, Appendix B.2–B.3](https://standards.nasa.gov/standard/NASA/NASA-HDBK-873918) — proportional investigation and causal analysis.
- [Zeller and Hildebrandt, Simplifying and Isolating Failure-Inducing Input (2002)](https://www.st.cs.uni-saarland.de/publications/details/zeller-tse-2002/) — delta debugging.
- [PStack, Attack the Premise](https://github.com/cursor/plugins/blob/main/pstack/skills/principle-attack-the-premise/SKILL.md) — informative inspiration for reassessing assumptions.
