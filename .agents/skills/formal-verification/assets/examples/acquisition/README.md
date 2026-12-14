# Acquisition: Atomicity and Negative Control

This finite TLA+ example specifies a one-shot acquisition protocol. It has
no corresponding production implementation. Its sole behavioral guarantee
is `ExclusiveOwnership`: at most one worker owns the resource. `TypeOK`
checks the state representation. The example demonstrates model-level
sensitivity; it does not establish production-code verification.

## Configurations

| File | Mode | Expected result |
|---|---|---|
| `Atomic.cfg` | An atomic check and claim | Both invariants hold in the configured model. |
| `Split.cfg` | A read and a later unconditional claim | `ExclusiveOwnership` fails. |

The model starts with no owner and two workers. In the split mode, both
workers can observe that the resource is free before either claims it.
Each can then claim based on its stale observation. The invariant is
unchanged between configurations.

## Run

With a compatible Java runtime and a pinned TLA+ tools release, set
`TLA2TOOLS_JAR` to the absolute path of the tool JAR. From this directory:

```bash
java -jar "$TLA2TOOLS_JAR" -config Atomic.cfg Acquisition.tla
java -jar "$TLA2TOOLS_JAR" -config Split.cfg Acquisition.tla
```

The commands are intended for an isolated copy of the example because TLC
may create working files. The split configuration is expected to produce a
counterexample and an unsuccessful verification result. Inspect the checker
output. Do not treat an unrelated parsing or execution error as a valid
negative control.

A representative predicted counterexample is:

1. Worker 1 observes that the resource is free.
2. Worker 2 observes that the resource is free.
3. Worker 1 claims ownership.
4. Worker 2 claims ownership using the earlier observation.
5. The resource has two owners.

The order of independent worker actions may differ in the actual trace.

## Limits

The model excludes release, renewal, lease expiration, crashes, external
storage, network failures, and liveness. The configurations disable deadlock
checking because the one-shot model intentionally permits terminal states;
no deadlock-freedom claim is made. The atomic variant assumes an actual
indivisible claim operation. An implementation would need independent
evidence that its storage and concurrency semantics provide that guarantee.

The supplied configuration outcomes are predictions. They are not a
recorded TLC run. Refer to the maintainer validation notes for the checks
performed on this package.
