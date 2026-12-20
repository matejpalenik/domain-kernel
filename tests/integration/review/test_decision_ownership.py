"""Verify exact decision, event, member and operation ownership on reopened stores."""

from __future__ import annotations

import asyncio
import sqlite3
from contextlib import closing
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

import domain_kernel as dk
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


async def _approve_tax(*, model: dk.Model) -> dk.ReviewReceipt:
    tax = await model.propose_definition(
        actor="writer",
        name="tax",
        meaning="Tax charge.",
        body=dk.ConceptDefinition(),
        reason="Separate review.",
    )
    return await model.record_decision(
        actor="reviewer",
        case=tax,
        decision=dk.AcceptChanges(reason="Approve charges."),
        idempotency_key="tax",
    )


def _duplicate_identity(
    *, conn: sqlite3.Connection, original: dk.ReviewReceipt, donor: dk.ReviewReceipt
) -> None:
    assert (
        conn.execute(
            "UPDATE dk_audit_effect SET identity=? WHERE kind='DecisionId' AND identity=?",
            (donor.decision_id.value, original.decision_id.value),
        ).rowcount
        == 1
    )


def _exchange(
    *, conn: sqlite3.Connection, first: str, second: str, kind: str = "DecisionId"
) -> None:
    rows: list[tuple[int, str, str]] = conn.execute(
        """SELECT event, identity, content_hash FROM dk_audit_effect
           WHERE kind=? AND identity IN (?, ?)""",
        (kind, first, second),
    ).fetchall()
    assert {identity for _, identity, _ in rows} == {first, second}
    for (event, _, _), (_, identity, digest) in zip(rows, reversed(rows), strict=True):
        assert (
            conn.execute(
                """UPDATE dk_audit_effect SET identity=?, content_hash=?
                   WHERE kind=? AND event=?""",
                (identity, digest, kind, event),
            ).rowcount
            == 1
        )


def _substitute(
    *, conn: sqlite3.Connection, damage: str, receipt: dk.ReviewReceipt, donor: dk.ReviewReceipt
) -> None:
    identity = receipt.decision_id.value
    if damage == "audit":
        _exchange(conn=conn, first=identity, second=donor.decision_id.value)
    elif damage == "member_audit":
        first, second = receipt.member_decision_ids
        _exchange(conn=conn, first=first.value, second=second.value)
    elif damage == "definitions":
        definitions: list[tuple[str]] = conn.execute(
            "SELECT identity FROM dk_audit_effect WHERE kind='DefinitionId' ORDER BY event"
        ).fetchall()
        ((first_id,), (second_id,), _) = definitions
        _exchange(conn=conn, first=first_id, second=second_id, kind="DefinitionId")
    elif damage in {"reserved", "resolved"}:
        version = 1 if damage == "reserved" else 2
        cases: list[tuple[bytes]] = conn.execute(
            """SELECT content FROM dk_review_case_version WHERE identity = (
               SELECT case_id FROM dk_decision WHERE id=?) AND version=?""",
            (receipt.member_decision_ids[0].value, version),
        ).fetchall()
        ((content,),) = cases
        case = RecordCodec.decode(content=content, expected=dk.ReviewCase)
        _ = conn.execute(
            "UPDATE dk_review_case_version SET content=? WHERE identity=? AND version=?",
            (
                RecordCodec.encode(value=replace(case, reason="Wrong reason.")),
                case.id.value,
                version,
            ),
        )
    elif damage == "actor":
        _ = conn.execute(
            """UPDATE dk_audit SET actor='other' WHERE number IN
               (SELECT event FROM dk_audit_effect WHERE kind='DecisionId' AND identity=?)""",
            (identity,),
        )
    elif damage == "member":
        _ = conn.execute(
            "DELETE FROM dk_decision WHERE id=?", (receipt.member_decision_ids[0].value,)
        )
    elif damage == "owner":
        _ = conn.execute(
            "DELETE FROM dk_operation WHERE operation='decide_review' AND result_id=?", (identity,)
        )
    else:
        target = receipt
        if damage == "member_revision":
            rows: list[tuple[bytes]] = conn.execute(
                "SELECT receipt FROM dk_decision WHERE id=?",
                (receipt.member_decision_ids[0].value,),
            ).fetchall()
            ((raw,),) = rows
            target = RecordCodec.decode(content=raw, expected=dk.ReviewReceipt)
        assert target.workspace_revision != donor.workspace_revision
        altered = replace(target, workspace_revision=donor.workspace_revision)
        _ = conn.execute(
            "UPDATE dk_decision SET receipt=? WHERE id=?",
            (RecordCodec.encode(value=altered), target.decision_id.value),
        )
    assert conn.execute("SELECT changes()").fetchone() == (1,)
    assert conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
    assert not conn.execute("PRAGMA foreign_key_check").fetchall()


