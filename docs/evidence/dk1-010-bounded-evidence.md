---
schema_version: 1
id: dk1-010-bounded-evidence-2026-12-18
type: verification
created_at: "2026-12-18T14:51:00Z"
producer:
  skill: domain-kernel-testing
subject:
  work_id: DK1-010
  base_revision: fc2d491ccdc28e54cf75505ac50f541aa77fa958
  result_revision: a072220f4f5cb7cd04a62e575693107115186ed8
  workspace_state: clean
  change_reference: "sha256:d3b9e2c0b2faa155313a800a5de2fef76a41725c39b3d8a8ab7278b7c470ded5"
tags: [discovery, evidence, persistence, public-api]
references:
  - {kind: issue, ref: "https://github.com/matejpalenik/domain-kernel/issues/83"}
  - {kind: pull-request, ref: "https://github.com/matejpalenik/domain-kernel/pull/129"}
evidence:
  - {kind: contract, ref: docs/architecture/discovery-and-reconciliation.md}
  - {kind: consumer, ref: development/public_api/consumers/pipeline.py}
  - {kind: inventory, ref: docs/evidence/dk1-010-bounded-evidence/sqlite.json}
  - {kind: inventory, ref: docs/evidence/dk1-010-bounded-evidence/postgresql.json}
  - {kind: test, ref: tests/integration/discovery/evidence_reader/test_acceptance.py}
  - {kind: test, ref: tests/unit/sources/application/test_evidence_integrity.py}
  - {kind: model, ref: tests/formal/evidence_reader/EvidenceReader.tla}
---

# Bounded access to exact evidence

