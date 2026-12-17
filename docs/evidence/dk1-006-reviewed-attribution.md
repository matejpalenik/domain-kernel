---
schema_version: 1
id: dk1-006-reviewed-attribution-2026-12-17
type: verification
created_at: "2026-12-17T17:06:00Z"
producer:
  skill: domain-kernel-testing
subject:
  work_id: DK1-006
  base_revision: 4e5b0a08d9b0148ac4cd81ae787a52c8cc64e0fd
  workspace_state: dirty
  change_reference: "sha256:062393968cc97c80744716a07ecae6f7d0b8184dfb83a55af67b1b9060470ae9"
tags: [attribution, review, persistence, public-api]
references:
  - {kind: issue, ref: "https://github.com/matejpalenik/domain-kernel/issues/79"}
evidence:
  - {kind: contract, ref: docs/architecture/review-and-publication.md}
  - {kind: contract, ref: src/domain_kernel/shared/domain/entities/definition.py}
  - {kind: consumer, ref: development/public_api/consumers/authoring.py}
  - {kind: test, ref: tests/unit/shared/domain/test_attribution_selectors.py}
  - {kind: test, ref: tests/unit/shared/domain/test_definition_support.py}
  - {kind: test, ref: tests/integration/modeling/test_definition_support.py}
  - {kind: test, ref: tests/integration/review/test_discovery_support.py}
  - {kind: test, ref: tests/integration/review/test_reviewed_attribution.py}
  - {kind: test, ref: tests/integration/review/test_support_sequences.py}
  - {kind: test, ref: tests/integration/sdk/test_database_compatibility.py}
---

# DK1-006 reviewed attribution verification

