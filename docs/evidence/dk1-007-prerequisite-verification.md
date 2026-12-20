---
schema_version: 1
id: dk1-007-prerequisite-verification-7019ca3
type: verification
created_at: "2026-12-19T18:54:34Z"
producer:
  skill: application-verification
subject:
  work_id: DK1-007
  base_revision: 7019ca3972b8815cf80d6cb3967169827a9aa7ff
  workspace_state: clean
tags: [sqlite, persistence, independent-acceptance, attribution, review, discovery]
references:
  - {kind: issue, ref: "https://github.com/matejpalenik/domain-kernel/issues/80"}
  - {kind: issue, ref: "https://github.com/matejpalenik/domain-kernel/issues/77"}
  - {kind: issue, ref: "https://github.com/matejpalenik/domain-kernel/issues/79"}
  - {kind: pull-request, ref: "https://github.com/matejpalenik/domain-kernel/pull/131"}
  - {kind: record, ref: docs/evidence/dk1-004-workspace-acceptance.md}
  - {kind: record, ref: docs/evidence/dk1-004-workspace-integrity.md}
  - {kind: record, ref: docs/evidence/dk1-013-discovery-pipeline.md}
evidence:
  - {kind: contract, ref: docs/architecture/persistence-and-reliability.md}
  - {kind: test, ref: tests/integration/sdk/test_workspace_record_identity.py}
  - {kind: test, ref: tests/integration/sdk/test_sqlite_workspace_safety.py}
  - {kind: test, ref: tests/integration/discovery/test_checkpoint_integrity.py}
  - {kind: test, ref: tests/integration/discovery/test_proposal_extraction.py}
  - {kind: test, ref: tests/integration/review/test_coordinated_review.py}
  - {kind: test, ref: tests/unit/shared/domain/test_attribution_selectors.py}
---

# DK1-007 prerequisite verification on integrated main