This amendment covers [the corrected implementation](https://github.com/matejpalenik/domain-kernel/commit/a072220f4f5cb7cd04a62e575693107115186ed8)
for [DK1-010](https://github.com/matejpalenik/domain-kernel/issues/83).
It replaces the [initial measurements and inventories](https://github.com/matejpalenik/domain-kernel/tree/6c7ba0a7a8e176c9a299bcf31e15bf2aa0b1b079/docs/evidence)
from before the two corrective commits. Only this record and the two
inventories changed after the tested revision. [Independent review and
acceptance](#independent-review-and-acceptance) passed on `d9a4135`.
The [reader contract](../architecture/discovery-and-reconciliation.md#bounded-evidence-access)
uses a controlled strategy owner. These checks cover no external inference,
extraction quality, proposal admission or automatic journal recovery.

## What was checked

| AC | REQ | Local result and owning check |
|---|---|---|
| 01 | 01, 05, 08 | [Scope](../../tests/integration/discovery/evidence_reader/test_traversal.py) rejects a foreign project, unknown citation and duplicate capture. An actual excluded capture spent zero reads and triggered no parse. |
| 02 | 02, 03, 09 | The [collection](../../tests/integration/discovery/evidence_reader/test_acceptance.py) delivered all 4,194,304 bytes. Only one capture had loaded at first delivery. |
| 03 | 02–05 | Reverse parser order yielded the expected numeric span order. Repeated passages kept 256 distinct witnesses. [Source checks](../../tests/integration/sources/test_exact_capture_access.py) reopen an earlier processing after a second processing of the same original. |
| 04 | 04, 06, 08 | Replaying a continuation after eviction reproduced both witness IDs. Changing the filter or byte limit, fabricating the cursor or crossing invocations failed. |
| 05 | 06 | [Ledger](../../tests/unit/discovery/evidence_reader/test_accounting.py) and [concurrent calls](../../tests/integration/discovery/evidence_reader/test_concurrency.py) conserve read, byte, capture and issuance allowances. |
| 06 | 03, 07 | A five-byte UTF-8 entry failed at four bytes and passed at five. An unsupported unit produced terminal `INCOMPLETE`. Removing an evicted original produced `evidence_unavailable`. |
| 07 | 08, 09 | Controlled gates covered cancellation, a resolver suppressing cancellation, deadline expiry, return, lease renewal, takeover and failed ownership inspection. No cancelled load issued a witness. |
| 08 | 05, 10 | [Sealed correspondence](../../tests/integration/discovery/evidence_reader/test_sealed_recovery.py) survived revocation and a fresh process. Forged and later-issued IDs, invalid quotes, different heading scopes, mistyped cells, changed pins and replacement responses failed. |
| 09 | 02, 03, 09 | The [installed consumer](../../development/public_api/consumers/pipeline.py) receives the SDK handle and manifest. Each database recorded 576 connection checkouts during the forward pass, zero outstanding at each page return and no observed DML. |
| 10 | 01–10 | [Compatibility checks](../../tests/integration/sdk/test_database_compatibility.py) enforce schema 15. [Source checks](../../tests/integration/sources/test_exact_capture_access.py) reject a parsed file receipt missing its digest and preserve its stored bytes. [Copy recovery](../../tests/integration/sources/test_source_ingestion.py) retains the commitment. |

## Review regressions

The five failures reproduced on `b8bf094`. The first four ran on both
file-backed SQLite and PostgreSQL 18.6. The fifth used the actual file
encoder with synthetic rows. All five corrections passed on Python
3.13.12 and 3.14.3.

| Boundary | Observation after correction |
|---|---|
| [Close during sealing](../../tests/integration/discovery/evidence_reader/test_concurrency.py) | Closing drained each of the two lease checks. Pausing the first check after eviction no longer triggered a fourth resolver call after close. |
| [Zero citations](../../tests/integration/sources/test_exact_capture_access.py) | Pairing an unreadable receipt with an empty profile failed before manifest delivery. Genuine empty coverage remained complete and an unprocessed original remained incomplete. |
| [Zero-byte continuation](../../tests/integration/discovery/evidence_reader/test_traversal.py) | After four of four bytes, the unprocessed original returned terminal `INCOMPLETE`. The page spent a read and a capture. A further request hit the read limit. |
| [Structural roles](../../tests/integration/discovery/evidence_reader/test_sealed_recovery.py) | The exact quote `Alpha Supplier` survived a 384-character inference split. Cross-line and sibling-heading claims still failed. |
| [Spreadsheet commitments](../../tests/unit/sources/application/test_evidence_integrity.py) | The three-row fixture encoded its header once per digest instead of three times. Changing a later row's header, coordinate, type or order changed the digest. A previous full-row commitment verified within the replay limit. |

For a larger digest check, a single-column table used a 1 MiB ASCII
heading, 4,096 integer rows numbered 0 through 4,095 and range `A1:A4097`.
Each data row had a processed coverage unit. Counting the header bytes
in the canonical encoder output found one copy during ingestion hashing
and one during verification. Each pass encoded 2,933,788 bytes in total.
This measures digest input. Page sizes still include the delivered header.
The [source contract](../architecture/sources-and-evidence.md#exact-processing-captures)
describes the 256 MiB limit for replaying older full-row receipts.

## Independent review and acceptance

On 18 December 2026, independent review of [the corrected code and
refreshed inventories](https://github.com/matejpalenik/domain-kernel/commit/d9a41357282404413fa139112de3416e808d369d)
found no remaining issues. All five regression probes passed. Independent
acceptance passed AC-01 through AC-10 on that revision. This amendment
records those results without changing the implementation or inventories.

The reviewer used Python 3.13.12 to replay both saved SQLite snapshots
in query-only memory databases with controlled source and lease adapters.
The replay reconstructed the deliberately removed source marker in memory.

| Criteria | Independent observations |
|---|---|
| AC-01–04 | Each snapshot yielded 33 capture IDs, 264 citations and their content commitments. Traversing the 32 authorized captures delivered 4,194,304 bytes, 128 pages, 127 linked cursors and 256 distinct witnesses. Text, typed cells, roles, coverage, filtering and replay after eviction matched the expected inventory. |
| AC-05–07 | Only one competing read could spend the last bytes or witness. Excess concurrency spent no admission. Cancellation, return, expiry, takeover and failed ownership checks issued no further bytes or witnesses. Renewal preserved access. Closing drained both sealing checks. |
| AC-08 | Retry and review preserved witness identity. Fresh invocations rejected old witnesses and cursors. All four saved closures reopened. All 48 altered, foreign, missing or unauthorized recovery cases failed as expected. |
| AC-09–10 | No connection remained checked out at page delivery. Missing digests failed compatibility inspection without a write. Both archives matched the 941 tracked SDK files. The 4,096-row probe encoded its header once. |

The reviewer checked all four inventory outputs and the retained results
for PostgreSQL, installed consumers, memory measurements and formal models.
Those runs were not repeated during independent acceptance. The procedure
below creates fresh snapshots for both databases.

## Independent acceptance procedure

Use a clean checkout of the candidate and a disposable PostgreSQL database.
Set `DK_TEST_POSTGRES_DSN` in the environment. The fixture creates a unique
schema and a separate SQLite file. Use a new temporary directory for each
run because pytest clears its base directory.

```sh
pnpm install --frozen-lockfile
pnpm python:prepare
work=$(mktemp -d)
uv run --locked --no-sync pytest -q -rs --tb=short --hypothesis-seed=83 --basetemp="$work" \
  tests/unit/discovery/test_discovery_layout.py tests/unit/discovery/evidence_reader \
  tests/unit/sources/application/test_evidence_integrity.py \
  tests/integration/discovery/evidence_reader tests/integration/sources/test_exact_capture_access.py \
  tests/integration/shared/infrastructure/test_idempotency.py tests/integration/sources/test_source_ingestion.py
```

1. Before opening the reader, derive the expected sequence from the numbered
   benign PDF markers and public ingestion results. Each authorized original
   has eight locations on page one. The start of location `i` is `16384 * i`
   and its exclusive end is `16384 * (i + 1)`. The first seven are prose.
   The last is a typed fee table, padded to the same size using an independent
   literal JSON encoding. The final document also has an unsupported unit
   on page two. Document 32 is outside the authorized set.
2. Compare the new `inventory.json` files under `$work` to the shape and
   relationships in the retained [SQLite](dk1-010-bounded-evidence/sqlite.json)
   and [PostgreSQL](dk1-010-bounded-evidence/postgresql.json) runs from Python 3.13.
   All four interpreter and database combinations passed the inventory
   checks. IDs vary between runs.
   Each `inventory` row holds a source, revision and ordered citation IDs.
   `captures` uses that same order. Each `pages` row holds the incoming
   cursor alias, outgoing alias and two witness aliases. Aliases are the first
   20 hex characters of SHA-256. No live token or source text is retained.
3. Check that the first input and last output are null. Match each other
   output to the next input. Require 127 unique continuations, 128 pages
   and 256 unique witnesses. Map the flattened witness sequence through
   `witnesses` and compare it to the flattened citation inventory in order.
   Compare exact contents and locations during the live traversal.
4. Only entries (0, 0) and (31, 6) match the consumer's selection rule.
   Their 32 KiB fit the controlled input budget. Check `structure` for the
   first table's key serving as anchor and source, and its rate as target.
   Verify the original, retry and review share one namespace. Match
   `recovered` to `selected` after revocation and require a distinct fresh
   invocation that rejects the old witnesses.
5. The forward budget is 5 MiB, 512 admissions, 64 captures, 1,024 witnesses,
   120 seconds and two concurrent reads. The replay and filtered page each
   spend another 32 KiB. The missing original spends one admission.
   `final_usage` is 131 reads, 4,259,840 delivered bytes, 256 issued
   identities and 32 accessed captures on both backends.

| Independent boundary | Observed outcome |
|---|---|
| Page limit 5, request 6 | `page_limit_exceeded`, no admission |
| Five bytes delivered from five, another nonempty read | `byte_allowance_exhausted`, no additional bytes |
| One read or one capture, then another capture | `page_read_limit` or `capture_limit`, one admitted read |
| Two calls, four remaining bytes, four bytes each | One page, two admissions, one witness and four delivered bytes |
| Two captures compete for one new identity | One page and one `witness_limit` refusal |
| Third call while two are pending | `concurrent_read_limit`, no third admission |
| Expired or superseded during retrieval | One admitted read, zero bytes and zero witnesses |
| Switched filter or changed page size | `cursor_scope_mismatch`, no extra consumption |

The generated checks compare A1 coordinates with numeric pairs, Unicode
page prefixes with direct UTF-8 concatenation and replay sequences with
independent counters. The final focused run uses Hypothesis seed 83.
Retain any failing example and the exact candidate when qualifying a change.

## Memory and ordering

Set `TLA_JAR` to the local TLA+ Tools 1.7.4 JAR. Omit the argument to
let each script download and verify the same tool.

```sh
for size in 4 16 64; do
  uv run --locked --no-sync python -m tests.integration.discovery.evidence_reader.measure_materialization "$size"
done
bash tests/formal/discovery_lease/check.sh "$TLA_JAR"
bash tests/formal/evidence_reader/check.sh "$TLA_JAR"
```

The [probe](../../tests/integration/discovery/evidence_reader/measure_materialization.py)
starts Python allocation tracing after constructing the fixture. It includes
manifest preparation, database work, evidence loading, page delivery and
witness accounting. Each process discards each page and checks weak
references after closing. The cache peak counts canonical content, separate
from transient allocations, metadata and allocator overhead. Python traces
exclude native memory and caller-retained results.

| Collection | Loads | Pages | Witnesses | Peak cached bytes | Peak traced bytes | Traced bytes after close and GC |
|---|---:|---:|---:|---:|---:|---:|
| 4 MiB | 32 | 128 | 256 | 262,144 | 6,156,015 | 161,167 |
| 16 MiB | 128 | 512 | 1,024 | 262,144 | 10,038,107 | 255,634 |
| 64 MiB | 512 | 2,048 | 4,096 | 262,144 | 16,286,760 | 556,701 |

Each capture loaded once. Two resident slots sufficed across all three
sizes. No parsed part remained alive after closure and collection. Total
allocations include the growing manifest, cursor and issuance inventories.
All three runs stayed within the 16 MiB peak check for this fixture. This
measurement does not establish a general bound on parser memory.

During initial development, the first 4 MiB run peaked at 73,050,452
traced bytes. Reading a small file requested the full configured source
allowance. The filesystem adapter now reads the verified file size plus
one byte and rejects size or metadata changes. The first 512-capture
probe lost its lease during instrumented setup. The controlled owner
now maintains its heartbeat during pinning.

The [bounded model](../../tests/formal/evidence_reader/README.md) ran with
TLA+ Tools 1.7.4 and Java 25.0.2. Both scripts verified the pinned JAR.
TLC generated 10,128 states, visited 5,856
distinct states to depth 13 and exhausted the queue. Six separate
reachability probes succeeded. Removing the budget, final authority and
namespace guards violated `WithinAllowance`, `CurrentOwner` and
`SeparateNamespace` respectively. The [lease model](../../tests/formal/discovery_lease/README.md)
visited 11 distinct states to depth 5. Disabling the lease guard let the
original owner save after takeover. Both intact models verified their
invariants within the stated bounds. The reader model assigns a positive
cost to each capture and abstracts sealing as one step. The concrete
tests above cover zero-byte admissions and cancellation during sealing.

## Regression and package scope

The focused suite passed all 137 tests on each interpreter with
Hypothesis seed 83. Both runs exercised file-backed SQLite and
PostgreSQL 18.6 in separate schemas. The two full suites used the same
database fixtures. Their counts include the focused tests.

| Python | SDK tests passed | Skipped | Coverage |
|---|---:|---:|---:|
| 3.13.12 | 1,254 | 8 | 88% |
| 3.14.3 | 1,254 | 8 | 87% |

Each run skipped four cases that require the pinned ROBOT JAR, one
requiring Docling layout and OCR assets and one requiring the pinned
manufacturing originals. Two PostgreSQL checks for workspace version
and pool binding skipped their SQLite parameters and passed on PostgreSQL.
The SDK runs excluded six notebook tests, which ran separately.

All 14 [isolated installation profiles](../../development/package_checks.py)
passed on each interpreter. Both core installs exercised `pipeline.evidence`
from the installed SDK, verified 495 exports and rejected 18 invalid calls.
Each combined installation passed 80 tests and skipped the same two
SQLite parameters. These installation checks are separate from the SDK totals.

Ruff, BasedPyright, pre-commit across all files, the frozen pnpm
install and `uv lock --check` passed.
All ten documentation tasks ran without cache hits and passed, including
six browser tests. The [offline notebook](../../examples/notebooks/coverage.json) passed
the walkthrough checks for 43 owners and all six tests with scripted
inputs, including restart and reopening.

### Repeat the checks

Prepare Python 3.13 as in the acceptance procedure. Keep the same
disposable PostgreSQL DSN. Use a separate environment for Python 3.14.
For the second focused run, set `UV_PROJECT_ENVIRONMENT` as below, pass
`--python 3.14` to `uv run` and use a fresh pytest base directory.

```sh
mkdir -p local/dk1-010
uv lock --check
uv run --locked --no-sync ruff check .
uv run --locked --no-sync ruff format --check .
uv run --locked --no-sync basedpyright
UV_NO_SYNC=1 uv run --locked --no-sync pre-commit run --all-files
UV_OFFLINE=1 pnpm notebook:check
UV_PROJECT_ENVIRONMENT="$PWD/local/dk1-010/docs-env" UV_PYTHON=3.13 UV_OFFLINE=1 \
  pnpm check:docs --force --env-mode=loose

COVERAGE_FILE="$PWD/local/dk1-010/coverage-313" uv run --locked --no-sync \
  pytest -m 'not notebook' -v -rs --tb=short -o cache_dir=local/dk1-010/cache-313 \
  --cov --cov-report=term-missing
(
  export UV_PROJECT_ENVIRONMENT="$PWD/local/dk1-010/py314"
  uv sync --locked --python 3.14 --extra ontology --extra linkml --extra documents \
    --extra discovery-workflow --extra matching --extra s3 --extra sharepoint --extra postgres
  COVERAGE_FILE="$PWD/local/dk1-010/coverage-314" uv run --locked --no-sync --python 3.14 \
    pytest -m 'not notebook' -v -rs --tb=short -o cache_dir=local/dk1-010/cache-314 \
    --cov --cov-report=term-missing
)
```

A direct checkout build included two ignored Ruff cache markers. The
verification build used a clean Git export. Both distributions contained
exactly the 941 tracked SDK files under `domain_kernel/`, including
`py.typed`. Each file matched the tested revision byte for byte.

```sh
snapshot=$(mktemp -d)
git archive a072220f4f5cb7cd04a62e575693107115186ed8 | tar -xf - -C "$snapshot"
uv build --no-sources --out-dir "$PWD/local/dk1-010/final-packages" "$snapshot"
for version in 3.13 3.14; do
  uv run --locked --no-sync python -m development.package_checks --python "$version" \
    --wheel local/dk1-010/final-packages/*.whl --source local/dk1-010/final-packages/*.tar.gz
done
```

## Verification inputs

| Local artifact | SHA-256 |
|---|---|
| SDK and consumer changes | `ae7ef09656c7477dde8f4dbea75b6f5c5361cb721760175d2391bb4aae9fdcc6` |
| Wheel | `24d73ef336fa8d1e815efe2e4a1253034e19ba59ad741df0f1f1c9bb2809e180` |
| Source distribution | `8ca30a274284b8ca2ab59bd5e87927acd64c9b4d0f332ac8aa67ae13cf77a9e6` |
| SQLite inventory | `4819bb686e12c19d9a49d0e81e0d716e57c6187de1d67ebcfe9e6a6fc3165f37` |
| PostgreSQL inventory | `52f195cc2899f95778a69dea073533ef0e1617e4d373164df099b03dcd6c208d` |

The front matter identifies the implementation commit and the digest
of the full branch change, including the refreshed inventories. Run this
in the checkout containing this amendment. It includes committed and
staged changes relative to the base and excludes only this report.
The SDK digest covers the changed files under `src/` and `development/`.

```sh
uv run --locked --no-sync python -B - <<'PY'
from pathlib import Path
from hashlib import sha256
import subprocess

base = "fc2d491ccdc28e54cf75505ac50f541aa77fa958"
report = "docs/evidence/dk1-010-bounded-evidence.md"
paths = subprocess.check_output(
    args=("git", "diff", "--name-only", "-z", base, "--"), text=True
).split("\0")
for name, prefix in [("sdk", ("src/", "development/")), ("all", ("",))]:
    h = sha256()
    for path in sorted(filter(None, paths)):
        if path != report and path.startswith(prefix):
            h.update(path.encode() + b"\0" + sha256(Path(path).read_bytes()).digest())
    print(name, h.hexdigest())
PY
```
