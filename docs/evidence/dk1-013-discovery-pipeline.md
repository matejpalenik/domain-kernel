---
schema_version: 1
id: dk1-013-discovery-pipeline-2026-12-18
type: verification
created_at: "2026-12-18T20:13:04Z"
producer:
  skill: domain-kernel-testing
subject:
  work_id: DK1-013
  base_revision: f71f3b3b05d54f7cbe968f533d8c3edeb2a47404
  workspace_state: dirty
  change_reference: "sha256:c352cbd5d1d3233eea06327ee18094a1f0f2fdbbea3d1c525e0d7a855e16477a"
tags: [discovery, attribution, evidence, public-api]
references:
  - {kind: issue, ref: "https://github.com/matejpalenik/domain-kernel/issues/86"}
  - {kind: issue, ref: "https://github.com/matejpalenik/domain-kernel/issues/79"}
  - {kind: issue, ref: "https://github.com/matejpalenik/domain-kernel/issues/83"}
evidence:
  - {kind: contract, ref: docs/architecture/discovery-and-reconciliation.md}
  - {kind: contract, ref: docs/architecture/persistence-and-reliability.md}
  - {kind: consumer, ref: development/public_api/consumers/pipeline.py}
  - {kind: test, ref: tests/support/discovery/pipeline/conformance.py}
  - {kind: test, ref: tests/integration/discovery/test_proposal_pipeline.py}
  - {kind: test, ref: tests/unit/discovery/pipeline/test_inventory.py}
  - {kind: test, ref: tests/unit/shared/domain/test_attribution_selectors.py}
  - {kind: test, ref: tests/integration/sdk/test_database_compatibility.py}
  - {kind: inventory, ref: docs/evidence/dk1-013-discovery-pipeline/conformance.json}
---

# DK1-013 whole-pipeline proposal verification

