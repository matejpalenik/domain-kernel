---
schema_version: 1
id: dk1-004-workspace-ownership-11f45215
type: verification
created_at: "2026-12-19T19:58:31Z"
producer:
  skill: application-verification
subject:
  work_id: DK1-004
  base_revision: 7019ca3972b8815cf80d6cb3967169827a9aa7ff
  change_reference: "sha256:11f45215d1a412c0acc14638aff92d4b85b8dd6ccfbc8f0487efdf7149e22a39"
  workspace_state: dirty
tags: [sqlite, postgresql, compatibility, independent-acceptance, review, discovery]
references:
  - {kind: issue, ref: "https://github.com/matejpalenik/domain-kernel/issues/77"}
  - {kind: pull-request, ref: "https://github.com/matejpalenik/domain-kernel/pull/131"}
  - {kind: record, ref: docs/evidence/dk1-004-workspace-acceptance.md}
  - {kind: record, ref: docs/evidence/dk1-004-workspace-integrity.md}
  - {kind: record, ref: docs/evidence/dk1-007-prerequisite-verification.md}
evidence:
  - {kind: contract, ref: docs/architecture/persistence-and-reliability.md}
  - {kind: contract, ref: docs/architecture/discovery-and-reconciliation.md}
  - {kind: test, ref: tests/integration/review/test_decision_ownership.py}
  - {kind: test, ref: tests/integration/discovery/test_proposal_extraction.py}
  - {kind: test, ref: tests/integration/discovery/test_checkpoint_integrity.py}
  - {kind: test, ref: tests/integration/discovery/test_schema_discovery.py}
  - {kind: test, ref: tests/integration/sources/test_exact_capture_access.py}
  - {kind: test, ref: tests/integration/shared/infrastructure/test_idempotency.py}
  - {kind: test, ref: tests/integration/shared/infrastructure/test_postgresql.py}
  - {kind: test, ref: tests/integration/shared/infrastructure/test_sqlite_audit.py}
---

# DK1-004 decision and extraction ownership