@pytest.mark.parametrize(
    "damage",
    [
        "audit",
        "actor",
        "revision",
        "legacy_revision",
        "member_revision",
        "member",
        "member_audit",
        "definitions",
        "reserved",
        "resolved",
        "owner",
    ],
)
async def test_exact_decision_ownership(tmp_path: Path, damage: str) -> None:
    config = dk.ClientConfiguration(base_dir=tmp_path)
    client = dk.Client(config=config)
    project = await client.create_project(actor="writer", name="delivery")
    model = await project.create_model(
        actor="writer", name="charges", kind=dk.ModelKind.OBSERVED, description="Delivery terms."
    )
    builder = dk.DomainModelBuilder(model_info=model.info)
    for name in ("estimate", "actual"):
        _ = builder.add_concept(name=name, meaning=f"The {name} charge.")
    case = await model.propose_change_plan(
        actor="writer", plan=builder.build_change_plan(reason="Review both charges.")
    )

    async def decide(*, handle: dk.Model) -> dk.ReviewReceipt:
        return await handle.record_decision(
            actor="reviewer",
            case=case,
            decision=dk.AcceptChanges(reason="Approve charges."),
            idempotency_key="charges",
        )

    receipt = await decide(handle=model)
    donor = await _approve_tax(model=model)
    path = tmp_path / ".domain-kernel/state.sqlite3"
    if damage == "legacy_revision":
        with closing(sqlite3.connect(database=path)) as conn, conn:
            assert conn.execute(
                """UPDATE dk_operation SET result_kind='decision', result_version=NULL
                   WHERE operation='decide_review'"""
            ).rowcount == len((receipt, donor))
    assert await decide(handle=model) == receipt
    assert (await client.inspect_database()).status == "ready"
    _ = await client.create_project(actor="writer", name="warm")
    with closing(sqlite3.connect(database=path)) as conn, conn:
        _substitute(conn=conn, damage=damage, receipt=receipt, donor=donor)

    before = await asyncio.to_thread(path.read_bytes)
    family = "review_receipt" if "revision" in damage else "decision"
    for reader in (client, dk.Client(config=config)):
        report = await reader.inspect_database()
        assert report.code == "database_record"
        assert report.record_family == family
        current = await (await reader.get_project(name="delivery")).get_model(name="charges")
        for case_id in (case.id, case.generated_member_case_ids[0]):
            with pytest.raises(dk.DatabaseCompatibilityError):
                _ = await current.get_review_history(case_id=case_id)
        if damage in {"reserved", "resolved"}:
            with pytest.raises(dk.DatabaseCompatibilityError):
                _ = await current.get_review_case(
                    case_id=case.generated_member_case_ids[0],
                )
            with pytest.raises(dk.DatabaseCompatibilityError):
                _ = await current.list_review_cases()
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await current.get_audit_history()
        with pytest.raises(dk.DatabaseCompatibilityError) as retry:
            _ = await decide(handle=current)
        assert retry.value.inspection == report
        with pytest.raises(dk.DatabaseCompatibilityError):
            await reader.initialize_database()
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await reader.create_project(actor="writer", name="forbidden")
        assert before == await asyncio.to_thread(path.read_bytes)
        assert list(path.parent.iterdir()) == [path]


