## Business context and expected behavior

[Who needs this change? Explain what they do today, what goes wrong or is
missing and why it matters. Define unfamiliar terms as you go.]

[Include a concrete, real-world example here. This is mandatory. Use a
logistics company by default. Give the person a specific situation or input,
describe what they do and show the result they will see after the change.
Explain any limit or exception that changes the outcome.]

<!-- The example can tell the whole story. For instance, a driver scans a
parcel at 10:02 and the recipient signs at 10:07. The company uses signature
time for delivery. A dispatcher checking the delivery record expects 10:07.
Adapt the scenario to this issue. Use another setting when requested or
when logistics would misrepresent the work. Keep the example concrete. -->

<!-- Read the title and opening alone. Can a new engineer explain the problem,
walk through the change and predict the result? Keep this explanation first.
Preserve hidden markers and IDs. Remove prompts and unused sections.
Use native GitHub relationships or put fallback links here. -->

## Scope and sources

- **Work item** [existing ID, target and specification revision where applicable]
- **Change** [entry point, consumers and deliverables]
- **Preserve** [existing behavior and data at risk]
- **Exclude** [adjacent work outside the authorized scope]
- **Observed today** [revision, evidence or reproducer]
- **Governing sources** [authorized intent, contract, decisions and relevant rule IDs]
- **Dependencies** [blocker and capability required, parent and integration check]

## Requirements

Uppercase MUST, MUST NOT, SHOULD, SHOULD NOT and MAY follow
[RFC 2119](https://www.rfc-editor.org/rfc/rfc2119) and
[RFC 8174](https://www.rfc-editor.org/rfc/rfc8174).

| ID and title | Condition, responsible party and observable obligation | Source |
| --- | --- | --- |
| REQ-01 — [title] | When [condition], [component] MUST [result]. | [decision or reference] |
| REQ-02 — [title] | When [condition], [component] MUST NOT [effect]. | [decision or reference] |

## Program design

[Link the established design or specify consequential choices. Identify
the affected REQs, call path, interface, ownership and enforcement point.
Separate fixed decisions from choices left to the implementer.]

[Where relevant, describe state transitions, permissions, failure effects,
concurrent actions, retry and recovery. Identify authorized compatibility
changes and any migration obligations.]

<!-- Challenge the design before assignment. Which settings change the
result and which preserve it? What happens when a dependency is unavailable?
Trace every path to a prohibited effect, including overrides and fallbacks.
Resolve competing interpretations in the affected REQs and ACs. -->

## Acceptance and verification

| ID | Requirement | Starting state and action | Observable pass condition | Check and evidence |
| --- | --- | --- | --- | --- |
| AC-01 | REQ-01 | [input and action from the opening example or an equivalent test case] | [result and resulting state] | [method and independent expectation] |
| AC-02 | REQ-02 | [vary one condition] | [specific refusal or unchanged state] | [where an unwanted effect would be visible] |

- **Procedure** [setup, environment, commands or repeatable steps, fixtures and regression checks]
- **Limits** [what these checks leave unverified and how required additional evidence will be obtained]
- **Completion** Report the revision, procedure, actual observations, GE-117 status and evidence for each AC. Explain deviations and gaps.

## Readiness and authority

- **Open decisions** [affected IDs, missing decision or evidence, owner and work on hold, or none]
- **Readiness** [draft or supported triage state, with rationale]
- **Execution** [explicit authorization and scope, or pending]
- **Review and release** [required review, independent acceptance record, merge authority and restricted actions]
