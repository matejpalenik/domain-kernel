---
schema_version: 1
id: dk1-004-workspace-integrity-e76c8d3
type: verification
created_at: "2026-12-19T09:10:30Z"
producer:
  skill: application-verification
subject:
  work_id: DK1-004
  base_revision: c13ce4a320aad5ee41240c19a9ab3eae022c67fd
  change_reference: e76c8d37ec52acd4306244d2b5c9fe8115ce931a
  workspace_state: clean
tags: [sqlite, persistence, compatibility, independent-acceptance]
references:
  - {kind: issue, ref: "https://github.com/matejpalenik/domain-kernel/issues/77"}
  - {kind: record, ref: docs/evidence/dk1-004-workspace-compatibility.md}
  - {kind: record, ref: docs/evidence/dk1-004-workspace-acceptance.md}
  - {kind: record, ref: docs/evidence/dk1-010-bounded-evidence.md}
  - {kind: record, ref: docs/evidence/dk1-013-discovery-pipeline.md}
evidence:
  - {kind: contract, ref: docs/architecture/persistence-and-reliability.md}
  - {kind: contract, ref: src/domain_kernel/shared/infrastructure/persistence/workspace_format.py}
  - {kind: test, ref: tests/integration/sdk/test_database_compatibility.py}
  - {kind: test, ref: tests/integration/sdk/test_sqlite_workspace_safety.py}
  - {kind: test, ref: tests/integration/sdk/test_workspace_record_identity.py}
  - {kind: test, ref: tests/integration/sources/test_exact_capture_access.py}
  - {kind: test, ref: tests/integration/sources/test_source_ingestion.py}
  - {kind: test, ref: tests/unit/shared/infrastructure/test_workspace_format.py}
---

# DK1-004 workspace integrity after correction

**Independent engineering review and independent SQLite acceptance both
passed on `e76c8d3`.** All eight requirements and ten acceptance criteria
passed for the integrated WS-1 contract. Earlier failures and the
[original implementation record](dk1-004-workspace-compatibility.md)
retain their historical verdicts.