@pytest.mark.parametrize("damage", ["reservation", "regroup", "after_approval"])
async def test_rejected_plan_keeps_exact_release(tmp_path: Path, damage: str) -> None:
    config = dk.ClientConfiguration(base_dir=tmp_path)
    writer = dk.Client(config=config)
    project = await writer.create_project(actor="writer", name="delivery")
    model = await project.create_model(
        actor="writer", name="terms", kind=dk.ModelKind.OBSERVED, description="Charges."
    )
    tax = await model.propose_definition(
        actor="writer",
        name="tax",
        meaning="Tax charge.",
        body=dk.ConceptDefinition(),
        reason="Check tax.",
    )
    plan = dk.DomainModelBuilder(model_info=model.info)
    _ = plan.add_concept(name="estimate", meaning="Estimate.")
    _ = plan.include_case(case=tax, decision=dk.AcceptChanges(reason="Approve tax."))
    parent = await model.propose_change_plan(
        actor="writer", plan=plan.build_change_plan(reason="Inspect charges.")
    )

    async def reject(handle: dk.Model, /) -> dk.ReviewReceipt:
        return await handle.record_decision(
            actor="reviewer",
            case=parent,
            decision=dk.RejectChanges(reason="Split."),
            idempotency_key="reject",
        )

    receipt = await reject(model)
    released = await model.get_review_case(case_id=tax.id)
    assert released == replace(tax, version=tax.version + 2)
    assert not (await model.get_review_history(case_id=tax.id)).items
    if damage == "after_approval":
        _ = await model.record_decision(
            actor="reviewer", case=released, decision=dk.AcceptChanges(reason="Checked separately.")
        )
    assert (await writer.inspect_database()).status == "ready"
    assert await reject(model) == receipt
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        if damage == "reservation":
            _ = conn.execute(
                "DELETE FROM dk_review_case_version WHERE identity=? AND version=?",
                (tax.id.value, released.version - 1),
            )
        else:
            wrong = replace(released, grouped_by_case_id=parent.id)
            _ = conn.execute(
                "UPDATE dk_review_case_version SET content=? WHERE identity=? AND version=?",
                (RecordCodec.encode(value=wrong), tax.id.value, released.version),
            )
        assert conn.execute("SELECT changes()").fetchone() == (1,)
    before = await asyncio.to_thread(path.read_bytes)
    for client in (writer, dk.Client(config=config)):
        current = await (await client.get_project(name="delivery")).get_model(name="terms")
        assert (await client.inspect_database()).code == "database_record"
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await current.get_review_case(case_id=tax.id)
        for subject in (parent.id, tax.id):
            with pytest.raises(dk.DatabaseCompatibilityError):
                _ = await current.get_review_history(case_id=subject)
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await reject(current)
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await client.create_project(actor="writer", name="forbidden")
        assert await asyncio.to_thread(path.read_bytes) == before


