# Correction and Closure

## DBG-005 — Corrective Action

### Requirements

- Recommend a correction justified by the causal evidence. Address the mechanism
  at its responsible boundary and preserve required behavior and guarantees.
- Implement the correction only within the authorized scope. Do not weaken
  validation, tests, security controls, or contracts to suppress the failure.
- Authorized containment MAY precede diagnosis when necessary to reduce harm.
  Identify residual risk and distinguish containment from permanent correction.
- Remove disproven experimental modifications while preserving user work.
- Prefer structural prevention or targeted automated enforcement when justified.
  Report broader improvements outside the current scope instead of implementing them.

## DBG-006 — Verification and Closure

### Requirements

- Re-execute the original reproduction and relevant regression checks after
  correction. Demonstrate failing-before and passing-after behavior where practical.
  If reproduction is unavailable, identify alternative evidence and its limits.
- Reuse adequate existing checks. Add targeted regression coverage when a material
  guarantee is otherwise unprotected. Repeat affected checks after further changes.
- Remove temporary diagnostics and release run-owned resources. Retain authorized,
  sanitized evidence and document any remaining cleanup obligation.
- Record the software item and affected revision, problem, recommended solution,
  implemented modifications (including tests, documents, and tooling), repeated
  checks with results, and final disposition. Distinguish cause confidence from
  correction verification. Follow GE-117 when applicable; link its evidence.
- Keep one canonical record in the existing tracking system for significant or
  recurring problems, or return it for authorized retention if writes are unavailable.
  Routine tasks do not require a separate file.
- High or critical severity software nonconformances MUST be referred for process
  assessment, even if the cause is unresolved. Recurring failures and supported
  systemic weaknesses SHOULD be referred when assessment can reduce recurrence.
  Use project severity criteria or the GE review severity definitions when
  available; otherwise record impact and provisional severity with rationale.
- A referral MUST identify the problem record, assessment trigger, observed
  process evidence, suspected weakness (if any), and proposed follow-up or evidence
  needed. Where known, record a candidate preventive action and effectiveness check.
  Do not attribute a process cause without evidence or claim assessment is complete.
- Keep technical disposition and process-action closure independent. Track any
  outstanding referral or action by reference. Do not modify the factory, skills,
  quality gates, or evaluation corpus without separate authorization.

Use the project's equivalent technical disposition states, or the following:

| State | Meaning |
|---|---|
| OPEN | Diagnosis, correction, or required technical verification remains incomplete. |
| MITIGATED | Temporary containment is supported by evidence; permanent correction remains open. |
| RESOLVED | Required corrective behavior and affected guarantees have sufficient verification evidence. |
| DEFERRED | An authorized decision postpones correction with recorded residual risk and follow-up. |
| NOT_A_DEFECT | Evidence establishes that the reported behavior satisfies the applicable contract. |

A disposition is not authorization to close an external issue. A diagnosis-only
task may be complete while its defect remains OPEN. RESOLVED does not imply a
CONFIRMED cause or closed process action. Use the project's verification status
vocabulary (GE-117 when applicable). Never classify inconclusive evidence as a pass.
A referral is REFERRED only when delivered to the responsible party or recorded in
the authorized assessment queue; otherwise report NOT_YET_REFERRED and the
handoff required. Neither state establishes assessment or action closure.

### References

- [ECSS-Q-ST-80C Rev.2 (30 April 2025), §5.2.5.2](https://ecss.nl/standard/ecss-q-st-80c-rev-2-software-product-assurance-30-april-2025/) — software problem report content; adapted.
- [NASA SWE-191](https://swehb.nasa.gov/spaces/SWEHBVD/pages/102695526/SWE-191%2B-%2BSoftware%2BRegression%2BTesting) — regression testing.
- [NASA SWE-201](https://swehb.nasa.gov/spaces/SWEHBVD/pages/102695535/SWE-201%2B-%2BSoftware%2BNon-Conformances) and [SWE-202](https://swehb.nasa.gov/spaces/SWEHBVD/pages/102695536/SWE-202%2B-%2BSoftware%2BSeverity%2BLevels) — tracking and severity.
- [NASA SWE-204](https://swehb.nasa.gov/spaces/SWEHBVD/pages/102695538/SWE-204%2B-%2BProcess%2BAssessments) — assessment and corrective-action closure; referral only in this skill.
