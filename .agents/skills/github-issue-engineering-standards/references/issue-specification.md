# Issue specification

- [ISS-001 — Explain the change to a new engineer](#iss-001--explain-the-change-to-a-new-engineer)
- [ISS-002 — Establish the source of each decision](#iss-002--establish-the-source-of-each-decision)
- [ISS-003 — Give each obligation a stable identity](#iss-003--give-each-obligation-a-stable-identity)
- [ISS-004 — State conditions and normative strength](#iss-004--state-conditions-and-normative-strength)
- [ISS-005 — Bound the change](#iss-005--bound-the-change)

## ISS-001 — Explain the change to a new engineer

### Requirements

- The title MUST name the change and the affected task or behavior.
- The first visible line of the issue body MUST be
  `## Business context and expected behavior`. Explain the change in plain
  language for a junior engineer with no prior knowledge of this area.
  Keep identifiers, status, dependencies, links, code and checklists below
  the opening. Preserve hidden tracking markers.
- The opening MUST identify who is trying to do what, how the relevant part
  of the system works today and why the current result causes a problem.
  For a new capability, describe the unmet need.
- It MUST walk through the finished behavior from the triggering action or
  event to the observable result. Explain the important difference from today
  and any limit essential to understanding success.
- Explain unfamiliar terms at first use. The reader MUST be able to follow
  the explanation without opening another issue or consulting a glossary.
- Every opening MUST include at least one concrete, real-world example.
  Identify the actor, a specific starting situation or input, the action or
  event and an observable result. A single story can explain the entire change.
- Use a logistics company by default. Choose a situation relevant to the
  issue, such as a dispatcher checking delivery times or a developer
  installing the package for a depot. Use another setting when requested
  or when logistics would misrepresent the work. The example remains
  mandatory, including for internal changes.

### Verification

Check the exact heading and its position. Read only the title and opening.
In your own words, answer the following.

1. Who needs this, what are they doing and why is it difficult today?
2. What starts the new behavior, what happens next and what will they observe?
3. In the example, who does what with which input, and what result do they see?

Fail the relevant check if any answer requires guessing, unexplained project
vocabulary or the technical sections. A company name alone, a placeholder
or an example found only in the acceptance criteria fails ISS-001.D.
Compare the example with the requirements and acceptance criteria. Resolve
any contradiction or unsupported promise.

### Example

Illustrative opening for “Verify offline recovery of a delivery policy definition”.

> ## Business context and expected behavior
>
> A driver scans a parcel at 10:02. The recipient signs at 10:07. The
> logistics company defines delivery time as the moment the recipient signs,
> so customer support should report 10:07.
>
> A developer uses Domain Kernel to extract the definition from the policy.
> Before installing an update at a depot with unreliable internet, the
> developer needs to know whether the saved result will still open offline.
> The depot's current checklist covers installation but leaves offline
> recovery untested.
>
> After this change, the check reopens a completed request offline. It
> passes only if the developer gets the saved definition and the policy
> sentence that supports it, with no new model calls. If the company changes
> the rule to use the scan time, the old answer cannot be reused.

## ISS-002 — Establish the source of each decision

### Requirements

- Authors MUST trace each material obligation to authorized intent, an owning
  contract, an applicable standard or an explicit decision. Group common sources.
- Use the reviewed GitHub revision for decisions it states. Historical
  references preserve traceability. If the issue relies on another document
  for a material detail, verify that detail before awarding a pass.
- Authors MUST support claims about existing behavior with inspectable evidence
  at an identified revision, such as a reproducer, test or code path. Put the
  citations after the opening. Distinguish observations, proposed changes,
  assumptions and unresolved decisions.
- Authors MUST NOT treat generated text, an example, a convenient default or
  an implementation accident as approval. Report conflicts under GE-101.

### Verification

Follow each source to the relevant clause or observation. Check versions,
limits and defaults against it. Flag an inaccessible source, an unresolved
conflict or a choice with no authority. A link to an entire repository alone
does not establish the claim.

## ISS-003 — Give each obligation a stable identity

### Requirements

- Each independently decidable obligation MUST have a unique, stable ID within
  its issue. Each acceptance criterion MUST have its own stable ID.
  Reuse established IDs. For new ones use `REQ-01`, `AC-01` and so on.
- Authors MUST preserve IDs through reordering and clarification. They MUST NOT
  reuse retired IDs. Qualify cross-issue references with the backlog ID or issue.
- When splitting or replacing an obligation, retain its original reference,
  record its successors and update affected criteria and dependencies.

### Verification

Try to satisfy one clause while violating another. If the two need separate
verdicts, give them separate IDs. Resolve every reference to one definition
and compare amended IDs with the preceding revision.

## ISS-004 — State conditions and normative strength

### Requirements

- For each new requirement, authors MUST name the responsible component or
  actor, applicable conditions and a single observable outcome or constraint.
  Authors MUST use a BCP 14 keyword at the intended strength.
- Authors MUST specify the scope of exceptions and the units, bounds and
  tolerances needed to decide compliance. Missing product decisions stay open.
- Examples and rationale MUST NOT silently add obligations. Preserve the
  original force of external requirements.

### Verification

For each statement, identify when it applies and what would violate it.
For a limit, determine the outcome at the limit and just beyond it. Reject
undefined terms such as “quickly” or “gracefully” when they decide acceptance.
Check that a recommendation or permission has not become a mandatory test.

## ISS-005 — Bound the change

### Requirements

- The issue MUST identify the affected entry points, deliverables and
  consumers, the guarantees at risk that must remain intact and adjacent
  work excluded from scope.
- For a change to an existing guarantee, the issue MUST name the authorized
  difference and affected compatibility or migration obligations.

### Verification

Identify one observable change and the closest behavior that must stay the
same, where one exists. Account for each affected consumer. Check any
compatibility exception against its source and scope.
