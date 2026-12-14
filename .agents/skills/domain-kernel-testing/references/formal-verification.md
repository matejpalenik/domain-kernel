# Discovery lease takeover

Use [formal verification](../../formal-verification/SKILL.md) with the
[maintained model and code mapping](../../../../tests/formal/discovery_lease/README.md).
The original caller must lose permission to save a checkpoint when another
caller takes the lease, even while the stored checkpoint version still matches.

## Check the model and the SDK separately

From the repository root, run the bounded TLA+ check with Java and curl.
The [script](../../../../tests/formal/discovery_lease/check.sh) verifies the
downloaded tool's digest. For offline use, pass the pinned JAR as described
in the model README.

```sh
pnpm check:tlc
```

Check the intact invariant, reachability of both callers' progress, and the
expected counterexample with the lease guard disabled. That counterexample
is part of the sensitivity check. Revisit the model's atomic steps if the
[lease renewal and checkpoint write](../../../../src/domain_kernel/discovery/application/services/run_discovery_service.py)
move across transaction boundaries.

Run the [two-client SDK regression](../../../../tests/integration/discovery/test_discovery_lease_takeover.py)
in a prepared environment. See the [database fixture requirements](testing-examples.md#test-recovery-against-a-real-backend).

```sh
uv run --locked --no-sync --offline pytest -q -rs \
  tests/integration/discovery/test_discovery_lease_takeover.py::test_discovery_takeover_fences_original_checkpoint_at_same_version
```

The test pauses the successor after takeover and before its checkpoint.
The original caller receives `StaleStateError`, the persisted checkpoint
stays unchanged, and the successor can finish. Record the model bounds,
tested revision and actual backend results separately. The notebook restart
journey exercises a different recovery path.
