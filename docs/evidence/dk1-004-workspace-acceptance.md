---
schema_version: 1
id: dk1-004-workspace-acceptance-c13ce4a
type: verification
created_at: "2026-12-18T23:15:09Z"
producer:
  skill: application-verification
subject:
  work_id: DK1-004
  base_revision: c13ce4a320aad5ee41240c19a9ab3eae022c67fd
  workspace_state: clean
tags: [sqlite, persistence, compatibility, independent-acceptance]
references:
  - {kind: issue, ref: "https://github.com/matejpalenik/domain-kernel/issues/77"}
  - {kind: issue, ref: "https://github.com/matejpalenik/domain-kernel/issues/80"}
  - {kind: record, ref: docs/evidence/dk1-004-workspace-compatibility.md}
  - {kind: record, ref: docs/evidence/dk1-010-bounded-evidence.md}
  - {kind: record, ref: docs/evidence/dk1-013-discovery-pipeline.md}
evidence:
  - {kind: contract, ref: docs/architecture/persistence-and-reliability.md}
  - {kind: contract, ref: src/domain_kernel/shared/infrastructure/persistence/workspace_format.py}
  - {kind: test, ref: tests/unit/shared/infrastructure/test_workspace_format.py}
  - {kind: test, ref: tests/integration/sdk/test_database_compatibility.py}
  - {kind: test, ref: tests/integration/shared/infrastructure/test_sqlite_schema.py}
  - {kind: fixture, ref: tests/support/persistence/fixtures/discovery_runs.jsonl}
  - {kind: fixture, ref: tests/support/persistence/fixtures/decisions.jsonl}
---

# DK1-004 independent workspace acceptance

