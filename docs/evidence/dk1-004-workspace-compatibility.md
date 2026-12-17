---
schema_version: 1
id: dk1-004-workspace-compatibility-2026-12-16
type: verification
created_at: "2026-12-16T15:23:00Z"
producer:
  skill: domain-kernel-testing
subject:
  work_id: DK1-004
  base_revision: 82c32bc5e1289e8e4307840e19437e28b133d40e
  workspace_state: dirty
tags: [sqlite, persistence, compatibility, public-api]
references:
  - {kind: issue, ref: "https://github.com/matejpalenik/domain-kernel/issues/77"}
evidence:
  - {kind: contract, ref: src/domain_kernel/shared/infrastructure/persistence/workspace_format.py}
  - {kind: contract, ref: docs/architecture/persistence-and-reliability.md}
  - {kind: test, ref: tests/unit/shared/infrastructure/test_workspace_format.py}
  - {kind: test, ref: tests/integration/sdk/test_database_compatibility.py}
  - {kind: test, ref: tests/integration/shared/infrastructure/test_sqlite_schema.py}
  - {kind: fixture, ref: tests/support/persistence/fixtures/discovery_runs.jsonl}
  - {kind: fixture, ref: tests/support/persistence/fixtures/decisions.jsonl}
  - {kind: consumer, ref: development/public_api/consumers/setup.py}
---

# DK1-004 SQLite compatibility verification

