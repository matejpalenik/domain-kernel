# Issue readiness review · v1.2

- **Issue and revision** [Worked example](worked-example.md), synthetic revision B below. This is a training exercise, independent of the original GitHub issue.
- **Baseline** `234380a` with the reader tests in a prepared checkout. Use the same specification and baseline for the entire exercise.
- **Business context and expected behavior** A depot worker opens the logistics company's file and sees revision 3 of “product” if the retirement record explains the gap. The opening leaves the current problem unclear.

## Calibration input

Keep the title and all other sections of the worked example. Replace the
opening with the following section.

> ## Business context and expected behavior
>
> A logistics company shares business definitions with its depots in a
> file called a bundle. It approved “product” in revision 1, retired it
> by taking it out of use in revision 2 and restored it in revision 3.
>
> After this change, when a depot worker opens the file, the application
> checks that the retirement explains the gap between approvals. If it does,
> the worker can look up “product” and see revision 3. If the record is
> missing or refers to different content, the application rejects the file.

For this exercise assume the reader change is independent, the parent
retains publication and installed package checks, and GE-117 is the required
report. No additional reviewer is required for the local check. The exercise
has no execution grant.

## Ambiguity challenge

| Challenge | Result | Evidence |
| --- | --- | --- |
| Alternative implementation | Clear | Rejecting every revision gap would fail AC-01, which requires the documented restoration to open. |
| Configuration changes | Clear | The wire 2.0 reader takes the bundle bytes alone. No deployment setting selects a different history policy. |
| Negative control | Clear | Accepting any retirement would pass AC-01 but miss the mismatched prior content in AC-03. |
| Existing behavior | Clear | AC-04 preserves ordinary revisions and AC-05 checks byte-for-byte serialization. |
| Operational failure | Clear | Removing the retirement from an otherwise valid bundle must produce the lineage diagnostic in AC-02 with no partial result. |
| Authority | Clear | Reading local bytes requires no publication, provider call or workspace write. The exercise grants no permission to implement. |

## Evidence

| Check | Marks | Evidence and reasons |
| --- | --- | --- |
| ISS-001 | PFPP | The title and first heading pass A. The depot example defines the terms and shows the action, the lookup result and the refusal case. B fails because the current rejection and its impact have disappeared. |
| ISS-002 | PPPP | Scope links the historical review, lifecycle contract and reader tests at the stated baseline. The example is marked historical. |
| ISS-003 | PPPP | REQ-01 through REQ-05 and AC-01 through AC-05 each resolve once. Revision B preserves all IDs. |
| ISS-004 | PPPP | Each rule names the component, history and required result. The gap cases are distinct. No quantitative limit needs a unit. |
| ISS-005 | PPPP | Scope names the receiving application, the reader change, ordinary revisions and file preservation. Publication and format changes are excluded. |
| ISS-006 | PPPP | Program design traces deserialization to the decision history, explains the intervening record and leaves helpers open. |
| ISS-007 | PPPP | REQ-02 and REQ-03 refuse malformed histories without returning a partial model. Reading the file is local and has no external retry or persistence policy. |
| ISS-008 | PPPP | Each AC maps to its matching REQ. The fixtures, procedure, revision, errors and byte comparisons distinguish all five results. |
| ISS-009 | PPPP | Original bytes and hand-built decisions supply expected results. A reader checking only for the existence of a retirement fails AC-03. Installed package claims are excluded. |
| ISS-010 | PPPP | The exercise fixes the independent scope, baseline and environment. The opening edit leaves the reader decisions and planned checks unchanged. |
| ISS-011 | PPPP | The final verification paragraph calls for the command, revision and observations per AC under GE-117. The exercise specifies the independent review boundary. |
| ISS-012 | PPPP | Readiness and authority state the example grants no implementation or release authority. All restrictions remain in force. |
| Dependencies | P | The exercise explicitly assumes no prerequisite issue. |
| Environment | P | The focused command in the worked example runs against the prepared checkout. |
| Execution | F | The exercise explicitly withholds implementation authority. |

## Findings

- **ISS-001.B** A new engineer cannot tell whether the current reader rejects
  a valid file or accepts a damaged one. Add “Today the depot's application
  treats the gap as a missing approval and refuses the entire file, so staff
  cannot look up any definitions.”
- **Execution** No execution is authorized. In an actual assignment, verify
  the owner's explicit grant separately. Improving the opening alone would
  bring the score to 10.0 and leave this hold in place.

## Decision

- **Issue quality** 9.8/10 (47/48)
- **Marks** P 47, F 1, U 0, N 0
- **Specification** HOLD
- **Readiness** HOLD
- **External conditions** Dependencies P, Environment P, Execution F
- **Autonomous implementation** HOLD
- **Holds** ISS-001.B, Execution
- **Recommendations to review** None
- **Excluded** None
