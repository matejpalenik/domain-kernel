---
schema_version: 1
id: dk1-007-scoped-review-08925de
type: verification
created_at: "2026-12-20T10:12:48Z"
producer:
  skill: application-verification
subject:
  work_id: DK1-007
  base_revision: 08925def10dad301656ba9c92f761d70a98b7233
  workspace_state: dirty
  change_reference: "sha256:562dee07066f81c90c94334da61c728072271f50962f359e5c01402cc4059965"
tags: [review, discovery, attribution, sqlite, postgresql]
references:
  - {kind: issue, ref: "https://github.com/matejpalenik/domain-kernel/issues/80"}
  - {kind: issue, ref: "https://github.com/matejpalenik/domain-kernel/issues/81"}
  - {kind: issue, ref: "https://github.com/matejpalenik/domain-kernel/issues/82"}
  - {kind: issue, ref: "https://github.com/matejpalenik/domain-kernel/issues/99"}
evidence:
  - {kind: contract, ref: docs/architecture/review-and-publication.md}
  - {kind: contract, ref: docs/architecture/persistence-and-reliability.md}
  - {kind: consumer, ref: development/public_api/consumers/review.py}
  - {kind: test, ref: tests/support/discovery/charge_review.py}
  - {kind: test, ref: tests/integration/review/test_scoped_review.py}
  - {kind: test, ref: tests/integration/discovery/test_schema_discovery.py}
  - {kind: test, ref: tests/integration/review/test_coordinated_review.py}
  - {kind: test, ref: tests/integration/review/test_reviewed_attribution.py}
  - {kind: test, ref: tests/integration/reconciliation/test_reconciliation.py}
  - {kind: test, ref: tests/unit/review/domain/test_review_closure.py}
---

# DK1-007 scoped review verification