This record covers the local changes for [issue #77](https://github.com/matejpalenik/domain-kernel/issues/77)
on [integrated main](https://github.com/matejpalenik/domain-kernel/commit/82c32bc5e1289e8e4307840e19437e28b133d40e).
Independent review, independent acceptance and human integration remain open.
The release candidate freeze belongs to [#99](https://github.com/matejpalenik/domain-kernel/issues/99).

## What the clients observed

| Acceptance | Requirements | Observed result |
|---|---|---|
| AC-01, AC-02 | 01–03 | A new file had application ID `0x444B5753`, one schema row `(1, "15")`, 33 application tables and two explicit indexes. Two clients reported `ready`, WS-1 and the same 25 family declarations at version 1. Inspection of an absent location created no directory. Repeated inspection and initialization of the populated file preserved its bytes. |
| AC-03 | 02–05 | A scripted discovery run reopened before injecting `coverage_strategy`. In an unmarked schema-14 catalog, inspection, get and list rejected the record. The failure identified `discovery_run`, the stored run ID, schema 14 and codec version 1. No WS-1 family version was inferred. The same defect under schema 15 reported family version 1. Both clients rejected an unrelated project write, including after warming their validation caches. |
| AC-04 | 02–05 | Schema 16, an altered catalog, a WS-2 family, decision family version 8, missing and additional declarations all produced `database_format`. An unknown decision field, envelope version 89 and a text value in a binary column produced `database_record`. The two clients preserved the database contents and file inventory on refusal. A separate test changed metadata between resource preparation and transaction entry. The writer rejected it before application code ran. |
| AC-05, AC-06 | 01, 03, 06, 07 | Two ordinary default clients initialized concurrently and observed the same project ID. The existing four-process bootstrap check passed. A named explicit file returned `database_uninitialized` before setup. A second client reopened it through settings alone. No default file appeared. |
| AC-07 | 05–07 | Foreign markers, shadow objects, missing tables, invalid bytes, a dangling foreign key and an orphan journal prevented initialization. An exclusive lock gave retryable `database_busy`. The original reopened after release. Read-only inspection saw the last committed version during a live rollback transaction, preserving journal bytes and the writer's pending version. Both a populated WAL and a checkpointed WAL-mode file with no companions gave `database_snapshot_required`. |
| AC-08, AC-09 | 01, 02, 08 | The [recovery procedure](../architecture/persistence-and-reliability.md#recover-an-unsupported-alpha-workspace) and [maintenance guidance](../architecture/persistence-and-reliability.md#maintain-the-compatibility-manifest) distinguish the editable workspace, historical exports, codec versions and release qualification. |
| AC-10 | 01–08 | The regression checks below cover SQLite, the experimental PostgreSQL adapter, public API checks and the scripted notebook restart. |

## Verification inputs

The [inventory test](../../tests/unit/shared/infrastructure/test_workspace_format.py)
checks every mapped binary column and the tagged audit text, then restores
representative records and compares their original canonical bytes. The two
JSON Lines files keep one payload per line. The line separator is outside the payload.

- [Discovery runs](../../tests/support/persistence/fixtures/discovery_runs.jsonl) contain a scripted current record and a constructed negative control with the three historical v23 selectors. The [public two-client test](../../tests/integration/sdk/test_database_compatibility.py) isolates just the obsolete option in an otherwise valid run. The schema-14 case removes the SQLite-only metadata in a disposable setup step before recording the original bytes for comparison.
- [Decisions](../../tests/support/persistence/fixtures/decisions.jsonl) contain an SDK-authored decision, an unsupported field and a future envelope. The corresponding public test changes a real review history and checks the failed retrieval and subsequent unrelated write.

No private historical archive or live provider was used. The historical examples
are controlled reproductions. Historical-reader recovery, portable wire 1.0
consumption, backup and subsequent-build restoration were outside this run.

| Input | SHA-256 |
|---|---|
| WS-1 manifest source | `c60ba9688462bb2cc02957891b102ad7eb037c87a912f8b1607d39154a9c2204` |
| Discovery fixtures | `25abd20befb81c74a2ce80f8d02a14f1c80506dad0d4677b10759dc8cc09da87` |
| Decision fixtures | `732b8376eaf314c7782ab6e55b73a50ef7fc1868766a483926f463c1799735b3` |
| Local wheel | `858463561ee61aaf00177d823ac32ae892cdbdf5ccc56a7c4ae179084c13e059` |
| Local source distribution | `939fb1d2f22aee9cccd408b0d020bd0d68210f3be4e533a9def486467ec67b2e` |

## Reproduce the checks

Use the repository's [locked setup](../../CONTRIBUTING.md) and a disposable
PostgreSQL database selected by `DK_TEST_POSTGRES_DSN`. This run used Python
3.13.12 with SQLite 3.50.4 and an isolated PostgreSQL 18 instance listening
only on its private local socket. The package checks used Python 3.13.12 and
3.14.3. The second interpreter ran the installed core checks only.

```sh
uv run --locked --no-sync --offline ruff check .
uv run --locked --no-sync --offline ruff format --check .
uv run --locked --no-sync --offline basedpyright
uv run --locked --no-sync --offline pytest -q --tb=short -o faulthandler_timeout=55 --maxfail=8
uv build --no-sources --out-dir local/dk1-004/dist2
for version in 3.13 3.14; do
  uv run --locked --no-sync --offline python -m development.package_checks \
    --python "$version" --wheel local/dk1-004/dist2/*.whl \
    --source local/dk1-004/dist2/*.tar.gz --core-only
done
pnpm check:docs
```

All four isolated installations executed the [public storage consumer](../../development/public_api/consumers/setup.py).
Each resolved 467 public exports, checked types, verified driver isolation,
initialized an explicit SQLite file and reopened the same project in a second
client. The [notebook coverage ledger](../../examples/notebooks/coverage.json)
describes the separate offline tour. Its restart check reopens the model using
scripted inputs. It does not exercise explicit database administration.

The initial concurrency run exposed two reader paths that acquired the writer
reservation. The SQLite session-isolation check and source manifest lookup
failed under contention. After marking reads explicitly, the original timeouts
and the concurrent acquisition and lease checks passed.

## Results and limits

- Ruff and BasedPyright passed. The full Python run passed 1,063 tests and skipped seven. Six skips required pinned Docling assets, manufacturing originals or a ROBOT JAR. The remaining skip was the PostgreSQL-only borrowed-pool case under SQLite. Its PostgreSQL run passed.
- The documentation check passed all ten tasks. The first run used no task cache. The final rerun reused two tasks and executed all six browser tests again.
- The isolated PostgreSQL server was stopped and its temporary cluster removed. The local distributions and verification logs were kept outside Git. No release was published.

### Cost of write protection

A local timing probe used [the scripted discovery setup](../../tests/support/discovery/create_discovery_workspace.py)
with a 5,032-byte run. After measuring one run, the probe inserted 199 copies
with distinct run IDs in a disposable file. It timed three calls per operation
on a single client with a monotonic clock. For writes it created distinct
projects. The first write after adding records checks the new bytes.

| Runs | List projects, median | First project write | Two following writes | Full inspection, median |
|---|---|---|---|---|
| 1 | 6.3 ms | 11.7 ms | 9.1 and 8.8 ms | 7.0 ms |
| 200 | 6.4 ms | 57.0 ms | 11.6 and 11.0 ms | 36.5 ms |

These measurements describe one synthetic run on macOS. They establish no
latency guarantee. The writer reservation covers the integrity checks and
payload scan. Reusing verified digests saves decoding work, while read volume
still grows with the stored data. Larger workspaces and deployments with
multiple competing writers need separate performance qualification.