The [review contract](../architecture/review-and-publication.md#inspect-reviewed-support)
keeps the reviewed assertion on the existing definition revision. A reviewer
accepted a sourced estimate and a separately authored rounding convention.
A fresh client could inspect both without a source resolver. The child kept
the parent's restrictions and had no source witnesses of its own.

This record covers the local changes for [issue #79](https://github.com/matejpalenik/domain-kernel/issues/79)
on [integrated main](https://github.com/matejpalenik/domain-kernel/commit/4e5b0a08d9b0148ac4cd81ae787a52c8cc64e0fd).
The [verification amendment](#verification-after-the-review-fixes) covers
the corrected working tree. Independent engineering review and public SDK
acceptance passed on `1f7b09d`. Those verdicts apply only to that revision.
The rerun covers local verification. Human integration remains open.

## Requirements and checks

| AC | REQ | What the check establishes |
|---|---|---|
| 01 | 01, 09 | [All 11 bodies](../../tests/unit/shared/domain/test_definition_support.py) use the same record contract. The [installed consumer](../../development/public_api/consumers/authoring.py) reads origin, qualifications, evidence and decisions on a concept and unit from a second client. |
| 02 | 02 | [Review](../../tests/integration/review/test_reviewed_attribution.py) requires a separately confirmed subject and current approval. [Origin checks](../../tests/unit/shared/domain/test_definition_support.py) distinguish deliberate authorship and derivation. A legacy hypothesis has no implied support. |
| 03 | 03 | [Witness checks](../../tests/unit/shared/domain/test_definition_support.py) reject partial groups, multiple selections, duplicate witnesses and altered citations. [Identity checks](../../tests/unit/shared/domain/test_support_identity.py) distinguish selecting another group from reordering the same witnesses. |
| 04 | 01, 02, 04, 06 | The [mixed estimate](../../tests/integration/modeling/test_definition_support.py) preserves the sourced tax condition and separates the authored rounding rule after reopening. |
| 05 | 04, 06, 09 | [Selectors](../../tests/unit/shared/domain/test_attribution_selectors.py) pin the selected content and its owner. Relationship limits include both endpoints in order. Ambiguity affects only the requested key and owner. Unsupported, duplicate, stale and overlapping selections fail. |
| 06 | 05, 06 | [Qualification checks](../../tests/unit/shared/domain/test_definition_support.py) cover typed limitations, explicit uncertainty and half-open intervals. [Child restrictions](../../tests/unit/shared/domain/test_attribution_selectors.py) retain applicable parent limits. |
| 07 | 07, 08 | [Revision and restoration plans](../../tests/unit/shared/domain/test_definition_support.py) require support for captured replacement citations. [Review and restoration](../../tests/integration/modeling/test_definition_support.py) and [concurrent decisions](../../tests/integration/review/test_reviewed_attribution.py) preserve prior attribution and require new approval on a material change or restoration. |
| 08 | 07–09 | Hypothesis permutes [unordered members and citations](../../tests/unit/review/domain/test_support_sequences.py) and compares [durable changes](../../tests/integration/review/test_support_sequences.py) with an independent model of five material facts. The separate acceptance model below also switches selected evidence while keeping the wording. |
| 09 | 01, 07, 09 | [Record checks](../../tests/unit/shared/domain/test_support_identity.py) reject changed content and substituted decisions. [SQLite checks](../../tests/integration/sdk/test_database_compatibility.py) reject a valid record moved to another row, even after warming the cache. A failed scan releases its cursor immediately. |
| 10 | 01–09 | The regression and installation checks below cover existing review, evidence, reconciliation, persistence, encoding, SDK consumers and publication. Supported workspaces refuse lossy wire 1.0 output. |

## Verification after the review fixes

The 2026-12-17 rerun includes the confirmation, discovery and selector
changes in `0495e893cebced35dcf80ad8c851140490d98670` and the local fixes
below. The two input hashes identify the tested working tree relative to
`4e5b0a0`. All changed files were tracked. Only this record is excluded
from the second hash so the results can be recorded after testing.

| Input or artifact | SHA-256 |
|---|---|
| SDK, dependencies and public API contract changes | `0e67a85a94d13328c1c165952e807f09d7e4f67e9b97e08ee50463410e1382af` |
| All changes including tests and architecture, excluding this record | `062393968cc97c80744716a07ecae6f7d0b8184dfb83a55af67b1b9060470ae9` |
| Wheel | `40645060e2ba36de76f0817f6309b4ca93c115d4b1d55248b54e248ec8225384` |
| Source distribution | `61a1592f7f3725b109e534db626db870442f4474d1952448a8225a9e952f6a1d` |

Run these commands from the repository root with no untracked inputs.
They include committed, staged and unstaged changes relative to the base.

```sh
base=4e5b0a08d9b0148ac4cd81ae787a52c8cc64e0fd
git diff --name-only "$base" -- src/domain_kernel pyproject.toml uv.lock development/public_api | LC_ALL=C sort | xargs shasum -a 256 | shasum -a 256
git diff --name-only "$base" -- . ':!docs/evidence/dk1-006-reviewed-attribution.md' | LC_ALL=C sort | xargs shasum -a 256 | shasum -a 256
```

### Regression results

All seven cases failed on `0495e89` before the fixes and passed on both
Python 3.13 and 3.14 after correction.

- The [four relationship cases](../../tests/unit/shared/domain/test_attribution_selectors.py)
  reject an old witness after reversing buyer and invoice. Replacing either
  endpoint invalidates each incoming and outgoing minimum and maximum.
  Changing another bound leaves the selection valid.
- Two `precision` constraints on `amount` make that specific selection
  ambiguous. The `total` attribute and its own `precision` constraint remain
  selectable. A missing key still returns `unknown_support_target`.
- Both [plan constructors](../../tests/unit/shared/domain/test_definition_support.py)
  validate the captured citations. A nonempty tuple whose `__bool__`
  returns false still requires support. With support, each draft keeps the
  citation and the operation survives encoding and decoding.

A separate public SDK check reopened a SQLite invoice with an attributed
constraint on the unaffected field. A stale buyer-to-invoice selector on
the reversed relationship returned `stale_support_target` without creating
a case. A fresh selector passed review at revision 2. After both invalid
plan constructions, a new client restored a retired definition at revision 3.

**Compatibility with the earlier branch.** Two synthetic SQLite workspaces
written by `0495e89` inspected as ready under that SDK. The corrected SDK
reopened the one with whole-relationship support. In the other, the outgoing
maximum selector lacked endpoint identity. Inspection reported an incompatible
definition and reading it raised `database_record`. This branch introduced
these selectors after `4e5b0a0`. Preserve any affected workspace and follow
the [alpha recovery procedure](../architecture/persistence-and-reliability.md#recover-an-unsupported-alpha-workspace).
Capture the bound again against its ordered endpoints for fresh review.

### Acceptance replay

The original model and scripts matched their retained checksums. The local
replay used CPython 3.13.12, disposable SQLite files and synthetic inputs.
It repeated the original scenarios without a new independent review.

| Check | Observed outcome |
|---|---|
| Inventory | All 11 definition kinds reopened. The workspace reported WS-1 ready. Reopening the concept and process made zero source requests. |
| Revision model | All 71 histories matched across 93 prefixes, with one creation, 74 approved changes, 18 reorder no-ops and one idempotent replay. |
| Refusals | The SDK rejected 33 invalid inputs or actions, four invalid confirmations and the competing writer. A corrected rule with a fresh selector passed at revision 2. |
| Storage and publication | Swapped rows and altered content returned `database_record`. A second writer acquired the lock immediately after each failed check. Restoring the records allowed a new write. The 6,003-byte legacy bundle round-tripped identically. Publication with active or retired support stayed blocked. |

For example, the reopened relationship `fadafd6e35794b3c93e1cc542756a50f`
at revision 1 retained approval `a376e8dfc0a7472db70245808642cb6c`.
Its outgoing minimum had selector digest
`sha256:f11391fdce9888e76b5d2a8da55d3623118107e14269984bbc6eb08ff5c80600`.

The original harness is local. From its directory, the replay ran
`uv run --locked --no-sync --offline python -Bu` with each of
`histories.py`, `scenarios.py inventory`, `scenarios.py rejection`,
`boundaries.py confirmation`, `boundaries.py concurrency`,
`boundaries.py publication`, `robustness.py`, `release.py` and `selected.py`.
The repository checks below can run without that harness.

### Repository checks on the corrected tree

The first coverage runs stopped to annotate the regression fixture's
`__slots__`. Both restarted from the final test files.

| Check | Observed outcome |
|---|---|
| Focused suite | 91 passed on Python 3.13.12, including SQLite and PostgreSQL 18.6 checks for review, [discovery evidence](../../tests/integration/review/test_discovery_support.py) and persistence. |
| Static checks and hooks | The lockfile check, frozen pnpm install and all pre-commit hooks passed. Ruff and BasedPyright passed on both interpreters with no diagnostics. |
| SDK on Python 3.13.12 and 3.14.3 | Each run passed 1,134 tests with 88% coverage. Only the SQLite parameter of the [PostgreSQL pool test](../../tests/integration/shared/infrastructure/test_postgresql.py) skipped. Its PostgreSQL parameter passed. The six notebook tests ran separately. |
| [Offline notebook tour](../../examples/notebooks/coverage.json) | Six tests passed with scripted inputs on Python 3.13.12, including a kernel restart. Pairing, pins, saved outputs and 43 owners passed validation. |
| Documentation | All ten tasks passed without cached results, including six browser checks. |
| Distribution builds and core installs | A second build produced a byte-identical wheel and source distribution. Both formats passed isolated installation on both interpreters. Each verified 481 exports and executed `authoring.support`. |
| [Installation matrix](../../development/package_checks.py) | All 14 profiles passed on each interpreter. Each combined installation passed 79 tests with only the inapplicable SQLite pool case skipped. |

Use the [same database and fixture setup](#reproduce-the-checks-at-1f7b09d)
with JDK 25.0.2. The rerun used separate locked environments and a populated
package cache. The focused command selects the affected files from the
complete suites.

```bash
work="$PWD/local/dk1-006/recheck"
pnpm install --frozen-lockfile --offline
uv lock --check
export HF_HUB_OFFLINE=1 UV_OFFLINE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
for version in 3.13 3.14; do
  export UV_PROJECT_ENVIRONMENT="$work/env$version" UV_PYTHON="$version"
  pnpm python:prepare
  uv run --locked --no-sync ruff check .
  uv run --locked --no-sync ruff format --check .
  uv run --locked --no-sync basedpyright
  COVERAGE_FILE="$work/.coverage-full-$version" uv run --locked --no-sync pytest \
    -m "not notebook" -v --tb=short --durations=12 --cov --cov-report=term-missing
done
export UV_PROJECT_ENVIRONMENT="$work/env3.13" UV_PYTHON=3.13
uv run --locked --no-sync pytest -q --tb=short \
  tests/unit/shared/domain/test_{attribution_selectors,definition_support,support_identity}.py \
  tests/unit/review/domain/test_support_sequences.py \
  tests/integration/modeling/test_definition_support.py \
  tests/integration/review/test_{reviewed_attribution,discovery_support,support_sequences}.py \
  tests/integration/sdk/test_database_compatibility.py
UV_NO_SYNC=1 uv run --locked --no-sync pre-commit run --all-files
pnpm notebook:check
UV_PROJECT_ENVIRONMENT="$work/docs-env" pnpm check:docs --force --env-mode=loose
SOURCE_DATE_EPOCH=0 uv build --no-sources --out-dir "$work/artifacts"
SOURCE_DATE_EPOCH=0 uv build --no-sources --out-dir "$work/rebuild"
for package in "$work"/rebuild/*; do
  cmp "$package" "$work/artifacts/${package##*/}"
done
for version in 3.13 3.14; do
  uv run --locked --no-sync python -m development.package_checks \
    --python "$version" --wheel "$work"/artifacts/*.whl --source "$work"/artifacts/*.tar.gz
done
```

## Independent acceptance at `1f7b09d`

The following inventory, identifiers, verdicts and verification results
belong to `1f7b09d3b40e3ac6030c7df8a4bdfbc4b9b948ea`. Both original input
hashes reproduce at that revision. The next commit, `0495e89`, changed
review ordering, discovery attribution, selectors and tests.

### Independent acceptance inventory

The acceptance check used synthetic public SDK calls on CPython 3.13.12
and disposable file-backed SQLite workspaces. It reopened all 11 kinds,
including a concept and a process with the original resolver disconnected.
The reads made zero source requests. An explicit fetch returned
`missing_capability`. The workspace inspection reported WS-1 ready.
IDs below belong to these controlled examples. Digests use SHA-256.

| Revision | Definition ID | Approval ID | Selected child digest |
|---|---|---|---|
| Estimate 1 | `dd3b5ee39d06477ebda034d60225e828` | `a6dbbf395288407abddf02417afb6f48` | `fd33de136a404614a4b05e0e476cd00beaeda436879a1c6ce51d11d150ff2342` |
| Process 1 | `8b2c9205d10b40338da37ae35977f06a` | `4a74760121c741108aad0359444a12e8` | `ffee770414655b1a49218333e300178bab999962e2b24120482d8ccde3acd192` |

Both revisions selected the estimate and tax qualification together. The third
citation formed a complete alternative. The ordered evidence IDs were

1. `sha256:1ea3e8aa9b1f90bc2a3f00decd7d1044c28b38876a902f7bdf16d96199c03f3b`
2. `sha256:a4aed9f972fc1a7fa9aba6805b2d32bed4c1de1ef38543d6545bc6ad5e312012`
3. `sha256:3216b797b4a90fc4fa0e50379714f5e58d379f1233bac2aa68c235cde9a34717`

The estimate's content digest was `3fd7cc97cc98f561b718fa4c7235bd2f748f12e84737d5f6da31236d0aa1ffa7`.
Its revision and decision binding was `3e4e7217d0fe06bd69ffd0c1f9f752e42da701e0b8bdccdab181de75eefa087a`.
The `digits` constraint identified the author `policy.author`, the instant
`2026-01-01T00:00:00Z`, explicit intent and the reason
“Set a domestic rounding convention”. A sibling with the same constraint
key had a different selection. Both the rounding constraint and the process
flow retained domestic applicability from 2026-01-01 inclusive to 2028-01-01
exclusive in UTC. The flow also kept express coverage unknown, island
coverage disputed, tentative mail routing, permission to return the estimate,
exclusion of unconfirmed shipments and no obligation to dispatch.

Revision 1 of derived definition `c1c009e0545b4443afa9bba375b68e3a` used an inference witness
`sha256:ec0d2e3c966931244fb27bfd2a95134c7dd8e06112543a52f0ed054f1782e669`, the derivation “Apply the rate to the subtotal.”
and approval `162a23073da84db0b5399cee5de51c04`. An unsubstantiated hypothesis
retained `support=None`.

Statement-backed definition `26c9818bb90a43a7ba43c6cadacd7d99` referenced statement
`sha256:52f2e1fb63f8d7777524a94b9cb2a76b57f11140f03487e91a20f6384d7b8cf4`. Revision 1 had confirmation
`4338bae2cfb641c382e2ee1e880b5232` and approval `575e78dbfb0e4a68a45c886faa68a9f7`.
Adding the domestic interval required fresh proof. Revision 2 retained the
same statement and used confirmation `ee0722b72e294367a091591ad1388612` and
approval `280ebab6671747c8a547888addedad18`. Missing, circular, foreign-subject
and old confirmations each gave `invalid_decision`.

### Independent revision model

A model fixed before execution described the selected witnesses, conditions,
tax wording, interval, precision and presence of an authored exception.
It compared these facts independently of the SDK digests and approval IDs.
All 71 histories matched across 93 distinct prefixes, with one creation, 74 reviewed
transitions, 18 reorder no-ops and an idempotent replay. New clients saw
the exact history. Each sequence below starts from the same controlled
definition `fb384cea19ed475297aedaf12d07621a` at revision 1.

| Sequence | Revision | Content digest | Approval recorded on support |
|---|---|---|---|
| Create | 1 | `318cba6e3a882c2e3c2f68f2551031c5bb5b958fef202c5e5893bdd59ba6b660` | `b62053ef40984d3a96b4ca25a49d880d` |
| Switch from two witnesses to the alternative | 2 | `b7041b3aa2754ca2dc2a1ddf2f26144fa46a6701c14491e6ce5699c36559c6df` | `180fb97a4742474382793fc5477008d9` |
| Switch back | 3 | `318cba6e3a882c2e3c2f68f2551031c5bb5b958fef202c5e5893bdd59ba6b660` | `624ac1c5029748b095ff0daca470c736` |
| Change applicability | 2 | `72c59512fc784adfe8b276248a277121a048705e0d4359866de7df0ccf83712c` | `4a3b82fc66444042a8e4f642e668a045` |
| Restore applicability | 3 | `318cba6e3a882c2e3c2f68f2551031c5bb5b958fef202c5e5893bdd59ba6b660` | `655744f73dfe416e89956f3a589d4311` |
| Retire | 2 | `318cba6e3a882c2e3c2f68f2551031c5bb5b958fef202c5e5893bdd59ba6b660` | `b62053ef40984d3a96b4ca25a49d880d` (historical) |
| Retire and restore | 3 | `318cba6e3a882c2e3c2f68f2551031c5bb5b958fef202c5e5893bdd59ba6b660` | `84acc539ff9742bdb489dadf660aca92` |

A separate rule kept its `digits` key while the selected output changed.
The old pin `fc715e6fc0ace5a81c9cb7d45d5ad0445498a7d8da49449d600cf7807c01bb4c`
failed both direct validation and reproposal with `stale_support_target`.
No extra case was created. Revision 2 accepted the new pin
`7071e2f4fef9fdeb8507120a5b7f5c58bbf4d41726fa442a7b261590663fbfd6`.

The negative inventory rejected 33 inputs and actions before a successful
correction. Representative diagnostics included `incomplete_witness_group`,
`mismatched_support_witness`, `mislabeled_derivation`,
`unknown_support_target`, `duplicate_support_target`,
`overlapping_support_targets`, `stale_support_digest` and
`stale_support_binding`. Concurrent writers could not replace one another's
decisions. A coordinated approval referenced each member's own decision.

### Review and recovery

Independent engineering review found four defects. A daylight-saving fold
could produce an unreadable interval, a rejected coordinated plan could pass
preparation, a deferred confirmation could select an old decision, and
mutable evidence could change between capture and replay. The corrected
candidate passed the independent reproductions and the unchanged-revision
probe. The focused review run passed 20 tests and skipped PostgreSQL in
its environment. The full regression run has its own disposable database.

The first acceptance run rejected the earlier candidate because a failed
multi-batch scan could retain a SQLite lock until garbage collection.
The corrected [scan](../../src/domain_kernel/shared/infrastructure/persistence/stored_records.py)
explicitly closes its cursor even when validation raises. In the repeated
check, another connection acquired `BEGIN EXCLUSIVE` immediately after
failed inspection and rejected write preflight, with cycle collection
disabled and the error retained. A swapped row and edited qualification
each produced `database_record`. Restoring the original allowed a fresh
write. The complete independent inventory then passed again.

The legacy bundle round-tripped identically (6,003 bytes). Injecting support
into that format returned `invalid_bundle`. Both active and retired examples
reported `support_requires_wire_2` and returned `publication_blocked` on
publication attempts. Citation identity alone cannot establish entailment.
[Scoped review](https://github.com/matejpalenik/domain-kernel/issues/80),
[wire 2.0](https://github.com/matejpalenik/domain-kernel/issues/81),
[publication authorization](https://github.com/matejpalenik/domain-kernel/issues/82)
and the [pipeline contract](https://github.com/matejpalenik/domain-kernel/issues/86)
remain separate. No live inference, release qualification or publication was performed.

The [generated reference check](../../tests/unit/tooling/test_docs_reference.py)
caught two journeys competing for the same concept getter. The support
journey now starts at `ProposedSupport`, leaving the existing lookup route
intact. Between the recovery run and `1f7b09d`, the only change to the SDK
and public API inputs was three lines of journey
metadata in the [public API manifest](../../development/public_api/manifest.toml).
Rebuilding produced byte-identical distributions. Both the reference and
manifest checks passed on rerun. Independent review and acceptance each
reconstructed the previous fingerprint by changing only these declarations
in memory and confirmed their verdicts for `1f7b09d`.

### Tested inputs at `1f7b09d`

| Input | SHA-256 |
|---|---|
| SDK, dependencies and API contract changes | `9fed971986e9851bc9b213dc4fa2393e127f987eb42405eba215ffd6aaafca87` |
| Reviewed changes including tests and architecture, excluding this record | `3787930d9b155da506f3b62e3957102f5660dfbe6c7948b4adfafecc54d5f818` |
| Independent acceptance model | `0739e43b48f175067459192b1ec8824e181052f1877a9480c643139bc3fba0d3` |
| Local acceptance report after recovery | `f2f9a94a8ca1d21effd28f81bfc8fbbb1c316961d22d0c179b0254a180708b16` |
| Acceptance amendment for `1f7b09d` | `5b57cf11d130d9b5e77221486fe8450f347b02dfb26b35a1d66025abc8a5631a` |
| Wheel | `ac6b04106e3d67b6ba5ff0e0127a76073311554bf8eafc3ff8f7e4040e0c2501` |
| Source distribution | `b2da795288d5d238ff05b9a068572bf5f05d97bd00fc2c187e7336e49e934386` |

To reproduce the first two hashes, use the [input commands](#verification-after-the-review-fixes)
in a clean checkout of `1f7b09d`.

### Reproduce the checks at `1f7b09d`

Use the [locked setup](../../CONTRIBUTING.md) and a disposable database
selected by `DK_TEST_POSTGRES_DSN`. This run used PostgreSQL 18.6 on a
private Unix socket, Python 3.13.12 with SQLite 3.50.4 and Python 3.14.3
with SQLite 3.51.2. Configure `DK_TEST_MANUFACTURING_ORIGINALS` with the
two [pinned PDFs](../../examples/notebooks/README.md),
`DK_TEST_DOCLING_ARTIFACTS` with the local layout, table and English OCR
models and `DOMAIN_KERNEL_TOUR_ROBOT_JAR` with the
[CI-pinned ROBOT 1.9.11](../../.github/workflows/ci.yml) JAR.
Point `JAVA_HOME` directly at the JDK. During provisioning three reasoner
tests failed because the Java version shim could not select a JDK outside
the checkout. All four reasoning controls passed with JDK 25.0.2.

```sh
pnpm install --frozen-lockfile
pnpm python:prepare
export HF_HUB_OFFLINE=1
uv lock --check
uv run --locked --no-sync ruff check .
uv run --locked --no-sync ruff format --check .
uv run --locked --no-sync basedpyright
UV_NO_SYNC=1 uv run --locked --no-sync pre-commit run --all-files
UV_OFFLINE=1 pnpm notebook:check
UV_PROJECT_ENVIRONMENT="$PWD/local/dk1-006/docs-env" UV_PYTHON=3.13 UV_OFFLINE=1 \
  pnpm check:docs --force --env-mode=loose
COVERAGE_FILE="$PWD/local/dk1-006/.coverage-suite313final" \
  uv run --locked --no-sync pytest -m "not notebook" -v --tb=short --durations=12 --cov --cov-report=term-missing
(
  export UV_PROJECT_ENVIRONMENT="$PWD/local/dk1-006/env314" UV_PYTHON=3.14
  pnpm python:prepare
  uv run --locked --no-sync basedpyright
  COVERAGE_FILE="$PWD/local/dk1-006/.coverage-suite314final" \
    uv run --locked --no-sync pytest -m "not notebook" -v --tb=short --durations=12 --cov --cov-report=term-missing
)
SOURCE_DATE_EPOCH=0 uv build --no-sources --out-dir local/dk1-006/artifacts
for version in 3.13 3.14; do
  uv run --locked --no-sync python -m development.package_checks \
    --python "$version" --wheel local/dk1-006/artifacts/*.whl \
    --source local/dk1-006/artifacts/*.tar.gz
done
```

### Verification results at `1f7b09d`

| Check | Observed outcome |
|---|---|
| Locked dependencies, Ruff and BasedPyright | Passed on both interpreters. BasedPyright reported zero errors, warnings or notes. |
| Pre-commit | All hooks passed after the reference correction, including the complete fast suite. |
| SDK on Python 3.13.12 | 1,106 passed, one expected skip, 88% coverage. |
| SDK on Python 3.14.3 | 1,106 passed, one expected skip, 88% coverage. |
| [Offline notebook tour](../../examples/notebooks/coverage.json) | All six checks passed on Python 3.13. The scripted offline kernel reopened the model without new provider attempts. Pairing, pins, saved outputs and 43 owners passed validation. |
| Documentation | All ten tasks passed without cached results, including the generated public reference and six browser checks. |
| Isolated core installations | The wheel and source distribution each passed on both interpreters. Each checked 481 exports and executed `authoring.support`. |
| [Installation matrix](../../development/package_checks.py) | All 14 profiles passed on each interpreter, covering both core installs, 11 optional profiles and the combined extras. The combined runs each passed 79 tests and skipped the inapplicable SQLite pool case. |

On each interpreter, the one skip was the SQLite parameter of the
[PostgreSQL pool test](../../tests/integration/shared/infrastructure/test_postgresql.py).
The PostgreSQL parameter passed. Both backends exercised mixed attribution,
reopening and competing approvals. The six notebook tests ran separately.
The original suite and package runs stopped when the cursor defect was found.
The counts above come from the corrected SDK. Both suites read the corrected
journey metadata during reference verification.

The Python 3.13 installation matrix had already loaded the earlier manifest by
the time the overlapping route was identified. The support consumer runs in
the core profile. A separate check repeated both core installations with the
final manifest and compared the artifacts. The Python 3.14 matrix started with the
final manifest.

```sh
SOURCE_DATE_EPOCH=0 uv build --no-sources --out-dir local/dk1-006/rebuild
shasum -a 256 local/dk1-006/rebuild/*
for package in local/dk1-006/rebuild/*; do
  cmp "$package" "local/dk1-006/artifacts/${package##*/}"
done
uv run --locked --no-sync python -m development.package_checks \
  --python 3.13 --wheel local/dk1-006/rebuild/*.whl \
  --source local/dk1-006/rebuild/*.tar.gz --core-only
```