This is an implementation record for `feat/dk1-007-scoped-review`. The
[review contract](../architecture/review-and-publication.md) describes the
SDK. The [compatibility contract](../architecture/persistence-and-reliability.md#reviewed-attribution-in-ws-1)
lists the seven changed record families and the recovery procedure.

The reference covers the changed files, including untracked inputs, except
this record. Run from the repository root with the same input paths.

```sh
base=08925def10dad301656ba9c92f761d70a98b7233
{ git diff --name-only "$base"; git ls-files --others --exclude-standard; } |
  grep -vxF docs/evidence/dk1-007-scoped-review.md |
  LC_ALL=C sort -u | xargs sha256sum | sha256sum
```

The test environment used Python 3.13.5, SQLite 3.46.1, uv 0.13.7,
Node 26.14.0 and pnpm 12.4.0. The database parity run used an isolated
PostgreSQL 18.6 instance. Controlled gateways supplied the source text
and discovery results. No paid inference or customer data was used.

## Observations by requirement

The tests create fresh workspaces. Names in the inventory below identify
the expected objects independently of the generated identifiers. The
assertions compare their actual IDs and versioned values.

| Requirement | Action and required observation | Observed result and retained evidence | Status |
|---|---|---|---|
| AC-01 | Inspect a partial run, an alignment before its checkpoint and a later successful check. | [Discovery tests](../../tests/integration/discovery/test_schema_discovery.py) rejected early approval and preserved the original run on resume. [Other runs](../../tests/integration/review/test_scoped_review.py) left the recorded outcome intact. | Passed |
| AC-02 | Inspect a correction of citations and a separate change to qualifications. Try to clear unknown impact without a judgment. | [Citation patch](../../tests/integration/review/test_reviewed_attribution.py) retained the limit and required both witnesses. [Support patch](../../tests/integration/review/test_discovery_support.py) retained unchanged fields. Preview and empty assessments did not authorize the partial case. | Passed |
| AC-03 | Qualify, correct, exclude and defer. Read back the selected version. | [Charge review](../../tests/integration/review/test_scoped_review.py) checked the assessment, decision, revision, run and deferral. Excluding a material condition or reusing a judgment about a different proposal failed. | Passed |
| AC-04 | Retain only the estimate while comparison review is incomplete. Fail an unrelated run. | The original unconditional approval failed. The cited tax condition and explicit comparison exclusion allowed the estimate. The separate failed run left that decision valid. | Passed |
| AC-05 | Defer or reject a required endpoint and try to record its relationship. | The missing endpoint and question blocked the relationship. Rebuilding the group with both participants allowed all three changes. [Generated graphs](../../tests/unit/review/domain/test_review_closure.py) covered cycles and shared and missing references. | Passed |
| AC-06 | Change a target, reason, revision or proof between inspection and recording. Try both recording forms. | [Reconciliation](../../tests/integration/reconciliation/test_reconciliation.py) refused the stale target and permitted fresh inspection. [Attribution](../../tests/integration/review/test_reviewed_attribution.py) checked competing confirmations. Altered and mixed selectors failed before acceptance. | Passed in focused cases |
| AC-07 | Edit twice, submit once, replay, and inject failure after the first member write. | [Connected plans](../../tests/integration/review/test_coordinated_review.py) preserved links, left one pending submission, refused stale bases and rolled back the failed write. A refreshed closed group committed together. | Passed |
| AC-08 | Synchronize conflicting clients on one inspected case. Replay the winner and reopen a mapping. | The barrier test found one committed effect. [Occurrence history](../../tests/integration/reconciliation/test_reconciliation.py) kept the prior reason and the unaffected choice. A reviewed revision linked its predecessor. | Passed |
| AC-09 | Use a separate client to inspect the earlier decision after correction or new discovery. | The original proposal, support, assessment and reason remained readable. Private explanations stayed outside the selected closure. The independent inventory below matched. | Passed |
| AC-10 | Recheck supporting lifecycle, storage, documentation, installed consumers and publication. | Focused results and outstanding checks appear below. Scoped output failed closed at the wire 1.0 boundary. | Partial |

## Mixed workspace for #81, #82 and #99

Use [charge_review and mixed_history](../../tests/support/discovery/charge_review.py)
with [the qualified estimate scenario](../../tests/integration/review/test_scoped_review.py).
The estimate excludes applicable taxes. The reviewer cites the schedule and
explains that the estimate does not depend on comparing the final charge.
The original incomplete comparison remains observable.

| Selection | Expected inventory |
|---|---|
| Estimate in isolation | Only the estimate case and original run, the selected witness and tax condition, no question. After approval, the estimate ID and its accepted revision occur together on the judgment. |
| Comparison | The comparison, estimate and deferred final-charge cases. The only missing definition is final charge. The only blocking question belongs to its deferral. The required decision and prior scope judgment both identify the estimate approval. |
| Private history | The final-charge deferral, insurance rejection, surcharge deferral and superseded freight choice retain the four exact reason strings in `PRIVATE`. None occurs in the selected closure. |

The tests check the workspace closure and the refusal to publish a scoped
judgment on wire 1.0. They make no claim about the future compiler or
portable representation. Human reviewers judge what the cited text
supports. The SDK checks identity, scope, revision and recorded judgments.

## Repeatable checks

The following commands describe the main selections. Use the locked
development environment with the repository extras installed. Run the
PostgreSQL selection with `DK_TEST_POSTGRES_DSN` pointing to an empty,
disposable test database. Counts from different selections overlap.

```sh
uv run --locked --no-sync pytest -q --tb=short tests/unit/review/domain/test_review_closure.py
uv run --locked --no-sync pytest -q --tb=short tests/integration/review/test_scoped_review.py tests/integration/review/test_reviewed_attribution.py tests/integration/review/test_discovery_support.py tests/integration/discovery/test_schema_discovery.py -k 'test_scoped_review or citation_patch or correction_is_a_patch or alignment_is_visible or partial_review_requires or restarts_partial'
uv run --locked --no-sync pytest -q --tb=short tests/integration/review tests/integration/reconciliation tests/integration/discovery/test_schema_discovery.py -k 'not postgres and (not test_schema_discovery or partial_review or partial_run)'
uv run --locked --no-sync pytest -q --tb=short tests/integration/review tests/integration/reconciliation tests/integration/shared/infrastructure/test_postgresql.py -m 'not notebook' -k postgres
uv run --locked --no-sync pytest -q --tb=short tests/integration/sdk/test_database_compatibility.py tests/integration/sdk/test_workspace_record_identity.py tests/integration/modeling/test_{publication,portable_bundle,definition_support}.py
uv run --locked --no-sync pytest -q --tb=short tests/integration/sdk/test_database_compatibility.py -k 'obsolete_discovery_option or decision_payload'
uv run --locked --no-sync pytest -q --tb=short -m 'not notebook' --cov --cov-report=term:skip-covered tests/integration/discovery/test_discovery_recovery.py tests/unit/review/domain/test_review_closure.py tests/integration/review/test_scoped_review.py tests/integration/discovery/test_evidence_bound_discovery.py -k 'test_discovery_recovery or test_review_closure or test_scoped_review or approved_endpoint_requires'
```

```sh
UV_NO_SYNC=1 uv run --locked --no-sync pre-commit run --all-files
pnpm check:sdk
pnpm check:notebook
pnpm check:docs
out=$(mktemp -d)
uv build --no-sources --out-dir "$out"
for python in 3.13 3.14; do
  uv run --locked --no-sync python -m development.package_checks --python "$python" --wheel "$out"/*.whl --source "$out"/*.tar.gz --core-only || exit 1
done
```

## Findings and limitations

These checks span implementation and focused reruns. They do not represent
a single clean CI run of the final candidate.

- The original partial approval test first failed because recording silently
  succeeded. The focused set passed all 10 cases after the guard, support
  corrections and historical inspection were in place. The two generated
  closure and decision-currency checks passed. Six mapping checks passed.
- The disposable PostgreSQL selection passed 24 cases, with five skips
  for backend-specific cases. It included the synchronized conflicting
  decision and rollback scenarios.
- The storage and modeling selection passed 155 cases and skipped six.
  Six expectations still assumed revision 2 for changed record families.
  The corrected compatibility selection passed all seven cases. These
  checks cover refusal of old records. No existing workspace was upgraded.
- The initial pre-commit run detected a duplicated primary operation in the
  consumer journeys. Correcting the manifest preserved a single primary
  journey for recording a decision. A later type check identified an
  untyped empty condition list in the scripted gateway. It now specifies
  the condition element type. Repository-wide Ruff lint and format passed.
- `pnpm check:sdk` was interrupted after 133 passes, 53 skips and three
  failures on an earlier working tree. A cancellation test reached its
  setup deadline, a checkpoint test expected the old inspection even after
  completion and an endpoint test received a generic stale-state message.
  The cancellation harness joins its task at the provider boundary. The
  checkpoint test compares the unchanged proposal separately from the
  refreshed inspection. The endpoint guard preserves the specific error.
  The full coverage gate remains unverified.
- All six notebook checks passed. The pinned Playwright Chromium download
  returned HTTP 403. The documentation checks used system Chromium
  156.0.8078.79 through a local Playwright browser path. An earlier browser
  timeout under load passed on a serial rerun of all six browser tests
  with `pnpm --filter @domain-kernel/docs exec playwright test --workers=1 --timeout=90000`.

- The focused coverage run passed 10 cases and skipped two PostgreSQL
  variants. The three process-exit tests all reached the 20-second
  subprocess deadline under concurrent load. Running that selection on
  its own with coverage passed all three checkpoints in 53.41 seconds.
  The original timeout and the process-exit assertions were unchanged.

```sh
uv run --locked --no-sync pytest -q -x --tb=short -m 'not notebook' --cov --cov-report= tests/integration/discovery/test_discovery_recovery.py -k process_dies
```

The broader review, reconciliation and selected discovery run passed
all 99 selected cases. The later charge and citation assertions also ran
in the focused selection. The final docs build, content, lint and type
checks passed. Two browser tests timed out during the parallel run. All
six passed with one worker against that build, including route reloads,
search results and mobile navigation.

The final build was installed in isolated environments for both Python
3.13.5 and 3.14.10. The core wheel and source distribution each passed
on both versions. Each installation verified 527 exports, exercised
`review.decide` and `authoring.submit` and rejected 22 invalid calls.

| Local build | SHA-256 |
|---|---|
| Wheel | `19efaf923dc83c5d26e326cc876ae923e6bfb9a0248a92b021bbec1e5c80a28e` |
| Source distribution | `50281d9150f4bcc33e1043a376105f1b0292f1750a2a47354377157b9c5c0490` |

One generated workspace-format example exceeded the 200 ms deadline
during concurrent checks. Its first run took 320 ms and replay took 53 ms.
The final all-files pre-commit run passed all 12 hooks, including the
full fast unit suite and BasedPyright, with the original deadline.

## Cleanup

The PostgreSQL helper stopped its disposable container. The tests used
temporary SDK workspaces. Build outputs, logs and the system Chromium
path used for Playwright are local and excluded from the change. No
package, review decision or issue update was sent to an external service.

## Conclusion

The scoped workflows passed the focused implementation checks. The
complete SDK coverage run, independent engineering review, separate
acceptance of the reviewed scope and verification on integrated main
remain outstanding. Keep #80 open for that work. Wire 2.0 validation
and compilation remain with #81 and #82 respectively.
