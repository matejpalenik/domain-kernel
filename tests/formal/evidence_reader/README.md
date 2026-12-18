# Bounded evidence reader

Can two pending reads overspend a shared allowance, publish after closure
or takeover, or import old witnesses into a new strategy invocation?

Run the model with Java and curl, or pass a local copy of the pinned
[TLA+ Tools 1.7.4 JAR](https://github.com/tlaplus/tlaplus/releases/tag/v1.7.4).
The script checks its SHA-256 digest and removes scratch files on exit.

```sh
bash tests/formal/evidence_reader/check.sh
bash tests/formal/evidence_reader/check.sh /path/to/tla2tools.jar
```

## Model and implementation

The model starts with one invocation. Two calls each select one of two
captures, with one entry per capture and a cost of one or two units.
The total allowance is two units and one distinct witness. Calls can
target the same entry. Each gets one admission. There is one renewal,
one takeover and at most one seal and one successor.

- `Admit` and `Prepare` model a reserved read and a candidate page.
  `Publish` checks the remaining budget and records all effects together.
  [EvidenceLedger](../../../src/domain_kernel/discovery/application/state/evidence_ledger.py)
  performs the final quota update synchronously. The preliminary
  `Fits` condition models a candidate that could pass a stale check.
- `Renew` rotates the owner's token. `Takeover` represents an observed
  change of owner. `Close` abstracts completion, cancellation and expiry.
  `Abort` drops a pending result. The [service](../../../src/domain_kernel/discovery/application/services/read_evidence_service.py)
  observes the lease before and after the load, then rechecks the local
  gate. The model treats that final observation as the authority decision.
  It cannot make a database observation and page delivery atomic across
  processes. The [checkpoint model](../discovery_lease/README.md) covers
  the separate guarded write.
- `Seal` records invocation-tagged identities. `Recover` assumes an independently
  authorized matching record. `Fresh` creates a second namespace over the same
  inputs. The [recovery tests](../../integration/discovery/evidence_reader/test_sealed_recovery.py)
  cover content and context checks that the model abstracts.

The script first exhausts the intact state space. Six separate reachability
checks require overlap, full consumption, publication after renewal,
interruption, takeover during a read and historical recovery alongside a
fresh invocation. Disabling the budget, final authority or namespace guard
must yield the corresponding invariant violation and a publication trace.

This is a finite safety check. Terminal states are intentional. It cannot
establish liveness, timing, SQL isolation, parser memory bounds or Python
cancellation behavior. Replay the concrete [schedules](../../integration/discovery/evidence_reader/test_concurrency.py)
against both database adapters when changing the model or the service.
