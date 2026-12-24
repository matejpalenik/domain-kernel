# Issue Readiness and Evaluation Rubric

Version 1.2 · One rating per GitHub issue revision and intended repository baseline.

Version 1.2 requires evidence of the ambiguity challenge. It retains the
48 checks, including the opening heading and example required in version 1.1.
For a new decision, review the current revision and complete a new scorecard.
Keep earlier reviews with their original rubric versions.

- [Review procedure](#review-procedure)
- [Ambiguity challenge](#ambiguity-challenge)
- [Scoring checks](#scoring-checks)
- [Score and decision](#score-and-decision)
- [Calculate a review](#calculate-a-review)
- [Calibration examples](#calibration-examples)

## Review procedure

1. Record the issue URL, body revision or update time, relevant decision links,
   intended commit and review date. Evaluate the scope of this issue. If a
   research ticket cannot authorize an implementation, state that explicitly.
2. Read only the title and opening. Check the first visible heading and
   retell the example before inspecting the technical sections. Record the
   actor, input or situation, action and observable result for ISS-001.
   A logistics company is the default setting. A concrete example from
   another appropriate domain also qualifies.
3. Inspect the governing sources and affected code or tests. Inventory the
   mandatory requirements, including prohibitions. Trace each to its criteria,
   then trace the criteria back. Complete the ambiguity challenge below.
4. Fill the [scorecard](../assets/issue-scorecard.md) using the checks below.
   Cite the exact passage, source, check or missing condition for each decision.
   Group citations when they support several checks. Apply the same standard
   to human and generated issues. A heading alone cannot establish content.
5. Check the three external conditions independently. Report the rating,
   every hold and the smallest correction or evidence that would clear each.
   Reassess affected checks when the issue, baseline or prerequisites change.

### Ambiguity challenge

Before scoring, independently try to disprove the proposed solution. Record
all six results on the scorecard. Use a short reason when a risk cannot
arise within scope. Cite a concrete REQ, AC, contract or observation.

| Challenge | What to try |
| --- | --- |
| Alternative implementation | Describe two reasonable readings with different observable results. Which decision rules one out? |
| Configuration changes | Vary a setting that changes the result and one that should preserve it. Check overrides and defaults. |
| Negative control | Find a wrong implementation that passes the happy path. Which observation catches it? |
| Existing behavior | Compare the change with a supported caller or saved input. Which behavior must remain intact? |
| Operational failure | Remove a required input, dependency or service. Predict the error, remaining state and permitted next action. |
| Authority | Trace each external effect, including fallback paths. Where does the implementation enforce permission? |

Use `Clear` for a resolved challenge. For a material counterexample or
unknown, enter the ID of an applicable mandatory check marked F or U,
such as `ISS-008.C`. List every affected check in the findings. These rows
add no points. A material ambiguity prevents a perfect score and holds
assignment. Keep equivalent implementation choices open.

### Evidence codes

| Code | Decision | Points |
| --- | --- | --- |
| P | The evidence establishes every applicable part of the check. | 1 |
| F | Required information is absent, incomplete, contradicted or demonstrably wrong. | 0 |
| U | Evidence is referenced but unavailable, or the reviewer cannot verify a material fact. Identify what would settle it. | 0, provisional |
| N | The check does not apply under the exclusions below. Record the reason. | Omit from denominator |

Apply each check to **all** relevant obligations. A single counterexample
defeats a pass. Cite its ID. A missing requirement is F. A cited decision
that cannot be inspected is U. Do not infer the decision. Reuse an applicable
project default when it uniquely answers the question. Cite it.

Exclude ISS-006 or ISS-007 only as a whole (`NNNN`) when its stated
applicability is false. Exclude ISS-009.D only when there is no material
risk requiring a contrasting case. No other exclusions are allowed. Within
an applicable row, a conditional detail is satisfied if the evidence shows
the condition cannot arise. Explain why. Unknown applicability is U.

## Scoring checks

Read each row left to right. Append the column letter to the rule ID, for
example `ISS-008.B`. Only ISS-009.D is a recommendation. All other checks
are mandatory when applicable. ISS-001.D always applies.

### Intent, requirements and scope

| Rule | A | B | C | D |
| --- | --- | --- | --- | --- |
| ISS-001 | Title names the change. The first visible line of the body is `## Business context and expected behavior`, followed by a plain-language explanation before metadata. | A newcomer can explain who needs what, how it works today and why that fails. | The opening alone explains the trigger, steps, result and essential limits without unexplained terms. It agrees with the detailed contract. | The opening includes a concrete, real-world example with an actor, a specific situation or input, an action and an observable result. |
| ISS-002 | Each material obligation has an authoritative source. | Baseline claims have inspectable evidence at a known revision. | Facts, proposals, assumptions and decisions are distinguishable. | Conflicts are resolved. No example, guess or incidental behavior is treated as approval. |
| ISS-003 | Each independently decidable obligation has its own unique ID. | Each acceptance criterion has its own unique ID. | IDs survive amendments without reuse. Replacements retain predecessor links. | References resolve unambiguously, including parent and cross-issue references. |
| ISS-004 | Each new requirement names its actor and conditions. | Each states one observable outcome or constraint. | BCP 14 strength is explicit and consistent with sources, examples and tests. | Limits, units, tolerances and exceptions resolve the boundary cases. |
| ISS-005 | Entry points and affected consumers are identified. | The deliverables and intended change are bounded. | At-risk guarantees and authorized compatibility or migration changes are identified. | Adjacent exclusions distinguish the closest out-of-scope change. |

### Design and verification

| Rule | A | B | C | D |
| --- | --- | --- | --- | --- |
| ISS-006 | A governing design resolves consequential choices. | A caller can be traced to the responsible component and back. | Interface, errors, state and enforcement mechanism explain the guarantee. | Binding decisions and implementation discretion are distinguishable. |
| ISS-007 | Each material failure has a starting state, trigger and observable result. | Required and prohibited effects and final state are predictable. | Retry, restart, concurrency and uncertain outcomes have defined handling where relevant. | The boundary protecting each invariant, permission or resource limit is identified. |
| ISS-008 | Every mandatory requirement and prohibition maps to an AC and vice versa. | Each AC gives setup, action, observable pass condition and method. | Normal, negative, boundary, interaction and recovery cases that affect correctness are covered. | The verification plan identifies inputs, environment, repeatable steps, regressions and retained evidence. |
| ISS-009 | Expected results have an independent basis. | The method and environment can establish the claim. Limits of simulations and coverage are stated. | A plausible wrong solution fails a named observation, including a detectable forbidden effect where relevant. | **SHOULD** The closest contrasting case is included for each material risk. |

### Readiness and evidence

| Rule | A | B | C | D |
| --- | --- | --- | --- | --- |
| ISS-010 | No material product or design choice remains open. | Dependencies name the capabilities required, with parent coverage for split work. | The intended environment and a feasible route to each check are specified. | Material changes since drafting have been reconciled with the active scope, decisions and checks. |
| ISS-011 | The expected report identifies the revision or diff and procedure. | Each AC will have observed results, status and evidence. | GE-117 status and completion rules cover deviations, exclusions and missing checks. | Required independent review or acceptance and its record are specified. |
| ISS-012 | Readiness and permission to implement are distinct. | Required grants identify their scope and source or are explicitly pending. | Required independent acceptance, merge and release authority remain separate. | Restrictions on spending, publication and external changes are preserved. |

Apply ISS-010 to the issue's own decisions and plan. Do not deduct again
merely because another row failed. For each additional deduction, name the
separate failed check. Assess the evidence requested by ISS-011 at assignment.
Actual test results are due at completion.

## Score and decision

**Score = 10 × P ÷ (P + F + U)** across the twelve rows. Round once to
one decimal, with exact halves rounded up. Report the raw counts and all
exclusions. Mark the rating provisional if any scored check is U. Each
applicable check has equal weight. The score measures documented coverage.
Actual implementation success requires separate measurement.

1. **Specification.** Every mandatory F is a defect. Every mandatory U is
   an unresolved verification hold. List both even if another check already
   prevents assignment. A recommendation alone cannot block implementation.
2. **Readiness.** In addition to a passing specification, verify the following
   conditions under ISS-010. Mark each P, F or U separately.
   - **Dependencies** — All blockers are closed and their capabilities exist
     on the target baseline. Confirmed absence of dependencies passes.
   - **Environment** — The required tools, fixtures, access and independent
     verification route are actually available for the intended work.
3. **Execution** — Under ISS-012, confirm explicit authority covers this
   actor, revision and scope. A pending, denied or human-only assignment is F.
   An unverified grant is U. A label, score or registration cannot grant permission.

These three external conditions carry no points. Any F or U among them holds
autonomous implementation. Report **ELIGIBLE** only if all mandatory checks
pass or legitimately do not apply and all three external conditions pass.
Otherwise report **HOLD** with all causes. Never round a score into permission.
No rating changes GitHub state or grants merge authority.

## Calculate a review

Copy the blank scorecard into the review record. Keep the version heading
and both tables. Enter four marks in column order without spaces, such as
`PFUP`, and one mark per external condition. Describe each F or U in the
findings. For example, “ISS-008.B · AC-03 requests a timeout test but gives
no expected send count. A duplicate request could pass. Specify the count
and where to observe it.”

From the repository root, run the following command with the completed file.
Use the [example review](example-review.md) to reproduce a known result.

```sh
uv run --locked --no-sync --offline python .agents/skills/github-issue-engineering-standards/scripts/score_issue.py .agents/skills/github-issue-engineering-standards/references/example-review.md
```

Copy the summary into the decision section. The calculator validates the
marks, presence of row evidence and links from open challenges to mandatory
holds. The reviewer determines whether the evidence supports the marks.
A successful command can report HOLD.

## Calibration examples

Assume all unmentioned checks and external conditions pass.

| Observation | Points | Rating | Decision |
| --- | --- | --- | --- |
| The title says only “Fix bug”. The opening is otherwise complete. ISS-001.A fails. | 47/48 | 9.8 | HOLD. Name the affected task and intended change. |
| The opening uses a different heading. ISS-001.A alone fails. | 47/48 | 9.8 | HOLD. Use the exact heading. |
| The only concrete example appears under acceptance criteria. ISS-001.D alone fails. | 47/48 | 9.8 | HOLD. Explain the example in the opening. |
| The opening example is complete but a recommended contrasting test is missing. ISS-009.D alone fails. | 47/48 | 9.8 | ELIGIBLE. Recommend the contrasting test. |
| A source for an obligation cannot be inspected. ISS-002.A is U. | 47/48 | 9.8 provisional | HOLD. Verify the decision. |
| The specification is complete and execution is explicitly pending. | 48/48 | 10.0 | HOLD. Ready for assignment once authorized. |
| Neither conditional rule applies. No other exclusions. | 40/40 | 10.0 | ELIGIBLE. Explain both exclusions. |

For a disputed rating, compare evidence at the first differing check on the
same revision. Resolve it against the rule or mark U. Do not average competing
opinions. Keep the rubric version with the review. Compare scores with later
instruction-caused corrections before claiming predictive accuracy.