**PASS for the eight #77 corrections.** Independent engineering review
and independent SQLite acceptance passed on the same local source and test
files. The [compatibility limit](#historical-inputs) affects some historical
workspaces. The [intermittent failure investigation](#intermittent-failures)
reproduced the lock timeout. The original connection warning could not
be attributed to a specific test.

The [integrated prerequisite check](dk1-007-prerequisite-verification.md#counterexamples)
reproduced eight failures on `7019ca3`, including writes to workspaces
whose contents disagreed. This record covers their local correction on
`feat/dk1-004-workspace-ownership`. [#80](https://github.com/matejpalenik/domain-kernel/issues/80)
remains blocked. This review does not qualify WS-1 for release.

## Review corrections after `19b0650`

Review of [PR #132](https://github.com/matejpalenik/domain-kernel/pull/132)
found three regressions beyond the original eight checks. The following
results cover the changes from `19b06507157b3821d598e57b660ec981b18d64cd`.
The original verdicts and suite totals below apply to the earlier files.

| Scenario | Expected result and regression |
|---|---|
| An older SDK saved a retryable SQLite failure after committing an alignment. | [Resume the exact pair](../../tests/integration/discovery/test_schema_discovery.py) without repeating inference. Verify each historical pair against its requests and alignment event throughout recovery. |
| A host progress callback raised `StaleStateError` during resume. | [Propagate the original exception](../../src/domain_kernel/discovery/application/services/run_discovery_service.py) and keep the committed checkpoint. A fresh client can retry with the same key. |
| One approval event was recorded as a proposal. | [Keep independent cases and histories readable](../../tests/integration/review/test_decision_ownership.py). Refuse the affected case, dependent releases, audit history and guarded writes. SQLite inspection reports an incompatible workspace. |

**First correction — FAIL in independent engineering review and acceptance.**
The `src` and `tests` fingerprint was
`430143d3d3d9ae326b1e0025b8ae60babc31a5a5093d95b018b2ad12d0ed6831`.
The first 156 focused passes on Python 3.14 missed two combinations.
After a second interruption, a changed historical draft could pass the
checkpoint check. A malformed event combined with a missing decision
could also hide the affected case. Eight of nine additional regression
cases failed locally before correction. All nine then passed.

**Second correction — PASS in the exercised SQLite checks, FAIL in
independent engineering review.** The [fingerprint command](#reproduction) produced
`b02eb6cfc1f6c6b536125ade147f8208ec87cc56ee24473993b97076f39b522c`
for `src` and `tests`. For `src` alone it produced
`132f8277ea422fd74763e280f4260b35cb714473b75de1da654877f808685151`.

Three real SQLite commit timeouts with the `7019ca3` writer covered the
first alignment, a repair and a chain of three alignments. Each recovered
the exact pair with zero new gateway calls. All 621 expected refusals
across 47 changed workspaces preserved the database bytes, file inventory
and contents of 33 tables.
All 48 reads of independent cases and histories succeeded. These are
individual observations on Python 3.13.12 with SQLite 3.50.4 and a
scripted gateway.

Engineering review found that two events could claim one decision ID.
If the earlier decision row was missing, its case could appear to have
an empty history. A rejected plan could also lose the link to its
released cases. The three additional regressions failed before the
correction, including one where only the `after` effect identified the
case. The [case index](../../src/domain_kernel/review/infrastructure/decision_links.py)
now keeps the primary case from both sides of each affected event.

**Independent engineering review — PASS.** Static review covered the
three corrections, including duplicate decision IDs, a missing primary
effect and released plan participants. The corrected fingerprint is
`705394842240c513cbf765c97ad5b50a9508ec432ffe750c4dd1a53a61999c0f`
for `src` and `tests` and
`a6b774734c189eb20d801ac1226bd9207566c2c22a3063016a1a75fe8e4b00b3`
for `src` alone.

**Independent SQLite acceptance — PASS on the corrected files.**
Acceptance repeated the recovery journeys using the retained historical
fixtures. Ten additional workspaces covered duplicate IDs in both event
orders, missing decision rows, a surviving `after` effect and plans with
three released cases. Across all 57 workspaces the 857 expected refusals
preserved the database bytes, file inventory and all 33 tables. All 184
independent case and history reads succeeded. The totals include the
repeated checks, counted once on the corrected files.

**PostgreSQL 18.6.** A separate local check used two clients and a fresh
schema. A callback interruption preserved the checkpoint and the same
key recovered it without repeating inference. After an approval event
was marked as a proposal, both clients read the independent case and
its history. Both refused the affected case, its history and the model
audit. The audit, decision and operation rows stayed unchanged. The
SQLite lock scenario is specific to SQLite.

**Focused regression results.** Python 3.13.12 passed 427 tests,
including 37 PostgreSQL parameters. Python 3.14.3 passed 167 tests,
including 21 PostgreSQL parameters. Both skipped four SQLite parameters for
PostgreSQL-specific behavior. On Python 3.13 the four changed production
modules had 90.90% combined statement and branch coverage. The focused
selection covered 57% of the SDK. The full SDK results later in this
record belong to the original correction.

All 12 pre-commit checks passed. Ruff checked formatting on 1,328
files, BasedPyright reported no diagnostics and 856 fast tests passed.
The [verification commands](#reproduction) also cover these checks.

### Reproduce the upgrade

To reproduce the upgrade, use the [schema discovery fixture](../../tests/integration/discovery/test_schema_discovery.py)
in a disposable file-backed workspace with the earlier writer. After
the alignment commits, start a read transaction on a second SQLite
connection and read `dk_discovery_run` before the `RECONCILING` checkpoint
commits. Hold the read lock until that commit times out. Release it so
the writer can save the retryable `database_busy` failure. Check for
`FAILED` on a first alignment or `PARTIALLY_FAILED` on a repair.
Reopen with the corrected SDK and inspect the saved failure. Resume with
an explicit key. Compare the returned draft and alignment IDs with the
committed pair in `dk_reconciliation`. Check that retrying the same key
returns the saved result.

To repeat the focused tests, use the [locked setup](#reproduction) for
each Python version and the same disposable PostgreSQL configuration.
Run the following selection on both interpreters.

```sh
uv run --locked --no-sync --offline pytest --hypothesis-seed=770077 \
  tests/unit/discovery/test_discovery_layout.py \
  tests/unit/shared/architecture/test_import_boundaries.py \
  tests/integration/discovery/test_checkpoint_integrity.py \
  tests/integration/discovery/test_schema_discovery.py \
  tests/integration/discovery/test_discovery_lease_takeover.py \
  tests/integration/discovery/test_discovery_recovery.py \
  tests/integration/discovery/test_linked_discovery.py \
  tests/integration/review/test_decision_ownership.py \
  tests/integration/review/test_coordinated_review.py \
  tests/integration/shared/infrastructure/test_sqlite_audit.py \
  tests/integration/shared/infrastructure/test_postgresql.py \
  tests/integration/shared/infrastructure/test_idempotency.py
```

For the wider Python 3.13 run, append `--cov --cov-report=term-missing`
and these six paths to that command.

```text
tests/integration/sdk/test_workspace_record_identity.py
tests/integration/sdk/test_database_compatibility.py
tests/integration/sdk/test_sqlite_workspace_safety.py
tests/integration/discovery/test_proposal_extraction.py
tests/integration/sources/test_exact_capture_access.py
tests/integration/modeling/test_publication.py
```

## What changed

| Original counterexample | Check on the corrected SDK | Regression |
|---|---|---|
| Exchange complete decision ID and digest pairs between audit events. | Match the primary case, actor, time, reason, digest and ordered definition effects within each event. | [Decision and member substitutions](../../tests/integration/review/test_decision_ownership.py) |
| Copy a different workspace revision into a review receipt. | Bind the complete serialized receipt to the request result. Reconstruct older revisions from verified advances in audit order. | [Receipt substitution and generated sequences](../../tests/integration/review/test_decision_ownership.py) |
| Remove a member decision while retaining its parent. | Compare the ordered children, reservations, resolved versions and any releases in both directions. | [Parent and member checks](../../tests/integration/review/test_decision_ownership.py) |
| Delete only the completed parent operation. | Require one matching request for each top-level decision, including rejected groups with no member decisions. | [Decision ownership](../../tests/integration/review/test_decision_ownership.py) |
| Copy other proposals into an inline draft. | Check processing identity on every proposal. Bind new standalone and consolidated results to the complete draft. | [Extraction replay](../../tests/integration/discovery/test_proposal_extraction.py) |
| Copy other proposals into a batch while keeping its ID and ordinal. | Apply the same check to the stored batch and verify the assembled result in order. | [Batch substitution](../../tests/integration/discovery/test_proposal_extraction.py) |
| Replace the prompt on both the reservation and its result. | Check the original operation and the full result. For historical standalone drafts, reproduce the aggregate input fingerprint. | [Drafts](../../tests/integration/discovery/test_proposal_extraction.py) and [historical captures](../../tests/integration/sources/test_exact_capture_access.py) |
| Replace a completed v23 consolidation with a valid source draft and alignment. | Require the extraction and alignment for the ordered source drafts, run and prior repair. Check the latest completed pair even on repeated partial failure. | [Single source](../../tests/integration/discovery/test_checkpoint_integrity.py) and [repair](../../tests/integration/discovery/test_schema_discovery.py) |

The [workspace contract](../architecture/persistence-and-reliability.md#ws-1-recognition-and-writes)
owns the read and write boundaries. Table layouts, family generations, the
public API and dependencies are unchanged. New receipt and draft digests
use the optional resource version inside the existing `@1` operation
binding. The SDK reads earlier tagged and untagged results without
rewriting them. Use the corrected SDK on every client to enforce the checks.

### Historical inputs

An earlier standalone extraction can have only one aggregate fingerprint
for separately read source revisions. Reprocessing can leave several
candidate inputs per revision. Requiring them to have been current at one
instant rejects genuine work. Accepting any compatible-looking inventory
can admit a different prompt.

The [reader](../../src/domain_kernel/discovery/infrastructure/persistence/legacy_extraction.py)
checks the retained citations and tries the latest and earliest candidates
before mixed selections. It limits additional comparisons to 128 MiB of
canonical input per draft. An inconclusive comparison gives `unavailable`
with `database_verification_limit`. It stops initialization, replay and
writes. This is a real compatibility limit, including for some valid older
workspaces. Preserve the original and use the [historical reader procedure](../architecture/persistence-and-reliability.md#recover-an-unsupported-alpha-workspace)
on a private copy. No historical wire import or automatic migration was added.

## Independent verdicts

The [failure at c13ce4a](dk1-004-workspace-acceptance.md), the
[313 passing controls at e76c8d3](dk1-004-workspace-integrity.md) and
the [failure at 7019ca3](dk1-007-prerequisite-verification.md#independent-outcomes-on-7019ca3)
are separate observations. The latter compared the accepted tree directly
with the squash merge. None of those counts is added to the results below.

The following fingerprints cover `src` and `tests`, including untracked
files. The source-only fingerprint of the original accepted candidate is
`cebf097ff683c84c001064ec4ebc18ecdb419dc4e0024d12b11c826a4d035df0`.

| Local fingerprint | Engineering | Acceptance | Finding and follow-up |
|---|---|---|---|
| `b702a6e9210fe5817f9f89906462bc45ce3befc07ae1a470e0df3cbb5c8461c4` | FAIL | FAIL | The original eight were refused. Additional probes found older partial pairs, misplaced definition effects, changed member versions, retagged events and valid mixed captures. Corrected the checks and isolated PostgreSQL reads from intervening commits. |
| `747c0621c60ac1f6cb8e24f8b1d286867779a06cbc45e358e94dc431946f6ecc` | FAIL | PASS for the exercised selection | Acceptance observed 533 typed refusals. Engineering reproduced cancellation after alignment and missing or regrouped releases. Recovery now selects the exact saved work. A busy checkpoint cannot supply a review outcome. |
| `e61002f643f0b92240939a9e505012ca915f1c4eabf7810095d95a17572bcd5c` | FAIL | FAIL | An incompatible profile could replace an interrupted repair. A missing earlier case distorted later receipt revisions. Released leaves could still be read without their rejecting parent. Added preflight, independent counting and checks from both sides of each release. An existing scoped read and a discovery layout check also failed locally and were corrected. |
| `5b4614cc2a524ddae11505db13dfce08265e6ae3ac4b1d814c534faea3775b1e` | FAIL | PASS for the exercised selection | All 1,042 incompatibility checks passed. Engineering found that a partial result lost its latest pair or selected an older subset after more sources became available. |
| `d4a080816a20990c8f77439b85ba6171b4766079d12ce0939d717a8f9af9cde3` | FAIL | FAIL | Both two-source checks passed. A three-source run could skip a completed intermediate result. A cancelled repair could lose its prior pair even though it had used that pair. The expanded acceptance selection refused 270 of 351 observations and incorrectly allowed 81. |
| `0d0d8648f6c1ff24c3c39c5ce1bae6bd49f37797f1509d7d301af48d0ba1b899` | PASS | PASS | The SDK checks intermediate aligned subsets, recovers a committed pair before retrying further sources, and checks whether the next extraction already consumed that pair. |
| `11f45215d1a412c0acc14638aff92d4b85b8dd6ccfbc8f0487efdf7149e22a39` | PASS | PASS | Only the [audit fixture and regression](../../tests/integration/shared/infrastructure/test_sqlite_audit.py) changed. All production files match `0d0d8648`. |

Both reviewers checked the source and test fingerprints against the
previously accepted files. Independent engineering review passed 19
focused tests on `11f45215`. An interrupted write left both original
events intact and removed the operation result. A new lease and one
revision advance succeeded. The original cursor excluded later events
and a fresh one returned all four in order. With the decision missing,
warm and fresh clients identified the exact event on project and model
reads, inspection, initialization and writes. The file stayed unchanged.

Independent SQLite acceptance reproduced both previous fixture failures,
then passed the four current audit tests. Three genuine events replayed
through their original keys. Rejection retained revision zero and approval
advanced to one. The reviewer verified public and SQL history, cursor
scope, rollback after a duplicate event and a subsequent successful write.

Removing only the decision ID from a rejection and an approval produced
22 refusals each. Changing a failed attempt to a successful event without
a decision produced 16 more. All 60 observations identified the decision
family and `database_record`. This included six inspections. Six read
transactions refused the affected history and six write transactions
refused entry. The 36 unaffected reads succeeded. File bytes and rows
from all 33 tables matched before and after each negative check. There
were no modifying SQL statements or gateway calls. Earlier independent
results apply to the byte-identical production code below.

### Independent checks on `0d0d8648`

The engineering reviewer exercised the corrected recovery paths with
actual cancellations, held SQLite locks and altered records. All 18
targeted integration cases passed with seed `790013`. The reviewer
compared revisions before reusing earlier results for the unchanged
review, extraction and legacy readers.

Independent acceptance checked the same frozen source and test trees
against the live fingerprints before and after execution. It observed
723 typed refusals on SQLite, comprising 351 expansion and repair checks,
81 repeats on copies of the previous failing workspaces, 108 mixed
source checks, 42 original pair checks and 141 extended observations.
These count operations across clients, not distinct tests. All preserved
the stored state without another model call. Five cancellations included a
nonconsecutive subset and a later source becoming available. A real lock
blocked the checkpoint commit for 5.346 seconds. Recovery reused the
alignment. Fourteen wrong-profile attempts preserved the original
requests and 32 historical replays returned the expected results.

A separate repeat on the same files recorded 1,042 expected
`database_record` refusals. It overlaps the preceding run. Of these,
360 covered the original eight counterexamples. Each ran on a workspace
produced by the corrected SDK and another produced by `7019ca3`. Two
clients read each workspace before the intervention. Across those clients
and a fresh client per workspace, there were 48 attempts each at inspection,
initialization, same-key retry and unrelated write. Another 168 calls checked the
affected histories, audit, run, coverage or reconciliation. All returned
the expected family or subject. Independent comparisons confirmed that
files and rows stayed unchanged and no further model calls were made.
All 32 valid replays, 32 new writes and 92 unrelated reads succeeded.

The repeat also verified earlier tagged and untagged results, with
16 replays each from `7019ca3` and `c13ce4a`. A nine-source mixed
history reopened. A genuine 16-source history with two deviations
exceeded the verification limit. Two clients reported the limit on
inspection, initialization, replay and write. The original database and
all 16 input files stayed unchanged. The producing SDK reopened a
private copy and completed both replay and a new write.

For both default and explicit initialization, two independent clients
observed one file with 33 tables, two indexes, 25 families and one
project. An interrupted coordinated approval rolled back all 33 tables.
Six matching requests then produced one parent and two members. A
contending writer timed out without mutation and retried successfully.

Both independent roles used file-backed SQLite with scripted inference.
PostgreSQL and the wider regression runs below are local verification.

### Scope of the repair checks

Two-source checks changed a one-source checkpoint into an expanded
partial result by relaxing the input limit. Removing the pair or choosing
the older one must fail even when both alignments exist. A third
source can fit on its own and exceed the combined input budget.
The [three-source test](../../tests/integration/discovery/test_schema_discovery.py)
uses limits of 16,000, 68,000 and 84,000 bytes. After the last attempt the
two-source pair must remain authoritative. If cancellation intervenes
after alignment, a resume first recovers the completed pair. If a
subsequent extraction has already used that pair, returning its
predecessor would lose a checkpoint. The tests compare the real run,
case and operation identities without an inference service.

## Intermittent failures

The [original run](dk1-007-prerequisite-verification.md#regression-results-and-limits)
had a SQLite lock timeout and an unreturned-connection warning during
a different test. Forty ordinary six-client repetitions on the baseline
passed. A controlled schedule then reproduced the lock failure.

1. Pause six independent factories after they observe the missing database.
   Let one initialize and hold its actual business write transaction. Release
   the other five into schema preparation.
2. With a 0.6 second hold, all return one result. With 5.8 seconds, the
   five contenders reach `SQLITE_BUSY` on `BEGIN IMMEDIATE`. This matches
   the recorded error and location. The default timeout is unchanged.
3. Observe SQLAlchemy pool checkout and checkin events and pending tasks.
   Waiting for siblings drained the pool. Exiting on the first exception
   left 12 tasks and one checkout at that instant. Two connection closes
   were cancelled during loop teardown.

The [concurrency regression](../../tests/integration/shared/infrastructure/test_idempotency.py)
now joins all six requests through `TaskGroup`. It also holds an
uncommitted insert through a real timeout, checks release and rollback
through an independent SQLite connection, and retries all six clients.
On the corrected test harness, both forced timeouts returned with zero
pending siblings and zero checked-out connections. All 40 ordinary
repetitions passed with no outstanding checkouts. This establishes a
cleanup hazard and its correction.
The original warning did not identify its allocating test. Its exact
source remains unproven. No warning filter, timeout or successful replay
assertion was relaxed.

## Verification coverage

| #77 obligation | Evidence and scope |
|---|---|
| REQ-01, REQ-02 · AC-01, AC-09 | [Manifest and retained codecs](../../tests/unit/shared/infrastructure/test_workspace_format.py) and [maintenance guidance](../architecture/persistence-and-reliability.md#maintain-the-compatibility-manifest). SQLite schema 15 and experimental PostgreSQL schema 16 remain distinct. |
| REQ-03, REQ-04 · AC-02–04 | [Historical options and unsupported generations](../../tests/integration/sdk/test_database_compatibility.py), [identity substitutions](../../tests/integration/sdk/test_workspace_record_identity.py) and the eight regressions above. |
| REQ-05, REQ-06, REQ-07 · AC-05–07 | [Workspace and journal handling](../../tests/integration/sdk/test_sqlite_workspace_safety.py), [transaction entry](../../tests/integration/shared/infrastructure/test_sqlite_schema.py), synchronized clients and independent observation after refusal. |
| REQ-08 · AC-08, AC-09 | [Private-copy recovery and export](../architecture/persistence-and-reliability.md#recover-an-unsupported-alpha-workspace). The historical export exercise was not repeated. |
| REQ-01–08 · AC-10 | The runs below include recognition, transaction, publication, recovery and replay checks. |

### Local results on the reviewed files

These runs overlap. Counts are separate from the independent results.

| Selection | Outcome |
|---|---|
| All 12 pre-commit hooks | PASS. Ruff lint passed and 1,328 files matched the format. BasedPyright reported zero errors, warnings or notes. The fast selection passed 856 tests. Documentation formatting and JavaScript lint passed. |
| Python 3.13.12 with SQLite 3.50.4 and PostgreSQL 18.6 | 1,728 distinct passes and four inapplicable parameters across runs. Combined coverage 88.40% with 33,634 of 36,612 statements and 6,920 of 9,264 branches. |
| Python 3.14.3 with SQLite 3.51.2 and PostgreSQL 18.6 | 1,728 distinct passes and four inapplicable parameters across runs. Combined coverage 88.47% with 33,607 of 36,580 statements and 6,953 of 9,264 branches. |
| Focused Python 3.14.3 regression | 275 passed, including 27 PostgreSQL parameters. Four SQLite parameters for PostgreSQL-specific behavior were skipped. |
| Public document, manufacturing and ontology tests | All six passed on each interpreter with the pinned inputs, including the real local ROBOT engine. |
| Canonical notebook on Python 3.13.12 | Pairing, pins, saved outputs and 43 owners verified. All six offline tests passed, including reopening after a kernel restart. |
| Installed distributions | All 14 profiles passed per interpreter. Both core installations verified 519 exports, typed consumers, cold imports and the quickstart. Extra and combined profiles recorded 228 passes and eight inapplicable SQLite parameters per interpreter. |

#### Full runs and sequential verification

The three full SDK runs on `0d0d8648` overlapped on one machine.
All three failed. The following counts preserve those outcomes.

| Interpreter | Passed | Failed | Skipped | Failure |
|---|---:|---:|---:|---|
| 3.13 | 1,719 | 2 | 10 | Audit rollback and pagination |
| 3.14 | 1,717 | 4 | 10 | Both audit cases, Excel ingestion and one proposal validation |
| 3.14 with the six local inputs | 1,721 | 6 | 4 | Both audit cases, three proposal validations and the quickstart subprocess |

Excel ingestion lost its lease during renewal. The quickstart subprocess
exceeded 30 seconds. On a separate Python 3.14 reproduction, the exception
chain on both adapters showed the local RDF parser exceeding its 2.5
second deadline. The validator reported `unsafe_constraint`. The timing
of the original process stalls was not instrumented.

After all jobs ended, the affected tests ran sequentially with coverage.
The Excel case, all eight validator variants and the quickstart passed
without changing deadlines or warning filters. The two audit tests
still failed on both interpreters before reaching their intended
rollback and cursor checks. Each appended a successful decision
event with model revisions alone. The following guarded transaction
correctly refused it.

In a separate reproduction, a rejected SDK proposal recorded its case,
decision, operation and audit event at workspace revision zero.
Inspection reported ready. Appending the old synthetic event changed
the result to `database_record` for the decision family. Reading the audit
and initializing failed with the same diagnostic. The bytes stayed
unchanged.

The two tests now use a genuine SDK rejection. The duplicate event still
raises `IntegrityError`, the revision and operation roll back, and the
test checks both original events in order. The cursor still excludes
events after its upper bound. An additional regression retains the
original malformed event and checks refusal. Only this test module
changed between the two fingerprints, as confirmed by comparing all
1,177 source and test files.

On `11f45215` the sequential selection passed **54 of 54 on each
interpreter**, including every earlier failure. The SDK totals use one
outcome per identifier from the final collection. We matched the full
run on 3.13 and the provisioned run on 3.14, then used the later results
for the six asset cases on 3.13 and the 54 sequential cases on each
version. No test identifier was missing. The final inventory had 1,732
SDK cases per interpreter. All 142 PostgreSQL parameters passed.
The four skips are SQLite variants of PostgreSQL checks for snapshots,
schema versions and borrowed pools. The six notebook tests are separate.

Coverage combines the corresponding data files, including paths through
earlier failures. These totals describe the complete collection across
runs. They do not represent a single green full-suite invocation.

#### Additional workspace checks

On each interpreter, all eight SQLite interventions produced
`database_record` and refused the unrelated write. Copies of all eight
unaltered baseline inputs reported `database_ready` and accepted a write
confirmed from another client. Copies of their altered counterparts
refused initialization without changing the database bytes.

A PostgreSQL repeat used the same interventions in separate schemas.
The original requests replayed before each substitution. All eight
altered results produced `DatabaseCompatibilityError` on each interpreter.
A separate connection compared the rows of every table before and after
refusal. No replay issued a new model request or created a SQLite file.
These are checks of the [experimental adapter](../architecture/persistence-and-reliability.md),
without the local SQLite maintenance contract.

The generated API reference for all 519 symbols matched a clean archive
of the baseline. Two builds produced byte-identical distributions.

| Output | SHA-256 |
|---|---|
| Wheel | `e9e59f50e170903aeedb0d56299a43725b3554514f1db72c78faaf394818d048` |
| Source distribution | `a944e960526b4392f475d316281511e7f17c1c30894a3bb9c5a05ba6c27828a2` |

The bounded Hypothesis oracle advances the expected revision on manual
approval and on both reservation and resolution of a coordinated plan.
A manual rejection leaves the counter unchanged. Up to six generated examples
of at most four actions and an explicit five-action sequence exercise
recovery and altered receipts. No generated failure remained to
minimize. The fixed seed was `770077`.

### Lease takeover

**VERIFIED within the [bounded model](../../tests/formal/discovery_lease/README.md).**
`pnpm check:tlc` ran digest-checked TLA+ Tools 1.7.4 (TLC 2.19,
Temurin 25.0.2). One run, two workers, one expiry and one checkpoint
attempt each suffice to reach takeover at a still-matching version.
The successor lease stays fresh. TLC checked `TypeOK` and
`NoOriginalSaveAfterTakeover` through depth five. It generated 15
states and visited all 11 distinct states with an empty final queue.
Both workers could progress. With the guard disabled the invariant was
**VIOLATED** on expiry, takeover at version zero and the old worker's
save. Deadlock checking is disabled. No liveness claim is made.

The additional recovery checkpoint still uses
[`_checkpoint`](../../src/domain_kernel/discovery/application/services/run_discovery_service.py),
which renews the fenced lease and saves the expected run version in one
transaction. The [takeover tests](../../tests/integration/discovery/test_discovery_lease_takeover.py)
exercise the ordering in the SDK. This source and test correspondence
does not prove the implementation or model arbitrary cancellations,
source selection or all database schedules.

## Reproduction

Use an isolated environment for each interpreter. Set `DK_TEST_POSTGRES_DSN`
to a disposable local PostgreSQL database for adapter tests. The runs
used fresh schemas on a private socket. For the six additional tests use
the [pinned parser, manufacturing and ROBOT inputs](dk1-013-discovery-pipeline.md#reproduction),
with `JAVA_HOME` pointing to Temurin 25.0.2. The Docling digest uses
relative paths sorted by path components, excluding `.cache`.

```sh
git ls-files --cached --others --exclude-standard -z -- src tests |
  LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256

uv sync --locked --python 3.13 --group notebook \
  --extra ontology --extra linkml --extra documents --extra discovery-workflow \
  --extra matching --extra s3 --extra sharepoint --extra postgres
uv lock --check
uv run --locked --no-sync ruff check .
uv run --locked --no-sync ruff format --check .
uv run --locked --no-sync basedpyright
uv run --locked --no-sync pytest --hypothesis-seed=770077 -m "not notebook" \
  --cov --cov-report=term-missing
uv run --locked --no-sync --offline python -m examples.notebooks._preview.validation
uv run --locked --no-sync --offline pytest --hypothesis-seed=770077 -m notebook
UV_NO_SYNC=1 uv run --locked --no-sync pre-commit run --all-files --verbose
uv build --no-sources --out-dir local/dk1-004-ownership/dist
uv run --locked --no-sync python -m development.package_checks --python 3.13 \
  --wheel local/dk1-004-ownership/dist/*.whl \
  --source local/dk1-004-ownership/dist/*.tar.gz
```

Repeat setup, the SDK suite and installed checks with Python 3.14. For the focused
selection use the following paths with `pytest --hypothesis-seed=770077`.

```sh
uv run --locked --no-sync pytest --hypothesis-seed=770077 \
  tests/integration/review/test_decision_ownership.py \
  tests/integration/discovery/test_schema_discovery.py::test_v23_restarts_partial_review_without_losing_its_run \
  tests/integration/shared/infrastructure/test_postgresql.py \
  tests/integration/sources/test_exact_capture_access.py::test_legacy_extraction_can_pin_sources_across_distinct_read_transactions \
  tests/integration/shared/infrastructure/test_idempotency.py \
  tests/integration/discovery/test_checkpoint_integrity.py \
  tests/integration/discovery/test_proposal_extraction.py \
  tests/integration/sdk/test_workspace_record_identity.py \
  tests/integration/sdk/test_sqlite_workspace_safety.py \
  tests/integration/review/test_coordinated_review.py \
  tests/integration/modeling/test_publication.py \
  tests/integration/discovery/test_schema_discovery.py::test_cancelled_repair_resumes_the_exact_consolidation \
  tests/integration/discovery/test_schema_discovery.py::test_busy_repair_checkpoint_does_not_replace_the_discovery_outcome \
  tests/unit/discovery/test_discovery_layout.py \
  tests/integration/discovery/test_linked_discovery.py \
  tests/integration/discovery/test_schema_discovery.py::test_partial_run_requires_its_expanded_consolidation \
  tests/integration/discovery/test_schema_discovery.py::test_partial_run_keeps_the_last_aligned_subset \
  tests/integration/discovery/test_discovery_recovery.py \
  tests/integration/discovery/test_discovery_lease_takeover.py
```

After the full runs, execute the focused regression below once per
interpreter, with no other test jobs running. Keep the same seed and
the database configured above.

```sh
uv run --locked --no-sync --offline pytest --hypothesis-seed=770077 --cov \
  'tests/integration/discovery/test_discovery_document_windows.py::test_docling_windows_reopen_gold_endpoints[late-xlsx-row]' \
  tests/integration/discovery/test_proposal_pipeline.py::test_validation_yields_and_drains \
  tests/integration/journeys/test_manual_journey.py::test_recipe_cli_transfers_both_versions_to_an_independent_process \
  tests/integration/shared/infrastructure/test_sqlite_audit.py \
  tests/integration/shared/infrastructure/test_idempotency.py \
  tests/integration/review/test_decision_ownership.py
```

The [executable reproductions](dk1-007-prerequisite-verification.md#local-reproduction)
provide the original SQLite interventions. Use independent copies of
workspaces produced on the baseline when comparing older results.

## Process follow-up for the maintainer

The [eight integrated examples](dk1-007-prerequisite-verification.md#counterexamples)
are a high-severity recurrence. A wrong decision or extraction could be
used while inspection still allowed writes. Earlier tests established
the validity of individual records but did not exercise every relationship
between valid records. The cause of the process gap is unconfirmed.
For the next persistence change, review a valid donor and target for
each result and a sequence with at least two repairs. Check that the
suite rejects exchanging their effects with a warm cache and after
reopening. This record supplies the assessment handoff. No external
tracker or process change was made.
