---
schema_version: 1
id: dk1-001-public-api-2026-12-15
type: verification
created_at: "2026-12-15T10:15:06Z"
producer:
  skill: domain-kernel-testing
subject:
  work_id: DK1-001
  base_revision: eed629ef889964fd2dee85c4330e797cada7e94f
  workspace_state: dirty
tags: [public-api, python, compatibility]
references:
  - {kind: issue, ref: "https://github.com/matejpalenik/domain-kernel/issues/74"}
evidence:
  - {kind: contract, ref: development/public_api/manifest.toml}
  - {kind: contract, ref: development/public_api/operations.toml}
  - {kind: contract, ref: development/public_api/values.toml}
  - {kind: test, ref: tests/unit/sdk/public_api/test_negative_controls.py}
  - {kind: test, ref: tests/unit/sdk/public_api/test_consumer_execution.py}
  - {kind: test, ref: tests/unit/shared/architecture/test_import_boundaries.py}
  - {kind: test, ref: development/package_checks.py}
---

# DK1-001 public API verification

The [initial implementation](https://github.com/matejpalenik/domain-kernel/commit/7884af9c221963d30fd838f0c92ca135f39f890c)
of [issue #74](https://github.com/matejpalenik/domain-kernel/issues/74) used
[main at eed629ef](https://github.com/matejpalenik/domain-kernel/commit/eed629ef889964fd2dee85c4330e797cada7e94f).
The [first follow-up](https://github.com/matejpalenik/domain-kernel/commit/9f4ef29a072df33d7e306fdc366f10c346c035bb)
verified the amended ontology and reference pack requirements on
the same base. The wheel and source distribution hashes matched the initial build.
The SDK implementation and root inventory stayed unchanged.

## What the checks established

| Acceptance | Requirements | Observed result |
|---|---|---|
| AC-01 | 01–03 | Of 465 original exports, only `hello` was retired. All 464 resolve. The [manifest](../../development/public_api/manifest.toml) lists 348 candidates, 49 alpha, 66 experimental and one internal name (`ExportPayload`). Ten current journeys have primary routes and consumer checks. The 32 planned entries have delivery owners and separate acceptance targets. |
| AC-02 | 02, 05 | The four core installations passed strict typing and executed [local modeling](../../development/public_api/consumers/core.py), [host extension binding](../../development/public_api/consumers/extensions.py) and [detached reading](../../development/public_api/consumers/consumption.py). |
| AC-03 | 02–04 | The checker compared 349 [operation entries](../../development/public_api/operations.toml) and 474 [reachable type records](../../development/public_api/values.toml). The mutation checks below failed as intended and passed after restoration. A private relocation passed throughout. |
| AC-04 | 05 | All 20 fresh import probes loaded no forbidden modules and launched no child processes. Client and extension setup made no workspace files and loaded no database driver. |
| AC-05 | 06 | The independent inspection reproduced six prohibited statements on the base and zero on this candidate. Catalog reading, LinkML, RDF, SHACL and reasoning passed their adapter tests. |
| AC-06 | 01, 03, 04 | Each core install demonstrated promotion in a temporary contract. Maintenance and post-release review are described in [CONTRIBUTING](../../CONTRIBUTING.md#maintaining-the-python-api). |
| AC-07 | 04–06 | The initial SDK suites and installation matrices passed. The follow-up repeated core installations, focused tests and documentation checks. |

The supported import path is `domain_kernel`. Candidates are proposed commitments.
No name was declared stable. Explicit change plans remain the current connected
authoring route. Drafts, new document and discovery routes, the pending queue
default and lightweight version pages remain with their delivery issues.
The [migration notes](../architecture/workspace-and-configuration.md#changes-for-alpha-clients)
cover the retired transaction and completion overrides. Borrowed engine ownership
is still tested at the adapter. Advanced setup and operator recipes use provisional
settings pending their owning changes.

Standalone proposal extraction remains experimental. The
[extraction tests](../../tests/integration/discovery/test_proposal_extraction.py)
cover malformed responses and draft recovery. The
[decision tests](../../tests/integration/discovery/test_discovery_decisions.py)
exercise coordinated discovery and fallback behavior. A standalone draft
does not establish admission to coordinated review.

## Amended contract checks

The [manifest checks](../../development/public_api/manifest.py) protect six distinct
planned scenarios against their delivery responsibilities. OWL exchange,
optional reasoning, inspection, pack authoring, selected conversion and pack
upgrades each need their own installed consumer before promotion. Their entries
provide no installed coverage. The existing `OntologyReasoner` protocol and
`reason_ontology` remain experimental.

On Python 3.13.12 and 3.14.3, the follow-up passed 69 focused tests per interpreter
and eight [host reasoning tests](../../tests/integration/modeling/interchange/test_ontology_reasoning.py)
per interpreter with the pinned ROBOT JAR. A host-supplied test engine exercised
reasoning separately from core imports. The four clean core installations passed
typing, execution and promotion checks. Each rejected all 14
[invalid calls](../../development/public_api/consumers/invalid.txt),
including a Java runtime option. All ten documentation tasks passed.

## Corrections after independent review

Independent review of `9f4ef29` found that a new script could type-check without
running and that overloads could hide a changed Python implementation. It also
identified a collision between unrelated consumer names. The earlier passing
results above did not cover those cases.

The [implementation signature checks](../../development/public_api/inspection.py)
now inspect the nine concrete methods behind public overloads. They compare
defaults and follow parameter and return types independently of the overloads.
The [consumer checks](../../development/public_api/consumer_checks.py) use each
script's registered profile. A [process-local probe](../../development/public_api/consumer_probe.py)
observes entry into each declared function in the copied script. The application
must also exit successfully. Assertions in the consumer still establish the
meaning of its calls. The probe alone cannot establish that meaning.

The focused suite passed 83 tests on each of Python 3.13.12 and 3.14.3.
In a disposable copy on each interpreter, a typed `exchange.owl` calling
`dk.Client()` failed verification without registration. With registration,
raising an exception failed the package command. Skipping the function also
failed. A successful call and the restored baseline each passed both core
installations. This checks how a future contribution is verified. OWL exchange
remains planned. The wheel and source hashes stayed unchanged.

## Installed applications and isolation

The full matrix below records the initial implementation.

| Python | Core wheel | Core source install | Separate extras | Combined extras | SDK suite excluding notebook |
|---|---|---|---|---|---|
| 3.13.12 | Pass | Pass | 11 passed | 79 passed, 1 skipped | 938 passed, 1 skipped, 87% coverage |
| 3.14.3 | Pass | Pass | 11 passed | 79 passed, 1 skipped | 938 passed, 1 skipped, 87% coverage |

The sole skip in each applicable suite was the SQLite parameter of the
[PostgreSQL borrowed pool test](../../tests/integration/shared/infrastructure/test_postgresql.py).
The PostgreSQL case ran against a disposable PostgreSQL 18 instance. Six notebook
tests ran separately. All 14 profiles per interpreter completed BasedPyright with
zero errors, warnings or notes. Each original core installation rejected the
13 invalid calls in the initial fixture on their expected lines.

The runner checked the installed path, `py.typed` and absence of optional extras.
The producer used default SQLite, created observed and proposed models, ingested a
statement and received a missing-gateway diagnostic without calling a provider.
It submitted connected changes, compared an awaited page with an async stream,
previewed and recorded a decision, published and reopened the same release.
A second process received only the serialized bundle and a separately computed
digest in a fresh directory. It validated typed lookups without a persistence
runtime or new workspace files. The digest check tests integrity given a trusted
value. It does not authenticate a distributor.

The updated [import probe](../../development/public_api/isolation.py) started fresh
interpreters for the root, `DefinitionId` and `ModelKind`, `ClientConfiguration`,
the group comprising `ClientIntegrations`, `SourceReader`, `FormatParser`,
`OriginalStore`, `ArtifactStore`, `SemanticValidator` and `ModelGateway`, and a
separate group with `OntologyReasoner`, `ReasoningRequest`, `ReasoningResult`
and `reason_ontology`. The probe monitors process launches throughout import
and symbol resolution and checks for Java bridges alongside other optional modules.
The intersection with its runtime inventory was empty at each stage. The
inventory includes SQLite, aiosqlite, Psycopg, SQLAlchemy, provider, document,
ontology, matching, cloud and HTTP runtimes. SDK wrapper declarations may load.
[Stream tests](../../tests/integration/sdk/test_review_stream.py) observed no
transaction at creation or between yields and verified cleanup on early exit
and cancellation on both databases.

After the last example edit, the 41 manufacturing and contract tests passed again
on each interpreter. The offline notebook checks passed all six tests. Documentation passed all ten
tasks, including five browser tests. The packaged Python 3.13 tour independently
replayed the release on SQLite and PostgreSQL. Three manufacturing consumers
validated delivered artifacts. The scripted notebook resumed in a fresh kernel
with zero new provider attempts. The kernel emitted its default local TCP
encryption warning. The tour used public fixtures and simulated provider results.

## Failure and restoration evidence

[Compatibility controls](../../tests/unit/sdk/public_api/test_negative_controls.py)
use disposable sources. [Architecture controls](../../tests/unit/shared/architecture/test_import_boundaries.py)
use temporary application modules. Each negative check passed on valid inputs,
caught the specified change, then passed again with the original input.

| Control | Isolated change | Observation |
|---|---|---|
| N01 | Remove `Client` and its export | `missing export Client` |
| N02–03 | Rename `limit` and independently change its default | Each reported `Client.list_projects` |
| N04–05 | Add an export or a public method | Unclassified export or unexpected `Client.surprise` |
| N06–07 | Substitute a catalog transaction directly or inside a result tuple | `CatalogTransaction` or `ProjectInfo.id` identified the leak |
| N08–09 | Substitute `str` for a nominal ID or change the pending discriminator | `ProjectInfo.id` or `CaseStatus.PENDING` |
| N10–11 | Widen a selector overload or turn iteration into an awaitable | `Model.get_definition` or `Model.iter_review_cases` |
| N12–13 | Import infrastructure directly, via an alias, relative path, literal loader, local function or type guard | Each prohibited edge was reported |
| N14 | Load SQLite before the cold root probe | The unexpected runtime set contained `sqlite3` |
| N15 | Promote `Model.submit_changes` prematurely or omit its consumer | Missing implementation or missing installed consumer |
| N16 | Move `ProjectInfo` with its public binding intact | Passed on both the moved and restored declarations |
| N17 | Remove the reasoning owner or consumer, omit inspection, change a pack owner or substitute an exchange consumer | The verifier identified the affected planned field or journey |
| N18 | Promote a pack upgrade using project creation or a missing consumer | The verifier rejected both the borrowed and absent scenario |
| N19 | Add `java_home` to the host protocol or inject a simulated Java launch audit event into the import probe | The checks identified `OntologyReasoner.reason` and `subprocess.Popen` respectively |
| N20 | Change only the runtime revision default or add a private transaction to `Model.get_definition` | The verifier identified the implementation or the private type even with unchanged overloads |
| N21 | Reuse a planned scenario in another plan or an unrelated current task | The manifest identified the reserved name and both tasks |
| N22 | Omit a runner, use the wrong profile, leave a script unused, fail or skip a registered scenario | The source checks rejected incomplete registration. The installed runner propagated the failure or named the skipped scenario |

The original imports comprised one filesystem reader, three LinkML statements,
one RDF renderer and one ontology validator dependency. The
[dependency rules](../architecture/components-and-ownership.md#python-compatibility-boundary)
identify the existing `ReferencePack` value import and two detached bundle calls.
No application-to-infrastructure exception was added.

In the [promotion check](../../development/public_api/consumer_checks.py), a disposable
`catalog_demo` started as planned. Promotion of `Client.list_projects` with
`core.review` failed. The installed declaration and the already type-checked and
executed `core.projects` scenario passed together. The exercise changed no live
planned entry.

## Independent review and limits

An independent reviewer reproduced the initial inventory change, the architecture
counts and the material controls. The first review exposed missed nominal alias rebinding
and failed decoding of nested serialized tags. After correction, the reviewer
passed 107 focused tests with the one inapplicable SQLite case skipped. Additional
probes covered alias identity, defaults, generic bounds, uncalled consumers and
strict nested tag round trips. The reviewer accepted the boundary. The full
matrices above were run separately. That acceptance predates the amended journey
and import checks.

Fixed tags are derived in the typed API. Some strict wire decoders still need
to receive matching tags at runtime and may expose them through introspection.
Forged values are rejected. The checks cover the SDK's declaration patterns and
selected runtime journeys. They do not prove every possible dynamic Python call.
No live inference or package publication was performed. Adoption, final 1.x stability,
the broader G1 gate, human merge and release authority remain separate.

## Reproduction and fingerprints

For a provider-free check, run the focused tests and installed applications
without PostgreSQL or optional extras.

```sh
uv run --locked pytest tests/unit/sdk/public_api tests/unit/shared/architecture tests/unit/tooling/test_docs_reference.py
uv build --no-sources
for version in 3.13 3.14; do
  uv run --locked --no-sync python -m development.package_checks \
    --python "$version" --wheel dist/*.whl --source dist/*.tar.gz --core-only
done
```

For engine conformance, set `DOMAIN_KERNEL_TOUR_ROBOT_JAR` to the pinned JAR and
run `uv run --locked --extra ontology pytest tests/integration/modeling/interchange/test_ontology_reasoning.py`
on both interpreters.

Use the [contribution setup](../../CONTRIBUTING.md#maintaining-the-python-api)
and the [CI job definitions](../../.github/workflows/ci.yml). Provide a disposable
`DK_TEST_POSTGRES_DSN` for full runs. The local run used the pinned manufacturing
PDFs, provisioned Docling models and the verified ROBOT 1.9.11 JAR through
`DK_TEST_MANUFACTURING_ORIGINALS`, `DK_TEST_DOCLING_ARTIFACTS` and
`DOMAIN_KERNEL_TOUR_ROBOT_JAR`. The pinned RapidOCR import emits a syntax
warning in a third-party module. Only the affected Docling test filters it.

```sh
uv run --locked pytest tests/unit/sdk/public_api tests/unit/shared/architecture tests/unit/tooling/test_docs_reference.py
uv run --locked pre-commit run --all-files
for version in 3.13 3.14; do
  uv run --locked --python "$version" --extra ontology --extra linkml --extra documents \
    --extra discovery-workflow --extra matching --extra s3 --extra sharepoint --extra postgres \
    pytest -m "not notebook" --cov --cov-report=term-missing
done
uv build --no-sources
for version in 3.13 3.14; do
  uv run --locked --no-sync python -m development.package_checks \
    --python "$version" --wheel dist/*.whl --source dist/*.tar.gz
done
pnpm check:docs
pnpm check:notebook
```

The [packaged tour job](../../.github/workflows/ci.yml) supplies
`DOMAIN_KERNEL_TOUR_POSTGRES_DSN` for the database recipe. Build the archive
with `uv run --locked --no-sync python -m development.tour_distribution`, then
run `uv run --locked --no-sync python -m development.package_checks --python 3.13 --wheel dist/*.whl --tour dist/domain-kernel-tour-*.zip --resume`.

Two independent builds produced byte-identical distributions and tour archives.

| Input | SHA-256 |
|---|---|
| Wheel | `1e41edb26c89caae9190b1bcb71a04cfd51d5cf5f9896deafbf5702035b0bc6e` |
| Source distribution | `c159c2e20cb9cb14d2293ad10ae6efa8c17217ec2b720cd418adf1c30f5df667` |
| Tour archive | `873635351c6cc8f60df2fa4e3fb45defb3f9156c169609243cc49dbe6b6f60e5` |
| Initial working files excluding this report | `81bb2fe529cc3bd5daccd60b6d698e4a68cd1b9005ccf76746a542653db84b8b` |
| Follow-up working files excluding this report | `4421c184414c405166e1d8d7c1ce59f819c92aef4c6d03d9282081c7e83582ee` |
| Review corrections excluding this report | `74faa28d6a10fb3df673d65fda6ed469235bf5b1c57d02b9547a4f4da0e78589` |

To reconstruct a working file digest, run this at the corresponding revision
from the repository root with the local environment installed.

```sh
git ls-files --cached --others --exclude-standard -z | .venv/bin/python -B -c '
from hashlib import sha256
from pathlib import Path
import sys
digest = sha256()
for name in sorted(sys.stdin.buffer.read().split(b"\0")):
    if name and name != b"docs/evidence/dk1-001-public-api.md":
        digest.update(name + b"\0" + sha256(Path(name.decode()).read_bytes()).digest())
print(digest.hexdigest())
'
```