**Independent review and acceptance both failed.** On [integrated main](https://github.com/matejpalenik/domain-kernel/commit/c13ce4a320aad5ee41240c19a9ab3eae022c67fd),
a first default read can delete a rollback journal beside an empty main
file. A case lookup can return another case, and a retry can return another
decision's receipt. These findings block
[DK1-007](https://github.com/matejpalenik/domain-kernel/issues/80). Preserve
affected originals and companions together. Use a separate, consistent copy
for diagnosis. Do not initialize a damaged location.

This is a separate assessment of [#77](https://github.com/matejpalenik/domain-kernel/issues/77).
The [implementation record](dk1-004-workspace-compatibility.md) describes the
earlier build. Two fresh reviewers worked independently. One examined the code
and tested the failure boundaries. The other derived the expected catalog,
identities and outcomes and exercised the public SDK. Local reproductions
below are separate from both verdicts. The fetched main branch, remote ref
and clean checkout agreed before verification. Both #77 and #79 were closed
and linked as prerequisites in both directions. Neither #77 nor #80 had
issue comments. The final remote check returned the same revision.

The [inspection contract](../architecture/persistence-and-reliability.md#inspect-a-sqlite-workspace)
requires a safe snapshot for ambiguous recovery state. The [write contract](../architecture/persistence-and-reliability.md#ws-1-recognition-and-writes)
requires checks on the transaction snapshot, including records unrelated
to the requested write.

## Integrated contract

The [manifest](../../src/domain_kernel/shared/infrastructure/persistence/workspace_format.py)
has SHA-256 `9442cad0bdbee9cfa29030549100df97ef545833c7111e6531c6fac56ac95da9`.
Expect SQLite application ID `0x444B5753`, one `dk_schema` row `(1, "15")`,
33 application tables, two explicit indexes and 25 WS-1 declarations.
An empty initialized workspace has only the schema row and declarations.

| Revision | Families |
|---|---|
| 2, [#83](dk1-010-bounded-evidence.md#independent-review-and-acceptance) | `source_ingestion`, `copy_intent` |
| 2, [#86](dk1-013-discovery-pipeline.md#prerequisites-and-compatibility) | `definition`, `review_case`, `decision`, `discovery_run`, `extraction_intent`, `extraction_result`, `candidate`, `candidate_review`, `publication`, `bundle` |
| 1 | `alignment`, `review_receipt`, `validation_report`, `reference_pack`, `source`, `source_revision`, `source_profile`, `source_manifest`, `evidence`, `excerpt`, `document`, `parsed_payload`, `audit_artifact` |

**#79 integration confirmed.** The [selector](../../src/domain_kernel/shared/domain/value_objects/attribution_selector.py)
matches the corrected SHA-256 `5dd265e12a1e01283cdac9fe70ce791d866d0c6f4626d2bd37e45556a0ff4d37`
from the #86 prerequisite checks. It binds key attributes, field owners,
assigned roles, flow endpoints and guards, decision inputs and directional
relationship bounds. The [support representation](../../src/domain_kernel/shared/domain/value_objects/definition_support.py)
and [inventory checks](../../src/domain_kernel/shared/domain/validators/definition_support_validation.py)
are unchanged from `8fc1178`. The [earlier verdict](dk1-006-reviewed-attribution.md#independent-acceptance-at-1f7b09d)
and the seven review probes and 28 acceptance cases recorded for the
correction retain their original scope. The local checks exercised selectors,
reviewed support and refusal of old family declarations. PostgreSQL uses
[its own schema 16](../../src/domain_kernel/shared/infrastructure/persistence/schema_version.py).
No family or schema change was made during this assessment.

## Independent acceptance

**FAIL.** Of 108 controlled cases on Python 3.13, 94 passed, 14 failed and
none remained blocked. Nine failures involved valid payloads on the wrong
rows. Five involved a zero-byte main file and a rollback journal. Four of
those destroyed the journal. An ordinary write to an operator-managed path
preserved the files but recommended initialization. The additional engineering
probes below are outside these counts.

### Decision by obligation

The table gives the independent acceptance result for each stated criterion.
Successful controls narrow the fault. The failed requirements and AC-07
prevent acceptance even though the regression suites pass.

| Criterion | Requirements | Independent verdict and scope |
|---|---|---|
| AC-01 | 01, 02 | PASS. Versioned inventory, closed codecs and retained examples. |
| AC-02 | 01, 03 | PASS for complete inputs and inspection side effects. False readiness on inconsistent inputs fails REQ-03. |
| AC-03 | 02–05 | PASS. Historical incompatibility, typed refusal and preservation. |
| AC-04 | 02, 04, 05 | PASS for future, mixed and unsupported field controls. Valid bytes under a different key fail REQ-04 and REQ-05. |
| AC-05 | 01, 06 | PASS. Two independent initializers, one catalog and shared identity. |
| AC-06 | 07 | PASS for eligible setup, explicit reopen and absence of fallback. Damaged locations fail AC-07. |
| AC-07 | 05–07 | **FAIL.** Existing data can be misidentified or destroyed. |
| AC-08 | 08 | PASS. Historical export through a verified reader on a copy. |
| AC-09 | 01, 02, 08 | PASS. Pre-release registration and the separate portable wire boundary. |
| AC-10 | 01–08 | PASS for the selected SQLite regressions. Local PostgreSQL results are separate. |

**TD-05.R01.** REQ-01 and REQ-02 passed for the inventory and closed
decoding. REQ-03 failed for incomplete recognition and unsafe recovery
advice. REQ-04 failed for affected reads, including idempotent replay.

**TD-05.R01 and TD-05.R02.** REQ-05 failed because the write guard admitted
inconsistent records and the SDK could initialize over recovery data.

**TD-05.R02.** REQ-06 passed for eligible defaults. REQ-07 failed for
initialization of damaged storage. REQ-08 passed for the amended guidance.

### Inputs and observations

The reviewer fixed the expected table and index names, declarations and
record identities separately from the implementation. For table and index
SQL the control was a schema-14 catalog generated by the historical SDK
plus an independently specified `dk_record_format` table. Each intervention
used a disposable file-backed database. The reviewer compared path inventories,
links, main file identity and file bytes after operations. On separate copies
including companions, the reviewer compared application ID, catalog SQL,
declarations, project IDs, row counts, digests over all rows, journal mode,
integrity and foreign keys where readable. Only the copies could undergo
SQLite recovery during comparison.

| Scenario and expected result | Observed on the integrated revision |
|---|---|
| A complete warehouse project must reopen at both default and explicit locations with the same IDs and bytes. | Two clients retrieved the authored definitions, reviews, receipts, scripted runs, alignments, captures, candidates and releases. Repeated initialization preserved the file. A reference pack, retained PDF with a controlled parser, folder ingestion, excerpts and artifact history completed coverage of all 25 families with 64 populated values. |
| An absent default path must stay absent during inspection. An operator-selected path must require explicit setup. | First default list created one empty WS-1 database. Explicit `SQLite(path=...)` and `SQLite()` returned `database_uninitialized` before setup. An eligible zero-byte file alone succeeded. A third ordinary client recovered the same project ID. No fallback or competing file appeared. Import and configuration loaded no database driver. SQLite use left PostgreSQL unloaded. |
| Two default clients must create one generation. | Two threads on separate connections met at a barrier immediately before their real `BEGIN IMMEDIATE`. Both returned ready in separate trials for lazy lists and explicit initialization. Each of the 33 tables was created once. Both trials had one file, 26 metadata rows and no business rows before a shared project was created and reopened. |
| Reject unsupported schemas, catalogs and families with `database_format` before mutation. | Both clients refused schema 401 with an extra table, decodable 14, missing or extra schema rows, missing table or index, extra table, missing manifest, foreign marker, missing or extra family, WS-8 `copy_intent`, `review_case` 98 and all 12 individual reversions from revision 2 to 1. Available versions and affected families matched. The duplicate-name exception appears in finding 3. |
| Refuse unsupported fields, malformed nested values and incompatible codecs with `database_record`. | Both clients refused a new decision field, boolean case version, wrong tag, text in a binary column, noncanonical bytes, retired discovery option and codec 824 on decision, run or definition. Invalid payloads failed safely in all 25 families. The SDK reported safe identity, available versions and recovery guidance without revealing the marker. |
| Revalidate current records even after successful writes and inspection. | Swapped run and definition payloads, wrong scope and a changed run version were refused. In nine other families each warmed client could write after a swap. A new client observed both projects that should have been refused. See finding 4. |
| Reject changes committed after preparation and before the business transaction. | With two warmed clients, a second SQLite connection committed schema 72 immediately before read or write entry, or added an unsupported decision field before write entry. The SDK refused all three before application DDL or DML. A second inspection agreed. Changing journal state earlier exposed finding 2. |
| Refuse unrelated, damaged and inaccessible locations without repair or fallback. | A foreign bookings database, marker-only file, 8 KiB truncation, non-database text, directory, dangling link and missing main with orphan journal, WAL or shared memory were preserved. A regular file in place of a parent directory returned `database_access`. Two clients with prior ordinary access refused recreation after removal and reopened the same project after restoration. |
| Preserve busy or ambiguous files. Distinguish a live rollback writer from an interrupted one. | An exclusive lock produced retryable `database_busy` in 5.49 s and retry succeeded after release. With a live rollback writer, inspection saw committed schema 15 while the writer still saw 824. An interrupted writer, a populated WAL and a checkpointed WAL-mode file without companions gave `database_snapshot_required`. Inspection left all bytes intact. |
| A zero-byte main file with recovery data must also require a safe snapshot. | Inspection recommended setup for both the 4,616-byte live-writer journal copy and the 27,144-byte interrupted-writer journal copy. Both explicit and lazy initialization removed each journal. Local replays on both Pythons confirmed the failure and the ordinary explicit-write refusal on both inputs. See finding 1. |

### Historical control and recovery

The [pinned reader](https://github.com/matejpalenik/domain-kernel/commit/794dd04b3a5a84cf22a63cea87a53168c6c925dc)
created the control. On a private copy only, the reviewer inserted
`coverage_strategy="focused"`, `reference_guidance="late_mapping"` and
`workflow_version="v23"` into the run options. The resulting input was
held unchanged. For direct retrieval, two current clients first obtained
model handles from a separate empty WS-1 database with matching project
and model coordinates. A copy of the historical input then occupied the
selected path. Both clients requested the run directly without preflight.
Both received a typed refusal. Listing, inspection, project open, write,
initialization and a fresh client open all returned `database_record` for
`discovery_run`, ID `45b9bfc522ff4093ba727f53db5048b7`, schema 14, codec 1,
with no inferred generation or family revision. No constructor error escaped.

For a separate local check, only `coverage_strategy="focused"` was added
to another copy of the historical control. On each Python version two
clients produced the expected diagnosis for the same six operations, with
byte-for-byte preservation after each call. The [repository control](../../tests/integration/sdk/test_database_compatibility.py#L96-L153)
also passed for schemas 14 and 15.

On another copy the pinned reader retrieved the run by ID and by list.
It exported model version `1.1.0` byte-for-byte and read the export back.
The [recovery procedure](../architecture/persistence-and-reliability.md#recover-an-unsupported-alpha-workspace)
and [manifest procedure](../architecture/persistence-and-reliability.md#maintain-the-compatibility-manifest)
apply. This exercise makes no claim about current consumption of wire 1.0.

| Input or result | SHA-256 |
|---|---|
| [Discovery fixtures](../../tests/support/persistence/fixtures/discovery_runs.jsonl), unchanged | `25abd20befb81c74a2ce80f8d02a14f1c80506dad0d4677b10759dc8cc09da87` |
| [Decision fixtures](../../tests/support/persistence/fixtures/decisions.jsonl), unchanged | `732b8376eaf314c7782ab6e55b73a50ef7fc1868766a483926f463c1799735b3` |
| Generated schema-14 control | `fe0fe835caf595217113ce1ffbca955a466e349278bfa22779a67529fb53bc55` |
| Separate copy with only the obsolete option | `31f24c8c46500f8c5f3326d384373d49f33b8b292bf18bd9967a573f33993977` |
| Historical test input, preserved original, tested copy and recovery copy after export | `93bdfebeb8b8955b0b0e61c8d5767567388d04b494cf3932d97ed566928705fd` |
| Historical run bytes | `71f4238418ad1f1a21a8ba4f65801492f96a750fecc474a520d7d619b169a8b3` |
| Expected and recovered historical bundle | `2ce3ddae39512dc0cd0c3888136578f28d0d8f822d301e66362b4f9dbda136bd` |

## Independent engineering review

**FAIL.** The reviewer identified four blockers. All four reproduced locally
on both Python versions below. Each input was an isolated test database.
These probes establish how the SDK handles damaged or inconsistent inputs.
They do not show that ordinary authoring creates those inputs.

### 1. A new workspace replaces recovery state (P0)

An interrupted SQLite writer left a 204,296-byte rollback journal containing
original data. On copies with a zero-byte main file, inspection returned
`database_uninitialized`. Both `initialize_database()` and the first default
`list_projects()` removed that journal and created a ready 335,872-byte
database. The local reproduction used 40 SDK projects and a 19,976-byte
journal. With either the intact main file or no main file, the same journal
caused `database_snapshot_required` and remained byte-identical.
Inspection alone preserved the files in all three cases.

[SchemaManager.location_exists](../../src/domain_kernel/_database.py#L93-L116)
checks for an orphan journal when the main file is absent. A zero-byte file
passes that check, and [initialization](../../src/domain_kernel/_database.py#L147-L164)
allows SQLite to reuse the location. Refuse ambiguous empty files before
writable access. Account for a concurrent first initializer with bounded
coordination and a fresh check. Retain the successful two-client bootstrap
and live rollback-writer controls. Recovery of a damaged file is outside
this requirement. Preserving its remaining bytes is essential.

### 2. Journal state changes between preparation and entry (P1)

The [resource factory](../../src/domain_kernel/_database.py#L204-L255)
uses separate preparation and operation connections. The [operation open](../../src/domain_kernel/shared/infrastructure/sqlite_database.py#L75-L118)
uses read-write mode even for a query. SQLite can act on recovery files
before the SDK has checked the journal mode or set query-only access.

To reproduce, pause just after the real `SQLiteUnitOfWorkFactory._prepare`
returns and before the business connection opens. Only the pause is
instrumented. Start with one project. Use a separate SQLite process for
each change below. Let it exit with `os._exit(0)` while its connection is
still open. Capture all bytes after it exits. A fresh inspection at this
point returned `database_snapshot_required` without any file changes.
Resume a public list or project creation on separate inputs.

| Intervention | Observed effects |
|---|---|
| Set WAL mode, disable auto-checkpoint, commit `UPDATE dk_schema SET version='16'`. | Both operations refused with `database_snapshot_required`. The main file changed and the 4,152-byte WAL and 32,768-byte shared memory file disappeared. Independent SQL dumps of copies before and after matched, including schema 16. The checkpoint preserved committed data. |
| In rollback mode set a three-page cache and full synchronization. Begin an immediate transaction and run `UPDATE dk_project SET display_name=hex(zeroblob(72000))` without commit. | Both operations succeeded. SQLite recovered the original row and removed the 9,736-byte journal. The list preserved logical state. The write added the requested project. |

These are SQLite recovery effects. The SDK opens a file for recovery
after its last safe check, even on a refusal. Establish the
safe view at the actual connection boundary and refuse uncertain state
before recovery or checkpointing can modify it. Keep the existing
[transaction checks](../../tests/integration/shared/infrastructure/test_sqlite_schema.py)
for changes to declarations under the writer reservation.

### 3. Catalog recognition depends on enumeration order (P1)

On a fresh initialized copy, add an inert `AFTER UPDATE ON dk_model`
trigger containing only `SELECT 1`. Give it the existing index name
`dk_audit_model_order`. Inspection returned `database_format`. Save the
index DDL from `sqlite_schema`, drop only that index and recreate it using
the saved DDL. The same extra trigger now precedes the index. Both clients
reported `database_ready`, initialization succeeded, and a fresh client
observed an unrelated committed project. The trigger never ran.

[SQLiteDatabase._read_schema](../../src/domain_kernel/shared/infrastructure/sqlite_database.py#L143-L165)
keeps one SQL string per name. The last row hides the earlier object.
Check the full inventory by object type and name or reject repeated names
before comparing DDL. Require refusal in both orders.

### 4. Correctly encoded records can identify the wrong subject (P1)

Create two subjects through the SDK. Verify both, warm the write cache,
then copy only the second serialized value over the first in a disposable
database. Keep all keys, versions and declarations fixed. SQLite integrity
and foreign keys pass. Expect `database_record` for the target family
and safe row identifier, with refusal of the affected operation,
initialization and all business writes. Unrelated ordinary reads can succeed.

| Changed value | Observed result on the affected operation |
|---|---|
| [Case, decision or receipt](../../src/domain_kernel/review/infrastructure/sqlite_review.py#L314-L443) | A pending or decided case lookup returned the other case. Listing showed a duplicate. History returned the other decision and reason. Retrying the first decision with its original key returned the second receipt. |
| [Source, source revision or ingestion](../../src/domain_kernel/sources/infrastructure/sqlite_sources.py#L130-L315) | Lookup and listing returned the other project's source. Revision lookup and keyed ingestion replay returned the other revision and capture. |
| [Alignment](../../src/domain_kernel/reconciliation/infrastructure/sqlite_reconciliation.py#L33-L43) or [candidate](../../src/domain_kernel/modeling/infrastructure/mappers/compiled_snapshot_mapper.py#L35-L44) | The public get operation returned the second ID when asked for the first. |
| [Publication or bundle](../../src/domain_kernel/modeling/infrastructure/sqlite_publications.py#L71-L153) | Acceptance requested `1.1.0` and received `1.2.0`. Engineering review requested `1.0.0` and received another project's `2.0.0`. Listing repeated the donor ID. |
| [Audit artifact](../../src/domain_kernel/shared/infrastructure/persistence/mappers/audit_record_mapper.py#L90-L119) | After a local model export, change only `dk_audit_effect.content_hash` to `sha256:` plus 64 zeros, or change `kind` from `artifact-record` to an unknown tag. Audit retrieval raised a raw `ValueError` or `KeyError` respectively. |

Cold inspections also reported ready. The failures persisted without cache reuse.
The separate [discovery run and definition controls](../../tests/integration/sdk/test_database_compatibility.py)
rejected swapped bytes, even after warming. Conversely, when the engineering
reviewer replaced the payload with `{}` in 25 separate copies, all 25
families correctly refused inspection, initialization and writes. Those
checks included a retained document, a source manifest, a reference pack,
scripted discovery, review, publication and an exported artifact.

[StoredRecords](../../src/domain_kernel/shared/infrastructure/persistence/stored_records.py#L268-L321)
compares row coordinates for discovery runs and definitions only. The audit
selection also filters by an already recognized tag. Require each family to
check its applicable scope, identifiers, revision, related keys and tagged
metadata against the selected row. Use the same checks on ordinary decoding,
full inspection and write preflight. Include those coordinates in
[cache identity](../../src/domain_kernel/shared/infrastructure/persistence/stored_records.py#L163-L189).
Translate incompatible values into safe typed diagnostics. Recheck replay,
history and list results through independent clients.

### Related observations

These are separate from the four blockers.

- A held SQLite read transaction (`BEGIN`, then `SELECT COUNT(*) FROM dk_project`)
  allowed a writer to enter but blocked [commit](../../src/domain_kernel/shared/infrastructure/persistence/sqlalchemy_transaction.py#L219-L245).
  After about 5.5 seconds the caller received SQLAlchemy `OperationalError`
  with driver details and no SDK retry indication. Bytes and rows were
  unchanged. An explicit retry succeeded after release. Translate recognized
  busy failures after confirmed rollback and preserve the
  [uncertain outcome contract](../architecture/persistence-and-reliability.md#uncertain-transaction-outcomes).
- Malformed `dk_project.created_at`, `dk_model.kind` and `dk_audit.action`
  separately yielded ready inspections and raw `ValueError` messages
  containing the test marker on ordinary reads. Include these relational
  fields when checking diagnostic coverage.
- Direct explicit configuration worked. An inherited Pydantic
  `model_copy(update={"database": ...})` on an omitted-database configuration
  selected automatic initialization of the new path. [Settings capture](../../src/domain_kernel/_settings.py#L135-L149)
  reads the original flag before revalidation. This helper is outside the
  documented setup example. Also, a client that had only inspected or
  initialized a default workspace recreated it after removal on its first
  ordinary read. A client with a prior ordinary read refused recreation.

## Verification and reproduction

Tested on macOS 26.3.1 arm64, SDK 0.1.0 from the checkout, uv 0.13.7,
CPython 3.13.12 and 3.14.3, SQLite 3.50.4, aiosqlite 0.22.1, SQLAlchemy
2.1.8, psycopg 3.3.8, pytest 9.2.0 and Hypothesis 6.170.40.
The independent checks ran on 3.13. The local reproductions used both
interpreters. The following suites overlap.

| Run | Result |
|---|---|
| Independent engineering regressions | 113 passed, 17 deselected. |
| Independent acceptance regressions | 250 passed, 81 PostgreSQL variants skipped without a DSN. |
| Local persistence and attribution checks on each Python | 188 passed, 3 skipped. PostgreSQL 18.6 ran on an isolated local socket. The three skips were PostgreSQL-specific checks in the SQLite parametrization. The PostgreSQL cases ran. |
| Repository pre-commit on the tracked baseline | Passed, including Ruff, formatting, documentation lint, BasedPyright with zero diagnostics and 855 unit tests with 644 integration tests deselected. |

From the repository root use [locked setup](../../CONTRIBUTING.md) and
a disposable PostgreSQL database selected by `DK_TEST_POSTGRES_DSN`.
Run the focused checks once per prepared environment with the matching
Python selected. Use the complete contributor environment for pre-commit.

```sh
uv run --locked --no-sync --offline pytest -q -rs --tb=short --hypothesis-seed=770004 \
  tests/unit/shared/infrastructure \
  tests/unit/shared/domain/test_record_encoding.py \
  tests/integration/sdk/test_database_compatibility.py \
  tests/integration/shared/infrastructure \
  tests/integration/discovery/infrastructure/test_checkpoint_compatibility.py \
  tests/integration/sources/test_exact_capture_access.py \
  tests/unit/shared/domain/test_attribution_selectors.py \
  tests/unit/shared/domain/test_definition_support.py \
  tests/integration/modeling/test_definition_support.py \
  tests/integration/review/test_reviewed_attribution.py \
  tests/integration/review/test_discovery_support.py
uv run --locked --no-sync --offline pre-commit run --all-files
```

The independent runner and raw observations are in the ignored local
verification directory on the review machine. The following commands
reuse that directory and write fresh outputs. Check `all.json` for the
verdict. The runner continues after product failures. The assessed run was
`acceptance.ejdd2M`, with matrix SHA-256
`6ba51d0f976077af394a6ecbfb0801022871452509e7311bd60ca5f5f56fa809`.
The independent run resolved earlier test setup errors in export hashing,
keyed replay and SQLite URI handling. A separate local replay,
`acceptance.j2cwoc`, generated new inputs with different identifiers and
timestamps. Its result matrix had the same digest, including all 14 failures.

```sh
D=local/dk1-007-c13ce4a
sh "$D/accept77/verify.sh"
sh "$D/accept77/regress.sh"
for probe in companions hot single; do
  uv run --locked --no-sync --offline python "$D/parent/$probe.py"
done
for probe in catalog_names review_rows source_release_rows catalog_rows commit_lock location_policy; do
  uv run --locked --no-sync --offline python "$D/review77/$probe.py"
done
```

### Standalone reproducer

This example requires only the locked SDK checkout. It creates its own
temporary data. On the tested revision, both initialization paths printed
`database_uninitialized database_ready 335872 journal preserved False`.
Both case checks printed `returned other case True copies 2` and the last
line was `committed unexpected`. A correction must preserve the journal,
refuse both initializations, diagnose the mismatched case and prevent
the write. The exact file size can vary by SQLite build.

<details>
<summary>Run the journal and case checks from the repository root</summary>

```sh
uv run --locked --no-sync --offline python - <<'PY'
import asyncio
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

import domain_kernel as dk


async def journal(*, root: Path) -> None:
    base = root / "interrupted"
    path = base / ".domain-kernel/state.sqlite3"
    client = dk.Client(config=dk.ClientConfiguration(base_dir=base))
    for index in range(40):
        _ = await client.create_project(
            actor="writer", name=f"retained-{index}", display_name="original-row-" + "x" * 250
        )
    assert (await client.inspect_database()).status == "ready"
    child = """
import os, sqlite3, sys
conn = sqlite3.connect(database=sys.argv[1])
conn.execute("PRAGMA journal_mode=DELETE")
conn.execute("PRAGMA synchronous=FULL")
conn.execute("PRAGMA cache_size=3")
conn.execute("BEGIN IMMEDIATE")
conn.execute("UPDATE dk_project SET display_name='interrupted'")
os._exit(0)
"""
    subprocess.run(args=[sys.executable, "-c", child, str(path)], check=True)
    main = path.read_bytes()
    sidecar = Path(str(path) + "-journal")
    log = sidecar.read_bytes()
    assert log.startswith(bytes.fromhex("d9d505f920a163d7")) and b"original-row-" in log
    for explicit in (True, False):
        site = root / ("explicit" if explicit else "default")
        db = site / ".domain-kernel/state.sqlite3"
        db.parent.mkdir(parents=True)
        db.touch()
        companion = Path(str(db) + "-journal")
        _ = companion.write_bytes(log)
        config = (
            dk.ClientConfiguration(base_dir=site, database=dk.SQLite(path=db))
            if explicit
            else dk.ClientConfiguration(base_dir=site)
        )
        reader = dk.Client(config=config)
        report = await reader.inspect_database()
        assert db.read_bytes() == b"" and companion.read_bytes() == log
        try:
            if explicit:
                await reader.initialize_database()
            else:
                _ = await reader.list_projects()
        except dk.DatabaseCompatibilityError as error:
            result = error.code
        else:
            result = (await dk.Client(config=config).inspect_database()).code
        preserved = companion.exists() and companion.read_bytes() == log
        print(site.name, report.code, result, db.stat().st_size, "journal preserved", preserved)
    assert path.read_bytes() == main and sidecar.read_bytes() == log


async def cases(*, root: Path) -> None:
    db = root / "selected.sqlite3"
    config = dk.ClientConfiguration(base_dir=root, database=dk.SQLite(path=db))
    writer = dk.Client(config=config)
    await writer.initialize_database()
    project = await writer.create_project(name="fees", actor="writer")
    model = await project.create_model(
        name="terms", kind=dk.ModelKind.OBSERVED, description="Charges.", actor="writer"
    )
    left, right = [
        await model.propose_definition(
            actor="writer", name=name, meaning=name, body=dk.ConceptDefinition(), reason=name
        )
        for name in ("estimate", "actual")
    ]
    _ = await writer.create_project(name="warm", actor="writer")
    assert await model.get_review_case(case_id=left.id) == left
    with closing(sqlite3.connect(database=db)) as conn, conn:
        assert (
            conn.execute(
                """UPDATE dk_review_case_version SET content=(
                SELECT content FROM dk_review_case_version WHERE identity=? AND version=1
            ) WHERE identity=? AND version=1""",
                (right.id.value, left.id.value),
            ).rowcount
            == 1
        )
        assert conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    before = db.read_bytes()
    for reader in (writer, dk.Client(config=config)):
        print("inspection", (await reader.inspect_database()).code)
        try:
            current = await (await reader.get_project(name="fees")).get_model(name="terms")
            case = await current.get_review_case(case_id=left.id)
            listed = await current.list_review_cases()
            print("returned other case", case == right, "copies", listed.items.count(right))
        except dk.DatabaseCompatibilityError as error:
            print("refused", error.code, error.record_family)
        assert before == db.read_bytes()
    try:
        _ = await writer.create_project(actor="writer", name="unexpected")
    except dk.DatabaseCompatibilityError as error:
        print("refused", error.code, error.record_family)
        assert before == db.read_bytes()
    else:
        print("committed", (await dk.Client(config=config).get_project(name="unexpected")).name)


with TemporaryDirectory() as folder:
    asyncio.run(journal(root=Path(folder)))
    asyncio.run(cases(root=Path(folder)))
PY
```

</details>

## Scope and next decision

The same four mechanisms reproduced with `src/domain_kernel` extracted
from the [original #77 merge](https://github.com/matejpalenik/domain-kernel/commit/4e5b0a08d9b0148ac4cd81ae787a52c8cc64e0fd)
on Python 3.13 with the **current** locked dependencies. The import path
was checked before each run. These counterexamples predate the later
family changes. This comparison does not reconstruct the old dependency
environment or change the earlier verdict.

All data was synthetic or came from the tracked verification fixtures.
No private archive, external service for inference or real workspace was
used. No claim is made about recovery of the discarded bytes, impact on
existing users, PostgreSQL filesystem behavior, backup or restoration,
the final WS-1 freeze or release readiness. The direct counterexamples
decide this gate without a model of SQLite internals.

**Maintainer action required.** Correct the four blockers under the
persistence ownership boundary. Retain the successful initialization and
live-writer controls, and add regressions for each failed case, including
cold and warm clients. Review the adjacent diagnostic findings. Repeat
independent review and acceptance on the exact corrected revision before
starting #80. No production changes were made under this verification.