[Issue #86](https://github.com/matejpalenik/domain-kernel/issues/86) covers
the detached contract through pre-admission validation. The assessment uses
the local changes on `feat/dk1-013-discovery-pipeline-contract` and the
base above. The initial fetch and clean checkout matched integrated main.
A final remote check found the same revision.
GitHub showed no issue comments or overlapping open pull requests. Native
dependencies agreed in both directions. Closed #79 and #83 block #86.
The direct successor is #107. No new dependency is required.

## Prerequisites and compatibility

- **DK1-010.** The independent checks recorded on `d9a4135` cover the
  implementation integrated via [#129](https://github.com/matejpalenik/domain-kernel/pull/129).
  The remaining change was the verification record. The current runs also
  exercise the reader, retention and sealed recovery tests.
- **DK1-006.** The independent acceptance recorded for
  [#128](https://github.com/matejpalenik/domain-kernel/pull/128) stopped at
  `1f7b09d`. The later fixes in `f04f5fa` and the integrated tree at
  `8fc1178` lacked an equivalent verdict. Two fresh, separate checks of
  the affected behavior on the current base confirmed the fixes and found
  additional stale selector bindings. Changes to key attributes, the owner
  of an attribute constraint, roles, flow endpoints or guards, and decision
  inputs could keep a prior assertion attached.
- **Correction.** The [selector](../../src/domain_kernel/shared/domain/value_objects/attribution_selector.py)
  now binds those dependencies. On the isolated base with only this file
  replaced (SHA-256 `5dd265e12a1e01283cdac9fe70ce791d866d0c6f4626d2bd37e45556a0ff4d37`),
  all seven independent SQLite review probes passed, plus 95 focused tests
  with 12 PostgreSQL skips. Independent acceptance moved from 19 passes and
  9 failures to 28 passes, including generated histories and an explicit
  11-step sequence (seed `790013`, independent test SHA-256
  `e00a4bc569c91ff2356a878877523162e8fb6485f6419af8250a283ea8776be5`).
  The separate owning subset passed 57
  with 11 PostgreSQL skips. The current [selector tests](../../tests/unit/shared/domain/test_attribution_selectors.py)
  preserve the new cases. These checks supplement the earlier verdict.
- **Workspace refusal.** Before the version checks changed, eight of nine
  older SQLite fixtures exposed incompatible selector bytes on read. Seven
  had approved definitions, one had a pending review case, and the control
  remained readable. A stale digest cannot certify the revised binding.
  Following the [workspace contract](../architecture/persistence-and-reliability.md),
  SQLite keeps WS-1 schema 15 and advances the ten affected record families
  to revision 2. PostgreSQL advances the shared schema to 16. The adapters
  refuse older declarations even on unaffected pre-release workspaces.
  Preserve originals, inspect copies with their producing SDK and establish
  assertions afresh. No in-place conversion or change to the publication
  wire contract is included.

## Design and verification map

The [contract](../architecture/discovery-and-reconciliation.md#whole-pipeline-proposals)
uses one typed operation and an SDK-owned, separate validation handle.
Reusing exact authored bodies preserves constructor checks and avoids
parallel models. Invocation-derived references allow forward declarations
without issuing durable IDs. The owner bounds and detaches the response,
checks issuance, closes the reader and retains the original result and
receipt separately after successful validation. A pure pass checks all
keys before resolving edges, accounts for questions and derives proposed
support. A failure identifies the first invalid position and yields no
subset. Current authority is checked again for replay.

Test names in the table refer to [pipeline unit tests](../../tests/unit/discovery/pipeline/),
the [live backend tests](../../tests/integration/discovery/test_proposal_pipeline.py)
and the [installed consumer](../../development/public_api/consumers/pipeline.py).
The [application policies](../../src/domain_kernel/discovery/application/policies/)
use the existing model, graph, support and evidence contracts.

| Requirement | Implementation | Section 8 checks and outcomes | Acceptance |
|---|---|---|---|
| REQ-01 | `DiscoveryPipeline`, `PipelineDescriptor` | `test_descriptor`, `test_boundaries`, consumer. Major 1, capabilities, all safety declarations and pre-call refusal | AC-01, AC-03 |
| REQ-02 | `DiscoveryInput`, `ProposalScope`, `ProposalInvocation` | `test_attempts_and_recovery`, consumer. Frozen scope, bounded reader, deadline, request and retry identity | AC-01, AC-04, AC-09 |
| REQ-03 | `ProposalBatch`, `DiscoveryAnswer`, `DiscoveryGap`, `ReportedUsage` | `test_batch`, `test_boundaries`, consumer. Complete and partial outcomes, clarification, voluntary measurements | AC-01, AC-02, AC-06 |
| REQ-04 | `DefinitionProposal`, `AuthoredContent`, `DefinitionBodyValidation`, `RecordCodec` | `test_inventory`, `test_conformance`. Closed union, discriminators, nested alternatives, per-kind construction, decoding and adverse controls | AC-02, AC-03, AC-07 |
| REQ-05 | `DiscoveryInput.local`, `member`, `ProposalMemberPolicy`, `ProposalContextPolicy` | `test_references`. Forward declarations, generated local IDs, aliases, exact pins, owner scope and permutations | AC-04, AC-09, AC-10 |
| REQ-06 | `ProposalAssertion`, `ProposalGroup`, `ProposalEvidencePolicy` | `test_conformance`, `test_references`, consumer. Names, terminology, independent assertions, qualifications, selectors and witness loss | AC-05, AC-09 |
| REQ-07 | `QuestionAccountingPolicy` | `test_batch`, `test_boundaries`, consumer. Bidirectional links, justified abstention, conflict, unfinished work and gaps | AC-06, AC-09 |
| REQ-08 | `ProposalSnapshotPolicy`, `ProposalPolicy` | `test_boundaries`, `test_batch`. Exact nested types, finite values, counts, limits, incompatible kinds, attempted authority and atomic refusal | AC-03, AC-07, AC-08, AC-10 |
| REQ-09 | `ProposalGraphPolicy`, `ShapeGraphValidationPolicy`, `ProposalMemberPolicy` | `test_references`, `test_attempts_and_recovery`. Recursive concepts and process cycles, illegal embedding, wrong owner, missing symbols, duplicate or stale pins, foreign tokens, ordered decision rules | AC-04, AC-08, AC-09, AC-10 |
| REQ-10 | `ProposalService`, `SealEvidenceService`, `ProposalEvidencePolicy` | Live recovery, record group, join, selected field and mutation tests. Revocation, mismatched receipt, range, role, lookup, sample-only restrictions and changed qualification | AC-05, AC-08, AC-09 |
| REQ-11 | `ProposalContextPolicy`, `ProposalConstraintPolicy`, `ProposalSchemaPolicy` | `test_boundaries`, `test_conformance`, `test_references`. Host closure and exact terms, inert text, JSON Schema and SHACL, unavailable parser, no retrieval or execution | AC-02, AC-07, AC-08 |
| REQ-12 | `ProposalValidationError.issue`, `ValidatedBatch`, `ProposalService` | `test_atomic_refusal`, `test_independent_mutation_observer`, `test_attempts_and_recovery`. Indexed refusal, closed partial response and fresh correction | AC-08, AC-09 |
| REQ-01–12 | Existing SDK, adapters, manifests and codecs | Full regression, installed public imports, distributions, notebook and documentation | AC-11 |

Revision 3 R1 (TD-02.R03) covers REQ-01–07 and 11, A1 covers AC-01–11
and V1 uses section 8. R2 (TD-02.R04) covers REQ-05–12, A2 covers
AC-02–11 and V2 uses section 8. Both belong to DK1-013, P06 and W3.
The checks address F01 and F05. G2 and G4 remain release gates.

## Conformance and replay

**Q05/A5 and Q12/A11.** The [shared inventory](../../tests/support/discovery/pipeline/conformance.py)
specifies each row independently of production traversal. Every row names
its edge positions, children, adverse replacement, refusal, support,
reviewed result, stale binding or pin failure and portable readback.
[Field coverage](../../tests/unit/discovery/pipeline/test_inventory.py)
also checks alternatives absent from the sample. The construction tests
exercise every owned selector and compare exact typed readback. A changed
qualification in a fresh proposal remains visible and differs from the
original. The same change under the original seal fails.

[Retained synthetic inputs and observations](dk1-013-discovery-pipeline/conformance.json)
include the policy text, actual SQLite issuance, scope and pins, key and
member inventories, canonical response, normalized bodies, citations,
receipt, sealed payload, unsupported obligations and eleven adverse bodies
with indexed diagnostics. Removing support from each row failed with
`incomplete_witness_group`. Each of the eleven qualification substitutions
failed with `correspondence_mismatch`. Profiling observed zero `uuid4` calls
during replay and refusals. The independent SQL observer allowed only
reads and transaction management on both backends. It covered a valid
batch and failures at the second item for a range, reference or attempted
acceptance. The separate installed check compared SQLite dumps.

**AV03.** Safe, unsafe, unknown and absent declarations are distinct.
Only an explicit safe declaration is positive. No value grants permission.
The live test shares one local ID and witness across two logical requests
and three transport attempts. A fresh invocation rejects the old witness.
Normal revocation allows the original result to be checked offline.
Cancellation, lost authority, missing or changed bytes, changed intent,
pins or qualification fail. The corrected invocation uses new identities.

The following repository-only check replays the synthetic fixture after
revocation. The fixture fixes the trusted receipt and current authority
for this test. Production owners must supply these independently. The
expected result has 11 proposals, 28 members, 11 support values and
reference digest `sha256:995250ef3ff89b7d2ac614eb617044de8ee1208f3a4ff59aec62083b982ad3bb`.

```sh
uv run --locked --no-sync python - <<'PY'
import json
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

import domain_kernel as dk
from domain_kernel.discovery.application.results.captured_proposals import CapturedProposals
from domain_kernel.discovery.application.services.proposal_service import ProposalService
from domain_kernel.discovery.application.value_objects.proposal_authority import ProposalAuthority
from domain_kernel.discovery.domain.value_objects.evidence_receipt import EvidenceReceipt
from domain_kernel.shared.canonical_json import CanonicalJson
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.json_value import JsonValue
from tests.support.discovery.pipeline.conformance import inventory

source = Path("docs/evidence/dk1-013-discovery-pipeline/conformance.json").read_bytes()
assert (
    sha256(source).hexdigest() == "ee18ca45e166ff31461418ae97c81c8c3d2a908c85dca9df1a87752065345bca"
)
record = json.loads(s=source)


def restore[T](*, item: JsonValue, expected: type[T]) -> T:
    return RecordCodec.decode(
        content=CanonicalJson.encode(value={"version": 1, "record": item}),
        expected=expected,
        root_type=expected,
    )


scope, rows = inventory()
receipt = restore(item=record["receipt"], expected=EvidenceReceipt)
headers = record["scope"]["fields"]["manifest"]["fields"]["captures"]
manifest = replace(
    scope.manifest,
    run_id=receipt.context.run_id,
    invocation_id=receipt.invocation_id,
    digest=receipt.manifest,
    captures=tuple(restore(item=h, expected=dk.EvidenceCapture) for h in headers),
)
batch = RecordCodec.decode(
    content=CanonicalJson.encode(value=record["batch"]), expected=dk.ProposalBatch
)
result = ProposalService.revalidate(
    scope=replace(scope, manifest=manifest),
    captured=CapturedProposals(
        batch=batch,
        payload=CanonicalJson.encode(value=record["sealed"]),
        evidence=tuple(restore(item=e, expected=dk.Evidence) for e in record["citations"]),
    ),
    receipt=receipt,
    authority=ProposalAuthority(current=receipt.context, authorized=True, cancelled=False),
)
assert len(result.members) == 28 and len(result.support) == 11
assert result.reference_digest.value == record["reference_digest"]
assert [item.key for item in result.batch.proposals] == [row.key for row in rows]
print(
    len(result.batch.proposals), len(result.members), len(result.support), result.reference_digest
)
PY
```

## Independent decisions

Tests first exposed the missing public contract and validator. Further
red runs exposed 16 boundary failures, 12 compatibility failures, 21
review regressions, six record cases and three final failures. Each set
was rerun after its correction. The first complete regression runs also
exposed a fixture that tried to corrupt a SQLite family by writing its new
valid version. The test now uses an unsupported revision.

| Implementation SHA-256 | Independent findings and resulting action |
|---|---|
| `b4ad8b0cdfeba7355fbc8c00f52e2f2e4102561a0621b7038643eee59fd68957` | Blocked. Corrected owner-scoped child IDs, ambiguous pin revisions, guard symbols, process inputs, ontology value-set coverage, text and JSON profile checks, optional field restrictions and record or lookup support. |
| `cd0589e4e86deecfabf7e05230ef93ba12464c7738296403420fd55e27b54b0f` | Blocked. A lookup-only alternative could establish support. A missing SHACL parser could be reported as unsafe input. Added refusal and unavailable-parser controls. |
| `c352cbd5d1d3233eea06327ee18094a1f0f2fdbbea3d1c525e0d7a855e16477a` | Both checks passed on the same corrected content. The new evidence record and sample are excluded from this fingerprint. |

- **Independent engineering review passed.** On Python 3.13.12, 231 tests
  passed and 26 PostgreSQL cases were deselected. The reviewer reran five
  independent probes and four lookup controls, checked the diff, and
  compared 919 Python and typing files in both artifacts. The reviewer
  did not run the installation matrix.
- **Independent acceptance passed AC-01 through AC-11.** The reviewer
  compared all 978 installed package files against source and the wheel,
  typed the standalone consumer with zero diagnostics, ran 377 targeted
  tests with 54 PostgreSQL cases deselected and passed seven additional
  SQLite record cases. Cases included 36 generated examples, 24 seeded
  permutations, four controls per kind, three limits, 12 language cases,
  conflicting pins in both orders, guard ownership and all dispositions.
  The core-only environment refused the unavailable SHACL parser with
  `unsupported_constraint_profile`. With RDFLib the same obligation
  remained unqualified. Two valid and 13 refused submissions, 16 replay
  refusals, four attempts across three requests and four receipt mixups
  preserved reader lifetime and authority boundaries.

These counts describe overlapping samples. The PostgreSQL results below
come from the implementation verification run. No CI result substitutes
for either independent verdict.

## Verification results

The initial SDK pass excluded the six notebook tests. Its nine skips per
interpreter included six cases requiring external fixtures. All six passed
in a separate offline run against the same implementation. The other three
are SQLite parameters for PostgreSQL-only workspace and pool tests. All
three PostgreSQL counterparts passed.

| SDK measure | Python 3.13.12 | Python 3.14.3 |
|---|---:|---:|
| Initial SDK pass | 1,403 passed | 1,403 passed |
| Additional asset cases | 6 passed | 6 passed |
| Distinct SDK cases after both runs | 1,409 passed, 3 inapplicable | 1,409 passed, 3 inapplicable |
| Initial statement and branch coverage | 87.7978% | 87.7060% |
| Statements covered after both runs | 31,960 / 34,872 | 31,893 / 34,840 |
| Branches covered after both runs | 6,364 / 8,612 | 6,363 / 8,612 |
| Combined coverage | 88.1336% | 88.0420% |

Coverage combines the SDK and six successful asset runs per interpreter
using `coverage.CoverageData.update`. Failed setup attempts, notebook,
package, independent and focused reruns are excluded. The asset cases
exercise a scanned PDF, the two pinned manufacturing originals and four
ROBOT cases. The following counts overlap the SDK runs.

- **Focused checks.** Seed `860013` passed 135 cases per interpreter.
  These include 99 pipeline unit tests and 18 live cases each on file-backed
  SQLite and PostgreSQL. The full runs include 72 evidence reader cases
  (36 per backend), 48 workspace compatibility tests and 128 public API
  tests per interpreter.
- **Distributions.** All 14 installation profiles per interpreter passed
  with zero BasedPyright errors, warnings or notes. Wheel and source
  installations each verified 519 exports and executed `pipeline.evidence`
  and `pipeline.propose` with only core dependencies. The procurement
  strategy read authorized text and proposed a keyed order, supplier,
  forward relationship, descriptive rule and manual criterion, with a
  disposition and unresolved question. Optional and combined profiles ran
  226 passing test executions per interpreter. Six inapplicable SQLite
  parameters repeat the three PostgreSQL-only checks across two profiles.
- **Repository checks.** Frozen pnpm install, `uv lock --check`, Ruff lint
  and formatting (1,301 files), strict BasedPyright (zero diagnostics) and
  all 12 pre-commit hooks passed. An earlier concurrent hook run timed out
  in an existing five-second benchmark fixture. The full rerun passed
  unchanged. Notebook validation and all six tests passed. All ten
  documentation tasks passed, including 13 Node tests and six browser checks.

## PR #130 review corrections

The full results above apply to [0254186](https://github.com/matejpalenik/domain-kernel/commit/025418616ffd5545960af7da42041a5b36fc0eff).
For the first [review corrections](https://github.com/matejpalenik/domain-kernel/pull/130),
run the fingerprint calculation below at [17ba4b6](https://github.com/matejpalenik/domain-kernel/commit/17ba4b6f14b1f706fed98fc2af38291bd176e36d) with
`base = "025418616ffd5545960af7da42041a5b36fc0eff"`. The two production files
and their integration tests give SHA-256
`1b16d5f9c1aad021f9098e39c37dc8f42f643aeef319e6521a9481ec2eb9f2a6`.

- `test_shacl_validation_yields_and_drains` holds the parser open while the
  event loop checks reader revocation. Repeated cancellation waits for the
  worker to finish and leaves both capture and receipt unset. Successful
  validation retains the unqualified SHACL obligation.
- `test_sampled_parent_with_documented_restrictions` checks that sampled
  concepts and structured values can rely on separate policy evidence for
  required fields and keys. Uncovered restrictions, sample-only keys and
  stale selectors still fail.

The first 20 cases reproduced 12 failures before the corrections. The
final suite includes two more cases for a sibling with a collection bound.
All 294 tests below passed on each of Python 3.13.12 and 3.14.3, including
11 new cases each on file-backed SQLite and PostgreSQL 18.6. Use the
environments and disposable database described below for each interpreter.

```sh
uv run --locked --no-sync pytest --hypothesis-seed=860013 \
  tests/unit/discovery/pipeline tests/integration/discovery/test_proposal_pipeline.py \
  tests/integration/discovery/evidence_reader tests/unit/shared/domain/test_attribution_selectors.py \
  tests/unit/shared/domain/test_definition_support.py tests/integration/modeling/test_definition_support.py \
  tests/integration/review/test_discovery_support.py tests/integration/review/test_reviewed_attribution.py
```

Independent engineering review found no remaining issue and passed all
11 new SQLite cases. Separate acceptance compared the same implementation
against `0254186` on SQLite. With a real RDFLib subprocess the event loop
ran callbacks during parsing only on the corrected version. Timeout and
repeated cancellation both propagated after cleanup. Two separately
documented examples passed, eight incomplete or sample-only controls
failed and both stale selectors produced `stale_support_target`.

All 12 pre-commit hooks passed after rerunning with this record held
steady. The retained eleven-kind sample reproduced its reference digest.
Both rebuilt distributions matched all 978 package files. Running the
package checks below with `--core-only` on both interpreters verified 519
exports and both installed pipeline examples with zero typing diagnostics.

## Record joins, vocabulary triggers, relationship bounds and capture

For the second set of [PR #130](https://github.com/matejpalenik/domain-kernel/pull/130)
corrections, use `base = "17ba4b6f14b1f706fed98fc2af38291bd176e36d"`.
The five production files, three test files and updated
[discovery contract](../architecture/discovery-and-reconciliation.md)
give SHA-256 `1afa3e8c8edfaa427ff34610114bee90e045c2204267f581a1678bd6ae5a103f`.

- `test_canonical_record_join` compares the two occurrences of 02:30 in
  Prague on 25 October 2026. A join across the two instants fails with
  `record_join`. The same instant in UTC passes validation and serialized
  replay. Boolean and integer keys differ, as do the two signed zeros.
- `test_vocabulary_trigger` checks local, aliased, reference-pack and
  pinned vocabularies. A closed set containing `issued` rejects `isssued`
  and `Issued`. An open set accepts new strings. A local declaration
  cannot shadow the vocabulary of a pinned focus.
- `test_independently_supported_bounds` accepts a sampled link with four
  documented bounds. A missing, sample-only or stale exception fails.
  A lookup alone cannot support the link.
- `test_validation_yields_and_drains` extends the earlier SHACL test to
  hold the initial snapshot open and observe batch encoding off the event
  loop. Live reads are already revoked. On SQLite a queued callback ran
  after 0.061 ms while validation of 200 concepts with 20 fields each
  (2,508,466 bytes) took 809 ms. These are observations from one run.
- `test_cancelled_validation_drains_reader_cleanup` covers the interrupted
  resolver cleanup found in independent review and acceptance. Validation
  and the page caller share one cancellation request. The resolver can
  clear cancellation and still release its resources. Nothing is captured.

On each of Python 3.13.12 and 3.14.3, the command in the previous section
passed 353 tests, including 59 new cases. The following command passed
156 more tests without overlap, for 509 per interpreter with no skips.
Use file-backed SQLite, PostgreSQL 18.6 and the local document assets
described below.

```sh
uv run --locked --no-sync pytest --hypothesis-seed=860013 \
  tests/integration/discovery --ignore=tests/integration/discovery/evidence_reader \
  --ignore=tests/integration/discovery/test_proposal_pipeline.py \
  tests/integration/modeling/test_published_dependencies.py \
  tests/integration/modeling/test_reference_pack_selection.py \
  tests/unit/shared/domain/test_record_encoding.py tests/unit/discovery/evidence_reader
```

Independent engineering review on Python 3.13.12 and SQLite passed
206 focused tests and 51 additional controls. The original cleanup
reproducer passed and review found no remaining issue. Separate
acceptance ran 44 SQLite controls twice on the same interpreter.
All passed both times. On `17ba4b6` the same controls produced 25 failures
and 19 passes. The controls covered seven joins, 18 vocabulary cases, ten
relationship cases and nine worker and cleanup cases.

Ruff checked 1,302 files and strict BasedPyright reported zero diagnostics.
All 12 pre-commit hooks passed. The 855 fast tests overlap the cases above.
The retained eleven-kind sample reproduced its digest. Both distributions
matched 978 package files. On each interpreter the wheel and source
installation checks with `--core-only` verified 519 exports, both pipeline
examples and zero typing diagnostics. The earlier full coverage and
notebook results remain specific to `0254186`.

## Reproduction

The change fingerprint includes tracked edits, removals and untracked
source, tests, manifests and architecture at the recorded base. Excluding
`docs/evidence/` avoids self-reference. Disabling rename detection keeps
both paths of each move in the calculation. Run from the repository root
at `0254186` for the original result. For each set of corrections, use
its own checkout and substitute the corresponding base shown above.

```sh
uv run --locked --no-sync python - <<'PY'
from hashlib import sha256
from pathlib import Path
from subprocess import check_output

base = "f71f3b3b05d54f7cbe968f533d8c3edeb2a47404"
changed = check_output(["git", "diff", "--no-renames", "--name-only", base], text=True)
added = check_output(["git", "ls-files", "--others", "--exclude-standard"], text=True)
result = sha256()
for path in sorted(set(changed.splitlines()) | set(added.splitlines())):
    if path.startswith("docs/evidence/"):
        continue
    file = Path(path)
    body = sha256(file.read_bytes()).digest() if file.is_file() else b"deleted"
    result.update(path.encode() + b"\0" + body)
print(result.hexdigest())
PY
```

Use the [locked toolchain](../../CONTRIBUTING.md) and a disposable
`DK_TEST_POSTGRES_DSN`. The backend runs used PostgreSQL 18.6 on a private
Unix socket with a separate schema per case. SQLite was 3.50.4 on
Python 3.13.12 and 3.51.2 on Python 3.14.3. No protected evaluation inputs,
remote inference or live provider credentials were required.

Use the [CI recipe](../../.github/workflows/ci.yml) for
`DOMAIN_KERNEL_TOUR_ROBOT_JAR` (ROBOT 1.9.11, SHA-256
`53cd275c8e4c0dad1fc2c1c34174876795cd7d6b6926e1444adcbb0cb3c7ab26`)
and `DK_TEST_MANUFACTURING_ORIGINALS`. Set `JAVA_HOME` to the actual JDK
directory. The isolated engine could not start through a version manager
shim. The corrected run used Temurin 25.0.2. Set `DK_TEST_DOCLING_ARTIFACTS`
to the [local layout, TableFormer and English OCR assets](../../examples/notebooks/README.md#document-parser-resources).
The 23 files outside `.cache` had digest
`4f4d2746379ed89f3ca01effb1a5f31c78b362a5a55ae043efba9d309451adc1`
using the same sorted path and binary digest calculation relative to the
models directory. Use the assets throughout to include all six additional
tests in the first pass.

```sh
pnpm install --frozen-lockfile
uv lock --check
pnpm python:prepare
uv run --locked --no-sync ruff check .
uv run --locked --no-sync ruff format --check .
uv run --locked --no-sync --group notebook --extra ontology --extra s3 \
  --extra sharepoint --extra documents basedpyright
UV_NO_SYNC=1 uv run --locked --no-sync pre-commit run --all-files
UV_OFFLINE=1 pnpm notebook:check
UV_PROJECT_ENVIRONMENT="$PWD/local/dk1-013/docs-env" UV_PYTHON=3.13 UV_OFFLINE=1 \
  pnpm check:docs --force --env-mode=loose

export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
for version in 3.13 3.14
do
  (
    if [ "$version" = "3.14" ]
    then
      export UV_PROJECT_ENVIRONMENT="$PWD/local/dk1-013/py314"
      uv sync --locked --python 3.14 --extra ontology --extra linkml --extra documents \
        --extra discovery-workflow --extra matching --extra s3 --extra sharepoint --extra postgres
    fi
    uv run --locked --no-sync --python "$version" pytest --hypothesis-seed=860013 \
      tests/unit/discovery/pipeline tests/integration/discovery/test_proposal_pipeline.py
    COVERAGE_FILE="$PWD/local/dk1-013/coverage-$version" \
      uv run --locked --no-sync --python "$version" pytest -m 'not notebook' \
        -v -rs --tb=short --cov --cov-report=term-missing
  )
done
```

Build from a clean export of the assessed files. This run copied regular
files from `git ls-files -co --exclude-standard` with the two removed
paths omitted. It compared all 978 package files in each archive against
`src/domain_kernel`, including `py.typed`. The archive hashes identify this
build. Use a fresh output directory for another build.

```sh
export_dir="$(mktemp -d)"
export export_dir
uv run --locked --no-sync python - <<'PY'
import os
from pathlib import Path
from shutil import copy2
from subprocess import check_output

root = Path(os.environ["export_dir"])
for entry in check_output(["git", "ls-files", "-co", "--exclude-standard", "-z"]).split(b"\0"):
    if entry and (path := Path(os.fsdecode(entry))).is_file():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        copy2(src=path, dst=root / path)
PY
out="$PWD/local/dk1-013/distributions"
uv build --no-sources --out-dir "$out" "$export_dir"
for version in 3.13 3.14
do
  uv run --locked --no-sync python -m development.package_checks --python "$version" \
    --wheel "$out"/*.whl --source "$out"/*.tar.gz
done
```

| Artifact | SHA-256 |
|---|---|
| Wheel | `b6ee68b06d9d21e7df815fba5e6a21742e520fb722b29ff778f6e230522c9f64` |
| Source distribution | `0d16d5edf7f6e9ef997758dfc1a1350ab15e6bb1e6606a785ac614f9b2c14291` |

## Remaining ownership

The public package root gains 24 names. The controlled owner supplies the
authorized request and validation handle. Existing `Model.discover` routing
is unchanged. Validation establishes structural integrity. Reviewers decide
semantic support. An in-process protocol provides no sandbox for Python.

- #84 owns effective attempt and provider identity. #85 owns retry policy
  and uncertain effects. #87 owns strategy selection, integrated routing,
  continuation authority and admission.
- #107 owns durable identity allocation, reference rewriting, stale mapping
  and pin checks during review, and rich reconciliation.
- #92 supplies the specialist extractor. #99 and #100 own separate candidate
  and independent reviewed publication, portable readback and reopen checks.

These later checks remain expectations in the inventory. This evidence
covers neither extractor quality nor release qualification.
