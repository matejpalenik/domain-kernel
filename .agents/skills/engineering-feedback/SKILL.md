---
name: engineering-feedback
description: Capture material deviations from expected agent-assisted engineering behavior, unexpected human interventions, missed verification, skill selection failures, and conflicting engineering instructions. Use when explicitly requested to record engineering feedback or when local feedback capture is explicitly enabled by the project.
---

# Engineering Feedback

## Purpose

Capture actionable observations from agent-assisted engineering activities to support the continuous improvement of engineering skills, agent configurations, execution environments, and engineering workflows.

Produce concise, structured, portable feedback records that can inform the subsequent design of independently verifiable evaluation cases.

This skill records observations. It does not establish evaluation cases, perform process assessments, determine systemic root causes, or modify engineering skills.

## Normative Language

Interpret normative keywords in accordance with [RFC 2119](https://www.rfc-editor.org/rfc/rfc2119) and [RFC 8174](https://www.rfc-editor.org/rfc/rfc8174), collectively published as BCP 14.

Requirement structure follows the authoring principles of the [NASA Systems Engineering Handbook, Appendix C](https://www.nasa.gov/reference/system-engineering-handbook-appendix/) and [ECSS-E-ST-10-06C](https://ecss.nl/standard/ecss-e-st-10-06c-technical-requirements-specification/).

These publications inform requirement authoring. Their full lifecycle processes are not adopted.

## Scope

Apply this skill to material deficiencies observed during the current authorized engineering activity.

The skill supports two capture modes:

| Mode | Applicability |
|---|---|
| Manual | The user explicitly requests that an observation be recorded as engineering feedback. |
| Opt-in | Project instructions or the user explicitly authorize local feedback capture during engineering activities. |

Manual capture is available by default. Unrequested capture is disabled unless explicitly enabled.

Installation, availability, or selection as a companion skill does not constitute authorization to capture feedback.

The skill MUST remain independently usable.

When available and applicable:

- General Engineering Standards govern the underlying engineering activity.
- Engineering Artifact Management governs artifact classification, storage, retrieval, and lifecycle.
- Debugging governs investigation and resolution of software defects.

Do not introduce additional engineering activities solely to collect feedback.

## Resources

- [Feedback template](assets/feedback-template.yaml): Canonical feedback record structure and field definitions.

Load the template only when creating or updating a feedback record.

## EF-001 — Capture Authorization

### Requirements

The agent MUST create feedback records only under an authorized capture mode.

Opt-in capture MUST remain limited to material observations encountered during the current engineering activity.

The agent MUST NOT inspect unrelated conversations, sessions, repositories, historical agent activity, or user behavior for the purpose of collecting feedback.

The agent MUST NOT introduce background monitoring, telemetry, automatic submission, or external data collection.

The agent MUST NOT interrupt ordinary engineering work solely to search for potential feedback.

### Verification

Confirm that each feedback record was created under an applicable capture authorization.

Confirm that feedback capture did not require access to unrelated activities or external systems.

## EF-002 — Feedback Eligibility

### Requirements

Capture feedback when an observation identifies a material deviation from expected engineering behavior or a consequential deficiency in the engineering process.

Eligible observations include:

| Category | Description |
|---|---|
| Requirement violation | An applicable engineering requirement was not satisfied. |
| Incorrect completion | Completion was reported despite an unmet requirement or insufficient verification. |
| Missed verification | Required verification was omitted or failed to detect a material defect. |
| Scope violation | Unauthorized changes were performed or proposed for execution. |
| Skill selection failure | An applicable and available skill was not selected when its use was required or expected. |
| Unnecessary procedure | An inappropriate engineering procedure introduced material cost, complexity, or delay. |
| Instruction conflict | Applicable engineering instructions were ambiguous, contradictory, or prevented effective execution. |
| Unexpected human intervention | Human intervention was required to correct a material engineering deviation. |
| Other material deviation | An observable deficiency not adequately represented by another category. |

A feedback record MUST identify an expected behavior and a corresponding observed deviation.

The deviation SHOULD be sufficiently concrete to inform a future evaluation of the underlying engineering capability.

A software defect alone does not establish a deficiency in agent-assisted engineering.

### Applicability Exclusions

The following do not ordinarily constitute feedback-worthy deviations:

- Compiler errors, failed tests, or unsuccessful intermediate approaches that are appropriately identified and resolved.
- Expected clarification of incomplete or ambiguous requirements.
- Legitimate requests for authorization.
- Planned human review and approval.
- Human decisions concerning product requirements or architectural tradeoffs.
- Verification that discovers a defect as intended.
- Environmental limitations handled according to applicable requirements.
- Differences in personal preference that do not violate an established requirement or expectation.

An otherwise excluded observation MAY be recorded when it demonstrates a separate material engineering deficiency.

### Verification

Confirm that the record describes a material deviation rather than an expected part of the engineering process.

## EF-003 — Observation Integrity

### Requirements

The agent MUST distinguish expected behavior, observed behavior, intervention, impact, and causal assessment.

Expected behavior MUST be derived from an applicable engineering requirement, project instruction, authorized task requirement, or human-confirmed expectation.

The agent MUST NOT invent requirements retrospectively to classify an observation as a failure.

Observed behavior MUST be described using concrete, observable facts.

Distinguish direct observations from human-reported observations.

When the relevant behavior cannot be independently inspected, identify the observation as reported rather than independently verified.

Record actual and potential consequences separately where the distinction is material.

The agent MUST NOT fabricate evidence, execution results, requirement identifiers, skill invocation, model configuration, or human interventions.

### Verification

Inspect the record for unsupported conclusions, invented requirements, and ambiguous descriptions of the observed deviation.

## EF-004 — Causal Attribution

### Requirements

An engineering deviation MUST NOT be attributed to a particular skill solely because that skill was installed, available, or relevant to the task.

Record skill exposure and version information only when supported by available evidence.

Distinguish the following where relevant:

- Skill instructions were observed to be available.
- Skill instructions were observed to have been accessed.
- Skill availability or access could not be established.

Access to skill instructions does not establish adherence.

Classify causal assessment using one of the following statuses:

| Status | Meaning |
|---|---|
| `unknown` | No defensible causal explanation has been established. |
| `suspected` | Available observations support a plausible causal explanation. |
| `established` | Sufficient evidence establishes the identified cause within the stated scope. |

Potential contributing areas include instruction quality, instruction adherence, skill selection, context availability, skill composition, runtime behavior, tool limitations, task definition, and environmental constraints.

A suspected cause MUST NOT be presented as an established root cause.

The agent MUST NOT perform an additional root cause investigation solely to complete a feedback record.

### Verification

Confirm that causal attribution is proportional to the available evidence.

## EF-005 — Record Structure

### Requirements

Feedback records MUST conform to the [feedback template](assets/feedback-template.yaml).

Create one record for each independently actionable observation or closely related group of observations.

Each record MUST contain:

- Stable record identity and schema version.
- Creation timestamp and capture mode.
- Event classification.
- Relevant task context.
- Expected behavior.
- Observed behavior.
- Causal assessment.

Include skill references, intervention, impact, and evaluation suggestions when relevant and supported by available information.

Record only the minimum context necessary to understand the observation.

Use concise, factual descriptions.

Do not include full execution narratives when a focused description is sufficient.

Related observations from the same engineering activity SHOULD be consolidated when they concern the same underlying behavior and do not require distinct evaluation criteria.

Materially different observations SHOULD remain separate.

### Verification

Confirm that the record conforms to the documented structure and contains enough information to understand the observed deviation.

## EF-006 — Data Minimization and Confidentiality

### Requirements

The agent MUST minimize the information collected and persisted.

Feedback records MUST NOT contain:

- Credentials, secrets, or authentication material.
- Sensitive personal information.
- Complete conversation transcripts.
- Complete execution traces.
- Proprietary source code or confidential business data.
- Private model reasoning.
- Unrelated repository contents.
- Unnecessary infrastructure identifiers, account identifiers, or internal URLs.

Describe project-specific observations using generic engineering terminology wherever this preserves their technical meaning.

Use synthetic domain examples when they adequately represent the observed behavior.

Local references to existing engineering records MAY be included when authorized and necessary.

Local references MUST NOT require the disclosure of confidential information to understand an exported record.

The agent MUST sanitize feedback before initial persistence. Subsequent human review is an additional safeguard, not a substitute for data minimization.

When sufficient information cannot be recorded without disclosing sensitive material, omit the sensitive information and identify the resulting limitation.

### Verification

Inspect the record for sensitive information, unnecessary identifiers, proprietary material, and avoidable duplication of existing records.

## EF-007 — Artifact Lifecycle and Submission

### Requirements

Classify feedback drafts as working context until they have been reviewed for repository-level sharing.

Apply the Engineering Artifact Management skill when available and applicable.

Where no equivalent project conventions exist, use the following locations:

| Artifact | Location |
|---|---|
| Pending feedback | `.engineering/workspace/<work-id>/feedback/<feedback-id>.yaml` |
| Approved persistent feedback | `docs/engineering/records/engineering-feedback/<feedback-id>.yaml` |

Pending feedback MUST remain excluded from version control.

Verify that the selected pending-feedback location is not tracked and is excluded from version control before persisting a draft.

If a suitable location is unavailable, provide the sanitized feedback through the current authorized reporting channel and report the persistence limitation.

Pending feedback MUST remain available until reviewed, discarded, or explicitly expired under the project's artifact lifecycle policy.

Ordinary task cleanup MUST NOT silently remove pending feedback awaiting disposition.

Unrelated temporary execution context MAY be removed when no longer required.

Promotion of feedback into the repository's persistent records requires applicable authorization.

Approval for retention in the originating repository does not constitute approval for disclosure to another repository or organization.

The agent MUST NOT automatically commit, upload, publish, submit, or otherwise transfer feedback records.

External submission is a separate, human-controlled activity outside this skill's responsibilities.

### Verification

Confirm that the record is stored in the applicable location and that no unauthorized publication or transfer has occurred.

## EF-008 — Evaluation Relevance

### Requirements

When sufficient information is available, identify a candidate engineering behavior that could be evaluated independently.

The evaluation suggestion SHOULD describe:

- The capability to assess.
- An observable success condition.
- An observable failure condition.
- A suitable verification method, when apparent.

Evaluation suggestions MUST remain independent of unnecessary project-specific implementation details.

The agent MUST NOT create an evaluation case solely by recording an observation.

The agent MUST NOT classify an observation as a confirmed regression without supporting evaluation evidence.

The agent MUST NOT modify engineering skills, evaluation datasets, acceptance policies, or execution configurations as a consequence of feedback capture.

Evaluation case design and admission remain the responsibility of the maintenance process.

### Verification

Confirm that the evaluation suggestion describes a testable capability without claiming that the proposed evaluation has already been implemented or verified.

## EF-009 — Engineering Workflow Integrity

### Requirements

Feedback capture MUST remain subordinate to the authorized engineering activity.

Continue the underlying engineering activity and apply required corrective actions independently of feedback capture.

A feedback record MUST NOT substitute for:

- Correcting a defect.
- Completing required verification.
- Reporting an incomplete outcome.
- Producing a required debugging record.
- Satisfying the applicable Definition of Done.

When an existing engineering record contains the relevant investigation, reference its material findings instead of duplicating its contents.

The agent SHOULD capture feedback after sufficient information is available to describe the deviation accurately.

The agent MUST NOT introduce an additional completion report solely for this skill.

### Verification

Confirm that feedback capture did not replace or materially obstruct required engineering activities.

## Procedure

1. Confirm that feedback capture is authorized.
2. Determine whether the observation satisfies the eligibility criteria.
3. Identify the expected and observed behavior.
4. Record material intervention and impact where applicable.
5. Establish the appropriate causal assessment.
6. Identify a candidate evaluation behavior where sufficient information exists.
7. Minimize and sanitize the record.
8. Persist the record using the applicable artifact management policy.
9. Communicate its location and review status through the existing reporting channel.

When an observation does not qualify for feedback capture, continue the engineering activity without creating a record.

## Completion Criteria

Feedback capture is complete when:

- Capture is authorized.
- The observation is eligible and actionable.
- Expected and observed behavior are distinguishable.
- Causal attribution is supported by available evidence.
- The record conforms to the feedback template.
- Unnecessary and sensitive information has been excluded.
- The record is stored or reported through an authorized mechanism.
- Pending human review remains explicit.
- No unauthorized publication or transfer has occurred.

No separate feedback completion report is required.

## References

The following publications inform the design of this skill:

- [OpenAI — Evaluation Best Practices](https://developers.openai.com/api/docs/guides/evaluation-best-practices): Evaluation-driven development and incorporation of real-world observations.
- [Anthropic — Demystifying Evals for AI Agents](https://www.anthropic.com/research/demystifying-evals-for-ai-agents): Conversion of observed agent failures into evaluation tasks and continuous evaluation development.
- [Google SRE — Postmortem Culture](https://sre.google/sre-book/postmortem-culture/): Proportionate failure reporting, evidence-based analysis, and improvement without blame.
- [NASA SWE-204 — Process Assessments](https://swehb.nasa.gov/): Identification and assessment of engineering process deficiencies and corrective actions.

These references provide methodological guidance. This skill does not adopt their complete assessment, evaluation, or incident management processes.
