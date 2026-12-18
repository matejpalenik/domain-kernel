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
  workspace_state: dirty
  change_reference: "sha256:59fc4968d8310da4ce3262c15bed59ea2238ec4ce07b98b4a2f3a387bd82bde9"
tags: [discovery, evidence, persistence, public-api]
references:
  - {kind: issue, ref: "https://github.com/matejpalenik/domain-kernel/issues/83"}
evidence:
  - {kind: contract, ref: docs/architecture/discovery-and-reconciliation.md}
  - {kind: consumer, ref: development/public_api/consumers/pipeline.py}
  - {kind: inventory, ref: docs/evidence/dk1-010-bounded-evidence/sqlite.json}
  - {kind: inventory, ref: docs/evidence/dk1-010-bounded-evidence/postgresql.json}
  - {kind: test, ref: tests/integration/discovery/evidence_reader/test_acceptance.py}
  - {kind: model, ref: tests/formal/evidence_reader/EvidenceReader.tla}
---

# Bounded access to exact evidence

Local implementation verification for [DK1-010](https://github.com/matejpalenik/domain-kernel/issues/83)
on [integrated main](https://github.com/matejpalenik/domain-kernel/commit/fc2d491ccdc28e54cf75505ac50f541aa77fa958).
Independent review, independent acceptance and integration remain open.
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
| 10 | 01–10 | [WS-1 checks](../../tests/integration/sources/test_exact_capture_access.py) read and replay older bytes. Unverifiable legacy reparsing fails. [Copy recovery](../../tests/integration/sources/test_source_ingestion.py) retains the new integrity commitment. See the regression scope below. |

## Independent acceptance procedure

Use a clean checkout of the candidate and a disposable PostgreSQL database.
Set `DK_TEST_POSTGRES_DSN` in the environment. The fixture creates a unique
schema and a separate SQLite file. Use a new temporary directory for each
run because pytest clears its base directory.

```sh
pnpm install --frozen-lockfile
pnpm python:prepare
work=$(mktemp -d)
uv run --locked --no-sync pytest -q -rs --hypothesis-seed=83 --basetemp="$work" \
  tests/unit/discovery/test_discovery_layout.py tests/unit/discovery/evidence_reader \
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
   and [PostgreSQL](dk1-010-bounded-evidence/postgresql.json) runs. IDs vary.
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
| Five bytes delivered from five, another read | `byte_allowance_exhausted`, no additional bytes |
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

```sh
for size in 4 16 64; do
  uv run --locked --no-sync python -m tests.integration.discovery.evidence_reader.measure_materialization "$size"
done
bash tests/formal/discovery_lease/check.sh
bash tests/formal/evidence_reader/check.sh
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
| 4 MiB | 32 | 128 | 256 | 262,144 | 6,358,548 | 152,880 |
| 16 MiB | 128 | 512 | 1,024 | 262,144 | 9,915,524 | 247,266 |
| 64 MiB | 512 | 2,048 | 4,096 | 262,144 | 16,350,682 | 548,002 |

Each capture loaded once. Two resident slots sufficed across all three
sizes. No parsed part remained alive after closure and collection. Total
allocations include the growing manifest, cursor and issuance inventories.
All three runs stayed within the 16 MiB peak check for this fixture. This
measurement does not establish a general bound on parser memory.

The first 4 MiB run peaked at 73,050,452 traced bytes. Reading a small file
requested the full configured source allowance. The filesystem adapter now
reads the verified file size plus one byte and rejects size or metadata
changes. A first 512-capture probe correctly lost its lease during instrumented
setup. The controlled owner now maintains its heartbeat during pinning.

The [bounded model](../../tests/formal/evidence_reader/README.md) ran with
TLA+ Tools 1.7.4 and Java 25. TLC generated 10,128 states, visited 5,856
distinct states to depth 13 and exhausted the queue. Six separate
reachability probes succeeded. Removing the budget, final authority and
namespace guards violated `WithinAllowance`, `CurrentOwner` and
`SeparateNamespace` respectively. The existing discovery lease check also
passed with its expected disabled-guard counterexample. These results apply
to the modeled transitions and bounds.

## Regression and package scope

- Python 3.13.12 and 3.14.3 each passed 1,206 non-notebook tests on the
  implementation before the last boundary checks. Both reported 87%
  branch-inclusive SDK coverage. Each run skipped the SQLite parameter
  of the PostgreSQL-only borrowed-pool check, four ROBOT engine cases,
  one local Docling asset case and one manufacturing-originals case.
  The actual PostgreSQL pool case passed. The optional inputs were absent.
- The later Python 3.13 SDK run passed 1,208 tests with the same seven
  skips, six notebook deselections and 87% coverage. The focused run below
  includes the two additional lease inspection failure cases.
- The final paired run passed 96 focused tests on each interpreter,
  including the failed ownership observation, public value validation,
  generated accounting sequences, real PostgreSQL and SQLite, and the
  returned SDK handle. For Python 3.14 set
  `UV_PROJECT_ENVIRONMENT=local/dk83-py314` and add `--python 3.14` to
  the focused command after preparing that environment.
- Ruff, BasedPyright, the frozen pnpm install and the locked Python
  dependency check passed. Both pre-commit runs passed. The site build and six browser
  tests passed. The [notebook](../../examples/notebooks/coverage.json)
  passed the walkthrough check and six tests with controlled inputs.
- All four rebuilt core installs passed the typed consumer checks,
  including `pipeline.evidence`, the cold imports, 495 exports and
  rejection of 18 invalid calls. The full package matrix passed 14
  profiles per interpreter on an earlier build. This included all 11
  individual extras and the combined environment. That build preceded
  the file read sizing, public value validation and lease inspection
  refinements. To repeat that matrix, omit `--core-only` below.

```sh
uv run --locked --no-sync ruff check .
uv run --locked --no-sync ruff format --check .
uv run --locked --no-sync basedpyright
UV_NO_SYNC=1 uv run --locked --no-sync pre-commit run --all-files
pnpm sdk:check
pnpm check:docs
pnpm check:notebook
uv build --no-sources --out-dir local/dk83-release
for version in 3.13 3.14; do
  uv run --locked --no-sync python -m development.package_checks --python "$version" \
    --wheel local/dk83-release/*.whl --source local/dk83-release/*.tar.gz --core-only
done
```

Use a dedicated environment for the second interpreter. Run with the
same disposable DSN and existing lockfile.

```sh
UV_PROJECT_ENVIRONMENT=local/dk83-py314 uv run --locked --python 3.14 \
  --extra ontology --extra linkml --extra documents --extra discovery-workflow \
  --extra matching --extra s3 --extra sharepoint --extra postgres \
  pytest -m 'not notebook' -q --tb=short -rs --cov --cov-report=term-missing
```

## Verification inputs

| Local artifact | SHA-256 |
|---|---|
| SDK and consumer changes | `a6d7af72b4b21a860176a6792a3caae5a492e4d67b1a2afef966eaefd83ebeee` |
| Wheel | `8fd6eb501400a36071245b14981efb6fc905c9727471245021196c553c2b3db7` |
| Source distribution | `dc9efcc534b6cecc72b28161319dcc201ea89a14b46e7cfbd9041da7a55c6a67` |

The front matter identifies the complete local change including the
sanitized inventories. Reproduce the two input hashes before staging,
relative to the stated base, excluding only this record.

```sh
uv run --locked --no-sync python -B - <<'PY'
from pathlib import Path
from hashlib import sha256
import subprocess
paths=sorted(set(subprocess.check_output(('git','ls-files','-m','-o','--exclude-standard','-z'),text=True).split('\0'))-{''})
for name,prefix in [('sdk',('src/', 'development/')),('all',('',))]:
    h=sha256()
    for path in paths:
        if path.startswith(prefix) and path!='docs/evidence/dk1-010-bounded-evidence.md':
            h.update(path.encode()+b'\0'+sha256(Path(path).read_bytes()).digest())
    print(name,h.hexdigest())
PY
```
