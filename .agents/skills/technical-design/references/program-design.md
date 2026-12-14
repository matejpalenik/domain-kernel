# Program Design

## TD-006 — Responsibilities, Contracts, and State

**Applicability:** A change affects software structure, business behavior, or
internal or external interfaces.

### Requirements

- Define the relevant component responsibilities, dependency direction, and
  public contracts before implementation when these choices are not established.
- Specify required inputs, outputs, errors, state ownership, and lifetime semantics.
  Distinguish persisted, in-memory, and transmitted representations where relevant.
- Define domain invariants and permitted state transitions. Prefer representations
  that exclude invalid combinations and enforce remaining invariants at their owner.
- Identify the validation, authorization, and mapping boundaries. Do not rely on
  static types alone to validate untrusted data or establish runtime immutability.
- Design only the modules, ports, classes, and types required to communicate the
  intended structure. Preserve established language and architectural conventions.
- Use code signatures or small snippets where they remove ambiguity. Label partial
  examples. Do not substitute complete speculative implementation code for a design.

### Examples

For a publication operation, the design may specify an outbound contract that
conditionally advances a revision pointer. The following partial TypeScript
contract assumes the project already uses branded revision identifiers and
immutable snapshots. `advance` must define stale, conflict, and missing-revision
semantics in the actual design; an ordinary read followed by a write does not
establish atomic compare-and-swap behavior.

```typescript
export interface PublicationRepository {
  advance(command: AdvancePublication): Promise<PublicationOutcome>;
}
```

A signature does not establish a transaction guarantee. Specify the database
operation or other mechanism that enforces the guarantee and how it is verified.

## TD-007 — Failure, Concurrency, and Integration Guarantees

**Applicability:** A design involves failure-prone boundaries, shared state,
transactions, external I/O, or asynchronous execution.

### Requirements

- Identify relevant failure modes, observable errors, partial effects, and recovery.
- Define transaction ownership and the actual atomicity guarantees required of
  storage or coordination mechanisms. Distinguish business invariants from
  infrastructure guarantees.
- Specify behavior under duplicate requests, retries, timeouts, cancellation,
  process termination, out-of-order events, and concurrent access when applicable.
- Specify the idempotency key scope, conflict semantics, and retention when
  idempotency is required. Do not claim exactly-once processing without evidence.
- Define public interface compatibility, adopted protocol versions, and schema
  evolution constraints. Refer to applicable specifications and existing contracts.
- Identify security boundaries, principal and resource ownership, authorization
  decisions, sensitive information, and required negative cases.
- Identify the verification needed for these guarantees. Use real infrastructure
  tests for infrastructure properties, property-based verification for suitable
  implementation invariants, and formal verification for justified model-level
  questions. No specialist skill is mandatory merely because it exists.

### Related Rules

TD-002, TD-005, TD-010.