@pytest.mark.parametrize("damage", ["retag", "duplicate", "without_effect"])
async def test_decision_effects_belong_only_to_their_own_successful_action(
    tmp_path: Path, damage: str
) -> None:
    config = dk.ClientConfiguration(base_dir=tmp_path)
    writer = dk.Client(config=config)
    project = await writer.create_project(actor="writer", name="freight")
    model = await project.create_model(
        actor="writer", name="terms", kind=dk.ModelKind.OBSERVED, description="Charges."
    )
    case = await model.propose_definition(
        actor="writer",
        name="charge",
        meaning="A charge.",
        body=dk.ConceptDefinition(),
        reason="Propose.",
    )
    receipt = await model.record_decision(
        actor="reviewer",
        case=case,
        decision=dk.AcceptChanges(reason="Approve."),
        idempotency_key="check",
    )
    assert (await writer.inspect_database()).status == "ready"
    before_page = await model.get_audit_history()
    assert (
        sum(
            isinstance(value, dk.AuditResource) and value.resource_id == receipt.decision_id
            for event in before_page.items
            for value in event.after
        )
        == 1
    )
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        if damage == "duplicate":
            _ = conn.execute("""
                INSERT INTO dk_audit_effect(
                    event,"group",position,kind,identity,revision,content_hash
                )
                SELECT (SELECT number FROM dk_audit WHERE action='propose_change'),
                       "group",position,kind,identity,revision,content_hash
                FROM dk_audit_effect WHERE kind='DecisionId'
            """)
        elif damage == "retag":
            _ = conn.execute(
                "UPDATE dk_audit SET action='propose_change' WHERE action='decide_review'"
            )
        else:
            _ = conn.execute(
                "UPDATE dk_audit SET action='decide_review' WHERE action='propose_change'"
            )
        assert conn.execute("SELECT changes()").fetchone() == (1,)
    before = await asyncio.to_thread(path.read_bytes)
    for client in (writer, dk.Client(config=config)):
        reopened = await client.get_project(name="freight")
        current = await reopened.get_model(name="terms")
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await reopened.get_audit_history()
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await current.get_audit_history()
        assert (await client.inspect_database()).record_family == "decision"
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await client.create_project(actor="writer", name="forbidden")
        assert before == await asyncio.to_thread(path.read_bytes)


def _damage_approval(
    *, path: Path, damage: str, receipt: dk.ReviewReceipt, donor: dk.ReviewReceipt | None
) -> None:
    with closing(sqlite3.connect(database=path)) as conn, conn:
        rows: list[tuple[int]] = conn.execute(
            "SELECT event FROM dk_audit_effect WHERE kind='DecisionId' AND identity=?",
            (receipt.decision_id.value,),
        ).fetchall()
        ((event,),) = rows
        if donor is not None:
            _duplicate_identity(conn=conn, original=receipt, donor=donor)
        elif damage == "after_only":
            _ = conn.execute(
                """DELETE FROM dk_audit_effect WHERE event=? AND kind='ReviewCaseId'
                   AND "group"='before'""",
                (event,),
            )
        elif damage in ("retag", "retag_missing"):
            _ = conn.execute("UPDATE dk_audit SET action='propose_change' WHERE number=?", (event,))
        elif damage in ("failed", "failed_missing"):
            _ = conn.execute("UPDATE dk_audit SET outcome='failed' WHERE number=?", (event,))
        elif damage == "position":
            _ = conn.execute(
                "UPDATE dk_audit_effect SET position=3 WHERE event=? AND kind='DecisionId'",
                (event,),
            )
        elif damage == "definition":
            _ = conn.execute(
                """UPDATE dk_audit_effect SET "group"='before', position=1
                   WHERE event=? AND kind='DefinitionId'""",
                (event,),
            )
        else:
            _ = conn.execute(
                """INSERT INTO dk_audit_effect(event,"group",position,kind,identity,content_hash)
                   SELECT (SELECT min(number) FROM dk_audit WHERE action='propose_change'),
                          "group",position,kind,identity,content_hash FROM dk_audit_effect
                   WHERE event=? AND kind='DecisionId'""",
                (event,),
            )
        assert conn.execute("SELECT changes()").fetchone() == (1,)
        if damage in ("retag_missing", "failed_missing", "duplicate_missing", "after_only"):
            assert (
                conn.execute(
                    "DELETE FROM dk_decision WHERE id=?", (receipt.decision_id.value,)
                ).rowcount
                == 1
            )