The [earlier assessment](dk1-004-workspace-acceptance.md) failed on
`c13ce4a320aad5ee41240c19a9ab3eae022c67fd`. The first default read could
remove a real rollback journal. A decision retry could return a receipt for a
different case. Both findings were high severity. The following results cover
[issue #77](https://github.com/matejpalenik/domain-kernel/issues/77)
on [e76c8d3](https://github.com/matejpalenik/domain-kernel/commit/e76c8d37ec52acd4306244d2b5c9fe8115ce931a)
with [#83](dk1-010-bounded-evidence.md) and
[#86](dk1-013-discovery-pipeline.md#prerequisites-and-compatibility) applied.

| Verified object | Git tree |
|---|---|
| Implementation | `359bd955959e04ad3e1959fffbbdd3b90cdc1082` |
| Source | `5c31bc4bf236bd992cfa0bb4c1c2b3ed107459f8` |
| Tests | `3929c96cea17b274fce13b3a834c25c6d0442b04` |

## Why the failures escaped detection

The first opener could let SQLite handle a journal before deciding whether
the location was safe for initialization. A database can also pass SQLite
integrity checks despite extra bytes after its last page. [File checks](../../src/domain_kernel/shared/infrastructure/persistence/sqlite_entry.py)
now consider the target and companions before opening for normal use.
[Compatibility checks](../../src/domain_kernel/shared/infrastructure/persistence/sqlite_compatibility.py)
compare the physical file with the locked page inventory. A read lock
protects the handoff to the actual transaction. A writer checks the
snapshot it reserved, including after a successful inspection.

A valid payload can belong to another subject. Caching by content alone
missed moves between rows. The [manifest](../../src/domain_kernel/shared/infrastructure/persistence/workspace_format.py)
and [record checks](../../src/domain_kernel/shared/infrastructure/persistence/stored_records.py)
now include the relevant coordinates and companion data. Scoped reads
check the selected records. Inspection and guarded writes also verify
[links across records](../../src/domain_kernel/shared/infrastructure/persistence/workspace_links.py).

Two preparations by the same actor can have identical inputs. The first
may be blocked and the second ready. Reconstructing the request alone
cannot tell which result goes with which key. The [operation mapper](../../src/domain_kernel/shared/infrastructure/persistence/mappers/operation_mapper.py)
binds new results to the scope, operation, key, request hash and outcome.
[Discovery reads](../../src/domain_kernel/discovery/infrastructure/persistence/run_links.py)
also compare the request inputs and the selected extraction and
reconciliation. Otherwise replacing a prompt while keeping the run ID
would pass the result check.

## Earlier verdicts

Each row records a separate assessment. The controlled inconsistencies
below were injected on disposable workspaces. They do not show that
normal authoring produces damaged records.

| Revision | Independent acceptance | Findings that prompted the next correction |
|---|---|---|
| `c13ce4a` | FAIL, 94 of 108 passed | Journal loss, changed files before transaction entry and valid payloads on wrong rows |
| `e81772c` | FAIL, 160 of 190 passed | Linked journal, invalid metadata, incorrect heads and replay references |
| `eb13c4e` | FAIL, 190 passed and one of three additional pairs passed | Manual proposal and ingestion retries returned the other subject. Engineering review also found unaccounted pages and capture mismatches. |
| `c2d0120` | FAIL, 193 passed and 36 of 44 additional cases passed | Empty and unreadable captures could be confused. An interrupted request could resume another actor's copy. |
| Tree `cff9ae7097546ae5a50da88bae59383ea93743e5` | FAIL, 263 of 268 passed | Same-actor preparations, missing release owners and exchanged reservations |
| `5ca2ffd` | FAIL, 281 of 288 raw checks passed | One product failure exchanged discovery instructions. Engineering review also found wrong extraction and reconciliation links and a legacy request exchange. |
| Tree `f4b06780e69087e91e203037110469ef1e064d74` | 313 public cases passed, engineering FAIL | The [discovery layout test](../../tests/unit/discovery/test_discovery_layout.py) caught unowned functions. The corrected helpers belong to documented classes. |

Six of the seven raw failures at `5ca2ffd` expected a codec version on
relational operation metadata. This metadata has no payload envelope.
Independent controls required a null codec there, with the exact subject,
family, schema and family revision. Checks on actual envelopes still
require their observed codec. The earlier raw results remain separate.

## Independent checks on the corrected implementation

The **engineering reviewer** verified all 993 source files and 179 test
files against the candidate tree. The review carried forward unchanged
findings and rechecked the affected paths. Sixty focused tests passed.
Two PostgreSQL variants needed a DSN and ran in the separate adapter
suites. In 16 combinations of four discovery substitutions, two SDK
producers and two clients, inspection identified the affected family.
Initialization, get, list, retry and an unrelated write refused the
altered input without changing the database bytes. Compatible v23 retries
and linked child runs reopened. Repeating the continuation made no
additional gateway calls.

A **separate acceptance reviewer** verified all 313 public and storage
controls with zero failures or blocks, 17 targeted integration tests and
both layout tests. The 313 include 108 workspace cases, 46 record cases,
27 initialization and transaction cases, 12 retry cases, 44 physical
and source checks, 31 checks across records, 20 further replay and
compatibility controls and 25 discovery ownership and v23 cases. Counts
include positive controls and repetitions. The populated fixture held
64 payloads across all 25 families. Two warmed readers and a new client
repeated the swapped-instruction failure. All 23 observations now gave
the expected refusals and preserved the bytes and logical state.
No inference ran on retry. The previous five checksum lists still
matched all 192 entries.

The acceptance inputs used public SDK clients and disposable file-backed
workspaces. Inference and document parsing used controlled outputs.
Expected identities came from the original calls. Expected schema, catalog
and family declarations came from the [integrated contract](dk1-004-workspace-acceptance.md#integrated-contract).
Checks compared the main file, companions, artifact inventory, object names,
SQL definitions, declarations, integrity, foreign keys and row contents.
Destructive steps used copies. Historical inputs were retained unchanged.

| Requirement | Criteria | Expected outcome and observation |
|---|---|---|
| REQ-01 | AC-01, AC-09 | A clean initialization produced application ID `0x444B5753`, schema row `(1, "15")`, 33 application tables, two named indexes and 25 WS-1 declarations. Twelve families were at revision 2 and thirteen at 1. |
| REQ-02 | AC-01, AC-03, AC-04 | Current records reopened under their original identities. Individual reversions of all 12 changed families and malformed contents in all 25 families were refused. The obsolete option and an unknown decision field failed closed. |
| REQ-03 | AC-02, AC-03, AC-07 | Inspection left absent paths absent and complete workspaces ready. An active rollback writer retained its pending revision while readers saw committed schema 15. WAL and interrupted or ambiguous journals required a consistent snapshot. The tested originals and companions survived refusal. |
| REQ-04 | AC-03, AC-04, AC-07 | Both clients refused the historical run on get and list. An unknown decision field reported `database_record`, schema 15, decision revision 2 and codec 1. Crossed payloads, pointers, prompt and output identities failed on affected reads or retries. Public diagnostics omitted driver text and private paths. |
| REQ-05 | AC-04, AC-07 | Schema 401, review case revision 98, mixed WS-8 metadata, incomplete catalogs, foreign and damaged databases were refused. Moving valid bytes after warming caches or between preparation and entry prevented unrelated writes. An exclusive lock and a blocked commit returned retryable busy after 5.13 and 5.26 seconds. Rollback and explicit retry succeeded. |
| REQ-06 | AC-05 | Two processes synchronized at `BEGIN IMMEDIATE` and only one created the tables. Independent reopening saw the project. Client configuration left unselected adapters unloaded. |
| REQ-07 | AC-06, AC-07 | An explicit file, copied configuration and TOML required intentional initialization. Concurrent setup converged. Locked or inaccessible paths, unrelated files, pages outside the declared inventory and linked recovery data produced safe refusals without replacement or fallback. |
| REQ-08 | AC-08, AC-09 | A [historical reader](https://github.com/matejpalenik/domain-kernel/commit/794dd04b3a5a84cf22a63cea87a53168c6c925dc) exported and reopened model 1.1.0 from a private copy. [Recovery](../architecture/persistence-and-reliability.md#recover-an-unsupported-alpha-workspace) and [maintenance guidance](../architecture/persistence-and-reliability.md#maintain-the-compatibility-manifest) describe preservation, version ownership and final qualification. |
| REQ-01–08 | AC-10 | All 193 original public cases passed. The added negative and positive controls and the owning regression tests passed. See the separate local runs below. |

The freshly generated schema-14 control retained SHA-256
`47da47bcf0ba7261250aa9d2557f6b394790f99f3a14a2b69a17d91184245d39`.
The obsolete `coverage_strategy` in discovery run
`bb19b09574344f93b3d0db4931dee2f6` gave nonretryable `database_record`,
schema 14, codec 1, no inferred WS-1 family revision and private-copy
recovery guidance. The original and private copy with all three retired
selectors retained SHA-256
`0a7ecabf2907fa25a1b8c7ff065085b3a7384d90b31bc78ae355857b25b2481b`.
The historical export digest was
`ba7e332cea2cd0e99ccefe03c4a19f20cea8562dd96f9923364424a7f4be27d6`.

## Reproduce the checks

Use a clean checkout at the implementation revision, separate locked
environments for the Python versions and a disposable PostgreSQL instance
selected by `DK_TEST_POSTGRES_DSN`. This run used macOS 26.3.1 arm64,
uv 0.13.7, SDK 0.1.0, SQLAlchemy 2.1.8, aiosqlite 0.22.1, psycopg 3.3.8,
PostgreSQL 18.6 over private Unix sockets, pytest 9.2.0, Hypothesis
6.170.40 and coverage.py 7.17.0.

```sh
git rev-parse 'HEAD^{tree}' HEAD:src HEAD:tests
uv sync --locked --python 3.13 --group notebook --extra ontology --extra linkml --extra documents \
  --extra discovery-workflow --extra matching --extra s3 --extra sharepoint --extra postgres
uv run --locked --no-sync pytest -q -rs \
  tests/unit/shared/infrastructure/test_workspace_format.py \
  tests/unit/discovery/test_discovery_layout.py \
  tests/integration/sdk/test_database_compatibility.py \
  tests/integration/sdk/test_sqlite_workspace_safety.py \
  tests/integration/sdk/test_workspace_record_identity.py \
  tests/integration/sources/test_exact_capture_access.py \
  tests/integration/sources/test_source_ingestion.py
uv run --locked --no-sync ruff check .
uv run --locked --no-sync ruff format --check .
uv run --locked --no-sync basedpyright
uv run --locked --no-sync --python 3.13 pytest -q -rs -m 'not notebook' \
  --hypothesis-seed=770004 --cov --cov-report=term-missing
(
  export UV_PROJECT_ENVIRONMENT="$PWD/local/verification-314"
  uv sync --locked --python 3.14 --group notebook --extra ontology --extra linkml \
    --extra documents --extra discovery-workflow --extra matching --extra s3 \
    --extra sharepoint --extra postgres
  uv run --locked --no-sync --python 3.14 pytest -q -rs -m 'not notebook' \
    --hypothesis-seed=770004
)
uv run --locked --no-sync python -m examples.notebooks._preview.validation
uv run --locked --no-sync pytest -q -rs -m notebook
UV_NO_SYNC=1 uv run --locked --no-sync pre-commit run --all-files
```

Use the [original reproductions](dk1-004-workspace-acceptance.md) for
the historical controls. The following extensions describe the independent
experiments. The commands above run the maintained regression tests.

1. Pause the first initializer at its writer reservation and release a
   second client. Repeat with explicit setup. Reopen through a third
   client and compare catalog, declarations and filesystem inventory.
   Repeat with a real interrupted journal beside an empty main file and
   with a symlink to that file. Preserve the journal on every refusal.
   SQLite can consume a cold journal on a successful operation.
2. Seed two projects and models with distinct subjects. Capture the
   original public results and warm two readers. On copies exchange
   one pair of row payloads or operation pointers, keeping the surrounding
   keys intact. Repeat after changing only a nested field. Compare exact
   retries, inspection, setup and an unrelated write on warm and fresh
   clients. Repeat the change immediately before the transaction begins.
3. In one model use two keys for the same actor's blocked and ready
   preparations. Exchange their result IDs and then the full results.
   Repeat with two interrupted source reservations and two completed
   revisions. Check the original actor, source, digest, processing and
   audit effects, including after removing access to the input.
4. Discover twice with different instructions on one revision. Swap
   the instructions alone, then the extraction, reconciliation and both
   references on separate copies. Check get, list, retry and guarded writes.
   Use actual baseline data to exercise untagged outcomes. A matching
   v23 request hash remains replayable. Unsupported serialized options
   still fail. A continuation must refer to the original parent.

## Local results

| Python | SQLite | SDK passes | Skips | Notebook tests run separately |
|---|---|---|---|---|
| 3.13.12 | 3.50.4 | 1,639 | 9 | 6 passed on 3.13 |
| 3.14.3 | 3.51.2 | 1,639 | 9 | Excluded from the SDK selection |

Each SDK run included 139 passing cases explicitly parameterized for
PostgreSQL and nine tests reporting Hypothesis statistics. The six
asset skips required pinned Docling assets, manufacturing originals or
a ROBOT JAR. Three PostgreSQL-only cases skipped under SQLite. Their
PostgreSQL counterparts passed. The private servers stopped after use.

Python 3.13 coverage was 87.78% combined, with 32,834 of 35,919 statements
(91.41%) and 6,562 of 8,962 branches (73.22%) covered. Ruff checked
1,320 formatted files. Strict BasedPyright reported zero errors, warnings
or notes. All pre-commit checks passed, including 856 fast tests.

Two independent event loops synchronized before opening each fresh path.
On each Python version 20 default pairs and 20 explicit pairs completed.
All 80 workspaces reopened through a third client with one database, one
schema row, 25 bindings and a successful integrity check.

For each reader, a separate process using the baseline SDK created a retained file,
a proposal, an early blocked preparation, a decision, a ready preparation
and a release. With input access removed, each updated interpreter
replayed the six operations with unchanged IDs, release digest, stored
rows and database bytes. Creating one more preparation left the six
untagged rows intact. A new client recognized the mixed completion formats.

Both builds from the implementation revision produced byte-identical
wheels and source distributions. SHA-256 values were
`848d7b5849301ff87fb3a6446d82e3519efa5796a28804ba128adb538672b684`
for the wheel and
`d33a1ca7fb00b7bdd389c628fac1e9083464c55ae4618c1f8e44b728b1358c12`
for the source distribution. All 14 installation profiles per interpreter
passed, including the public API manifest, typed consumers, cold imports
and optional adapters. Each matrix recorded 226 test passes and six
adapter-specific skips across overlapping selections. These counts are
separate from the SDK totals.

An isolated documentation build used the same SDK and tooling files,
Node 26.14.0, pnpm 12.4.0 and the frozen lockfile. All ten tasks passed,
including 13 script tests and six Chromium tests. The walkthrough
validated source pairing, pinned inputs, outputs and 43 owners.
All six notebook tests passed with controlled inputs.

```sh
uv build --no-sources --out-dir local/build-a
uv build --no-sources --out-dir local/build-b
for file in local/build-a/*.whl local/build-a/*.tar.gz; do
  cmp "$file" "local/build-b/$(basename "$file")"
  shasum -a 256 "$file"
done
for version in 3.13 3.14; do
  uv run --locked --no-sync python -m development.package_checks \
    --python "$version" --wheel local/build-a/*.whl --source local/build-a/*.tar.gz
done
pnpm install --frozen-lockfile
pnpm check:docs
```

## Compatibility and limits

- The [manifest](../../src/domain_kernel/shared/infrastructure/persistence/workspace_format.py)
  SHA-256 is `53980d393d30e3cf3c514c6693e70df1c37765a6a931c2c3348394733222dfe2`.
  SQLite schema 15, experimental PostgreSQL schema 16, serialized family
  versions and the public API are unchanged. Both adapters share the
  [new completion format](../architecture/persistence-and-reliability.md#ws-1-recognition-and-writes).
  Upgrade readers and writers together. Earlier SDKs can report a
  workspace ready yet fail to replay a new tagged result.
- There is no migration or backfill. Historical results lack enough
  information to distinguish some otherwise identical requests. Some
  file inputs can only be checked on retry. These consistency checks
  cannot authenticate a deliberately rewritten database. Scanning links
  during inspection and before SQLite writes adds work as the workspace
  grows. No latency guarantee was tested.
- Review also observed an existing `source_revision_mismatch` during
  initial versioned S3 and SharePoint folder acquisition on both baseline
  and candidate with in-process transports. This prevented those replay
  checks. Separate interrupted aliases can still report
  `source_already_exists`. Combined alias recovery and unversioned S3
  retries worked. Live cloud access and live inference were excluded.
- Backup, restoration, future builds, wire compatibility and final WS-1
  qualification remain separate. This assessment covers the prerequisite
  for [#80](https://github.com/matejpalenik/domain-kernel/issues/80).
  No review or publication authority was added.

## Process review for maintainers

The high-severity findings on [the original build](dk1-004-workspace-acceptance.md)
warrant process assessment. Passing checks for invalid bytes did not
detect every valid payload moved to another owner. A complete logical
catalog did not establish safe ownership of the physical file. For
future family or replay changes, review a pair of distinguishable subjects
and an interrupted first open alongside the positive fixture. Check
effectiveness by confirming the owning regression fails on each original
defect and preserves an untouched control. Process assessment and any
policy changes remain open.