**DK1-007 is BLOCKED.** Independent engineering review and separate acceptance
both returned **FAIL** for [#77](https://github.com/matejpalenik/domain-kernel/issues/77).
A database can report ready while the audit credits a different reviewer
or a keyed retry returns another extraction's proposals. The SDK allowed
an unrelated project write in each affected workspace.
The [#79](https://github.com/matejpalenik/domain-kernel/issues/79) selector,
support and format checks passed.

These results apply to the existing SDK before implementation of
[#80](https://github.com/matejpalenik/domain-kernel/issues/80). All
interventions used disposable files and controlled inputs. The tests
establish how the SDK handles inconsistent records. They do not show that
ordinary SDK use creates those inconsistencies.

## Revision and historical evidence

The initial clean checkout, fetched `origin/main` and `FETCH_HEAD` agreed
on [7019ca3972b8815cf80d6cb3967169827a9aa7ff](https://github.com/matejpalenik/domain-kernel/commit/7019ca3972b8815cf80d6cb3967169827a9aa7ff).
Its source tree was `f98ecec24376c0e632e2a5622988d58f1909ce50` and its tests
tree was `a57d896011a9dc348cdd829bed6ebb194909f333`. The squash and
[PR #131](https://github.com/matejpalenik/domain-kernel/pull/131) head
`9f91e91c170485abd11074f35fcfa563868add93` had the same tree,
`fb11e4c12a0c6318a978069a8cf4d91d81fa2a16`. The direct comparison with
the accepted tree covers 15 source files, seven test files, two documents
and one workflow.

```sh
git rev-parse HEAD origin/main FETCH_HEAD 'HEAD^{tree}' HEAD:src HEAD:tests
git diff --exit-code 9f91e91c170485abd11074f35fcfa563868add93 HEAD
git diff e76c8d37ec52acd4306244d2b5c9fe8115ce931a HEAD
```

GitHub showed both closed prerequisites in both directions. The direct
successors were #82 and #107. The issue included the Q02/A2 amendment and
the Q15 correction. There were no comments on #77, #79 or #80, no PR #131
discussion or submitted reviews, and no open PRs at the check.

| PR history in order | Scope of verification |
|---|---|
| `e81772c`, `eb13c4e`, `c2d0120`, `5ca2ffd`, `e76c8d3` | Recovery, catalog, record and operation identity, then discovery ownership. The [original implementation](dk1-004-workspace-compatibility.md), [failure at c13ce4a](dk1-004-workspace-acceptance.md) and [correction at e76c8d3](dk1-004-workspace-integrity.md) retain their separate verdicts. |
| `41a681f`, `42eecbd`, `da0c28a`, `42e1f53`, `ca7071f` | Record of the earlier pass, decision audit effects, ingestion receipt ownership, extraction intent and source checkpoints. |
| `2be54b6`, `edb5a0d`, `bfa5cdc`, `a8b8024`, `9f91e91` | Documentation, CI time allowance, exact preparation bytes, proposal batches, ordered review receipts, v23 pairing, concurrent journal removal and the final CI allowance. |

The earlier **313 passes** remain evidence for the tested build and
inputs. The catalog layout, historical recovery procedure, unmodified
family readers and their retained fixtures did not change. The new
checks cover the affected paths below. No aggregate count combines
the historical controls with these runs.

## Independent outcomes on 7019ca3

**Engineering review failed.** The reviewer reproduced inconsistent
audit ownership, a changed review receipt, missing coordinated history
and operation ownership, a different prompt, a different batch of
proposals and a source alignment used in place of consolidation.

**Acceptance failed.** Eight file-backed cases compared original SDK
results with the observations of two warmed clients and a fresh client.
Four controls passed. Replacing the complete draft, batch or receipt,
or exchanging only decision digests, gave `database_record` and preserved
files on refusal. Four cases failed, identified below as **A**. A separate
repeat produced the same result log. In the extended run all 12 inspections
and 12 initialization calls on the four damaged inputs accepted them.
The files remained unchanged until an unrelated write committed in each
workspace. Independent SQL and a fourth SDK client confirmed those writes.

### Counterexamples

Every row below produced `database_ready` and allowed an unrelated write.
**E** indicates an engineering reproduction. **A** indicates a failed
independent acceptance case. The local repetitions are reported separately.

| Input intervention | Public result on the affected workspace | Origin |
|---|---|---|
| Exchange two unchanged `(identity, content_hash)` pairs in `dk_audit_effect` for successful decisions by different people in the same model. Keep the case effects in place. | Audit names the other reviewer and reason. Decision history still identifies the original reviewer and reason. | E, A |
| Change only `ReviewReceipt.workspace_revision` to that of a later approval. | The original key returns revision 2 instead of 1. In a separate coordinated plan it returns 3 instead of 2. | E, A |
| Remove one `dk_decision` member of an approved plan. | Member history is empty. The parent and its replayed receipt still list every member. | E |
| Remove only the parent's completed `decide_review` operation. | The identical request raises `StaleStateError` despite the retained decision. No compatibility diagnostic identifies the missing owner. | E |
| Copy only the proposals from a different standalone extraction into an inline draft. Use the same model and source revision but different instructions. | Retry returns the target draft ID and prompt with the other definition and a conflicting proposal fingerprint. | A |
| Repeat for the proposal tuple inside a batch, keeping the correct draft ID and ordinal. | Retry returns the other extraction's proposals. No gateway call occurs on replay. | E, A |
| Copy a different extraction's prompt to both the reservation and completed draft. Keep the request and processing fingerprint unchanged. | An identical retry returns the original ID with the other instructions. Changing the draft alone was refused. | E |
| For a completed single-source v23 run, align its source draft separately. Select that draft and alignment on the run instead of its consolidated pair. | Get, list and retry return the source pair. The original alignment has one case and the replacement has none. Both pairs belong to this run. | E |

SQLite integrity and foreign-key checks passed after each intervention.
The clients used current SDK-created results, including the `@1` operation
format. These cases do not depend on ambiguity in older untagged results.
No test regenerated an operation binding or decision audit digest.

### What the checks miss

1. [DecisionAudit](../../src/domain_kernel/review/infrastructure/decision_audit.py#L32-L68)
   indexes scoped decision IDs and digests. It discards the event that
   owns each effect. Check the actor, reason, time and inspected case or
   coordinated parent together with the digest. The
   [audit contract](../architecture/persistence-and-reliability.md#durable-action-audit)
   requires attributable history.
2. [Receipt validation](../../src/domain_kernel/shared/infrastructure/persistence/record_key.py#L260-L283)
   checks the case successor and ordered member IDs. The
   [operation result](../../src/domain_kernel/review/application/coordinated_review.py#L847-L877)
   identifies the decision. Neither binds the workspace revision in the
   [original receipt](../architecture/review-and-publication.md#record-the-review-decision).
   Preserve a verifiable commitment to the entire returned effect.
3. [OutcomeLinks](../../src/domain_kernel/shared/infrastructure/persistence/outcome_links.py#L330-L375)
   starts with existing decisions and completed requests. Require the
   reverse links too. Each parent needs its operation and each ordered
   member needs its own decision, case and matching parent. Account for
   cases explicitly released without a decision.
4. [Proposal checks](../../src/domain_kernel/discovery/domain/snapshots/extraction_intent.py#L32-L42)
   check model and cited revisions. The
   [draft mapper](../../src/domain_kernel/discovery/infrastructure/persistence/mappers/extraction_draft_mapper.py#L38-L56)
   compares the header with its reservation. Check nested provenance
   against its actual extraction and check the returned capture against
   the [original request](../../src/domain_kernel/discovery/application/services/extract_proposals_service.py#L234-L259).
   Preserve the [effective instructions](../architecture/discovery-and-reconciliation.md#preserve-the-effective-instructions).
5. [Run output checks](../../src/domain_kernel/discovery/infrastructure/persistence/run_links.py#L198-L241)
   establish that the draft and alignment agree. Require the result of
   the [consolidation operation](../../src/domain_kernel/discovery/application/services/run_discovery_service.py#L648-L693)
   for the actual ordered inputs and prior work. Keep legitimate source
   checkpoints and inherited continuations readable.

## Decision by obligation

| #77 obligations | Result and supporting observation |
|---|---|
| REQ-01, REQ-02 · AC-01, AC-09 | PASS for manifest, declared generations and closed decoding. The receipt now uses decision content as peer data. No family version or table changed in the direct comparison. |
| REQ-03 · AC-02, AC-07 | FAIL for readiness of inconsistent inputs. Inspection itself preserved the observed files. |
| REQ-04 · AC-03, AC-04, AC-07 | FAIL for affected public reads and retries. The obsolete option and malformed or unsupported record controls still refuse incompatible input. |
| REQ-05, REQ-07 · AC-04, AC-06, AC-07 | FAIL for initialization and writes on damaged existing files. Eligible explicit setup and the covered transaction-entry checks passed. |
| REQ-06 · AC-05 | PASS for the controlled concurrent initialization and journal checks below. |
| REQ-08 · AC-08, AC-09 | The earlier reader exercise and recovery procedure remain applicable. No historical export was repeated. |
| REQ-01–08 · AC-10 | Two original test failures passed on rerun. The maintained checks do not cover all eight counterexamples. |

The discovery failures block the original observation and retained scope
requirements in #80 (TD-01.R03, REQ-01–05 and REQ-09). The review failures
block reliable attribution, decision binding, replay and coordinated
history (TD-01.R04, REQ-06–09). No #80 requirement or acceptance criterion
has an implementation verdict here.

## Controls that passed

- Independent clients synchronized at `BEGIN IMMEDIATE` for default and
  explicit setup. One initializer created 33 application tables. The
  reopened database had application ID `0x444B5753`, schema 15, two explicit
  indexes, 25 WS-1 declarations and the original project ID.
- Independent acceptance held a descriptor for a live 37,448-byte journal
  across a real SQLite commit. Its link count fell from one to zero.
  Supplying that observation to the lookup triggered a fresh check and
  preserved both projects. A separate local experiment paused the SDK
  writer after inserting a project. It resumed the commit during the
  reader's journal lookup and supplied the descriptor's actual post-commit
  stat. Three default and three explicit trials per interpreter all
  succeeded. A third client and read-only SQL verified both projects, one
  database file, integrity and foreign keys. These are controlled schedules.
- The [journal tests](../../tests/integration/sdk/test_sqlite_workspace_safety.py)
  include absent, hard-linked and still ambiguous replacements. The
  [transaction checks](../../tests/integration/shared/infrastructure/test_sqlite_schema.py)
  change metadata between preparation and entry. The
  [publication check](../../tests/integration/modeling/test_publication.py#L172-L207)
  refuses an equal instant with different serialized preparation bytes.
  The original preparation publishes and replays successfully.
- Additional refusal controls include a reordered receipt, a missing
  parent decision, an invalid audit digest and inconsistent extraction
  headers. The observed database bytes and file inventories survived the
  refused operations.

## Reviewed attribution prerequisite

**PASS for integrated compatibility.** The
[selector](../../src/domain_kernel/shared/domain/value_objects/attribution_selector.py)
has SHA-256 `5dd265e12a1e01283cdac9fe70ce791d866d0c6f4626d2bd37e45556a0ff4d37`.
It matches the [#86 prerequisite correction](dk1-013-discovery-pipeline.md#prerequisites-and-compatibility).
The seven independent probes and 28 acceptance cases there remain historical
evidence for the same selector. The
[support values](../../src/domain_kernel/shared/domain/value_objects/definition_support.py)
and [inventory checks](../../src/domain_kernel/shared/domain/validators/definition_support_validation.py)
have no diff from `8fc1178`.

The [manifest](../../src/domain_kernel/shared/infrastructure/persistence/workspace_format.py)
has SHA-256 `7b09038e2a01d52ce7717ea07eef372c40d31c4f3def6471b82c509552db7e6b`.
All ten [selector-bearing families](../architecture/persistence-and-reliability.md#reviewed-attribution-in-ws-1)
and the two evidence capture families retain revision 2. Thirteen families,
including `review_receipt`, retain revision 1. Experimental PostgreSQL retains
schema 16. The review failures above limit the reliability of the underlying
history even with correct attribution selectors.

## Regression results and limits

These are separate, overlapping runs on the integrated revision.
The [commands](#regression-commands) identify the selections.

| Run | Outcome |
|---|---|
| Independent engineering, Python 3.13 | 251 passed, 10 PostgreSQL variants deselected. |
| Independent acceptance, Python 3.13 | 254 passed, 10 PostgreSQL variants deselected. The four failed acceptance controls above were additional cases. |
| Local, Python 3.13 | 406 passed, 2 failed, 3 skipped out of 411. All 44 PostgreSQL cases passed. The skips were SQLite parameters for PostgreSQL schema and pool tests. |
| Local, Python 3.14 | 83 passed and one ontology case skipped. The omitted case passed with the locked extra. |
| #79 subset of the local runs | All 65 support and attribution cases passed on each interpreter, including 11 PostgreSQL cases. This includes the separate ontology check on 3.14. |
| Pre-commit on the tracked baseline | All 12 hooks passed. Ruff lint passed and 1,323 files matched the format. BasedPyright reported zero diagnostics. The unit selection passed 856 tests with 831 deselected. Documentation formatting and lint passed. |

The six competing [SQLite requests](../../tests/integration/shared/infrastructure/test_idempotency.py#L41-L65)
encountered a locked database during schema preparation. Pytest also
reported an unhandled finalizer warning during the
[foreign checkpoint case](../../tests/integration/discovery/test_checkpoint_integrity.py#L49-L128).
SQLAlchemy reported a connection that had not returned to its pool.
The warning does not identify which test opened that connection.
Both tests passed together on each Python version. Both complete modules
also passed on 3.13 (25 tests). The seed, timeouts and warning policy
were unchanged. The cause of the intermittent failures remains open.
Neither failure is needed to reproduce the eight deterministic results.

The PostgreSQL run exercised the supported experimental adapter paths.
The new inconsistencies were tested on file-backed SQLite only. No
historical export, full coverage campaign, package build or final WS-1
qualification was performed. Sequential checks on durable state already
disprove the required guarantees. A concurrency model would not resolve
these failures. The controlled schedules above cover specific orderings.

## What must change before scoped review

Correct the existing ownership and replay checks before adding decision
and disposition records. Include same-model substitutions that keep
valid headers, reciprocal checks for missing records and comparisons
with the complete effect originally returned to the caller. Preserve the
positive retries, continuations and coordinated releases. The recurrence
of these failures warrants reviewing how new record families are tested.

Repeat independent review and acceptance on the corrected integrated
revision. Require typed refusals before incompatible use or mutation
and compare the files after refusal. Investigate the intermittent lock
and cleanup observations separately. No #80 implementation, compatibility
change or publication authority was introduced.

## Local reproduction

Python 3.13.12 and 3.14.3 both used SQLite 3.50.4. The eight scenarios in
the example below produced identical output on both interpreters. SHA-256
of the eight output lines was
`a63654525c6cd7aef0721d804c25cc782b005a6f12b36c301e534cb3902b86dd`.
Each input was valid before the one intervention. The list of gateway
requests did not grow on retry. The separate coordinated test added a
relationship between the two charges. Both warm clients and a fresh client
reproduced the reviewer, revision and missing member failures on that plan.

For comparison, a Python 3.13 process loaded `src` extracted with
`git archive e76c8d37ec52acd4306244d2b5c9fe8115ce931a src` into an
isolated directory. The process verified the imported SDK path before
running the same example with the current test helpers. The lockfile and
project metadata have no diff. All eight outcomes matched. These are
additional cases that already failed on the earlier source. The result
does not change the recorded verdict on the earlier 313 controls.

<details>
<summary>Reproduce the eight failures from a locked SDK checkout</summary>

Use the repository root and a prepared development environment. The
example creates a separate temporary directory for each case. The SQL
changes apply only to those files. The final column shows whether the
unexpected write persisted. A corrected build must diagnose the
inconsistency, refuse affected use and preserve the original files.

```sh
uv run --locked --no-sync --offline python - <<'PY'
import asyncio
import json
import sqlite3
from collections.abc import Awaitable, Callable
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import final, override

import domain_kernel as dk
from domain_kernel.discovery.domain.snapshots.discovery_run import DiscoveryRun
from domain_kernel.discovery.domain.snapshots.extraction_intent import ExtractionIntent
from domain_kernel.discovery.infrastructure.persistence.proposal_batch import _ProposalBatch
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from tests.support.discovery.create_discovery_workspace import create_discovery_workspace
from tests.support.discovery.v23_gateway import V23Gateway

type Change = tuple[str, tuple[str | bytes | int, ...]]
type Replay = Callable[[dk.Model], Awaitable[str]]


@final
class Offline(dk.ModelGateway):
    def __init__(self, *, batch: bool) -> None:
        self.batch_proposals = batch
        self.requests: list[dk.ModelRequest] = []

    @override
    async def generate(self, *, request: dk.ModelRequest) -> dk.ModelResponse:
        self.requests.append(request)
        name = "code" if len(self.requests) == 1 else "provision"
        return dk.ModelResponse(
            model_id="test/offline",
            output_json=json.dumps(
                obj={
                    "concepts": [
                        {
                            "name": name,
                            "display_name": name,
                            "meaning": f"The {name}.",
                            "citations": [1],
                            "confidence": None,
                        }
                    ],
                    "relationships": [],
                }
            ),
        )


async def review(*, model: dk.Model, db: Path, fault: str, changes: list[Change]) -> Replay:
    builder = dk.DomainModelBuilder(model_info=model.info)
    for name in ("estimate", "actual"):
        _ = builder.add_concept(name=name, meaning=f"The {name} charge.")
    case = await model.propose_change_plan(
        actor="writer", plan=builder.build_change_plan(reason="Review both charges.")
    )

    async def decide(*, handle: dk.Model) -> dk.ReviewReceipt:
        return await handle.decide_review(
            actor="first",
            case=case,
            decision=dk.Accept(reason="Approve charges."),
            idempotency_key="charges",
        )

    receipt = await decide(handle=model)
    member = receipt.member_decision_ids[0]
    if fault == "member":
        changes.append(("DELETE FROM dk_decision WHERE id=?", (member.value,)))
    elif fault == "owner":
        changes.append(
            (
                "DELETE FROM dk_operation WHERE operation='decide_review' AND request_key=?",
                ("charges",),
            )
        )
    else:
        tax = await model.propose_definition(
            actor="writer",
            name="tax",
            meaning="Tax charge.",
            body=dk.ConceptDefinition(),
            reason="Separate review.",
        )
        later = await model.decide_review(
            actor="second", case=tax, decision=dk.Accept(reason="Approve tax.")
        )
        if fault == "revision":
            assert receipt.workspace_revision != later.workspace_revision
            wrong = replace(receipt, workspace_revision=later.workspace_revision)
            changes.append(
                (
                    "UPDATE dk_decision SET receipt=? WHERE id=?",
                    (RecordCodec.encode(value=wrong), receipt.decision_id.value),
                )
            )
        else:
            with closing(sqlite3.connect(database=db)) as sql:
                effects: list[tuple[int, str, str]] = sql.execute(
                    "SELECT event, identity, content_hash FROM dk_audit_effect "
                    + "WHERE kind='DecisionId' AND identity IN (?, ?)",
                    (receipt.decision_id.value, later.decision_id.value),
                ).fetchall()
            assert len(effects) == 2
            for (event, _, _), (_, identity, digest) in zip(
                effects, reversed(effects), strict=True
            ):
                changes.append(
                    (
                        "UPDATE dk_audit_effect SET identity=?, content_hash=? "
                        + "WHERE kind='DecisionId' AND event=?",
                        (identity, digest, event),
                    )
                )

    async def replay(handle: dk.Model, /) -> str:
        current = await decide(handle=handle)
        if current != receipt:
            return f"revision {receipt.workspace_revision} became {current.workspace_revision}"
        history = await handle.get_review_history(case_id=case.generated_member_case_ids[0])
        if tuple(record.id for record in history.items) != (member,):
            return "missing member history"
        (event,) = [
            item
            for item in (await handle.get_audit_history()).items
            if any(
                isinstance(v, dk.AuditResource) and v.resource_id == receipt.decision_id
                for v in item.after
            )
        ]
        return "original" if event.actor == "first" else "wrong reviewer"

    return replay


async def extraction(
    *, model: dk.Model, source: dk.SourceRevision, db: Path, fault: str, changes: list[Change]
) -> Replay:
    async def extract(*, handle: dk.Model, name: str) -> dk.DiscoveryDraft:
        return await handle.extract_proposals(
            actor="editor",
            source_revisions=[source],
            additional_instructions=f"Keep {name}.",
            idempotency_key=name,
        )

    expected = await extract(handle=model, name="codes")
    donor = await extract(handle=model, name="names")
    assert expected.processing_fingerprint != donor.processing_fingerprint
    key = expected.id.value
    if fault == "prompt":
        with closing(sqlite3.connect(database=db)) as sql:
            rows: list[tuple[bytes]] = sql.execute(
                "SELECT intent FROM dk_extraction WHERE identity=?", (key,)
            ).fetchall()
        ((raw,),) = rows
        intent = RecordCodec.decode(content=raw, expected=ExtractionIntent)
        changes.append(
            (
                "UPDATE dk_extraction SET intent=? WHERE identity=?",
                (RecordCodec.encode(value=replace(intent, prompt=donor.prompt)), key),
            )
        )
        value = RecordCodec.encode(value=replace(expected, prompt=donor.prompt))
    elif fault == "inline":
        value = RecordCodec.encode(value=replace(expected, proposals=donor.proposals))
    else:
        with closing(sqlite3.connect(database=db)) as sql:
            batches: list[tuple[str, bytes]] = sql.execute(
                "SELECT identity, result FROM dk_extraction WHERE identity<>? "
                + "AND intent=(SELECT intent FROM dk_extraction WHERE identity=?)",
                (key, key),
            ).fetchall()
        ((key, raw),) = batches
        batch = RecordCodec.decode(content=raw, expected=_ProposalBatch, root_type=_ProposalBatch)
        value = RecordCodec.encode(
            value=replace(batch, proposals=tuple(donor.proposals)), root_type=_ProposalBatch
        )
    changes.append(("UPDATE dk_extraction SET result=? WHERE identity=?", (value, key)))

    async def replay(handle: dk.Model, /) -> str:
        current = await extract(handle=handle, name="codes")
        return "original" if current == expected else "wrong draft"

    return replay


async def consolidated(
    *, model: dk.Model, source: dk.SourceRevision, db: Path, changes: list[Change]
) -> Replay:
    async def discover(*, handle: dk.Model) -> dk.DiscoveryResult:
        return await handle.discover(actor="editor", sources=[source], idempotency_key="run")

    expected = await discover(handle=model)
    with closing(sqlite3.connect(database=db)) as sql:
        rows: list[tuple[bytes]] = sql.execute("SELECT content FROM dk_discovery_run").fetchall()
    ((raw,),) = rows
    run = RecordCodec.decode(content=raw, expected=DiscoveryRun)
    source_id = run.tasks[0].draft_id
    assert source_id is not None and source_id != expected.discovery_id
    other = await model.propose_alignment(actor="editor", discovery_id=source_id)
    changed = replace(expected, discovery_id=source_id, reconciliation_id=other.id)
    changes.append(
        (
            "UPDATE dk_discovery_run SET content=? WHERE id=?",
            (RecordCodec.encode(value=replace(run, snapshot=changed)), expected.id.value),
        )
    )

    async def replay(handle: dk.Model, /) -> str:
        current = await discover(handle=handle)
        assert current == await handle.get_discovery_run(run_id=expected.id)
        return "original" if current == expected else "wrong alignment"

    return replay


async def check(*, base: Path, fault: str) -> None:
    gateway = V23Gateway() if fault == "pair" else Offline(batch=fault == "batch")
    model, source = await create_discovery_workspace(path=base, gateway=gateway)
    config = dk.ClientConfiguration(base_dir=base, model_gateway=gateway)
    db = base / ".domain-kernel/state.sqlite3"
    changes: list[Change] = []
    if fault == "pair":
        replay = await consolidated(model=model, source=source, db=db, changes=changes)
    elif fault in ("prompt", "inline", "batch"):
        replay = await extraction(model=model, source=source, db=db, fault=fault, changes=changes)
    else:
        replay = await review(model=model, db=db, fault=fault, changes=changes)
    original = await replay(model)
    assert original == "original"
    calls = len(gateway.requests)
    with closing(sqlite3.connect(database=db)) as sql, sql:
        for query, params in changes:
            cursor = sql.execute(query, params)
            assert cursor.rowcount == 1
        assert sql.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert not sql.execute("PRAGMA foreign_key_check").fetchall()
    before = db.read_bytes()
    client = dk.Client(config=config)
    inspection = await client.inspect_database()
    try:
        current = await (await client.get_project(name="recruitment")).get_model(name="locators")
        result = await replay(current)
    except (dk.DatabaseCompatibilityError, dk.StaleStateError) as error:
        result = type(error).__name__
    assert db.read_bytes() == before and len(gateway.requests) == calls
    try:
        project = await client.create_project(actor="writer", name="after")
    except dk.DatabaseCompatibilityError:
        assert db.read_bytes() == before
        write = "refused"
    else:
        assert (await dk.Client(config=config).get_project(name="after")).id == project.id
        write = "committed"
    print(fault, inspection.code, result, write)


for fault in ("audit", "revision", "member", "owner", "inline", "batch", "prompt", "pair"):
    with TemporaryDirectory() as folder:
        asyncio.run(check(base=Path(folder), fault=fault))
PY
```

</details>

## Regression commands

Use the [contributor setup](../../CONTRIBUTING.md) and a disposable
PostgreSQL database identified by `DK_TEST_POSTGRES_DSN`. This run used
PostgreSQL 18.6 on a private Unix socket. The following selections overlap.

### Independent regression selections

These are the two reviewers' test selections with common paths factored
out. Each reviewer used a separate working directory for temporary data.

```sh
set -- tests/integration/sdk/test_database_compatibility.py \
  tests/integration/sdk/test_sqlite_workspace_safety.py \
  tests/integration/sdk/test_workspace_record_identity.py \
  tests/integration/discovery/test_checkpoint_integrity.py \
  tests/integration/discovery/test_proposal_extraction.py \
  tests/integration/review/test_coordinated_review.py \
  tests/integration/modeling/test_publication.py \
  tests/integration/shared/infrastructure/test_sqlite_schema.py \
  tests/unit/shared/infrastructure/test_workspace_format.py
uv run --locked --no-sync --offline pytest -q -rs --tb=short "$@" \
  tests/unit/discovery/test_discovery_layout.py -k 'not postgresql'
uv run --locked --no-sync --offline pytest -q -rs --tb=short -p no:cacheprovider \
  -k 'not postgres' --hypothesis-seed=770004 "$@" \
  tests/unit/shared/domain/test_record_encoding.py
```

### Local selections

The first five paths in both Python selections cover #79.

```sh
uv run --locked --no-sync --offline pytest -q -rs --tb=short --hypothesis-seed=790013 \
  tests/unit/shared/domain/test_attribution_selectors.py \
  tests/unit/shared/domain/test_definition_support.py \
  tests/integration/modeling/test_definition_support.py \
  tests/integration/review/test_discovery_support.py \
  tests/integration/review/test_reviewed_attribution.py \
  tests/unit/shared/infrastructure/test_workspace_format.py \
  tests/integration/sdk/test_database_compatibility.py \
  tests/integration/sdk/test_workspace_record_identity.py \
  tests/integration/sdk/test_sqlite_workspace_safety.py \
  tests/integration/shared/infrastructure \
  tests/integration/discovery/test_checkpoint_integrity.py \
  tests/integration/discovery/test_proposal_extraction.py \
  tests/integration/review/test_coordinated_review.py \
  tests/integration/modeling/test_publication.py \
  tests/integration/sources/test_source_ingestion.py \
  tests/integration/sources/test_exact_capture_access.py
UV_NO_SYNC=1 uv run --locked --no-sync --offline pre-commit run --all-files --verbose
```

The second interpreter used a separate locked environment with the
`postgres` extra. The ontology test initially skipped. It passed separately
after adding the locked `ontology` extra to that environment.

```sh
uv run --locked --no-sync --offline --python 3.14 pytest -q -rs --tb=short --hypothesis-seed=790013 \
  tests/unit/shared/domain/test_attribution_selectors.py \
  tests/unit/shared/domain/test_definition_support.py \
  tests/integration/modeling/test_definition_support.py \
  tests/integration/review/test_discovery_support.py \
  tests/integration/review/test_reviewed_attribution.py \
  tests/unit/shared/infrastructure/test_workspace_format.py \
  tests/integration/sdk/test_database_compatibility.py::test_definition_attribution_cannot_move_between_rows_after_cache_warmup \
  tests/integration/sdk/test_sqlite_workspace_safety.py::test_commit_can_unlink_a_rollback_journal_during_lookup \
  tests/integration/sdk/test_sqlite_workspace_safety.py::test_second_client_waits_for_a_slow_winner \
  tests/integration/review/test_coordinated_review.py::test_receipt_preserves_decision_member_order \
  tests/integration/modeling/test_publication.py::test_publish_requires_the_exact_preparation_encoding
```

### Focused reruns

Select the corresponding locked environment for each interpreter.

```sh
set -- 'tests/integration/shared/infrastructure/test_idempotency.py::test_concurrent_matching_requests_replay_a_single_outcome[sqlite]' \
  'tests/integration/discovery/test_checkpoint_integrity.py::test_each_checkpoint_requires_its_completed_source_extraction[foreign]'
uv run --locked --no-sync --offline pytest -vv -rs --tb=short --hypothesis-seed=790013 "$@"
uv run --locked --no-sync --offline pytest -q -rs --tb=short --hypothesis-seed=790013 \
  tests/integration/shared/infrastructure/test_idempotency.py \
  tests/integration/discovery/test_checkpoint_integrity.py
uv run --locked --no-sync --offline --python 3.14 pytest -vv -rs --tb=short --hypothesis-seed=790013 \
  tests/unit/shared/domain/test_definition_support.py::test_ontology_uses_the_same_support_without_exposing_a_second_graph "$@"
```