@pytest.mark.parametrize(
    "damage",
    [
        "retag",
        "failed",
        "position",
        "definition",
        "duplicate",
        "retag_missing",
        "failed_missing",
        "duplicate_missing",
        "after_only",
    ],
)
async def test_bad_decision_event_preserves_independent_case_reads(
    tmp_path: Path, damage: str
) -> None:
    config = dk.ClientConfiguration(base_dir=tmp_path)
    writer = dk.Client(config=config)
    project = await writer.create_project(name="delivery", actor="writer")
    model = await project.create_model(
        name="charges", actor="writer", kind=dk.ModelKind.OBSERVED, description="Charges."
    )
    first, second = [
        await model.propose_definition(
            actor="writer",
            name=name,
            meaning=f"The {name} amount.",
            body=dk.ConceptDefinition(),
            reason="Check.",
        )
        for name in ("estimate", "actual")
    ]
    receipt = await model.record_decision(
        actor="reviewer", case=first, decision=dk.AcceptChanges(reason="Checked.")
    )
    donor = await _approve_tax(model=model) if damage == "duplicate_missing" else None
    _ = await model.record_decision(
        actor="reviewer", case=second, decision=dk.AcceptChanges(reason="Independent.")
    )
    expected = await model.get_review_case(case_id=second.id)
    history = await model.get_review_history(case_id=second.id)
    assert len(history.items) == 1
    assert (await writer.inspect_database()).status == "ready"
    path = tmp_path / ".domain-kernel/state.sqlite3"
    _damage_approval(path=path, damage=damage, receipt=receipt, donor=donor)
    before = await asyncio.to_thread(path.read_bytes)
    for client in (writer, dk.Client(config=config)):
        current = await (await client.get_project(name="delivery")).get_model(name="charges")
        assert await current.get_review_case(case_id=second.id) == expected
        assert (
            await current.get_review_case(case_id=second.id, version=expected.version) == expected
        )
        assert await current.get_review_history(case_id=second.id) == history
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await current.get_review_case(case_id=first.id)
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await current.get_review_case(case_id=first.id, version=receipt.case_version)
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await current.get_review_history(case_id=first.id)
        if donor is not None:
            with pytest.raises(dk.DatabaseCompatibilityError):
                _ = await current.get_review_case(case_id=donor.case_id)
            with pytest.raises(dk.DatabaseCompatibilityError):
                _ = await current.get_review_history(case_id=donor.case_id)
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await current.get_audit_history()
        assert (await client.inspect_database()).record_family == "decision"
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await client.create_project(actor="writer", name="forbidden")
        assert await asyncio.to_thread(path.read_bytes) == before


@pytest.mark.parametrize("damage", ["case", "case_and_receipt", "decision_and_receipt"])
async def test_legacy_revision_cannot_skip_a_prior_approval(tmp_path: Path, damage: str) -> None:
    config = dk.ClientConfiguration(base_dir=tmp_path)
    writer = dk.Client(config=config)
    project = await writer.create_project(name="delivery", actor="writer")
    model = await project.create_model(
        name="charges", actor="writer", kind=dk.ModelKind.OBSERVED, description="Charges."
    )
    first, second = [
        await model.propose_definition(
            actor="writer",
            name=name,
            meaning=f"The {name} amount.",
            body=dk.ConceptDefinition(),
            reason="Check.",
        )
        for name in ("estimate", "actual")
    ]
    accepted = await model.record_decision(
        actor="reviewer", case=first, decision=dk.AcceptChanges(reason="Checked.")
    )
    refused = await model.record_decision(
        actor="reviewer", case=second, decision=dk.RejectChanges(reason="Declined.")
    )
    assert accepted.workspace_revision == refused.workspace_revision == 1
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        assert conn.execute(
            """UPDATE dk_operation SET result_kind='decision', result_version=NULL
               WHERE operation='decide_review'"""
        ).rowcount == len((accepted, refused))
    expected = await model.get_review_history(case_id=second.id)
    current = await model.get_review_case(case_id=second.id)
    assert (await writer.inspect_database()).status == "ready"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        if damage == "decision_and_receipt":
            assert (
                conn.execute(
                    "DELETE FROM dk_decision WHERE id=?", (accepted.decision_id.value,)
                ).rowcount
                == 1
            )
        else:
            assert (
                conn.execute(
                    "DELETE FROM dk_review_case_version WHERE identity=? AND version=?",
                    (first.id.value, first.version),
                ).rowcount
                == 1
            )
        if damage != "case":
            assert (
                conn.execute(
                    "UPDATE dk_decision SET receipt=? WHERE id=?",
                    (
                        RecordCodec.encode(value=replace(refused, workspace_revision=0)),
                        refused.decision_id.value,
                    ),
                ).rowcount
                == 1
            )

    before = await asyncio.to_thread(path.read_bytes)
    for client in (writer, dk.Client(config=config)):
        reopened = await (await client.get_project(name="delivery")).get_model(name="charges")
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await reopened.get_review_history(case_id=first.id)
        if damage == "case":
            assert await reopened.get_review_history(case_id=second.id) == expected
            assert await reopened.get_review_case(case_id=second.id) == current
        else:
            with pytest.raises(dk.DatabaseCompatibilityError):
                _ = await reopened.get_review_history(case_id=second.id)
            with pytest.raises(dk.DatabaseCompatibilityError):
                _ = await reopened.get_review_case(case_id=second.id)
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await client.create_project(actor="writer", name="forbidden")
        assert await asyncio.to_thread(path.read_bytes) == before


