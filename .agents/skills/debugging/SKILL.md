---
name: debugging
description: >-
  Investigate and correct software defects through evidence-based causal
  analysis. Use for uncertain causes, intermittent failures, regressions,
  misleading symptoms, cross-component defects, failed repair attempts, or
  explicit debugging and root-cause analysis requests. Do not activate solely
  for routine compiler diagnostics, obvious local corrections, or ordinary
  implementation-time checks.
---

# Debugging

## Scope

Establish the cause of an observed failure sufficiently to justify an effective
correction and verify its outcome, including defects in build and verification
tools. Scale investigation to risk. Diagnosis does not authorize implementation,
deployment, or destructive operations.

## Engineering Standards

Apply project requirements and established contracts. When installed, use the
applicable general and language-specific engineering standards, particularly
GE-101 and GE-102 (precedence and scope), GE-105 and GE-117 (verification and
completion), GE-112 and GE-114 (safe diagnostics and cleanup), and GE-096
(automated enforcement). This skill has no mandatory companion dependency.

Use uppercase MUST, MUST NOT, SHOULD, SHOULD NOT, and MAY according to
[RFC 2119](https://www.rfc-editor.org/rfc/rfc2119) and
[RFC 8174](https://www.rfc-editor.org/rfc/rfc8174). Apply the collection's
requirements-writing conventions based on NASA, ECSS, and ASD-STE100.
The external sources inform this method; full standards compliance is not claimed.

## Workflow

1. Characterize the failure and establish reproduction or alternative evidence
   (DBG-001).
2. Form testable causal hypotheses and select discriminating observations
   (DBG-002).
3. Execute controlled investigations. Reassess contradicted assumptions and
   repeat only while further investigation is justified (DBG-003/004).
4. Recommend or implement an authorized correction (DBG-005).
5. Verify the outcome, record the disposition, and identify any process-assessment
   referral (DBG-006).

Combine steps when evidence already establishes the cause. Use application,
property-based, or formal verification when their respective assurance methods
are appropriate. Do not require another skill or a new tool for every investigation.

## References

| Task | Reference |
|---|---|
| Characterization, causal hypotheses, experiments, reassessment | [Scientific investigation](references/scientific-investigation.md) |
| Correction, verification, reporting, and process feedback | [Correction and closure](references/correction-and-closure.md) |

## Completion

Record the failure, material evidence, cause confidence, recommended action,
implemented modifications, repeated checks, and disposition. Use the existing
issue or report, or the [debugging record template](assets/debugging-record-template.md).
Use the [process assessment referral template](assets/process-assessment-referral-template.md)
when DBG-006 requires or recommends referral. Link existing evidence rather than
copying it. A concise inline record is sufficient unless persistent tracking is
warranted. Do not claim a correction, root cause, or process improvement was
verified without corresponding evidence.
