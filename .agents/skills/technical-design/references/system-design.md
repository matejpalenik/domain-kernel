# System Design

## TD-004 — Decision Quality

### Requirements

- Select the least complex design that satisfies the established requirements.
- Reuse existing capabilities and established architecture when suitable.
- For consequential decisions, compare plausible alternatives against the same
  requirements, quality attributes, compatibility, cost, and operational constraints.
  Include the existing design or no-change option when viable.
- Prefer established technical standards and supported implementations to proprietary
  alternatives where applicable. Identify the adopted revision and relevant provisions.
- Do not introduce a pattern, dependency, abstraction, or service without an
  identified responsibility or guarantee.
- Identify rejected alternatives and reasons when they affect the decision.
- Use the project's ADR format for consequential architectural decisions where
  required or recommended by project policy. When general-engineering-standards
  is available, follow GE-115 and reuse its ADR template.

### Verification

Check that the chosen option satisfies the requirements and that any accepted
trade-off is explicit. For an unresolved feasibility question, use a small
experiment if authorized. Distinguish observed results from estimates.

## TD-005 — System Boundaries and Quality Attributes

**Applicability:** A change affects system components, integrations, data ownership,
infrastructure, or material quality attributes.

### Requirements

- Identify the system boundary, participating actors, components, responsibilities,
  and external dependencies.
- Assign an authoritative owner to each relevant state and contract. Separate
  independently owned state before introducing shared-write coordination.
- Describe significant control and data flows, including synchronous or asynchronous
  interactions, trust boundaries, consistency, and resource lifetimes.
- Specify required reliability, performance, security, privacy, compatibility,
  and operability guarantees. Include capacity assumptions where relevant.
- Identify actual deployment and failure boundaries. Do not equate logical layers
  with separately deployed services.
- Use diagrams when they clarify relationships or sequences. Diagrams MUST agree
  with the described contracts and ownership; label proposed and existing components.
- Establish failure and recovery behavior at relevant boundaries. State the
  conditions under which delivery, retries, or progress are guaranteed.

### Examples

A revision analysis service might own revision jobs, while a snapshot publication
service owns the published revision pointer. A design must state who can update
that pointer, how concurrent updates are fenced, and which failure paths leave
an unpublished snapshot. This is an example of a required ownership decision,
not a requirement to create two services.