@pytest.mark.parametrize(
    "damage", ["decision", "audit", "receipt", "reservation", "retag_missing", "duplicate_missing"]
)
async def test_released_pending_cases_still_require_the_parent_decision(
    tmp_path: Path, damage: str
) -> None:
    config = dk.ClientConfiguration(base_dir=tmp_path)
    writer = dk.Client(config=config)
    project = await writer.create_project(name="delivery", actor="writer")
    model = await project.create_model(
        name="charges", actor="writer", kind=dk.ModelKind.OBSERVED, description="Charges."
    )
    leaves = [
        await model.propose_definition(
            actor="writer",
            name=name,
            meaning=f"The {name} amount.",
            body=dk.ConceptDefinition(),
            reason="Check.",
        )
        for name in ("estimate", "actual")
    ]
    parent = await model.propose_change_set(
        actor="author",
        decisions=[
            dk.CaseDecision(
                case_id=leaf.id,
                expected_version=leaf.version,
                decision=dk.AcceptChanges(reason="Reviewed."),
            )
            for leaf in leaves
        ],
        expected_workspace_revision=model.info.revision,
        reason="Review together.",
    )
    result = await model.record_decision(
        actor="expert", case=parent, decision=dk.RejectChanges(reason="Split.")
    )
    assert not result.member_decision_ids
    donor = await _approve_tax(model=model) if damage == "duplicate_missing" else None
    pending = (await model.list_review_cases(status=dk.CaseStatus.PENDING)).items
    assert {case.id for case in pending} == {leaf.id for leaf in leaves}
    for leaf in leaves:
        assert not (await model.get_review_history(case_id=leaf.id)).items
    assert (await writer.inspect_database()).status == "ready"
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        identity = (result.decision_id.value,)
        if damage in ("decision", "retag_missing", "duplicate_missing"):
            if donor is not None:
                _duplicate_identity(conn=conn, original=result, donor=donor)
            elif damage == "retag_missing":
                assert (
                    conn.execute(
                        "UPDATE dk_audit SET action='propose_change' WHERE action='decide_review'"
                    ).rowcount
                    == 1
                )
            _ = conn.execute("DELETE FROM dk_decision WHERE id=?", identity)
        elif damage == "receipt":
            _ = conn.execute("UPDATE dk_decision SET receipt=X'00' WHERE id=?", identity)
        elif damage == "reservation":
            _ = conn.execute(
                """DELETE FROM dk_audit_effect WHERE kind='ReviewCaseId' AND identity=?
                   AND position>=2 AND event IN
                   (SELECT number FROM dk_audit WHERE action='propose_change')""",
                (leaves[0].id.value,),
            )
        else:
            _ = conn.execute(
                "DELETE FROM dk_audit_effect WHERE kind='DecisionId' AND identity=?", identity
            )
        assert conn.execute("SELECT changes()").fetchone() == (1,)
    before = await asyncio.to_thread(path.read_bytes)
    for client in (writer, dk.Client(config=config)):
        reopened = await (await client.get_project(name="delivery")).get_model(name="charges")
        for leaf in pending:
            with pytest.raises(dk.DatabaseCompatibilityError):
                _ = await reopened.get_review_history(case_id=leaf.id)
            with pytest.raises(dk.DatabaseCompatibilityError):
                _ = await reopened.get_review_case(case_id=leaf.id)
            with pytest.raises(dk.DatabaseCompatibilityError):
                _ = await reopened.get_review_case(case_id=leaf.id, version=leaf.version)
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await reopened.list_review_cases(status=dk.CaseStatus.PENDING)
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await client.create_project(actor="writer", name="forbidden")
        assert await asyncio.to_thread(path.read_bytes) == before


