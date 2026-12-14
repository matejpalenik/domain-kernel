# Model Checking

## FV-007 — Model Checking

**Applicability:** Correctness properties of state-transition systems,
including concurrent and distributed protocols.

### Requirements

- Define the initial states, permitted transitions, state variables, and
  checked properties. Model unexpected events and adversarial interleavings
  when relevant to the property.
- Distinguish state invariants from temporal properties. For liveness,
  state the required progress condition and justify fairness and recovery
  assumptions. Do not assume progress that the system cannot provide.
- Use finite instances or justified abstractions when required by the
  checker. Record model constants, state or action constraints, symmetry
  reductions, and other configuration choices that restrict the result.
- Distinguish exhaustive exploration of the configured model from
  simulation, interrupted exploration, bounded search, or an incomplete
  symbolic result. A run that stops before its required checks finish
  MUST NOT be reported as a successful exhaustive check.
- Evaluate deadlock checks according to the intended termination semantics.
  A terminal state is not necessarily a failure. Disabling a deadlock
  check removes that assurance and MUST be reported if relevant.

### TLA+ and TLC

Use the project's existing TLA+ toolchain. For a new model, select a
supported, pinned release of the TLA+ tools and its compatible Java runtime.
Do not require TLA+ for every stateful problem.

A TLC configuration identifies the specification or initial and next-state
predicates, constants, invariants, and temporal properties to check. Inspect
the effective configuration before execution. Preserve both the model and
configuration in the evidence.

Example invocation from the model directory, with `TLA2TOOLS_JAR` set to the
actual path of the selected tool release:

```bash
java -jar "$TLA2TOOLS_JAR" -config Model.cfg Model.tla
```

Read the verifier's output and actual result, not only its exit status.
Record tool version, command, properties, configuration, completion of
exploration, and relevant search statistics. A passing TLC run establishes
only the checked properties of the configured model. It does not establish
that larger instances, excluded behaviors, or production code satisfy them.

### Examples

The [acquisition example](../assets/examples/acquisition/README.md) contains
one finite specification and two configurations. One represents atomic
acquisition. The other allows a stale observation to authorize a later
write. Both check the same invariant. The example is illustrative and does
not correspond to a production implementation.

### Verification

Apply FV-011 through FV-013 to the checked property and any counterexamples.
Check that relevant actions are reachable and that restrictions do not
remove the failure modes the property is intended to detect. For a
state-space restriction or symmetry reduction, verify its validity for the
property before treating a reduced result as equivalent to the full scope.

### References

- [TLA+ tools usage](https://github.com/tlaplus/tlaplus/blob/master/USE.md) — tool invocation and integration; informative, use documentation matching the selected release.
- [TLA+ tools repository](https://github.com/tlaplus/tlaplus) — checker documentation and releases.