@settings(max_examples=6, deadline=timedelta(seconds=60))
@example(actions=["decline", "accept", "release", "decline", "plan"])
@given(
    actions=st.lists(
        st.sampled_from(("decline", "accept", "plan", "release")), min_size=1, max_size=4
    )
)
async def test_legacy_revisions_follow_the_committed_review_sequence(actions: list[str]) -> None:
    """Derive each expected revision from the actions, without querying the model counter."""
    with TemporaryDirectory() as directory:
        base = Path(directory)
        config = dk.ClientConfiguration(base_dir=base)
        project = await dk.Client(config=config).create_project(actor="writer", name="freight")
        model = await project.create_model(
            actor="writer", name="terms", kind=dk.ModelKind.OBSERVED, description="Charges."
        )
        expected = 0
        history: list[
            tuple[dk.ReviewCase, dk.AcceptChanges | dk.RejectChanges, str, dk.ReviewReceipt]
        ] = []
        for index, step in enumerate(actions):
            name = f"charge-{index}"
            if step in ("plan", "release"):
                current = await project.get_model(name="terms")
                builder = dk.DomainModelBuilder(model_info=current.info)
                _ = builder.add_concept(name=name, meaning="A charge.")
                case = await current.propose_change_plan(
                    actor="writer", plan=builder.build_change_plan(reason="Reserve the charge.")
                )
                expected += 2  # Reserve and resolve, including a rejected plan.
            else:
                case = await model.propose_definition(
                    actor="writer",
                    name=name,
                    meaning="A charge.",
                    body=dk.ConceptDefinition(),
                    reason="Check the charge.",
                )
                expected += int(step == "accept")
            action = (
                dk.AcceptChanges(reason="Checked.")
                if step in ("accept", "plan")
                else dk.RejectChanges(reason="Declined.")
            )
            receipt = await model.record_decision(
                actor="reviewer", case=case, decision=action, idempotency_key=name
            )
            assert receipt.workspace_revision == expected
            history.append((case, action, name, receipt))

        path = base / ".domain-kernel/state.sqlite3"
        with closing(sqlite3.connect(database=path)) as conn, conn:
            assert conn.execute(
                """UPDATE dk_operation SET result_kind='decision', result_version=NULL
                   WHERE operation='decide_review'"""
            ).rowcount == len(history)
        reader = dk.Client(config=config)
        restored = await (await reader.get_project(name="freight")).get_model(name="terms")
        for case, action, name, receipt in history:
            assert (
                await restored.record_decision(
                    actor="reviewer", case=case, decision=action, idempotency_key=name
                )
                == receipt
            )
        original = history[0][-1]
        with closing(sqlite3.connect(database=path)) as conn, conn:
            altered = replace(original, workspace_revision=original.workspace_revision + 1)
            assert (
                conn.execute(
                    "UPDATE dk_decision SET receipt=? WHERE id=?",
                    (RecordCodec.encode(value=altered), original.decision_id.value),
                ).rowcount
                == 1
            )
        before = await asyncio.to_thread(path.read_bytes)
        assert (await reader.inspect_database()).record_family == "review_receipt"
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await restored.get_review_history(case_id=original.case_id)
        assert await asyncio.to_thread(path.read_bytes) == before
